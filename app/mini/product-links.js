/* Optional links between two instruments on the Pi. The service owns the rules and runs them even when no editor is open.
 * The source of a rule is one saved preset or scene. Reading the destination must never load it or claim its console. */
(() => {
  /* eslint-disable no-undef */
  const MAX = 8;
  const slot = p => Math.floor(p / 3) + 1 + "ABC"[p % 3];
  const nameOf = (lines, k) => lines.names[k - 1] || (k === 1 ? "Guitar" : "Voice");
  const label = (n, name) => slot(n) + (name ? " · " + name : "");
  const sceneName = (n, names) => "Scene " + (n + 1) + (names.has(n) ? " · " + names.get(n) : "");
  const indices = bits => Array.from(bits, (b, i) => b === "1" ? i : -1).filter(i => i >= 0);
  const bad = () => { throw new Error("The Raspberry Pi returned an incomplete link. Try again."); };
  function names(text, limit) {
    const list = new Map();
    if (text && text !== "-") for (const pair of text.split(";")) {
      const m = /^(\d+):(.*)$/.exec(pair);
      if (!m || +m[1] >= limit) bad();
      list.set(+m[1], m[2]);
    }
    return list;
  }
  function targetOf(text) {
    const m = /^active=([01]) scenes=([01]{8}) b=(-|[a-z0-9_,]+)(?: n=(.*))?$/.exec(text);
    if (!m) bad();
    return { active: +m[1], scenes: indices(m[2]), blocks: m[3] === "-" ? [] : m[3].split(","), names: names(m[4], 8) };
  }
  function editsOf(list) {
    if (list.length > MAX) bad();
    return list.map(item => {
      const m = /^(\d{1,3}):([a-z0-9_]{1,23}):(-1|[0-6]):(-?\d{1,5})$/.exec(item);
      if (!m || +m[1] > 203 || +m[4] < -32768 || +m[4] > 32767 || (+m[3] === -1 && !/^[01]$/.test(m[4]))) bad();
      return { index: +m[1], type: m[2], row: +m[3], value: +m[4] };
    });
  }
  function linkOf(text) {
    if (text === "-") return null;
    const [preset, scene, stay, ...actions] = text.split(" ");
    if (!/^[12]?\d$/.test(preset) || !/^(?:-1|[0-7])$/.test(scene) || !/^[01]$/.test(stay)) bad();
    return { preset: +preset, scene: +scene, stay: stay === "1", actions: editsOf(actions) };
  }
  function wire(rule) {
    return rule ? [rule.preset, rule.scene, +rule.stay, ...rule.actions.map(a => [a.index, a.type, a.row, a.value].join(":"))].join(" ") : "-";
  }
  function recentOf(text) {
    const m = /^seq=(\d+) status=(\w+) from=(-?\d+)\.(-?\d+) p=(-?\d+) s=(-?\d+) loaded=([01]) count=(\d+)(?: (.+))?$/.exec(text);
    if (!m) bad();
    const actions = editsOf(m[9] ? m[9].split(" ") : []);
    if (actions.length !== +m[8]) bad();
    return { seq: +m[1], status: m[2], preset: +m[5], loaded: m[7] === "1", actions };
  }
  function choices(type) {
    const t = S.types && S.types[type];
    const result = [{ idx: -1, lab: "State", min: 0, max: 1, def: 1 }];
    for (const p of t && t.params || []) {
      if (p.idx < 0 || p.idx > 6 || p.name === "ir_slot" || p.name === "nam_slot" || (type === "amp" && !p.idx)) continue;
      const info = type === "amp" ? { lab: p.name[0].toUpperCase() + p.name.slice(1), unit: "dB10" } : plabel(p.name);
      result.push({ ...p, ...info });
    }
    return result;
  }
  const setting = a => choices(a.type).find(p => p.idx === a.row);
  const formatted = (a, p) => a.row < 0 ? (a.value ? "Enable" : "Bypass") : String(fmtVal(a.value, p.unit));
  const blockName = type => type === "amp" ? "AMP" : lookOf(type).name;
  function describe(a) {
    const block = blockName(a.type) + " #" + (a.index + 1), p = setting(a);
    if (a.row < 0) return (a.value ? "Enable " : "Bypass ") + block;
    return p ? block + " " + p.lab + " " + formatted(a, p) : block + " parameter " + (a.row + 1);
  }
  function problem(rule, target) {
    if (!target) return "Choose an available sound.";
    if (rule.scene >= 0 && !target.scenes.includes(rule.scene)) return "Choose an available scene.";
    if (rule.stay && rule.scene < 0 && !rule.actions.length) return "Choose a scene or add a block action.";
    const used = new Set();
    for (const a of rule.actions) {
      const p = setting(a), key = a.index + "." + a.row;
      if (target.blocks[a.index] !== a.type || !p) return "A block or setting has changed. Choose it again or remove that action.";
      if (!Number.isInteger(a.value) || a.value < p.min || a.value > p.max) return "Choose a value within the parameter range.";
      if (used.has(key)) return "Choose each setting on a block only once.";
      used.add(key);
    }
    return "";
  }

  const el = (tag, props, ...children) => {
    const node = Object.assign(document.createElement(tag), props);
    node.append(...children);
    return node;
  };
  const button = (text, onclick, cls = "") => el("button", { type: "button", className: ("btn " + cls).trim(), onclick }, text);
  function pick(title, values, chosen, change) {
    const list = el("select", { onchange: e => change(+e.target.value) });
    list.setAttribute("aria-label", title);
    for (const [value, name] of values) list.append(el("option", { value: String(value) }, name));
    list.value = String(chosen);
    return list;
  }
  const field = (title, node) => el("label", { className: "hrl-field" }, title, node);
  const tell = (text, kind = "err") => { if (typeof toast === "function") toast(text, kind); };
  function connection(protection = false) {
    if (typeof S === "undefined" || !S.connected || S.connecting ||
        typeof hrPiActions !== "function" || !hrPiActions() || !hrPiPlace() || (!protection && !hrPiBothActive())) return null;
    const ctx = hrLinesNow();
    if (ctx.place !== hrPiPlace() || (!protection && ctx.lines !== 2)) return null;
    return { ...ctx, id: [ctx.place, ctx.line, Pedal.gen].join("/") };
  }
  async function ask(ctx, request, extra = "", reply = request) {
    const check = () => {
      if (connection(request.startsWith("protect "))?.id !== ctx.id) throw new Error("The active instrument changed. Open Links again.");
    };
    check();
    const text = await hrPiService("HRPI " + request + extra);
    check();
    if (text.startsWith("HRPI ERR ")) throw new Error(text.slice(9));
    const prefix = "HRPI " + reply + " ";
    if (!text.startsWith(prefix)) bad();
    return text.slice(prefix.length);
  }

  globalThis.hrLinksButton = () => {
    const b = button("Links", () => open(curPreset), "mini hr-links-open");
    b.title = "Recall a sound, scene or block settings on the other instrument";
    b.setAttribute("aria-haspopup", "dialog");
    return b;
  };
  globalThis.hrLinksOpen = open;
  function open(preset, scene = -1) {
    if (document.querySelector("dialog.hr-links")) return;
    const ctx = connection(), src = ctx && ctx.line, dst = 3 - src;
    if (!ctx) { tell("Activate both inputs on the Raspberry Pi to use links."); return; }
    const source = plist.find(p => p[0] === preset);
    if (!source || preset < 0 || preset >= 30) { tell("Save this sound to a slot before adding links."); return; }
    const me = nameOf(ctx, src), other = nameOf(ctx, dst);
    const box = el("dialog", { className: "hr-links" });
    const title = me + " " + label(preset, source[1]);
    box.setAttribute("aria-label", title + " links");
    box.dataset.source = src;
    const close = () => { box.close(); box.remove(); };
    const body = el("fieldset", {}), notice = el("p", { className: "hrl-notice" });
    notice.setAttribute("role", "status");
    const cancel = button("Cancel", close), save = button("Save link", () => send(false), "primary");
    const remove = button("Remove link", () => send(true), "danger");
    remove.hidden = true;
    const footer = el("div", { className: "hrl-foot" }, remove, el("span", { className: "grow" }), cancel, save);
    box.append(el("h2", {}, title + " links"), body, notice, footer);
    box.onkeydown = e => e.stopPropagation();
    box.oncancel = e => { e.preventDefault(); if (!cancel.disabled) close(); };
    document.body.append(box);
    box.showModal();
    let slots, bits, current, rule, target, original, summary, actions, add, when;
    const key = () => "action " + src + " " + preset + " " + scene;
    const active = () => scene < 0 ? me + " " + slot(preset) : me + " " + slot(preset) + " scene " + (scene + 1);
    const message = (text, warn = false) => { notice.textContent = text; notice.classList.toggle("warn", warn); };
    function lock(writing) {
      body.disabled = save.disabled = remove.disabled = true;
      cancel.disabled = writing;
      message(writing ? "Saving…" : "Reading the Raspberry Pi…");
    }
    function failed(e) {
      if (!box.open) return;
      cancel.disabled = false;
      message("Could not update links. " + e.message, true);
    }
    async function send(deleting) {
      if (!box.open || body.disabled || (!deleting && problem(rule, target))) return;
      lock(true);
      try {
        const out = wire(deleting ? null : rule), answer = await ask(ctx, key(), " " + out);
        if (wire(linkOf(answer)) !== out) bad();
        close();
        tell(deleting ? "Link removed." : "Link saved. Select " + active() + " to run it.", "ok");
      } catch (e) {
        body.disabled = save.disabled = false;
        remove.disabled = !original;
        failed(e);
      }
    }
    function update() {
      const err = problem(rule, target);
      save.disabled = !!err;
      add.disabled = !target || !target.blocks.length || rule.actions.length >= MAX;
      message(err || "A recall never fires another link. Block changes are temporary until you keep and save them.", !!err);
      if (rule.preset < 0) { summary.textContent = "No saved sounds on " + other + "."; return; }
      const parts = [(rule.stay ? "Only on " : "Recall ") + other + " " + label(rule.preset, slots.get(rule.preset))];
      if (rule.scene >= 0) parts.push(sceneName(rule.scene, target?.names || new Map()));
      parts.push(...rule.actions.map(describe));
      summary.textContent = active() + " → " + parts.join(" · ");
    }
    function editRow(a, i) {
      const suffix = " for action " + (i + 1), blocks = target?.blocks || [];
      const items = blocks.map((type, j) => [j, (j + 1) + " · " + blockName(type)]);
      const valid = blocks[a.index] === a.type;
      if (!valid) items.unshift([-1, "Missing " + blockName(a.type)]);
      const select = pick("Block" + suffix, items, valid ? a.index : -1, n => {
        if (n >= 0) Object.assign(a, { index: n, type: blocks[n], row: -1, value: 1 });
        drawActions();
      });
      const rows = choices(a.type), p = setting(a);
      const kind = pick("Setting" + suffix, rows.map(q => [q.idx, q.lab]), a.row, n => {
        a.row = n; a.value = rows.find(q => q.idx === n).def;
        drawActions();
      });
      let value;
      if (a.row === -1) {
        value = pick("State" + suffix, [[1, "Enable"], [0, "Bypass"]], a.value, v => { a.value = v; update(); });
      } else if (p) {
        const input = el("input", { type: "range", min: p.min, max: p.max, step: 1, value: a.value });
        input.setAttribute("aria-label", p.lab + suffix);
        const number = el("output", {});
        const show = () => { number.textContent = formatted(a, p); input.setAttribute("aria-valuetext", number.textContent); };
        const set = value => { a.value = +value; input.value = value; show(); update(); };
        input.oninput = () => set(input.value);
        if (typeof hrKnobType === "function") {
          number.tabIndex = 0;
          number.title = "Type a value";
          number.setAttribute("role", "button");
          number.onclick = () => hrKnobType(number, set, p.min, p.max, p.unit);
          number.onkeydown = e => {
            if (e.key === "Enter" || e.key === " ") { e.preventDefault(); number.click(); }
          };
        }
        show();
        value = el("div", { className: "hrl-value" }, input, number);
      } else value = el("span", {}, "Unavailable");
      const del = button("×", () => { rule.actions.splice(i, 1); drawActions(); }, "hrl-remove");
      del.setAttribute("aria-label", "Remove action " + (i + 1));
      return el("div", { className: "hrl-action" }, select, kind, value, del);
    }
    function drawActions() {
      actions.replaceChildren(...rule.actions.map(editRow));
      update();
    }
    function draw(triggers) {
      const presets = [...slots].map(([id, name]) => [id, label(id, name)]);
      if (rule.preset >= 0 && !slots.has(rule.preset)) presets.unshift([rule.preset, slot(rule.preset) + " · Unavailable"]);
      const destination = pick("Destination preset", presets, rule.preset, n => {
        rule = { preset: n, scene: -1, stay: rule.stay, actions: [] };
        void load(false);
      });
      const scenes = [[-1, "No scene override"]];
      if (target) for (const k of target.scenes) scenes.push([k, sceneName(k, target.names)]);
      if (rule.scene >= 0 && !target?.scenes.includes(rule.scene)) scenes.push([rule.scene, "Scene " + (rule.scene + 1) + " · Unavailable"]);
      const scenePick = pick("Destination scene", scenes, rule.scene, n => { rule.scene = n; update(); });
      const stay = el("input", { type: "checkbox", checked: rule.stay, onchange: e => { rule.stay = e.target.checked; update(); } });
      const heading = el("h3", {}, "On " + other);
      const fields = el("div", { className: "hrl-fields" }, field(dst === 1 ? "Rig" : "Preset", destination), field("Scene", scenePick));
      const check = el("label", { className: "hrl-check" }, stay, "Only act if this sound is already playing");
      add = button("+ Add action", () => {
        const index = Math.max(0, target.blocks.findIndex((t, i) => !rule.actions.some(a => a.index === i && a.row < 0)));
        rule.actions.push({ index, type: target.blocks[index], row: -1, value: 1 });
        drawActions();
      }, "mini hrl-add");
      actions = el("div", { className: "hrl-actions" });
      const head = el("div", { className: "hrl-head" }, el("h3", {}, "Block actions"), add);
      summary = el("p", { className: "hrl-summary" });
      when = pick("When I select", triggers, scene, n => { scene = n; void load(true); });
      body.replaceChildren(field("When I select", when), heading, fields, check, head, actions, summary);
      body.disabled = cancel.disabled = false;
      remove.hidden = remove.disabled = !original;
      drawActions();
      if (!slots.size) message("Save a sound on " + other + " before linking to it.", true);
    }
    async function load(readRule) {
      lock(false);
      try {
        if (!slots) {
          slots = names(await ask(ctx, "slots " + dst), 30);
          bits = await ask(ctx, "actions " + src + " " + preset);
          if (!/^[01]{9}$/.test(bits)) bad();
        }
        if (!box.open) return;
        if (readRule) {
          original = linkOf(await ask(ctx, key()));
          if (!original && current == null && slots.size && box.open) {
            const look = await ask(ctx, "look " + dst);
            current = +(look.match(/\bp=(-?\d+)\b/) || [0, -1])[1];
          }
          rule = original || { preset: slots.has(current) ? current : (slots.keys().next().value ?? -1), scene: -1, stay: false, actions: [] };
        }
        if (!box.open) return;
        target = null;
        if (slots.has(rule.preset)) {
          try { target = targetOf(await ask(ctx, "target " + dst + " " + rule.preset)); }
          catch (e) {
            if (e.message !== "preset missing or unreadable") throw e;
            // Still allow removal or reassignment if the sound disappeared while editing.
            slots.delete(rule.preset);
          }
        }
        if (!box.open) return;
        const linked = n => bits[n + 1] === "1" ? " · linked" : "";
        const triggers = [[-1, (src === 1 ? "This rig" : "This preset") + linked(-1)]];
        for (let k = 0; k < 8; ++k) {
          const here = curPreset === preset;
          if (!(here ? S.snaps[k] : source[4] & (1 << k)) && !linked(k) && scene !== k) continue;
          const name = here && S.snapNames[k];
          triggers.push([k, "Scene " + (k + 1) + (name ? " · " + name : "") + linked(k)]);
        }
        draw(triggers);
      } catch (e) { failed(e); }
    }
    void load(true);
  }

  // Protect unsaved edits even in the second desktop window. The Pi also clears protection on disconnect.
  let protectedAt = "", protecting = false;
  async function protect() {
    // An edit made in solo mode must already be protected when both inputs resume.
    const ctx = connection(true);
    if (!ctx) { protectedAt = ""; return; }
    if (protecting || typeof edCount !== "function") return;
    const state = edCount() ? "1" : "0", next = ctx.id + "/" + state;
    if (!hrPiBothActive() && state === "0" && protectedAt !== ctx.id + "/1") return;
    if (protectedAt === next) return;
    protecting = true;
    try {
      if (await ask(ctx, "protect " + ctx.line, " " + state) !== state) bad();
      protectedAt = next;
    } catch (e) { protectedAt = ""; } // Retry on the next poll.
    finally { protecting = false; }
    if (protectedAt && state !== (edCount() ? "1" : "0")) void protect();
  }
  if (typeof renderSaveBar === "function") {
    const render = renderSaveBar;
    renderSaveBar = function (...args) {
      const result = render.apply(this, args);
      void protect();
      return result;
    };
  }

  // The Pi executes links from any controller. Refresh only after a change, never on a background poll alone.
  let live, warning, status, keep, clear, last, polling = false, writing = false;
  const failures = {
    missing: "The linked sound or scene is missing.",
    changed: "A linked block changed. Check its link.",
    inactive: "The linked sound is not playing.",
    dirty: "Unsaved changes prevented a linked recall.",
    failed: "The Raspberry Pi could not run the link."
  };
  function show(ctx, data) {
    if (last?.id === ctx.id && last.seq === data.seq) return;
    last = { ...data, id: ctx.id };
    warning?.remove();
    if (failures[data.status]) {
      // The desktop mirrors this banner even if the destination editor is in the background.
      const banner = el("div", { className: "hr-links-warning" }, failures[data.status]);
      banner.setAttribute("role", "alert");
      document.getElementById("chain")?.before(banner);
      warning = banner;
      setTimeout(() => banner.remove(), 7500);
    }
    if (data.actions.length) {
      if (!live) {
        const chain = document.getElementById("chain");
        if (!chain) return;
        status = el("span", { className: "hr-links-status" });
        status.setAttribute("role", "status");
        keep = button("Keep in scene", () => settle("keep"), "mini hr-links-keep");
        clear = button("Clear", () => settle("clear"), "mini hr-links-clear");
        keep.title = "Keep these changes in the editor until you save or discard them";
        clear.title = "Restore the settings before this link";
        live = el("div", { className: "hr-links-live" }, status, keep, clear);
        chain.before(live);
      }
      status.textContent = "Temporary from " + nameOf(ctx, 3 - ctx.line) + " · " + data.actions.map(describe).join(" · ");
    }
    if (live) live.hidden = !data.actions.length;
    if (data.seq && (data.loaded || data.status === "ok" || data.status === "cleared")) void refreshFromPedal(true);
  }
  const query = async ctx => recentOf(await ask(ctx, "recent " + ctx.line));
  async function settle(verb) {
    const ctx = connection(), prev = last;
    if (writing || !ctx || prev?.id !== ctx.id || !prev.actions.length || !["keep", "clear"].includes(verb)) return;
    writing = keep.disabled = clear.disabled = true;
    try {
      const now = await query(ctx);
      if (now.seq !== prev.seq || (verb === "keep" && now.preset !== curPreset)) {
        show(ctx, now);
        tell("The sound changed. Check the linked changes again.");
        return;
      }
      const data = recentOf(await ask(ctx, verb + " " + ctx.line, "", "recent " + ctx.line));
      show(ctx, data);
      if (data.status === "kept") {
        edMark("on");
        tell("Changes kept in this scene. Save to store them.", "ok");
      }
    } catch (e) { tell("Could not update linked changes. " + e.message); }
    finally { writing = keep.disabled = clear.disabled = false; }
  }
  globalThis.hrLinksSettle = settle;
  async function poll() {
    const ctx = connection();
    if (last && last.id !== ctx?.id) {
      last = null;
      warning?.remove();
      if (live) live.hidden = true;
    }
    void protect();
    if (!ctx || polling || writing || (typeof pageHidden === "function" && pageHidden())) return;
    const before = last;
    polling = true;
    try {
      const data = await query(ctx);
      if (!writing && before === last) show(ctx, data);
    } catch (e) { /* A disconnected or busy Pi will be checked on the next poll. */ }
    finally { polling = false; }
  }
  setInterval(poll, 1500);

  // Explain the service's save guard before asking the player to choose a slot or scene.
  function guarded(save) {
    return async function (...args) {
      if (last?.actions.length && connection()?.id === last.id) {
        tell("Use Keep or Clear on the linked changes before saving.");
        void poll();
        return false;
      }
      return save.apply(this, args);
    };
  }
  if (typeof saveFlow === "function") saveFlow = guarded(saveFlow);
  if (typeof savePreset === "function") savePreset = guarded(savePreset);
  if (typeof saveSnap === "function") saveSnap = guarded(saveSnap);
})();
