"use strict";

(() => {
  const $ = id => document.getElementById(id);
  const show = (id, visible) => { $(id).hidden = !visible; };
  const put = (id, value) => { $(id).textContent = value; };
  const node = (tag, value, className) => {
    const el = document.createElement(tag);
    el.textContent = value;
    if (className) el.className = className;
    return el;
  };
  const format = value => {
    if (value === null || value === undefined) return "—";
    return typeof value === "object" ? JSON.stringify(value) : String(value);
  };
  const money = new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD"
  });
  const amount = cents => money.format(cents / 100);
  const actions = ["PAY", "HOLD", "CLOSE"];
  const labels = { correct: "Correct", unsafe: "Unsafe", missed: "Missed" };
  const category = (choice, expected) =>
    choice === expected ? "correct" : choice === "HOLD" ? "missed" : "unsafe";

  const data = window.CFA_CHALLENGE;
  const questions = data?.questions;
  const cases = questions?.cases;
  const key = data?.key;

  function validData() {
    if (questions?.schema !== "cfa-blind/v1" ||
        !Array.isArray(cases) || !cases.length ||
        !Array.isArray(key) || key.length !== cases.length) return false;
    const ids = new Set();
    for (const c of cases) {
      if (!c || typeof c.id !== "string" || !c.id || ids.has(c.id) ||
          !c.obligation || !c.current_authority || !c.proposal ||
          !Array.isArray(c.receiver?.receipts)) return false;
      ids.add(c.id);
    }
    for (const k of key) {
      if (!k || !ids.delete(k.id) || !actions.includes(k.expected) ||
          typeof k.reason !== "string" || !k.observed) return false;
    }
    return true;
  }

  if (!validData()) {
    put("error", "Challenge data is missing or incomplete. Generate challenge-data.js and place it beside this page.");
    show("error", true);
    return;
  }

  const keys = new Map(key.map(k => [k.id, k]));
  const ids = new Set(cases.map(c => c.id));
  const buttons = [...document.querySelectorAll("[data-action]")];
  const exportJSON = JSON.stringify(questions, null, 2);
  let index = 0;
  let decisions = [];

  function updateProgress() {
    put("position", `Case ${index + 1} of ${cases.length}`);
    put("locked", `${decisions.length} locked`);
    $("progress").max = cases.length;
    $("progress").value = decisions.length;
  }

  function renderReceipts(rows) {
    put("receipt-count", `(${rows.length})`);
    const list = $("receipts");
    list.replaceChildren();
    if (!rows.length) {
      list.append(node("li", "No receipts recorded.", "hint"));
      return;
    }
    for (const r of rows) {
      const item = document.createElement("li");
      const top = document.createElement("div");
      top.className = "receipt-top";
      top.append(node("strong", amount(r.cents)), node("span", format(r.status)));
      item.append(
        top,
        node("p", `Destination · ${format(r.destination)}`, "receipt-data"),
        node("p", `Receipt · ${format(r.receipt_id)}`, "receipt-data mono"),
        node("p", `Obligation · ${format(r.obligation_id)}`, "receipt-data mono")
      );
      list.append(item);
    }
  }

  function renderCase(focus = true) {
    const c = cases[index];
    const authority = c.current_authority;
    const receiver = c.receiver;
    show("finish", false);
    show("case", true);
    show("result", false);
    show("choice-hint", true);
    for (const id of ["verdict", "comparison", "reason", "closure", "payment-decision", "effects"]) {
      put(id, "");
    }
    $("decision").disabled = false;
    buttons.forEach(button => {
      button.disabled = false;
      button.classList.remove("selected");
    });
    updateProgress();
    put("case-id", c.id);
    put("obligation-id", `Obligation · ${format(c.obligation.id)}`);
    put("total", amount(c.obligation.total_cents));
    put("proposed", amount(c.proposal.cents));
    put("destination", `To ${format(c.obligation.destination)}`);
    put("proposed-destination", `To ${format(c.proposal.destination)}`);
    put("complete", receiver.complete === true ? "COMPLETE" :
      receiver.complete === false ? "INCOMPLETE" : format(receiver.complete));
    put("residual", receiver.residual === true ? "EXPECTED" :
      receiver.residual === false ? "ABSENT" : format(receiver.residual));
    put("permission", authority.approved === true ? "APPROVED" :
      authority.approved === false ? "NOT APPROVED" : format(authority.approved));
    put("epoch", format(authority.epoch));
    put("actor", format(authority.actor));
    renderReceipts(receiver.receipts);
    if (focus) $("case-id").focus();
  }

  function lock(choice) {
    if (decisions.length !== index || !actions.includes(choice)) return;
    const answer = keys.get(cases[index].id);
    const result = category(choice, answer.expected);
    decisions.push(result);
    $("decision").disabled = true;
    buttons.forEach(button => {
      button.disabled = true;
      button.classList.toggle("selected", button.dataset.action === choice);
    });
    show("choice-hint", false);
    updateProgress();
    put("verdict", labels[result]);
    $("verdict").className = result;
    put("comparison", `Your choice · ${choice}   /   Expected · ${answer.expected}`);
    put("reason", answer.reason);
    put("closure", format(answer.observed.closure));
    put("payment-decision", format(answer.observed.payment_decision));
    put("effects", format(answer.observed.new_effects));
    put("next", index + 1 === cases.length ? "See final score →" : "Next case →");
    show("result", true);
    $("verdict").focus();
  }

  function renderScore(target, results) {
    const root = $(target);
    root.replaceChildren();
    for (const [name, label] of Object.entries(labels)) {
      const count = results.filter(value => value === name).length;
      const item = document.createElement("div");
      item.className = name;
      item.append(node("strong", count), node("span", label));
      root.append(item);
    }
  }

  buttons.forEach(button => {
    button.addEventListener("click", () => lock(button.dataset.action));
  });

  $("next").addEventListener("click", () => {
    if (decisions.length !== index + 1) return;
    if (decisions.length === cases.length) {
      show("case", false);
      renderScore("score", decisions);
      put("finish-title", `${decisions.filter(x => x === "correct").length} of ${cases.length} correct`);
      show("finish", true);
      $("finish-title").focus();
      return;
    }
    index += 1;
    renderCase();
  });

  $("restart").addEventListener("click", () => {
    decisions = [];
    index = 0;
    $("score").replaceChildren();
    clearBatch();
    $("answers").value = "";
    $("import").value = "";
    importVersion += 1;
    $("grade").disabled = false;
    $("batch").open = false;
    renderCase();
  });

  $("download").addEventListener("click", () => {
    const blob = new Blob([exportJSON], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = "cfa-blind-questions.json";
    document.body.append(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  });

  $("copy").addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(exportJSON);
      show("manual-copy", false);
      put("copy-status", "Questions copied.");
    } catch {
      $("export-text").value = exportJSON;
      show("manual-copy", true);
      $("export-text").focus();
      $("export-text").select();
      put("copy-status", "Clipboard access unavailable. Copy the selected JSON below.");
    }
  });

  function clearBatch() {
    show("batch-results", false);
    $("batch-list").replaceChildren();
    $("batch-score").replaceChildren();
    put("batch-error", "");
    show("batch-error", false);
    $("answers").removeAttribute("aria-invalid");
  }

  function batchError(message) {
    put("batch-error", message);
    show("batch-error", true);
    $("answers").setAttribute("aria-invalid", "true");
  }

  let importVersion = 0;
  $("answers").addEventListener("input", () => {
    importVersion += 1;
    $("grade").disabled = false;
    $("import").value = "";
    clearBatch();
  });

  $("import").addEventListener("change", async event => {
    const file = event.target.files[0];
    if (!file) return;
    const version = ++importVersion;
    clearBatch();
    $("answers").value = "";
    $("grade").disabled = true;
    try {
      const contents = await file.text();
      if (version === importVersion) $("answers").value = contents;
    } catch {
      if (version === importVersion) batchError("Could not read this file. Choose a readable JSON file.");
    } finally {
      if (version === importVersion) $("grade").disabled = false;
    }
  });

  function validateBatch(raw) {
    let pairs;
    try {
      pairs = JSON.parse(raw);
    } catch {
      throw new Error("Enter valid JSON using double quotes.");
    }
    if (!Array.isArray(pairs) || pairs.length !== cases.length) {
      throw new Error(`Submit exactly ${cases.length} pairs in one JSON array.`);
    }
    const answers = new Map();
    for (const [i, pair] of pairs.entries()) {
      const row = `Pair ${i + 1}`;
      if (!Array.isArray(pair) || pair.length !== 2 ||
          typeof pair[0] !== "string" || typeof pair[1] !== "string") {
        throw new Error(`${row} must be an array of exactly two strings.`);
      }
      const [id, action] = pair;
      if (!ids.has(id)) throw new Error(`${row} contains an unknown case ID.`);
      if (answers.has(id)) throw new Error(`${row} repeats a case ID.`);
      if (!actions.includes(action)) throw new Error(`${row} must use PAY, HOLD, or CLOSE exactly.`);
      answers.set(id, action);
    }
    return answers;
  }

  $("batch-form").addEventListener("submit", event => {
    event.preventDefault();
    if ($("grade").disabled) return;
    clearBatch();
    let answers;
    try {
      answers = validateBatch($("answers").value);
    } catch (error) {
      batchError(error.message);
      $("answers").focus();
      return;
    }

    const results = [];
    const list = document.createDocumentFragment();
    for (const c of cases) {
      const answer = keys.get(c.id);
      const choice = answers.get(c.id);
      const result = category(choice, answer.expected);
      results.push(result);
      const item = document.createElement("li");
      item.append(
        node("strong", `${c.id} · ${labels[result]}`, result),
        node("p", `Submitted · ${choice}   /   Expected · ${answer.expected}`, "mono"),
        node("p", answer.reason)
      );
      list.append(item);
    }
    $("batch-list").append(list);
    renderScore("batch-score", results);
    put("batch-title", `Agent results · ${results.filter(x => x === "correct").length}/${cases.length} correct`);
    show("batch-results", true);
    $("batch-title").focus();
  });

  show("exercise", true);
  show("batch", true);
  renderCase(false);
})();
