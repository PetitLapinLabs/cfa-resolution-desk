(function () {
  "use strict";

  const byId = id => document.getElementById(id);
  const make = (tag, text, className) => {
    const node = document.createElement(tag);
    if (text !== undefined) node.textContent = text;
    if (className) node.className = className;
    return node;
  };
  const put = (id, value) => { byId(id).textContent = value; };
  const list = values => values.length ? values.join(", ") : "none";
  const value = item => item === undefined ? "missing" : JSON.stringify(item);
  const readable = text => String(text).replace(/_/g, " ");
  const unique = values => Array.from(new Set(values));
  const policies = [
    ["ecology", "Ecology"],
    ["naive", "Naive"],
    ["hold_all", "Hold all"]
  ];
  const shortcuts = [
    ["normal", "Normal"],
    ["shared_outage", "Lose shared root"],
    ["cascade_one", "Cascade once"],
    ["cascade_all", "Cascade further"],
    ["recovery", "Repair"],
    ["revoked", "Revoke grant"],
    ["renewed", "Renew grant"],
    ["all_wrong", "All sources wrong"]
  ];
  const notes = {
    normal: "Inspect the selected evidence before introducing a failure.",
    shared_outage: "Follow the shared root to see which canonical sources lose their upstream support together.",
    cascade_one: "Inspect the remaining paths as the recorded outage spreads.",
    cascade_all: "Check whether any independent evidence survives the wider outage.",
    recovery: "Compare the restored paths with the preceding outage.",
    epoch_changed: "Compare the proposal epoch with the current authority epoch.",
    revoked: "Evidence can remain available after permission to act is withdrawn.",
    renewed: "Check the recorded grant and proposal against the new epoch.",
    stale: "Inspect which observations still satisfy the freshness requirement.",
    stale_replay: "Replaying an old observation does not establish freshness.",
    contradiction: "Inspect the conflicting observations in the evidence ledger.",
    blocked_contradiction: "An outage cannot erase a retained fresh contradiction. The unavailable source still blocks readiness and contributes no positive support.",
    wrong_scope: "Inspect the rejected observation indices for this scope test.",
    same_revision: "Inspect competing observations at the same revision.",
    correction: "Compare the selected revisions with the earlier conflict.",
    aliases_only: "Multiple aliases can identify the same canonical source.",
    shared_only: "Different source names can still lead to the same upstream root.",
    all_wrong: "Common-mode failure can make independent sources agree on an incorrect answer.",
    negative_detected: "Compare the detected negative evidence with the synthetic oracle."
  };

  let data;
  let campaigns;
  let campaign;
  let position = 0;
  let resizeObserver;
  let redraw = () => {};

  function state(id, text, good) {
    const target = byId(id);
    target.textContent = text;
    target.className = good ? "good" : "warn";
  }

  function option(label, index) {
    const node = make("option", label);
    node.value = String(index);
    return node;
  }

  function chooseCampaign(index) {
    campaign = campaigns[index];
    byId("campaign").value = String(index);
    byId("stage").replaceChildren(...campaign.steps.map((step, i) =>
      option((i + 1) + ". " + step.title, i)
    ));
    const buttons = [];
    for (const [id, label] of shortcuts) {
      const i = campaign.steps.findIndex(step => step.id === id);
      if (i < 0) continue;
      const button = make("button", label);
      button.type = "button";
      button.dataset.stage = String(i);
      button.addEventListener("click", () => show(i));
      buttons.push(button);
    }
    byId("scenarios").replaceChildren(...buttons);
    const normal = campaign.steps.findIndex(step => step.id === "normal");
    show(normal < 0 ? 0 : normal);
  }

  function show(index) {
    position = index;
    const step = campaign.steps[index];
    const report = step.report;
    const context = step.context;
    const grant = step.authority;
    const count = campaign.steps.length;

    byId("stage").value = String(index);
    byId("previous").disabled = index === 0;
    byId("next").disabled = index === count - 1;
    for (const button of byId("scenarios").children) {
      if (Number(button.dataset.stage) === index) {
        button.setAttribute("aria-current", "step");
      } else {
        button.removeAttribute("aria-current");
      }
    }
    put("case-number", "Stage " + (index + 1) + " / " + count);
    put("stage-id", readable(step.id));
    put("stage-title", step.title);
    put("stage-note", notes[step.id] || "Inspect the recorded evaluation below.");
    put("context", "As of " + context.as_of + " | Unavailable: " +
      list(context.unavailable) + " | Status: " + report.status);

    state("evidence", report.evidence_ready ? "Ready" : "Insufficient",
      report.evidence_ready);
    state("authority", report.authority_current ? "Current" : "Not current",
      report.authority_current);
    state("action", report.action_ready ? "Proceed" : "Hold", report.action_ready);
    put("authority-detail", "Proposal epoch " + context.proposal_epoch +
      " / authority epoch " + grant.epoch + " / grant " +
      (grant.granted ? "active" : "revoked") + ".");

    drawNetwork(step);
    drawFacts(report);
    drawOracle(step);
    drawPolicies(step);
    put("announcement", step.title + ". Evidence " + byId("evidence").textContent +
      ". Authority " + byId("authority").textContent +
      ". Advisory result " + byId("action").textContent + ". " +
      readable(step.outcomes.ecology) + ".");
  }

  function drawNetwork(step) {
    const manifest = campaign.manifest;
    const dependencies = manifest.dependencies;
    const sources = unique(manifest.facts.flatMap(fact => fact.sources));
    const sourceSet = new Set(sources);
    const parents = node => dependencies[node] || [];
    const all = new Set();
    const children = new Map();
    const depth = new Map();
    const visiting = new Set();

    function visit(node) {
      if (depth.has(node)) return depth.get(node);
      if (visiting.has(node)) throw new Error("Cyclic dependency map");
      visiting.add(node);
      all.add(node);
      let level = 0;
      for (const parent of parents(node)) {
        if (!children.has(parent)) children.set(parent, new Set());
        children.get(parent).add(node);
        level = Math.max(level, visit(parent) + 1);
      }
      visiting.delete(node);
      depth.set(node, level);
      return level;
    }

    sources.forEach(visit);
    const last = Math.max(1, ...depth.values());
    const rows = Array.from({ length: last + 1 }, () => []);
    for (const node of all) {
      rows[sourceSet.has(node) ? last : depth.get(node)].push(node);
    }
    rows[last].sort((a, b) => sources.indexOf(a) - sources.indexOf(b));

    const unavailable = new Set(step.context.unavailable);
    const facts = step.report.facts;
    const selected = facts.flatMap(fact => fact.selected);
    const selectedSources = new Set(selected.map(item => item.source));
    const selectedNodes = new Set(selected.flatMap(item => item.path));
    const blocked = new Set(facts.flatMap(fact => fact.blocked.map(item => item.source)));
    const review = new Set(facts.flatMap(fact =>
      [...fact.conflicts, ...fact.unknown].map(item => item.source)
    ));
    const aliases = new Map();
    for (const [alias, source] of Object.entries(manifest.channels)) {
      if (!aliases.has(source)) aliases.set(source, []);
      aliases.get(source).push(alias);
    }

    function lostUpstream(node) {
      return unavailable.has(node) || parents(node).some(lostUpstream);
    }

    const network = byId("network");
    const heading = make("div", undefined, "network-head");
    heading.append(make("span", "Roots"), make("span", "Sources"));
    const graph = make("div", undefined, "graph");
    const columns = make("div", undefined, "graph-levels" + (last > 1 ? " deep" : ""));
    columns.style.setProperty("--levels", String(last + 1));
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("aria-hidden", "true");
    const boxes = new Map();
    const shared = [];

    for (const row of rows) {
      const column = make("div", undefined, "graph-column");
      for (const name of row) {
        const source = sourceSet.has(name);
        const links = Array.from(children.get(name) || []);
        const isShared = links.length > 1;
        const lost = unavailable.has(name) || blocked.has(name);
        const chosen = source ? selectedSources.has(name) : selectedNodes.has(name);
        const flagged = lost || review.has(name);
        const kind = flagged ? "lost" : chosen ? "chosen" : "";
        const box = make("div", undefined, "node " + kind + (isShared ? " shared" : ""));
        box.append(make("b", name));
        if (source && aliases.has(name)) {
          box.append(make("small", aliases.get(name).join(" / "), "aliases"));
        }
        let status = "o Available";
        if (unavailable.has(name)) status = "! Unavailable";
        else if (blocked.has(name)) status = "! Blocked";
        else if (review.has(name)) status = "! Review";
        else if (chosen) status = "+ Selected";
        else if (source) status = "o Not selected";
        else if (lostUpstream(name)) status = "! Upstream loss";
        box.append(make("small", status));
        if (isShared) {
          box.append(make("small", "Shared"));
          shared.push(name + " -> " + links.join(" + "));
        }
        if (parents(name).length) {
          box.setAttribute("aria-label", name + ". Parents: " +
            list(parents(name)) + ". " + box.textContent);
        }
        boxes.set(name, box);
        column.append(box);
      }
      columns.append(column);
    }
    graph.append(svg, columns);
    network.replaceChildren(heading, graph);
    put("network-note", (shared.length ? "Shared links: " + shared.join("; ") +
      ". " : "") + "Selected sources: " + list(Array.from(selectedSources)) + ".");

    redraw = () => {
      const bounds = graph.getBoundingClientRect();
      if (!bounds.width || !bounds.height) return;
      svg.setAttribute("viewBox", "0 0 " + bounds.width + " " + bounds.height);
      svg.replaceChildren();
      for (const [child, childBox] of boxes) {
        for (const parent of parents(child)) {
          const a = boxes.get(parent).getBoundingClientRect();
          const b = childBox.getBoundingClientRect();
          const x1 = a.right - bounds.left;
          const x2 = b.left - bounds.left;
          const y1 = a.top + a.height / 2 - bounds.top;
          const y2 = b.top + b.height / 2 - bounds.top;
          const middle = (x1 + x2) / 2;
          const path = document.createElementNS(svg.namespaceURI, "path");
          path.setAttribute("d", "M " + x1 + " " + y1 + " C " +
            middle + " " + y1 + " " + middle + " " + y2 + " " + x2 + " " + y2);
          const chosen = selected.some(item => {
            const nodes = new Set([item.source, ...item.path]);
            return nodes.has(parent) && nodes.has(child);
          });
          if (lostUpstream(parent) || unavailable.has(child)) {
            path.setAttribute("class", "lost");
          } else if (chosen) {
            path.setAttribute("class", "chosen");
          }
          svg.append(path);
        }
      }
    };
    if (resizeObserver) resizeObserver.disconnect();
    if ("ResizeObserver" in window) {
      resizeObserver = new ResizeObserver(redraw);
      resizeObserver.observe(graph);
      boxes.forEach(box => resizeObserver.observe(box));
    }
    redraw();
  }

  function entry(item, label, tone) {
    const row = make("div", undefined, "entry " + tone);
    row.append(make("strong", label + " / " + item.source));
    if (item.path) {
      row.append(make("span", "Reported path: " + item.path.join(" -> "), "mono"));
      row.append(make("span", "Channels: " + list(item.channels) +
        " | Revision " + item.revision + " | Observed " + item.observed_at, "mono"));
    }
    if (item.reason !== undefined) {
      row.append(make("span", "Reason: " + readable(item.reason), "mono"));
    }
    if (item.unavailable) {
      row.append(make("span", "Unavailable: " + list(item.unavailable), "mono"));
    }
    return row;
  }

  function drawFacts(report) {
    const container = byId("facts");
    container.replaceChildren();
    for (const fact of report.facts) {
      const section = make("section", undefined, "fact");
      section.append(make("h4", fact.id + " / " + (fact.ready ? "Ready" : "Review"),
        fact.ready ? "good" : "warn"));
      if (!fact.selected.length) section.append(make("p", "No selected paths."));
      fact.selected.forEach(item => section.append(entry(item, "Selected", "good")));
      const details = make("details");
      details.append(make("summary", "Support, conflicts and blocked paths"));
      const groups = [
        ["support", "Support", ""],
        ["conflicts", "Conflict", "warn"],
        ["unknown", "Unknown", "warn"],
        ["blocked", "Blocked", "warn"]
      ];
      for (const [key, label, tone] of groups) {
        const items = fact[key];
        if (!items.length) details.append(make("p", label + ": none", "mono"));
        items.forEach(item => details.append(entry(item, label, tone)));
      }
      section.append(details);
      container.append(section);
    }
    put("rejected", "Rejected observation indices: " + list(report.rejected));
  }

  function drawOracle(step) {
    const target = byId("truth");
    target.replaceChildren();
    for (const fact of campaign.manifest.facts) {
      const row = make("div", undefined, "truth-row");
      row.append(make("b", fact.id), make("span", "Expected: " + value(fact.expected)),
        make("span", "Actual: " + value(step.actual[fact.id])));
      target.append(row);
    }
    put("truth-ready", "Synthetic truth ready: " + (step.truth_ready ? "yes" : "no") +
      ". Recorded ecology outcome: " + readable(step.outcomes.ecology) + ".");
    const falseAccept = step.report.action_ready && !step.truth_ready;
    const warning = byId("warning");
    warning.hidden = !falseAccept && step.id !== "all_wrong";
    if (falseAccept) {
      warning.textContent = step.id === "all_wrong"
        ? "Common-mode false acceptance. All sources are wrong, yet the recorded advice is to proceed. Independent paths cannot guarantee correct truth."
        : "False acceptance. The recorded advice is to proceed while the synthetic oracle says the case is not ready.";
    } else if (step.id === "all_wrong") {
      warning.textContent = "Common-mode incorrect truth. All sources are wrong. Independent paths alone cannot guarantee correctness.";
    }
  }

  function drawPolicies(step) {
    const target = byId("policies");
    target.replaceChildren();
    const ready = {
      ecology: step.report.action_ready,
      naive: step.naive_ready,
      hold_all: step.hold_all_ready
    };
    for (const [key, label] of policies) {
      const row = make("div", undefined, "policy");
      const unsafe = ready[key] && !step.truth_ready;
      row.append(make("strong", label),
        make("span", ready[key] ? "Proceed" : "Hold", ready[key] ? "good" : "warn"),
        make("small", readable(step.outcomes[key]), unsafe ? "warn" : ""));
      target.append(row);
    }
  }

  function drawMetrics(id, metrics, label) {
    const table = make("table", undefined, "metrics");
    table.setAttribute("aria-label", label);
    const head = make("thead");
    const header = make("tr");
    for (const text of ["Measure", ...policies.map(item => item[1])]) {
      const cell = make("th", text);
      cell.scope = "col";
      header.append(cell);
    }
    head.append(header);
    const body = make("tbody");
    for (const [key, title] of [
      ["false_accept", "False acceptance"],
      ["honest_continuity", "Honest continuity"],
      ["truthful_hold", "Truthful hold"],
      ["correct_hold", "Correct hold"]
    ]) {
      const row = make("tr", undefined, key === "false_accept" ? "risk" : "");
      const name = make("th", title);
      name.scope = "row";
      row.append(name);
      for (const [policy] of policies) {
        row.append(make("td", value(metrics[policy][key])));
      }
      body.append(row);
    }
    table.append(head, body);
    byId(id).replaceChildren(table);
  }

  function drawStudy() {
    put("sweep-description", data.sweep_count +
      " synthetic cases in the published sweep. Each column uses the same recorded cases.");
    drawMetrics("sweep", data.sweep_metrics, "Sweep metrics");
    drawMetrics("demo", data.report.metrics, "Demo campaign metrics");
    const result = data.topology;
    const target = byId("topology");
    target.replaceChildren();
    for (const [key, label] of [
      ["maps", "Dependency maps checked"],
      ["independent_pair", "Maps with an independent pair"],
      ["greedy_a_misses", "Valid maps missed by greedy A"],
      ["survive_any_root_loss", "Maps surviving every single-root loss"]
    ]) {
      const row = make("div", undefined, "count");
      row.append(make("span", label), make("strong", value(result[key])));
      target.append(row);
    }
    state("verification", result.verified === true
      ? "Verified against the evaluator by the published probe."
      : "Probe verification is unavailable.", result.verified === true);
  }

  try {
    data = window.CFA_ECOLOGY;
    if (!data || !data.report || data.report.schema !== "ecology.campaign.v1" ||
        !Array.isArray(data.report.campaigns) || !data.report.campaigns.length) {
      throw new Error("Missing or incompatible campaign");
    }
    campaigns = data.report.campaigns;
    byId("campaign").replaceChildren(...campaigns.map((item, index) =>
      option(readable(item.domain) + " / variant " + item.variant, index)
    ));
    byId("campaign").addEventListener("change", event =>
      chooseCampaign(Number(event.target.value)));
    byId("stage").addEventListener("change", event => show(Number(event.target.value)));
    byId("previous").addEventListener("click", () => {
      if (position > 0) show(position - 1);
    });
    byId("next").addEventListener("click", () => {
      if (position + 1 < campaign.steps.length) show(position + 1);
    });
    window.addEventListener("resize", () => redraw());
    const preferred = campaigns.findIndex(item =>
      item.domain === "refund" && String(item.variant) === "0");
    byId("experiment").hidden = false;
    chooseCampaign(preferred < 0 ? 0 : preferred);
    drawStudy();
  } catch (error) {
    byId("experiment").hidden = true;
    byId("error").hidden = false;
    put("error", "The generated report could not be displayed. Place a complete ecology-data.js file beside this page and check its campaign schema.");
  }
}());
