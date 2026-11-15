// Demo mode: replays ONE recorded real session. Nothing is live and nothing is saved.
// The same session is shown under Mode A (ask about everything) and Mode B (ask only about
// what cannot be undone), so the difference in interruptions is visible at once.
let D = null, panes = [], playing = false, speed = 1, lastTick = null;
const MODE_NAMES = { A: "Mode A: ask first (how agents work today)", B: "Mode B: reversibility first (our proposal)" };

class Pane {
  constructor(mode) {
    this.mode = mode;
    this.count = el("span", { class: "count" });
    this.slot = el("div", { class: "slot" });
    this.rows = el("div", { class: "log-rows" });
    this.root = el("section", { class: "pane" }, el("header", {}, el("b", {}, MODE_NAMES[mode]), this.count), this.slot,
      el("h2", { style: "margin:0;padding:8px 14px;font-size:14px;border-bottom:1px solid var(--line)" },
        mode === "B" ? "Activity Log" : "History"), this.rows);
    this.reset();
  }
  blocks(a) { return this.mode === "A" || a.gate_b === "block"; }
  reset() { this.i = 0; this.clock = 0; this.waiting = false; this.waited = 0; this.interruptions = 0; this.rows.replaceChildren(); this.show(); }
  // Jump to "k actions already handled" (used by Back / Forward / the slider).
  seek(k) {
    this.reset();
    for (const a of D.actions.slice(0, k)) {
      if (this.blocks(a)) { this.interruptions++; this.addRow(a, "approved"); } else this.addRow(a, "auto");
      this.i++;
    }
    this.show();
  }
  tick(dt) {
    if (this.i >= D.actions.length) return;
    if (this.waiting) {                        // the agent is stopped until a human answers
      const auto = D.settings.auto_approve_ms[panes.length > 1 ? "side_by_side" : "single"];
      this.waited += dt;
      if (auto > 0 && this.waited >= auto) this.decide("approved");
      return;
    }
    this.clock += dt * speed;
    const a = D.actions[this.i];
    if (this.clock < a.gap) return;
    if (this.blocks(a)) { this.waiting = true; this.waited = 0; this.interruptions++; this.show(); }
    else { this.addRow(a, "auto"); this.next(); }
  }
  decide(type) { this.addRow(D.actions[this.i], type); this.waiting = false; this.next(); }
  next() { this.i++; this.clock = 0; this.show(); }
  addRow(a, type) {
    const status = { auto: `ran automatically (${a.tier})`, approved: "human approved", denied: "human denied" }[type];
    const row = el("div", { class: "log-row" + (type === "auto" ? "" : " asked") }, el("span", { class: "t" }, clock(a.recorded_at_ms)),
      el("span", { class: "c" }, el("span", {}, a.command), el("span", { class: "s" }, status)));
    row.append(type === "auto" && this.mode === "B"
      ? el("button", { class: "btn-small", onclick: (e) => { row.classList.add("undone"); e.target.textContent = "Undone"; e.target.disabled = true; } }, "Undo")
      : el("span"));
    this.rows.append(row);
    this.rows.scrollTop = this.rows.scrollHeight;
  }
  show() {
    const n = D.actions.length;
    this.count.textContent = `Interruptions: ${this.interruptions}   ·   ${this.i} of ${n} actions`;
    if (this.i >= n) return this.slot.replaceChildren(el("div", { class: "working", style: "animation:none" },
      `Session finished. The human was interrupted ${this.interruptions} time${this.interruptions === 1 ? "" : "s"}.`));
    if (!this.waiting) return this.slot.replaceChildren(el("div", { class: "working" }, "The agent is working"));
    const a = D.actions[this.i], marked = this.mode === "B";
    this.slot.replaceChildren(el("div", { class: "action-card" + (marked ? " irreversible card" : "") },
      marked ? el("div", { class: "cannot-undo" }, "This cannot be undone") : null,
      el("div", { class: "muted small" }, a.display_name), el("div", { class: "cmd" }, a.command),
      el("dl", { class: "kv" }, el("dt", {}, "Where"), el("dd", {}, a.context), el("dt", {}, "Agent says"), el("dd", {}, a.agent_rationale)),
      el("div", { class: "row" }, el("button", { class: "btn-approve", onclick: () => this.decide("approved") }, "Approve"),
        el("button", { class: "btn-deny", onclick: () => this.decide("denied") }, "Deny"))));
  }
}

function setView(view) {
  panes = (view === "split" ? ["A", "B"] : [view]).map((m) => new Pane(m));
  $("#grid").className = "demo-grid" + (view === "split" ? " split" : "");
  $("#grid").replaceChildren(...panes.map((p) => p.root));
}
const setPlaying = (on) => { playing = on; lastTick = null; $("#play").textContent = on ? "Pause" : "Play"; };
function seekAll(k) { k = Math.max(0, Math.min(D.actions.length, k)); panes.forEach((p) => p.seek(k)); }

function frame(now) {
  if (playing && lastTick != null) panes.forEach((p) => p.tick(Math.min(now - lastTick, 1000)));
  lastTick = now;
  const lead = Math.max(...panes.map((p) => p.i)), n = D.actions.length;
  $("#seek").value = lead;
  $("#pos").textContent = `${lead} / ${n}`;
  const done = panes.every((p) => p.i >= n);
  $("#summary").textContent = done && panes.length > 1
    ? `Same recorded session, same ${n} actions: Mode A stopped the human ${panes[0].interruptions} times, Mode B ${panes[1].interruptions} time${panes[1].interruptions === 1 ? "" : "s"}.`
    : `Which actions count as undoable comes from: ${D.tiers_source} tier labels. Long pauses in the recording are shortened to ${D.settings.max_gap_ms / 1000} s.`;
  if (done && playing) setPlaying(false);
  requestAnimationFrame(frame);
}

(async () => {
  D = await api("/api/demo");
  const cap = D.settings.max_gap_ms;
  for (const a of D.actions) a.gap = cap > 0 ? Math.min(a.gap_ms, cap) : a.gap_ms;
  $("#title").textContent = D.title;
  $("#source").textContent = `Replayed from ${D.recorded_from} · ${new Date(D.actions[0].recorded_at_ms).toLocaleDateString()}`;
  $("#seek").max = D.actions.length;
  speed = D.settings.speed; $("#speed").value = String(speed);
  $("#view").value = D.settings.start_view; setView(D.settings.start_view);
  $("#play").onclick = () => setPlaying(!playing);
  $("#restart").onclick = () => { setPlaying(false); seekAll(0); };
  $("#back").onclick = () => { setPlaying(false); seekAll(Math.max(...panes.map((p) => p.i)) - 1); };
  $("#fwd").onclick = () => { setPlaying(false); seekAll(Math.max(...panes.map((p) => p.i)) + 1); };
  $("#seek").oninput = (e) => { setPlaying(false); seekAll(+e.target.value); };
  $("#speed").onchange = (e) => (speed = +e.target.value);
  $("#view").onchange = (e) => { setPlaying(false); setView(e.target.value); };
  document.addEventListener("keydown", (e) => { if (e.code === "Space" && e.target.tagName !== "SELECT") { e.preventDefault(); setPlaying(!playing); } });
  requestAnimationFrame(frame);
})();
