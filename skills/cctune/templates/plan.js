(function () {
  var planEl = document.getElementById("plan");
  var plan = JSON.parse(planEl.textContent);
  var PHASES = { 0: "Security", 1: "Global config", 2: "Instruction files", 3: "Skills, rules, scripts", 4: "Pipelines", 5: "Habits", 6: "Later" };
  var PHASE_TEXT = { 0: "Rotate leaked keys and limit what Claude may read. Most items are steps you run yourself.",
    1: "Changes to ~/.claude/settings.json and plugin settings. They apply to every project.",
    2: "Edits to CLAUDE.md and rule files: the text Claude reads at the start of every session.",
    3: "New or removed skills. A skill is a slash command, such as /merge-prs, that holds the steps Claude follows each time.",
    4: "Changes to headless and scheduled runs.",
    5: "Changes to how you work. Claude cannot apply these; you do them.",
    6: "Ideas that need more evidence before they become a change." };
  var WHO = { safe: "Claude applies", review: "Claude applies after you review", manual: "You do it" };
  var CLOSED = { applied: 1, done: 1, "applied-purged": 1, dismissed: 1 };
  var STORE = "cctune-selection-" + (plan.generated || "");
  var selected = {};
  var filter = "all";
  try { selected = JSON.parse(localStorage.getItem(STORE) || "{}"); } catch (e) { selected = {}; }
  var byId = {}; plan.items.forEach(function (it) { byId[it.id] = it; });
  var closed = function (it) { return !!CLOSED[it.status]; };
  var riskOf = function (it) { return it.risk_effective || it.risk; };

  function el(tag, cls, text) { var n = document.createElement(tag); if (cls) n.className = cls; if (text != null) n.textContent = text; return n; }
  function stat(label, value, tip) { var s = el("span"); if (tip) s.title = tip; s.appendChild(el("b", null, String(value))); s.appendChild(document.createTextNode(" " + label)); return s; }
  function blockers(it) {
    return (it.depends_on || []).filter(function (d) { var dep = byId[d]; return !dep || !(dep.status === "applied" || dep.status === "done"); })
      .map(function (d) { var dep = byId[d] || {}; return d + (dep.risk === "manual" ? " (manual, not done)" : " (" + (dep.status || "proposed") + ")"); });
  }
  function codeBlock(step) {
    var pre = el("pre"); var code = el("code", "language-" + (step.lang || "bash") + (step.label ? " wrap" : ""), step.code); pre.appendChild(code);
    if (window.hljs) { try { hljs.highlightElement(code); } catch (e) { /* unhighlighted code is still readable */ } }
    return pre;
  }
  function changeNode(change) {
    var node = el("div", "op"); node.appendChild(el("div", "change-summary", change.summary));
    change.blocks.forEach(function (b) { node.appendChild(el("div", "block-label", b.label)); node.appendChild(codeBlock(b)); });
    if (!(change.steps || []).length) return node;
    var ol = el("ol", "steps");
    change.steps.forEach(function (step) { var li = el("li", null, step.text); if (step.code) li.appendChild(codeBlock(step)); ol.appendChild(li); });
    node.appendChild(ol); return node;
  }
  function detail(it) {
    var d = el("div", "detail"); d.appendChild(el("p", "youdo", "What you do: " + it.view.you_do)); var dl = el("dl");
    var rows = [["Why", it.why], ["Evidence", it.evidence], ["Source", it.source], ["Impact", it.impact],
      ["Consumers", (it.consumers || []).join(", ")], ["Blocked by", blockers(it).join(", ")],
      ["Depends on", (it.depends_on || []).join(", ")], ["Reversible", it.reversible + "; takes effect " + it.takes_effect],
      ["Checks", it.view.checks.join("\n")]];
    if (it.risk !== "manual") rows.push(["Rollback", "/cctune-apply --rollback " + it.id]);
    else rows.push(["When done", "/cctune-apply --done " + it.id]);
    rows.forEach(function (pair) { if (!pair[1]) return; dl.appendChild(el("dt", null, pair[0])); var dd = el("dd", null, pair[1]); dd.style.whiteSpace = "pre-wrap"; dl.appendChild(dd); });
    if (it.docs) { dl.appendChild(el("dt", null, "Docs")); var dd = el("dd"); var a = el("a", null, it.docs); a.href = it.docs; a.target = "_blank"; a.rel = "noopener"; dd.appendChild(a); dl.appendChild(dd); }
    d.appendChild(dl);
    d.appendChild(el("div", "block-label", "What changes"));
    var ops = el("div", "ops"); it.view.changes.forEach(function (c) { ops.appendChild(changeNode(c)); }); d.appendChild(ops);
    return d;
  }
  function confidenceOf(it) {
    if (!it.docs || /UNVERIFIED/.test(it.docs + " " + it.impact)) return "unverified";
    return it.confidence || null;
  }
  function chipsFor(it) {
    var chips = el("span", "chips"); var conf = confidenceOf(it);
    if (conf) chips.appendChild(el("span", "chip conf-" + conf, conf));
    chips.appendChild(el("span", "chip " + riskOf(it), WHO[riskOf(it)] || riskOf(it)));
    if (it.status && it.status !== "proposed") chips.appendChild(el("span", "chip " + it.status, it.status.replace("_", " ")));
    var b = blockers(it); if (b.length && !closed(it)) chips.appendChild(el("span", "chip blocked", "needs " + b.join(", ")));
    return chips;
  }
  function renderItem(it, sec) {
    var item = el("article", "item" + (closed(it) ? " disabled" : "")); item.id = "item-" + it.id;
    var row = el("label", "row"); var cb = el("input"); cb.type = "checkbox"; cb.id = "cb-" + it.id; cb.checked = !!selected[it.id] && !closed(it); cb.disabled = closed(it);
    cb.onchange = function () { selected[it.id] = cb.checked; update(); };
    row.appendChild(cb); row.appendChild(el("span", "id", it.id)); var title = el("span", "title", it.title); if (it.headline) title.appendChild(el("span", "headline", it.headline)); row.appendChild(title);
    var chips = chipsFor(it);
    var toggle = el("button", "ghost", "Details"); toggle.type = "button"; toggle.style.cssText = "padding:4px 8px;font-size:12px";
    toggle.onclick = function (ev) { ev.preventDefault(); var open = item.classList.toggle("open"); if (open) item.appendChild(detail(it)); else item.removeChild(item.lastChild); toggle.textContent = open ? "Hide" : "Details"; };
    chips.appendChild(toggle); row.appendChild(chips); item.appendChild(row); sec.appendChild(item);
  }
  function matches(it) {
    if (filter === "settled") return closed(it);
    if (closed(it)) return false;
    if (filter === "claude") return riskOf(it) !== "manual";
    if (filter === "you") return riskOf(it) === "manual";
    return true;
  }
  function renderPhase(ph, items, root) {
    var sec = el("section", "phase"); var head = el("div", "phase-head");
    var h = el("h2", null, "Phase " + ph + " · " + (PHASES[ph] || "")); var n = items.length; h.appendChild(el("small", null, n + (n === 1 ? " item" : " items"))); head.appendChild(h);
    var b = el("button", null, "Select phase (not manual)"); b.type = "button";
    b.onclick = function () { items.forEach(function (it) { if (!closed(it) && it.risk !== "manual") selected[it.id] = true; }); render(); }; head.appendChild(b);
    sec.appendChild(head); if (PHASE_TEXT[ph]) sec.appendChild(el("p", "phase-text", PHASE_TEXT[ph]));
    items.forEach(function (it) { renderItem(it, sec); });
    root.appendChild(sec);
  }
  function renderSettled(items, root) {
    var box = el("details", "settled"); box.open = filter === "settled";
    box.appendChild(el("summary", null, "Settled: " + items.length + (items.length === 1 ? " item" : " items") + " applied, done or dismissed"));
    var sec = el("section", "phase"); items.forEach(function (it) { renderItem(it, sec); }); box.appendChild(sec); root.appendChild(box);
  }
  function render() {
    var root = document.getElementById("phases"); root.textContent = "";
    Array.prototype.forEach.call(document.querySelectorAll("[data-filter]"), function (b) { b.setAttribute("aria-pressed", String(b.getAttribute("data-filter") === filter)); });
    var shown = plan.items.filter(function (it) { return matches(it) && !closed(it); });
    var byPhase = {}; shown.forEach(function (it) { (byPhase[it.phase] = byPhase[it.phase] || []).push(it); });
    Object.keys(byPhase).sort().forEach(function (ph) { renderPhase(ph, byPhase[ph], root); });
    var settled = plan.items.filter(closed);
    if (settled.length && (filter === "all" || filter === "settled")) renderSettled(settled, root);
    if (!root.childNodes.length) root.appendChild(el("p", "hint", "No items match this filter."));
    update();
  }
  function update() {
    var ids = plan.items.filter(function (it) { return selected[it.id] && !closed(it); }).map(function (it) { return it.id; });
    var manual = ids.filter(function (id) { return byId[id].risk === "manual"; });
    var toApply = ids.filter(function (id) { return byId[id].risk !== "manual"; });
    document.getElementById("cmdDry").textContent = "/cctune-apply --dry-run" + (toApply.length ? " " + toApply.join(" ") : "");
    document.getElementById("cmdApply").textContent = "/cctune-apply" + (toApply.length ? " " + toApply.join(" ") : "") + " --expect <digest from the preview>";
    document.getElementById("cmdDone").textContent = "/cctune-apply --done " + manual.join(" ");
    document.getElementById("rowDone").hidden = !manual.length;
    var count = document.getElementById("count"); count.textContent = "";
    count.appendChild(el("b", null, String(ids.length))); count.appendChild(document.createTextNode(" selected" + (manual.length ? ", " : "")));
    if (manual.length) { count.appendChild(el("b", null, String(manual.length))); count.appendChild(document.createTextNode(" manual: do them yourself, then copy the done command")); }
    var blocked = toApply.filter(function (id) { return blockers(byId[id]).length; });
    document.getElementById("warn").textContent = blocked.length ? "Blocked until their prerequisites are done: " + blocked.map(function (id) { return id + " needs " + blockers(byId[id]).join(", "); }).join("; ") : "";
    try { localStorage.setItem(STORE, JSON.stringify(selected)); } catch (e) {}
  }
  function showSummary() {
    document.getElementById("summary").textContent = plan.summary || "";
    document.getElementById("summaryBox").hidden = !plan.summary;
    var list = document.getElementById("leverList");
    (plan.levers || []).filter(function (id) { return byId[id]; }).forEach(function (id) {
      var li = el("li"); var a = el("a", null, id + " " + byId[id].title); a.href = "#item-" + id;
      li.appendChild(a); var effect = byId[id].headline || byId[id].impact; if (effect) li.appendChild(el("span", "lever-impact", " · " + effect));
      list.appendChild(li);
    });
    document.getElementById("levers").hidden = !list.childNodes.length;
  }
  function copyFrom(id, btn) {
    var text = document.getElementById(id).textContent; var label = btn.textContent;
    function done(ok) { btn.textContent = ok ? "Copied" : "Select the text and copy"; setTimeout(function () { btn.textContent = label; }, 1800); }
    function fallback() { var r = document.createRange(); r.selectNodeContents(document.getElementById(id)); var s = window.getSelection(); s.removeAllRanges(); s.addRange(r); done(false); }
    if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(text).then(function () { done(true); }, fallback); else fallback();
  }
  Array.prototype.forEach.call(document.querySelectorAll("[data-copy]"), function (btn) { btn.onclick = function () { copyFrom(btn.getAttribute("data-copy"), btn); }; });
  document.getElementById("selSafe").onclick = function () { plan.items.forEach(function (it) { if (riskOf(it) === "safe" && !closed(it)) selected[it.id] = true; }); render(); };
  Array.prototype.forEach.call(document.querySelectorAll("[data-filter]"), function (b) { b.onclick = function () { filter = b.getAttribute("data-filter"); render(); }; });
  document.getElementById("clear").onclick = function () { selected = {}; render(); };
  var counts = { safe: 0, review: 0, manual: 0, closed: 0 };
  plan.items.forEach(function (it) { counts[riskOf(it)] = (counts[riskOf(it)] || 0) + 1; if (closed(it)) counts.closed++; });
  var stats = document.getElementById("stats");
  [["changes", plan.items.length - counts.closed, (plan.window_days || "?") + "-day window, plan of " + (plan.generated || "").slice(0, 10)],
   ["safe", counts.safe, "reversible, no judgement needed"],
   ["review", counts.review, "read the diff: deletes, env, permissions, hooks, instruction files"],
   ["manual", counts.manual, "only you can do it; record it with --done"],
   ["done", counts.closed, "applied or recorded with --done"]]
    .forEach(function (row) { stats.appendChild(stat(row[0], row[1], row[2])); });
  document.getElementById("stale").textContent = "Rendered " + (planEl.getAttribute("data-rendered-at") || "?") + ". Statuses do not refresh here: after applying, run /cctune-apply --list.";
  showSummary();
  render();
})();
