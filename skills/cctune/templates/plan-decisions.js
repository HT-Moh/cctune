// Decisions made on the plan page: apply, done, later or dismiss with a reason, per item.
// They live in this browser and, when the page runs as a claude.ai Artifact with the db
// capability, in the artifact's database, where /cctune-apply --from-page reads them.
var CctuneDecisions = (function () {
  var VERBS = { apply: 1, done: 1, later: 1, dismiss: 1 };
  var MAX_REASON = 200;

  function planKey(plan) { return String(plan.generated || "plan").replace(/[^A-Za-z0-9_-]/g, "-"); }
  function cleanReason(text) { return String(text || "").replace(/["`$\\\r\n]/g, " ").replace(/\s+/g, " ").slice(0, MAX_REASON).trim(); }
  function valid(id, body, byId) { return !!byId[id] && body && VERBS[body.verb] === 1 && typeof (body.reason || "") === "string"; }

  function create(plan, byId, onChange) {
    var storeKey = "cctune-decisions-" + planKey(plan);
    var state = {}; var remote = null;
    try { state = JSON.parse(localStorage.getItem(storeKey) || "{}") || {}; } catch (e) { state = {}; }
    Object.keys(state).forEach(function (id) { if (!valid(id, state[id], byId)) delete state[id]; });

    function keepLocal() { try { localStorage.setItem(storeKey, JSON.stringify(state)); } catch (e) { /* the page works without storage */ } }
    function push(id) {
      if (!remote) return;
      var ref = remote.doc(id);
      var write = state[id] ? ref.set({ verb: state[id].verb, reason: state[id].reason, at: new Date().toISOString() }) : ref.delete();
      write.catch(function () { remote = null; onChange("Saving to the page failed; decisions stay in this browser."); });
    }
    function set(id, verb, reason) {
      if (verb) state[id] = { verb: verb, reason: cleanReason(reason) }; else delete state[id];
      keepLocal(); push(id); onChange();
    }
    function clear() { Object.keys(state).forEach(function (id) { delete state[id]; push(id); }); keepLocal(); onChange(); }
    function get(id) { return state[id] || null; }
    function tokens() {
      return plan.items.filter(function (it) { return !!state[it.id]; })
        .map(function (it) {
          var d = state[it.id];
          return d.verb === "dismiss" ? '"' + it.id + "=dismiss:" + (d.reason || "no reason given") + '"' : it.id + "=" + d.verb;
        });
    }
    function adopt(snap, first) {
      var seen = {};
      snap.docs.forEach(function (doc) { var body = doc.data(); if (valid(doc.id, body, byId)) { state[doc.id] = { verb: body.verb, reason: cleanReason(body.reason) }; seen[doc.id] = 1; } });
      Object.keys(state).forEach(function (id) { if (seen[id]) return; if (first) push(id); else delete state[id]; });
      keepLocal(); onChange("Decisions are saved with this page; Claude can read them.");
    }
    function connect() {
      if (!window.claude || typeof window.claude.use !== "function") return;
      window.claude.use("db").then(function (db) {
        if (!db) return;
        remote = db.collection("plans/" + planKey(plan) + "/decisions");
        var first = true;
        remote.onSnapshot(function (snap) { adopt(snap, first); first = false; },
          function () { remote = null; onChange("The page cannot reach its database; decisions stay in this browser."); });
      }, function () { /* no db: browser storage only */ });
    }
    return { set: set, get: get, clear: clear, tokens: tokens, connect: connect };
  }

  function connectComments(onReady) {
    if (!window.claude || typeof window.claude.use !== "function") return;
    window.claude.use("comments").then(function (c) { if (c) onReady(c); }, function () { /* no comments here */ });
  }

  return { create: create, connectComments: connectComments, planKey: planKey };
})();
