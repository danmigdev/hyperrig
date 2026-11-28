/* HyperRig for TANK-MINI, product builds: undo and redo of what you changed in a preset, before it is saved or after. A change is what the editor sends
 * to the pedal to change what plays (a knob, a block on or off, the gains, the amp's tone, the tempo, stereo, a block added, taken away, moved or
 * replaced, another capture or cab); changes that come within a moment of each other are one step, so a knob turned is one. Before the first of a
 * step, what played is kept as it was read; undo puts it back (product-try.js: blocks taken away, added or moved as the editor does it, then the knobs by their
 * commands; the same preset stays), redo the other way. Another preset starts anew. Nothing is saved by undo: the save line says what is not saved, as ever. Ctrl+Z, Ctrl+Y or Ctrl+Shift+Z. */
(function () {
  "use strict";
  const CHANGE = /^(?:FXP|FXE|FXOS|FXIR|FXMIX|FXXO|FXM|FXL|FXR|FXA|FXC|GAIN|AMPEQ|AMP|AMPX|BPM|STW|CLOAD|ILOAD) (?!info\b)\S/, ANEW = /^(?:PLOAD \d+|PNEW)$/;
  const QUIET = 900, MOST = 40;
  const u = { back: [], ahead: [], now: null, open: false, timer: null, replaying: false, reading: false, p: null };
  const usable = () => !!S.connected && !hrOther.kind && !!globalThis.hrTryState && !(globalThis.hrTry && hrTry.on) && !(typeof pioBusy !== "undefined" && pioBusy);

  async function settle() {
    if (!usable() || u.replaying || u.reading) return;
    u.reading = true;
    try {
      const r = await hrTryState.read();
      if (r.p !== u.p) { u.back = []; u.ahead = []; u.p = r.p; }
      if (!u.open) u.now = r;
    } catch (e) { u.now = null; } finally { u.reading = false; draw(); }
  }
  function soon() {
    clearTimeout(u.timer);
    u.timer = setTimeout(() => { u.open = false; void settle(); }, QUIET);
  }
  function sent(line) {
    if (u.replaying || u.reading || !usable()) return;              // a reading's own questions are no change
    if (ANEW.test(line)) { u.back = []; u.ahead = []; u.now = null; u.open = false; soon(); draw(); return; }
    if (!CHANGE.test(line)) return;
    if (!u.open) {
      if (u.now) { u.back.push(u.now); if (u.back.length > MOST) u.back.shift(); u.ahead = []; }
      u.now = null;
      u.open = true;
    }
    soon();
    draw();
  }
  async function go(from, to) {
    if (u.replaying || !usable() || !from.length) return;
    while (u.open || u.reading) await new Promise(r => setTimeout(r, 150));
    if (!u.now) await settle();
    const target = from.pop();
    if (!target || !u.now) { draw(); return; }
    to.push(u.now);
    u.replaying = true;
    draw();
    Log.act(from === u.back ? "undo" : "redo", {});
    try {
      const left = await hrTryState.restore(target);
      if (left && left.length) toast(`Not all of it came back: ${left.join(", ")}.`, "info");
    } catch (e) { toast("Couldn't do that: " + errText(String((e && e.message) || e)), "err"); }
    finally { u.replaying = false; }
    u.now = null;
    await settle();
  }
  const undo = () => go(u.back, u.ahead), redo = () => go(u.ahead, u.back);

  function draw() {
    const bar = document.getElementById("saveBar");
    if (!bar) return;
    let box = document.getElementById("hrUndoBox");
    if (!box) {
      box = document.createElement("span");
      box.id = "hrUndoBox";
      box.className = "hrundo";
      for (const [id, label, title, f] of [["hrUndo", "Undo", "Undo (Ctrl+Z)", undo], ["hrRedo", "Redo", "Redo (Ctrl+Y)", redo]]) {
        const b = document.createElement("button");
        b.type = "button"; b.id = id; b.className = "btn mini"; b.textContent = label; b.title = title;
        b.onclick = () => void f();
        box.append(b);
      }
      const before = document.getElementById("saveDiscard");
      if (before) before.before(box); else bar.append(box);
    }
    const on = usable() && !u.replaying;
    document.getElementById("hrUndo").disabled = !on || !u.back.length;
    document.getElementById("hrRedo").disabled = !on || !u.ahead.length;
    box.hidden = !u.back.length && !u.ahead.length;
  }

  window.addEventListener("load", () => {
    if (typeof Pedal === "undefined" || typeof Pedal.cmd !== "function") return;
    const send = Pedal.cmd.bind(Pedal);
    Pedal.cmd = function (line, until, timeout) { sent(String(line)); return send(line, until, timeout); };
    document.addEventListener("keydown", e => {
      if (!(e.ctrlKey || e.metaKey) || e.altKey) return;
      const t = e.target, typing = t && (t.isContentEditable || /^(?:INPUT|TEXTAREA|SELECT)$/.test(t.tagName));
      if (typing || document.querySelector(".modal.on, dialog[open]")) return;
      const key = e.key.toLowerCase();
      if (key === "z" && !e.shiftKey) { e.preventDefault(); void undo(); }
      else if (key === "y" || (key === "z" && e.shiftKey)) { e.preventDefault(); void redo(); }
    });
  });
  // The first reading of a preset, as soon as the page does nothing else; and the buttons follow the connection.
  const calm = () => !(typeof txn !== "undefined" && txn) && !(typeof refreshing !== "undefined" && refreshing) && !(typeof saveRun !== "undefined" && saveRun);
  setInterval(() => {
    if (!S.connected) { u.back = []; u.ahead = []; u.now = null; u.p = null; }
    else if (!u.now && !u.open && !u.reading && !u.replaying && usable() && calm()) void settle();
    draw();
  }, 700);
  globalThis.hrUndo = Object.freeze({ undo, redo, get steps() { return { back: u.back.length, ahead: u.ahead.length }; }, get ready() { return !!u.now && !u.open && !u.reading; } });
})();
