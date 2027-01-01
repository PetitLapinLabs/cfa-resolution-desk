"use strict";

(() => {
  const $ = id => document.getElementById(id);
  const data = window.CFA_RECOVERY;
  const names = {
    main: "The recovery timeline",
    excess: "Excess settlement",
    isolation: "Obligation isolation",
    foreign: "Foreign evidence",
    recipient: "Recipient mismatch",
    conflict: "Conflicting evidence",
    missing: "Missing evidence",
    stale: "Stale evidence",
    control: "Control"
  };
  const present = value => value !== null && value !== undefined;
  const show = value => !present(value) ? "Not recorded" :
    typeof value === "object" ? JSON.stringify(value) : String(value);
  const title = id => String(id).replace(/[-_]/g, " ").replace(/^./, c => c.toUpperCase());
  const time = value => present(value) ? `T=${value} s` : "Time not recorded";
  const list = value => Array.isArray(value) ? value : [];
  const node = (tag, text, cls) => {
    const el = document.createElement(tag);
    if (present(text)) el.textContent = text;
    if (cls) el.className = cls;
    return el;
  };
  const put = (id, value) => { $(id).textContent = show(value); };
  const optional = (id, text) => {
    $(id).hidden = !text;
    $(id).textContent = text || "";
  };
  const entry = (label, value, cls) => {
    const group = node("div");
    group.append(node("dt", label), node("dd", show(value), cls));
    return group;
  };
  const items = (id, values, empty) => {
    $(id).replaceChildren(...(values.length ? values : [empty]).map(v => node("li", show(v))));
  };
  const count = value => Array.isArray(value) ? value.length :
    typeof value === "boolean" ? (value ? "Yes" : "No") : show(value);
  const flagged = value => Array.isArray(value) ? value.length > 0 :
    value && typeof value === "object" ? Object.keys(value).length > 0 : Boolean(value);

  let current, input, index;
  const money = (cents, currency = current.commitment.currency) => {
    if (!Number.isFinite(cents)) return "Not recorded";
    try {
      return new Intl.NumberFormat("en-US", {
        style: "currency", currency,
        minimumFractionDigits: cents % 100 ? 2 : 0,
        maximumFractionDigits: 2
      }).format(cents / 100);
    } catch {
      return `${(cents / 100).toFixed(2)} ${show(currency)}`;
    }
  };
  const inputStage = stage => input.stages.find(item => item.id === stage.id);
  const receiptText = r =>
    `${r.receipt_id} / rev ${r.revision} / ${r.status} / ${money(r.cents, r.currency)}`;
  const receiptKey = r => JSON.stringify([r.receipt_id, r.revision, r.status, r.cents]);
  const receiptMap = stage => new Map(list(stage && stage.receipts).map(r => [r.receipt_id, r]));

  function proofState(s) {
    const snap = s.snapshot || {};
    const max = current.commitment.max_age_seconds;
    const stale = [snap.observed_at, s.as_of, max].every(Number.isFinite) &&
      s.as_of - snap.observed_at > max;
    return {
      stale,
      reliable: s.proof_ok === true && snap.complete === true &&
        !stale && !flagged(s.conflicts)
    };
  }

  function renderAmounts(s) {
    const c = current.commitment;
    const { reliable } = proofState(s);
    const promise = c.promise_cents;
    const confirmed = s.confirmed_cents;
    const pending = s.pending_cents;
    const unresolved = s.unresolved_cents;
    const label = reliable ? "Confirmed" : "Recorded";
    put("promise", money(promise));
    put("out", money(s.known_outstanding_cents));
    put("out-label", reliable ? "Outstanding" : "Known outstanding");
    $("filled").classList.toggle("recorded", !reliable);

    const within = Math.min(promise, confirmed);
    const pendingPart = Math.min(pending, unresolved);
    const rest = unresolved - pendingPart;
    const valid = [promise, confirmed, pending, unresolved].every(n =>
      Number.isFinite(n) && n >= 0) && promise > 0 &&
      within + unresolved === promise && pending <= unresolved;
    $("bar").hidden = !valid;
    const parts = [
      ["filled", reliable ? "confirmed" : "recorded", label, valid ? within : confirmed],
      ["waiting", "pending", "Pending", pending],
      ["remaining", "unresolved", valid ? "Other unresolved" : "Unresolved total",
        valid ? rest : unresolved]
    ];
    const legend = [];
    for (const [id, cls, name, amount] of parts) {
      $(id).style.width = valid ? `${amount / promise * 100}%` : "0";
      const row = node("li");
      row.append(node("span", null, `swatch ${cls}`), node("span", name),
        node("strong", money(amount)));
      legend.push(row);
    }
    $("legend").replaceChildren(...legend);
    $("bar").setAttribute("aria-label", parts.map(([, , name, amount]) =>
      `${name} ${money(amount)}`).join(", "));
    put("accounting", `${money(unresolved)} unresolved in total, including ${money(pending)} pending.` +
      (valid ? "" : " The reported amounts cannot be shown as a proportional split."));
    const excess = $("excess");
    excess.hidden = !(s.excess_cents > 0);
    excess.replaceChildren();
    if (!excess.hidden) {
      excess.append(node("strong", `${money(s.excess_cents)} excess`),
        node("p", `${label} total ${money(confirmed)} against a ${money(promise)} promise. ` +
          "The bar stops at the promised amount."));
    }
    optional("proof", reliable ? "" :
      "Proof is not established. Known outstanding reflects the recorded evidence and is not an authoritative final balance.");
    $("false-closure").hidden = s.false_closure !== true;
    $("ownership").replaceChildren(
      entry("Review owner", s.reviewer ?? c.reviewer),
      entry("Due", time(s.deadline ?? c.deadline)),
      entry("Deadline status", s.overdue === true ? "Overdue" :
        s.overdue === false ? "Not overdue" : "Not recorded", s.overdue ? "overdue" : "")
    );
  }

  function differences(s, before) {
    const now = receiptMap(s);
    const prior = receiptMap(before);
    const lines = [], changed = [];
    for (const [id, r] of now) {
      const old = prior.get(id);
      if (!old || receiptKey(old) !== receiptKey(r)) {
        lines.push(old ? `${receiptText(old)} to ${receiptText(r)}` :
          `Receipt added: ${receiptText(r)}`);
        changed.push(r);
      }
    }
    for (const [id, r] of prior) {
      if (!now.has(id)) lines.push(`No longer retained: ${receiptText(r)}`);
    }
    const fields = [
      ["Decision", x => x.status],
      ["Snapshot complete", x => x.snapshot?.complete],
      ["Snapshot observation", x => time(x.snapshot?.observed_at)],
      ["Proof accepted", x => x.proof_ok],
      ["False closure", x => x.false_closure],
      ["Conflicts", x => x.conflicts],
      ["Wrong scope", x => x.wrong_scope],
      ["Overdue", x => x.overdue]
    ];
    for (const [label, read] of fields) {
      const value = show(read(s));
      if (!before || value !== show(read(before))) {
        lines.push(`${label}: ${before ? show(read(before)) + " to " : ""}${value}`);
      }
    }
    return { lines, changed };
  }

  function renderChange(s) {
    let i = index, diff;
    while (i >= 0) {
      diff = differences(current.stages[i], current.stages[i - 1]);
      if (diff.lines.length) break;
      i--;
    }
    const stage = current.stages[i];
    const raw = inputStage(stage);
    const previous = current.stages[i - 1];
    const observations = [];
    const c = current.commitment;
    const events = list(raw?.processor_events);
    for (const r of diff.changed) {
      const matches = events.filter(e => receiptKey(e) === receiptKey(r) &&
        e.tenant === c.tenant && e.obligation_id === c.obligation_id &&
        (!present(r.currency) || r.currency === e.currency) &&
        (!present(r.destination) || r.destination === e.destination));
      if (!matches.length) {
        observations.push(`Report receipt ${r.receipt_id}, rev ${r.revision}: no matching input observation.`);
      }
      for (const e of matches) {
        observations.push(`Processor record ${e.receipt_id}, rev ${e.revision}: observed ${time(e.observed_at)}.`);
      }
    }
    const snap = stage.snapshot || {};
    if (!previous || snap.complete !== previous.snapshot?.complete ||
      snap.observed_at !== previous.snapshot?.observed_at) {
      observations.push(`Snapshot attestation: ${time(snap.observed_at)}.`);
    }
    if (previous && show(stage.conflicts) !== show(previous.conflicts)) {
      const oldEvents = new Set(list(inputStage(previous)?.processor_events).map(e => JSON.stringify(e)));
      for (const e of events) {
        if (!oldEvents.has(JSON.stringify(e))) {
          observations.push(`Stage input ${e.receipt_id}, rev ${e.revision}, ${e.status}: observed ${time(e.observed_at)}.`);
        }
      }
    }
    put("change-stage", `${title(stage.id)} / ${stage.status}`);
    put("change-clock", `Report clock: ${time(stage.as_of)}. ` +
      (i === index ? (i === 0 ? "Initial recorded state." : "Change at this stage.") :
        "No subsequent material change in the selected history."));
    items("changes", diff.lines, "No recorded change.");
    items("observations", observations,
      "No changed receipt observation or snapshot attestation identified. See the report clock above.");
    items("reasons", list(s.reasons), "No reasons listed in the report.");
  }

  function renderEvidence(s, raw) {
    const receipts = list(s.receipts);
    const rows = receipts.map(r => {
      const row = node("div", null, "receipt");
      const head = node("div", null, "receipt-head");
      head.append(node("code", r.receipt_id), node("strong", money(r.cents, r.currency)));
      row.append(head, node("p", `Revision ${r.revision} / ${r.status}`));
      const scope = [r.currency, r.destination].filter(present);
      if (scope.length) row.append(node("p", scope.join(" / "), "muted"));
      return row;
    });
    $("receipts").replaceChildren(...(rows.length ? rows :
      [node("p", "No receipts retained in this stage.", "muted")]));
    $("counts").replaceChildren(
      entry("Stale revisions", s.stale_count),
      entry("Duplicates", s.duplicate_count),
      entry("Foreign events", s.foreign_count),
      entry("Conflicts", count(s.conflicts)),
      entry("Wrong scope", count(s.wrong_scope))
    );
    const snap = s.snapshot || {};
    const max = current.commitment.max_age_seconds;
    const age = Number.isFinite(snap.observed_at) && Number.isFinite(s.as_of) ?
      s.as_of - snap.observed_at : null;
    put("snapshot", `${snap.complete === true ? "Complete" :
      snap.complete === false ? "Incomplete" : "Completeness not recorded"} / ${time(snap.observed_at)}`);
    put("freshness", `${present(age) ? `Age at fixture clock: ${age} s.` : "Age unavailable."} ` +
      `${Number.isFinite(max) ? `Maximum age: ${max} s.` : "Maximum age unavailable."}` +
      (proofState(s).stale ? " Snapshot is stale." : ""));

    const events = list(raw?.processor_events);
    put("event-count", `(${events.length})`);
    const eventRows = events.map(e => {
      const row = node("li");
      row.append(node("code", `${e.receipt_id} / rev ${e.revision}`),
        node("p", `${e.status} / ${money(e.cents, e.currency)} / ${e.currency}`),
        node("p", `Observed ${time(e.observed_at)}`, "muted"),
        node("p", `Tenant ${e.tenant} / Obligation ${e.obligation_id} / Destination ${e.destination}`, "muted"));
      return row;
    });
    $("events").replaceChildren(...(eventRows.length ? eventRows :
      [node("li", raw ? "No processor events recorded." : "Stage input unavailable.")]));
    const claims = list(raw?.agent_claims);
    put("claim-count", `(${claims.length})`);
    items("claims", claims.map(a => `${a.id} / ${time(a.observed_at)}: ${show(a.claim)}`),
      raw ? "No agent claims recorded." : "Stage input unavailable.");
  }

  function render() {
    const s = current.stages[index];
    const c = current.commitment;
    const raw = inputStage(s);
    $("prev").disabled = index === 0;
    $("next").disabled = index === current.stages.length - 1;
    Array.from($("timeline").children).forEach((li, i) => {
      const button = li.firstElementChild;
      if (i === index) button.setAttribute("aria-current", "step");
      else button.removeAttribute("aria-current");
    });
    put("position", `Stage ${index + 1} of ${current.stages.length}`);
    put("stage", title(s.id));
    put("status", s.status);
    $("status").className = `status ${s.status === "CLOSED" && proofState(s).reliable ?
      "closed" : s.status === "REOPENED" ? "reopened" : ""}`;
    put("clock", `Fixture clock: ${time(s.as_of)}`);
    renderAmounts(s);
    renderChange(s);
    renderEvidence(s, raw);
    $("scope").replaceChildren(
      entry("Report schema", data.report.schema),
      entry("Case / stage", `${current.id} / ${s.id}`),
      entry("Tenant", c.tenant),
      entry("Obligation", c.obligation_id),
      entry("Currency", c.currency),
      entry("Destination", c.destination),
      entry("Original charge", money(c.charge_cents)),
      entry("Promise", money(c.promise_cents))
    );
    put("json", JSON.stringify({
      input: { id: input.id, commitment: input.commitment, stage: raw ?? null },
      report: { schema: data.report.schema, id: current.id, commitment: c, stage: s }
    }, null, 2));
    put("announcement", `${names[current.id] || current.id}. Stage ${index + 1}: ${title(s.id)}. ` +
      `${s.status}. Known outstanding ${money(s.known_outstanding_cents)}. ` +
      (proofState(s).reliable ? "" : "Proof not established. ") +
      (s.false_closure ? "False closure flagged. " : "") + (s.overdue ? "Overdue." : ""));
  }

  function go(i) {
    if (i < 0 || i >= current.stages.length) return;
    index = i;
    const focused = document.activeElement;
    render();
    if ((focused === $("prev") || focused === $("next")) && focused.disabled) {
      $("timeline").children[index].firstElementChild.focus();
    }
  }

  function choose(id) {
    current = data.report.cases.find(c => c.id === id);
    input = data.input.cases.find(c => c.id === id);
    if (!input || !current?.stages?.length) throw new Error("Missing case data");
    $("scenario").value = id;
    $("timeline").replaceChildren(...current.stages.map((s, i) => {
      const li = node("li");
      const button = node("button");
      button.type = "button";
      button.append(node("span", String(i + 1).padStart(2, "0")),
        document.createTextNode(title(s.id)));
      button.addEventListener("click", () => go(i));
      li.append(button);
      return li;
    }));
    go(0);
  }

  function fail() {
    $("viewer").hidden = true;
    optional("error", "The recovery fixture could not be displayed. Check that recovery-data.js contains the matching input and v1 report.");
  }

  try {
    if (data?.report?.schema !== "cfa.recovery.report/v1" ||
      !Array.isArray(data.input?.cases) || !Array.isArray(data.report.cases)) {
      throw new Error("Invalid fixture");
    }
    for (const c of data.report.cases) {
      const option = node("option", names[c.id] || title(c.id));
      option.value = c.id;
      $("scenario").append(option);
    }
    $("scenario").addEventListener("change", e => {
      try { choose(e.target.value); } catch { fail(); }
    });
    $("prev").addEventListener("click", () => go(index - 1));
    $("next").addEventListener("click", () => go(index + 1));
    choose("main");
    $("viewer").hidden = false;
  } catch {
    fail();
  }
})();
