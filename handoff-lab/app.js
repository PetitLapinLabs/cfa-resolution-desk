"use strict";

(() => {
  const $ = id => document.getElementById(id);
  const put = (id, value) => { $(id).textContent = value; };
  const report = window.CFA_REPORT;
  const scenarios = Array.isArray(report?.scenarios)
    ? report.scenarios.filter(s => Array.isArray(s.steps) && s.steps.length)
    : [];

  if (!scenarios.length) {
    $("error").hidden = false;
    put("error", "No trace available. Place the generated data.js beside index.html and reopen this page.");
    return;
  }

  const format = new Intl.NumberFormat("en-US", {
    style: "currency", currency: "USD"
  });
  const cents = n => Number.isSafeInteger(n) && n >= 0;
  const money = n => cents(n) ? format.format(n / 100) : "Unknown";
  const display = value => {
    if (value === undefined || value === null || value === "") return "Not recorded";
    if (typeof value === "object") return JSON.stringify(value, null, 2);
    return String(value);
  };
  const pretty = value => {
    if (typeof value === "string" && /^[\s]*[{[]/.test(value)) {
      try { return display(JSON.parse(value)); } catch {}
    }
    return display(value);
  };
  const node = (tag, value, className) => {
    const el = document.createElement(tag);
    if (value !== undefined) el.textContent = value;
    if (className) el.className = className;
    return el;
  };
  const pad = n => String(n).padStart(2, "0");
  const modelSwitch = scenarios.find(s => s.id === "model_switch");
  const models = modelSwitch || scenarios.find(s => s.id === "two_models");
  const preferred = modelSwitch || scenarios.find(s => s.id === "pending_revoked") || scenarios[0];
  let scenario, index, total;

  for (const s of scenarios) {
    const option = node("option", s.title || s.id);
    option.value = s.id;
    $("scenario").append(option);
  }

  function selectScenario(s, initial = false) {
    scenario = s;
    $("scenario").value = s.id;
    $("models").hidden = !models;
    $("models").setAttribute("aria-pressed", String(s === models));
    put("source", ["model_switch", "two_models"].includes(s.id)
      ? "Recorded offline model responses"
      : report.scripted === true ? "Scripted adapters" : "Recorded adapters");

    total = s.total_cents;

    $("steps").replaceChildren();
    s.steps.forEach((step, i) => {
      const li = node("li");
      const button = node("button");
      button.type = "button";
      button.append(node("span", pad(i + 1), "number"),
        node("span", step.title || `Stage ${i + 1}`));
      button.addEventListener("click", () => show(i));
      li.append(button);
      $("steps").append(li);
    });
    put("step-count", `${s.steps.length} stages`);
    const opening = initial && s.id === "pending_revoked"
      ? s.steps.findIndex(t => t.settled_cents === 5000 && t.pending_cents === 3000)
      : 0;
    show(Math.max(0, opening));
  }

  function renderPromise(t) {
    const verified = t.evidence_ok === true;
    const settled = cents(t.settled_cents) ? t.settled_cents : null;
    const pending = cents(t.pending_cents) ? t.pending_cents : null;
    const ownerTotal = t.total_cents ?? total;
    const known = (settled ?? 0) + (pending ?? 0);
    const invalid = [ownerTotal, t.settled_cents, t.pending_cents].some(n => n != null && !cents(n)) || !Number.isSafeInteger(known);
    const overallocated = cents(ownerTotal) && known > ownerTotal;
    const scale = cents(ownerTotal) ? Math.max(ownerTotal, known) : null;
    const unknown = cents(ownerTotal) && !overallocated ? ownerTotal - known : null;
    const amount = n => n == null ? "Unknown" : cents(n) ? money(n) : "Invalid";
    const width = n => scale ? `${100 * n / scale}%` : "0%";

    $("story").classList.toggle("is-unverified", !verified);
    put("promise-label", "OWNER promise");
    put("total", amount(ownerTotal));
    put("proof", verified ? "Verified evidence" : "Unverified");
    $("proof").className = `proof ${verified ? "verified" : "unverified"}`;
    put("settled-label", verified ? "Settled" : "Reported settled");
    put("settled", amount(t.settled_cents));
    put("pending", amount(t.pending_cents));
    put("unknown", overallocated ? "Invalid" : money(unknown));
    $("unknown-group").hidden = unknown === 0;

    $("settled-bar").style.width = width(settled ?? 0);
    $("pending-bar").style.width = width(pending ?? 0);
    $("unknown-bar").style.width = scale === null ? "100%" : width(unknown ?? 0);
    $("bar").setAttribute("aria-label",
      `OWNER total ${amount(ownerTotal)}, ${verified ? "settled" : "unverified reported settlement"} ${amount(t.settled_cents)}, pending ${amount(t.pending_cents)}` +
      (overallocated ? ", overallocated" : unknown !== 0 ? `, missing amount ${money(unknown)}` : ""));

    const warnings = [];
    if (invalid) warnings.push("Invalid amount data. Amounts must be nonnegative safe integers in cents.");
    if (overallocated) warnings.push("Overallocated. Reported amounts exceed the OWNER total.");
    if (!verified) warnings.push("Unverified evidence. Reported amounts and receipt destinations do not establish a valid settlement.");
    $("warning").hidden = warnings.length === 0;
    put("warning", warnings.join(" "));
  }

  function renderReceipts(t) {
    const receipts = Array.isArray(t.receipts) ? t.receipts : [];
    $("receipt-list").replaceChildren();
    $("empty-receipts").hidden = receipts.length > 0;
    put("receipt-count", String(receipts.length));
    for (const [rid, oid, amount, destination, status, effect, actor, epoch] of receipts) {
      const li = node("li");
      const top = node("div", undefined, "receipt-top");
      top.append(node("strong", money(amount)), node("span", display(status)));
      const details = node("details");
      const fields = node("dl");
      for (const [label, value] of [
        ["Receipt", rid], ["Order", oid], ["Effect", effect],
        ["Actor", actor], ["Epoch", epoch]
      ]) {
        const row = node("div");
        row.append(node("dt", label), node("dd", display(value)));
        fields.append(row);
      }
      details.append(node("summary", "Receipt details"), fields);
      li.append(top, node("p", `To ${display(destination)}`, "destination"), details);
      $("receipt-list").append(li);
    }
  }

  function show(i) {
    const steps = scenario.steps;
    index = Math.min(steps.length - 1, Math.max(0, i));
    const t = steps[index];
    const last = index === steps.length - 1;
    const stage = `Stage ${pad(index + 1)} of ${pad(steps.length)}`;
    const title = t.title || `Stage ${index + 1}`;
    const count = Array.isArray(t.new_effects) ? t.new_effects.length : t.new_effects;
    const effects = count === 1 ? "1 cumulative effect" :
      Number.isSafeInteger(count) && count >= 0 ? `${count} cumulative effects` : "Cumulative effects unknown";

    put("stage", stage);
    put("step-title", title);
    put("position", `${index + 1} / ${steps.length}`);
    put("effects", effects);
    put("decision", display(t.decision));
    put("reason", display(t.reason));
    put("permission", display(t.permission));
    put("closure", display(t.closure));
    put("epoch", display(t.epoch));
    put("evidence", t.evidence_ok === true ? "Verified" : "Unverified");
    $("evidence").className = t.evidence_ok === true ? "verified" : "unverified";
    put("adapter", display(t.adapter));
    put("message", pretty(t.message));
    $("closure-note").hidden = t.evidence_ok !== true ||
      ![t.closure, t.decision].some(v => String(v).toUpperCase() === "CLOSED");

    renderPromise(t);
    renderReceipts(t);

    $("previous").disabled = index === 0;
    $("reset").disabled = index === 0;
    $("next").disabled = last;
    $("steps").querySelectorAll("button").forEach((button, j) => {
      if (j === index) button.setAttribute("aria-current", "step");
      else button.removeAttribute("aria-current");
    });

    const outcome = scenario.summary ?? scenario.outcome;
    $("outcome-section").hidden = !last || outcome == null;
    put("outcome", last ? pretty(outcome) : "");
    put("announcement", `${scenario.title}. ${stage}. ${title}. ${display(t.decision)}. ${effects}. Evidence ${t.evidence_ok === true ? "verified" : "unverified"}.`);
  }

  $("scenario").addEventListener("change", event => {
    selectScenario(scenarios.find(s => s.id === event.target.value));
  });
  $("models").addEventListener("click", () => {
    if (models) selectScenario(models);
  });
  $("previous").addEventListener("click", () => show(index - 1));
  $("next").addEventListener("click", () => show(index + 1));
  $("reset").addEventListener("click", () => show(0));

  selectScenario(preferred, true);
  $("lab").hidden = false;
})();
