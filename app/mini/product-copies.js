/* On a Raspberry Pi a chain is not held to a pedal's sixteen blocks, ten on a side, three splits and one AMP block: the Pi plays
 * copies of the pedal's application one behind the other (platform/rpi/core/hrpedal.h, "copies in series"; the service runs a
 * line as them, platform/rpi/tools/hr_service.c, "HRPI copies", "@N" and "@*"), each with its own banks, its own AMP block and
 * its own splits, as many as the Pi's processor and memory take. Here the editor's one pedal is made of them.
 *
 * - The chain the page reads (FXS) is the copies' chains one after the other: the page's first bank is everything before the
 *   first AMP block, its AMP block that one, its second bank everything after it, where the other AMP blocks stand as blocks of
 *   their own ("amp", the AMP block: its panel is the AMP's, for that copy). A block's id here is the copy's id, 100 more for
 *   each copy behind the first; an AMP block's is 99 behind its copy's hundred.
 * - A line about a block or a split goes to its copy; a line about the AMP to the copy whose AMP the panel shows; a preset, a
 *   scene and the settings to every copy, so that each keeps its part of a preset and a MIDI program change loads them all.
 * - A change of the chain (the page's commitSegs, and FXA, FXM) is laid over the copies again: in order, each copy's first bank
 *   up to its AMP block, the AMP block, its second bank, a copy's limits kept (10 a bank, 16, 3 splits a bank, 4 reverbs that
 *   share their memory); where a copy is full the chain goes on in the next one, made when needed. A block that has to go to
 *   another copy is made there again with its settings, an AMP block with its capture, its EQ and its state.
 * The pedal on a cable is not touched: all of this is for a Pi (hrPiPlace). */
(() => {
  /* eslint-disable no-undef */
  const onPi = () => typeof hrPiPlace === "function" && !!hrPiPlace();
  const CC = { n: 1, most: 1, ticks: 0, ampTicks: 0, sub: "0", lastL: null, parts: [], vids: new Map(), A: 0, amps: [], models: [], rows: [], ampCopy: -1,
    nested: new Map(), stands: [], groups: { P: [], Q: [] }, ready: false };
  const BANK = 10, ALL = 16, SPLITS = 3, POOLS = 4, POOLED = new Set([27, 31, 32, 33, 34, 35]);
  const VID = (c, id) => (c ? 100 * c + id : id);
  /* An AMP block that stands as a block has rows, so that a preset file and a backup keep it as any block: its capture's
   * slot (-1: the one it has, which is in no slot), then its EQ as the AMP's panel sets it (AMPEQ, tenths of dB). The number 98 is
   * the service's too (hr_service.c, AMP_BLOCK: MIDI's map). */
  const AMP_TYPE = { id: 98, name: "amp", cost: 0, cat: "amp", mem: 0, params: [
    { idx: 0, name: "capture", min: -1, max: 14, def: -1 }, { idx: 1, name: "volume", min: -240, max: 120, def: 0 },
    { idx: 2, name: "bass", min: -120, max: 120, def: 0 }, { idx: 3, name: "mid", min: -120, max: 120, def: 0 },
    { idx: 4, name: "treble", min: -120, max: 120, def: 0 }, { idx: 5, name: "presence", min: -120, max: 120, def: 0 },
    { idx: 6, name: "gain", min: -120, max: 120, def: 0 }] };
  const EQ_WORDS = ["volume", "bass", "mid", "treble", "presence", "(?:gain|drive)"];
  /* A branch of a split that holds an AMP block is played by copies of its own, nested (core/hrpedal.c, nested copies): in the
   * copy that has the split an EQ block stands for it and says so in its rows: bass and treble -15, the mid's frequency 4,300 +
   * how many copies, its level + 16 how far behind that copy the first of them is. The page never sees that block: it sees the
   * branch's own blocks in its place. */
  const STAND = { type: "eq", low: -15, hz: 4300, most: 23 };
  const standOf = it => (it && it.type === STAND.type && it.p && it.p[0] === STAND.low && it.p[3] === STAND.low && it.p[2] > STAND.hz && it.p[2] <= STAND.hz + STAND.most
    ? { offset: it.p[1] + 16, count: it.p[2] - STAND.hz } : null);
  const AMP_VID = c => 100 * c + 99;
  const isAmpVid = v => typeof v === "number" && v % 100 === 99;
  const copyOf = v => Math.floor(v / 100);
  const strip = (c, l) => l.slice(String(c).length + 2);

  /* A line sent as it is, past the page's list of lines (the copies' prefix is not in it), its answers the lines that begin with
   * the prefix asked for; in the page's turn with its own lines. */
  function raw(line, until, timeout = 3000) {
    if (!Pedal.tr.isOpen() || Pedal.lost) return Promise.reject(new Error("not connected"));
    const g = Pedal.gen;
    Pedal.busy++;
    const p = Pedal.chain.then(() => new Promise((resolve, reject) => {
      if (!Pedal.tr.isOpen() || Pedal.lost || g !== Pedal.gen) { reject(new Error("not connected")); return; }
      const done = lines => resolve(lines.filter(l => /^@\d+ /.test(l)));
      Pedal.cur = { lines: [], until, resolve: done, reject, raw: true };
      Pedal.cur.t = setTimeout(() => { const c = Pedal.cur; Pedal.cur = null; if (c) done(c.lines); }, timeout);
      Pedal.tr.write(line + "\n").catch(() => {});
    })).finally(() => { Pedal.busy--; });
    Pedal.chain = p.catch(() => {});
    return p;
  }
  /* A line to copy C: its answers without the prefix, up to the one END says. */
  async function ask(c, line, end, timeout) {
    const p = `@${c} `, stop = typeof end === "string" ? (l => l.startsWith(end) || l.startsWith("ERR")) : end;
    return (await raw(p + line, l => l.startsWith(p) && stop(l.slice(p.length)), timeout)).filter(l => l.startsWith(p)).map(l => l.slice(p.length));
  }
  /* A line to every copy: each one's answers, up to the one END says. */
  async function askAll(line, end, timeout = 4000) {
    const stop = typeof end === "string" ? (l => l.startsWith(end) || l.startsWith("ERR")) : end, seen = new Set();
    const lines = await raw("@* " + line, l => {
      const m = /^@(\d+) (.*)$/.exec(l);
      if (m && stop(m[2])) seen.add(+m[1]);
      return seen.size >= CC.n;
    }, timeout);
    const out = Array.from({ length: CC.n }, () => []);
    for (const l of lines) { const m = /^@(\d+) (.*)$/.exec(l); if (m && +m[1] < CC.n) out[+m[1]].push(m[2]); }
    return out;
  }
  /* A line of the service's own (HRPI): its one answer, which has no prefix. */
  async function serviceLine(line) {
    if (!Pedal.tr.isOpen() || Pedal.lost) return "";
    const g = Pedal.gen;
    Pedal.busy++;
    const p = Pedal.chain.then(() => new Promise(resolve => {
      if (!Pedal.tr.isOpen() || Pedal.lost || g !== Pedal.gen) { resolve(""); return; }
      Pedal.cur = { lines: [], until: l => l.startsWith("HRPI"), resolve: ls => resolve(ls.find(l => l.startsWith("HRPI")) || ""), reject: () => resolve(""), raw: true };
      Pedal.cur.t = setTimeout(() => { const c = Pedal.cur; Pedal.cur = null; if (c) resolve(""); }, 15000);
      Pedal.tr.write(line + "\n").catch(() => {});
    })).finally(() => { Pedal.busy--; });
    Pedal.chain = p.catch(() => {});
    return p;
  }
  async function copiesAsk(want) {
    const m = /^HRPI copies (\d+) most=(\d+)(?: ticks=(\d+) amp=(\d+))?/.exec(await serviceLine(want ? "HRPI copies " + want : "HRPI copies"));
    if (m) {
      const was = CC.n;
      CC.n = +m[1]; CC.most = +m[2]; CC.ticks = +(m[3] || 0); CC.ampTicks = +(m[4] || 0); CC.ready = true;
      if (want && CC.n > was) {                         /* new copies get the cab IR the first one has: IR blocks need it */
        const cur = (await ask(0, "ILIST", doneBy("ILIST end", "ILIST fin"), 3000).catch(() => [])).map(l => /(?:end|fin) (?:current|actual)=(-?\d+)/.exec(l)).find(Boolean);
        if (cur && +cur[1] >= 0) for (let c = Math.max(was, 1); c < CC.n; c++) await ask(c, `ILOAD ${cur[1]}`, "ILOAD", 3000).catch(() => {});
      }
      if (was !== CC.n && CC.sub !== "0") {             /* the live meter's output follows the last copy */
        if (was > 1) await ask(was - 1, "LVLSUB 0", "LVLSUB", 800).catch(() => {});
        if (CC.n > 1) await ask(CC.n - 1, "LVLSUB " + CC.sub, "LVLSUB", 800).catch(() => {});
      }
    }
    return CC.n;
  }

  /* --- the copies' chains, and the one the page reads --- */
  function parse(lines) {
    const r = parseFxs(lines), raws = { P: [], Q: [] };
    for (const l of lines) { const m = /^FX ([PQ])\d+ id=(\d+) /.exec(l); if (m) raws[m[1]].push(l); }
    r.raws = raws;
    r.amp = r.amp || { present: 1, on: 1 };
    return r;
  }
  async function read() {
    if (!CC.ready) await copiesAsk();
    const all = CC.n > 1 ? await askAll("FXS", FXS_END, 6000) : [await ask(0, "FXS", FXS_END, 3000)];
    CC.parts = all.map(parse);
    if (CC.parts.some(p => !p.done)) return false;
    CC.nested = new Map();
    CC.stands = [];
    CC.parts.forEach((p, c) => {
      for (const b of PQ) for (const it of p.chain[b]) {
        const s = standOf(it);
        if (!s || c + s.offset + s.count > CC.n) continue;
        const st = { c, id: it.id, bank: b, lane: it.lane || 0, first: c + s.offset, count: s.count };
        CC.stands.push(st);
        for (let k = st.first; k < st.first + st.count; k++) CC.nested.set(k, st);
      }
    });
    CC.amps = CC.parts.map(p => !!p.amp.present);
    CC.A = Math.max(0, CC.amps.findIndex((a, c) => a && !CC.nested.has(c)));    /* the page's own AMP: the first of the series */
    if (CC.ampCopy >= CC.n || (CC.ampCopy >= 0 && !CC.amps[CC.ampCopy])) CC.ampCopy = -1;
    CC.vids.clear();
    CC.parts.forEach((p, c) => { for (const b of PQ) for (const it of p.chain[b]) if (!standOf(it)) CC.vids.set(VID(c, it.id), { c, id: it.id, bank: b, it }); });
    for (let c = 0; c < CC.n; c++)                      /* the capture each AMP block plays, for its look */
      if (CC.amps[c] && c !== CC.A) {
        const m = (await ask(c, "MODEL", "MODEL", 2000)).map(l => /^MODEL '([^']*)'/.exec(l)).find(Boolean);
        CC.models[c] = m ? m[1] : "";
        CC.rows[c] = await ampRows(c);
      }
    return true;
  }
  const ampAt = () => (CC.ampCopy >= 0 ? CC.ampCopy : CC.A);
  /* The time the copies take together, their AMPs that play counted in it, and the time they share. */
  function load() {
    let used = 0, budget = 0;
    CC.parts.forEach(p => {
      if (p.cpu) { used += p.cpu[0]; budget = Math.max(budget, p.cpu[1]); }
      if (p.amp.present && p.amp.on !== 0) used += CC.ampTicks;
    });
    return [used, CC.ticks || budget || 1];
  }
  /* The merged listing, in the page's words. */
  function merged() {
    const out = [], groups = { P: [], Q: [] }, n = { P: 0, Q: 0 };
    let mem = 0;
    const ampLine = c => `FX Q0 id=99 amp on=${CC.parts[c].amp.on === 0 ? 0 : 1} p=${(CC.rows[c] || [-1, 0, 0, 0, 0, 0, 0]).join(",")} ticks=0 l=0 g=-1 fu=0 mem=0`;
    /* a line of copy C's bank B as the page's bank PB; OVER: the branch it is in, for a nested copy's line (the split's copy,
     * its bank and split, the branch) */
    const put = (PB, c, b, l, over) => {
      const m = /^FX [PQ]\d+ id=(\d+) /.exec(l), g = / g=(-?\d+)/.exec(l);
      const st = !over && CC.stands.find(x => x.c === c && x.id === +m[1]);
      if (st) {                                         /* the block that stands for a branch: the branch's copies' blocks */
        const o = { c, b, g: g ? +g[1] : -1, lane: +((/ l=(\d+)/.exec(l) || [0, 0])[1]) };
        for (let k = st.first; k < st.first + st.count; k++) {
          const q = CC.parts[k];
          if (!q) continue;
          for (const x of q.raws.P) put(PB, k, "P", x, o);
          if (q.amp.present) put(PB, k, "Q", ampLine(k), o);
          for (const x of q.raws.Q) put(PB, k, "Q", x, o);
        }
        return;
      }
      let line = l.replace(/^FX [PQ]\d+ id=\d+ /, `FX ${PB}${n[PB]++} id=${VID(c, +m[1])} `);
      const key = over || (g && +g[1] >= 0 ? { c, b, g: +g[1] } : null);
      if (over) line = line.replace(/ l=\d+/, ` l=${over.lane}`);
      if (key && key.g >= 0) {
        let k = groups[PB].findIndex(x => x.c === key.c && x.b === key.b && x.g === key.g);
        if (k < 0) { groups[PB].push({ c: key.c, b: key.b, g: key.g }); k = groups[PB].length - 1; }
        line = line.replace(/ g=-?\d+/, ` g=${k}`);
      }
      out.push(line);
    };
    CC.parts.forEach((p, c) => {
      mem += p.mem || 0;
      if (CC.nested.has(c)) return;                     /* listed in the branch it plays */
      if (c < CC.A) { for (const b of PQ) for (const l of p.raws[b]) put("P", c, b, l); }
      else if (c === CC.A) { for (const l of p.raws.P) put("P", c, "P", l); for (const l of p.raws.Q) put("Q", c, "Q", l); }
      else {
        for (const l of p.raws.P) put("Q", c, "P", l);
        if (p.amp.present) put("Q", c, "Q", ampLine(c));
        for (const l of p.raws.Q) put("Q", c, "Q", l);
      }
    });
    const a = CC.parts[ampAt()] || CC.parts[0];
    out.push(`FXS amp=${CC.amps[CC.A] ? 1 : 0} on=${a && a.amp.on === 0 ? 0 : 1}`);
    const [used, budget] = load();
    out.push(`FXS cpu=${used}/${budget} ticks (${Math.round(100 * used / budget)}%) mem_fx=${mem} B`);
    for (const B of PQ) groups[B].forEach((x, k) => {
      const p = CC.parts[x.c], mx = p.mix && p.mix[x.b] && p.mix[x.b][x.g], xo = p.xo && p.xo[x.b] && p.xo[x.b][x.g], eq = p.xeq && p.xeq[x.b] && p.xeq[x.b][x.g];
      if (mx) out.push(`FXMIX ${B} ${k} ${mx[0]} ${mx[1]}`);
      if (xo != null) out.push(`FXXO ${B} ${k} ${xo || 0} ${eq ? 1 : 0}`);
    });
    CC.groups = groups;
    out.push("FXS peak=0 ticks skipped=0");
    return out;
  }
  const local = v => CC.vids.get(+v);
  /* The chain as the copies hold it now, in the page's segments: for a line that changes it by itself (FXA, FXM), which the page
   * may send one behind the other without reading the chain between them (a preset file's import). */
  async function segsNow() {
    await read();
    const r = parseFxs(merged());
    return buildSegs(r.chain, r.mix || { P: [], Q: [] }, r.xo || { P: [], Q: [] }, r.xeq || { P: [], Q: [] });
  }

  /* --- laying a chain over the copies --- */
  const typeId = name => (S.types[name] ? S.types[name].id : -1);
  function newCopy() { return { amp: null, P: [], Q: [], pooled: 0 }; }
  const count = x => x.P.reduce((n, e) => n + e.size, 0) + x.Q.reduce((n, e) => n + e.size, 0);
  const inBank = (x, b) => x[b].reduce((n, e) => n + e.size, 0);
  const splits = (x, b) => x[b].filter(e => e.k === "grp").length;
  function fits(x, b, e) {
    return inBank(x, b) + e.size <= BANK && count(x) + e.size <= ALL && (e.k !== "grp" || splits(x, b) < SPLITS) && x.pooled + e.pooled <= POOLS;
  }
  /* The page's segments (k "fx", "grp", "amp"; the AMP blocks behind the first are "fx" of type amp) as entries, in order. */
  function entries(segs) {
    const out = [];
    const block = vid => { const v = local(vid); return v ? { vid, type: v.it.type, it: v.it } : null; };
    for (const s of segs) {
      if (s.k === "amp") { out.push({ k: "amp", vid: CC.amps[CC.A] ? AMP_VID(CC.A) : null, absent: !CC.amps[CC.A] }); continue; }
      if (s.k === "fx") {
        if (isAmpVid(s.id) || s.id === "new-amp") { out.push({ k: "amp", vid: s.id === "new-amp" ? null : s.id, fresh: s.id === "new-amp" }); continue; }
        const b = s.fresh ? { vid: null, type: s.fresh, it: null } : block(s.id);
        if (!b) continue;
        out.push({ k: "fx", size: 1, pooled: POOLED.has(typeId(b.type)) ? 1 : 0, items: [{ ...b, lane: 0 }] });
        continue;
      }
      /* A split must fit as a unit. Long parallel paths use the same nested copies as paths with an AMP. */
      const all = [...s.A, ...s.B];
      const large = all.length > BANK || all.filter(id => { const b = block(id); return b && POOLED.has(typeId(b.type)); }).length > POOLS;
      const branch = (ids, lane) => {
        if (!large && !ids.some(id => isAmpVid(id) || id === "new-amp")) return ids.map(id => ({ ...block(id), lane })).filter(x => x.type);
        const list = entries(ids.map(id => ({ k: "fx", id })));      /* played by copies of its own: one block stands for it */
        return list.length ? [{ vid: null, type: STAND.type, it: null, lane, stand: { list } }] : [];
      };
      const items = [...branch(s.A, 1), ...branch(s.B, 2)];
      if (items.length) out.push({ k: "grp", size: items.length, pooled: items.filter(x => POOLED.has(typeId(x.type))).length, items, mix: s.mix, xo: s.xo, eq: s.eq });
    }
    return out;
  }
  /* Where an entry is now: the copy of its block (of its first block, for a split) or of its AMP block; null for a new one. */
  function nowOf(e) {
    let c = null;
    if (e.k === "amp") c = e.vid != null && !e.fresh ? copyOf(e.vid) : null;
    else { const it = e.items.find(x => x.vid != null), v = it && local(it.vid); c = v ? v.c : null; }
    return c != null && CC.nested.has(c) ? null : c;      /* one that is in a branch's copies now is laid as a new one */
  }
  /* The entries over the copies, in order: each copy's first bank (before its AMP block), its AMP block, its second bank. What is
   * where it can stay stays there: an entry never goes back to an earlier copy to fill a place that was left, and one that is in
   * a later copy keeps it, unless something behind it in the chain is in an earlier copy still (then it comes to where the chain
   * is); only where a copy is full does an entry go on to the next one (the second bank of a copy without an AMP block, in
   * stereo, or the first bank of the copy whose AMP block comes after it). */
  function lay(list, fresh) {
    const copies = [newCopy()];
    const at = c => { while (copies.length <= c) copies.push(newCopy()); return copies[c]; };
    const now = fresh ? () => null : nowOf;
    const ampLater = fresh ? (c, from) => !at(c).amp && list.slice(from).some(e => e.k === "amp" && !e.absent)
      : (c, from) => list.slice(from).some(e => e.k === "amp" && !e.absent && now(e) === c);
    const ahead = (c, from) => list.slice(from).every(e => (e.k === "amp" && e.absent) || now(e) == null || now(e) >= c);
    let ci = 0, phase = ampLater(0, 0) ? "P" : "Q";
    list.forEach((e, i) => {
      if (e.k === "amp") {
        if (e.absent) { phase = "Q"; return; }
        if (fresh) {                                    /* a branch's AMP block: the copy it begins, or the next */
          if (at(ci).amp || at(ci).Q.length) ci++;
          at(ci).amp = e;
          phase = "Q";
          return;
        }
        const want = now(e);
        if (want != null && want > ci && ahead(want, i + 1)) ci = want;
        else if (!(want === ci && !at(ci).amp) && !(want == null && !at(ci).amp && !at(ci).Q.length && !ampLater(ci, i + 1))) ci++;
        at(ci).amp = e;
        phase = "Q";
        return;
      }
      const cur = now(e);
      if (cur != null && cur > ci && ahead(cur, i + 1)) { ci = cur; phase = ampLater(ci, i) ? "P" : "Q"; }
      if (fresh && phase === "Q" && !at(ci).amp && ampLater(ci, i)) phase = "P";
      while (!fits(at(ci), phase, e)) { ci++; phase = ampLater(ci, i) ? "P" : "Q"; }
      at(ci)[phase].push(e);
      at(ci).pooled += e.pooled;
    });
    return copies;
  }
  /* The series as lay makes it, then behind it the copies of each branch that holds an AMP block, in the order of the series'
   * copies and of their splits: each block that stands for a branch is told where its copies are. */
  function layAll(list) {
    const plan = lay(list), series = plan.length;
    for (let c = 0; c < series; c++) for (const b of PQ) for (const e of plan[c][b]) for (const it of e.items) {
      if (!it.stand) continue;
      const sub = lay(it.stand.list, true);
      it.stand.first = plan.length;
      it.stand.count = sub.length;
      for (const x of sub) { x.nestedBy = c; plan.push(x); }
    }
    return plan;
  }

  /* A copy's scenes: which are kept, and the one that plays (SNAPS). */
  async function scenesOf(c) {
    const l = (await ask(c, "SNAPS", "SNAPS", 2000)).find(x => x.startsWith("SNAPS")) || "", m = /^SNAPS ([01]+) (?:current|actual)=(-?\d+)/.exec(l);
    return m ? { list: [...m[1]].map((x, k) => (x === "1" ? k : -1)).filter(k => k >= 0), cur: +m[2] } : { list: [], cur: -1 };
  }
  /* A row of block ID of TYPE set in copy C: an IR block's IR by FXIR (the row is the slot plus one; 0, the cab IR), the rest by FXP. */
  async function setRow(c, type, id, k, v) {
    const q = S.types && S.types[type] && (S.types[type].params || []).find(x => x.name === "ir_slot");
    if (q && q.idx === k) return ask(c, `FXIR ${id} ${v > 0 ? v - 1 : -1}`, "FXIR", 3000);
    return ask(c, `FXP ${id} ${k} ${v}`, "FXP", 2000);
  }
  /* A copy's working state as it stands (its blocks' rows and on), by the copy's ids. */
  const workingOf = fx => { const w = new Map(); for (const b of PQ) for (const it of fx.chain[b]) w.set(it.id, { p: it.p.slice(), on: it.on }); return w; };
  const working = c => workingOf(CC.parts[c]);
  /* A copy put back as it was after its scenes were gone through: the scene that played, then whatever differs from WAS. */
  async function putBack(c, was, cur) {
    if (cur >= 0) await ask(c, `SNAP ${cur}`, "SNAP", 3000);
    const now = parse(await ask(c, "FXS", FXS_END, 3000));
    for (const b of PQ) for (const it of now.chain[b]) {
      const w = was.get(it.id);
      if (!w) continue;
      for (let k = 0; k < w.p.length; k++) if (w.p[k] !== it.p[k]) await setRow(c, it.type, it.id, k, w.p[k]);
      if (w.on !== it.on) await ask(c, `FXE ${it.id} ${w.on ? 1 : 0}`, "FXE", 2000);
    }
  }

  /* The rows of copy C's AMP block: its capture's slot, its EQ. */
  async function ampRows(c) {
    const list = await ask(c, "CLIST", doneBy("CLIST end", "CLIST fin"), 4000), m = list.map(l => /(?:end|fin) (?:current|actual)=(-?\d+)/.exec(l)).find(Boolean);
    const eq = (await ask(c, "AMPEQ", l => AEQ_PRE.some(x => l.startsWith(x)) || l.startsWith("ERR"), 2000)).find(l => AEQ_PRE.some(x => l.startsWith(x))) || "";
    return [m ? +m[1] : -1, ...EQ_WORDS.map(w => { const v = new RegExp(` ${w}=(-?\\d+)`).exec(eq); return v ? +v[1] : 0; })];
  }
  /* An AMP block's state, to be made again in another copy: on, its capture's slot, its EQ. */
  async function ampState(c) {
    const s = { on: CC.parts[c] && CC.parts[c].amp.on !== 0, slot: -1, eq: null };
    const list = await ask(c, "CLIST", doneBy("CLIST end", "CLIST fin"), 4000);
    const m = list.map(l => /(?:end|fin) (?:current|actual)=(-?\d+)/.exec(l)).find(Boolean);
    if (m) s.slot = +m[1];
    const eq = (await ask(c, "AMPEQ", l => AEQ_PRE.some(x => l.startsWith(x)) || l.startsWith("ERR"), 2000)).find(l => AEQ_PRE.some(x => l.startsWith(x)));
    if (eq) s.eq = eq;
    return s;
  }
  async function ampMake(c, s) {
    await ask(c, "AMPX 1", "AMPX", 3000);
    if (s && s.slot >= 0) await ask(c, `CLOAD ${s.slot}`, "CLOAD", 8000);
    if (s && s.eq) {
      const nums = [...s.eq.matchAll(/=(-?\d+)/g)].map(m => m[1]);
      if (nums.length >= 5) await ask(c, "AMPEQ " + nums.join(" "), l => AEQ_PRE.some(x => l.startsWith(x)) || l.startsWith("ERR"), 2000);
    }
    await ask(c, `AMP ${!s || s.on ? 1 : 0}`, "AMP ", 2000);
  }

  /* What the copies are to hold, made so: the copies that are needed, the AMP blocks where they are to be, the blocks that change
   * copy taken out (their values in each scene read first) and made again where they go (with their settings, then their scenes),
   * then each copy's order and splits as the page's own plan makes them. */
  async function apply(plan) {
    let err = "", made = null, madeAmp = -1;
    {                                                   /* what is added fits the time the copies share */
      let more = 0;
      for (const x of plan) {
        for (const b of PQ) for (const e of x[b]) for (const it of e.items) if (it.vid == null && !it.stand) more += (S.types[it.type] && S.types[it.type].cost) || 0;
        if (x.amp && x.amp.fresh) more += CC.ampTicks;
      }
      const [used, budget] = load();
      if (more && used + more > budget) return { made: null, madeAmp: -1, err: "ERR FXA not enough cpu: the Raspberry Pi's processor is full (" + Math.round(100 * used / budget) + "% in use)" };
    }
    if (plan.length > CC.n) await copiesAsk(Math.min(plan.length, CC.most));
    if (plan.length > CC.n) return { made: null, madeAmp: -1, err: "ERR FXA the Raspberry Pi has no room for more blocks (" + CC.n + " parts of the chain at most)" };
    const want = Array.from({ length: CC.n }, (_, c) => plan[c] || newCopy());
    /* AMP blocks: read where they are, then put where they go */
    const states = new Map();
    for (let c = 0; c < CC.n; c++) {
      const a = want[c].amp;
      if (a && !a.fresh && a.vid != null && copyOf(a.vid) !== c) states.set(a.vid, await ampState(copyOf(a.vid)));
    }
    for (let c = 0; c < CC.n; c++) {
      const a = want[c].amp;
      if (a && (a.fresh || a.vid == null || copyOf(a.vid) !== c)) await ampMake(c, a.fresh ? null : states.get(a.vid) || null);
      if (a && a.fresh) madeAmp = c;
      if (!a && CC.amps[c]) await ask(c, "AMPX 0", "AMPX", 3000);
    }
    /* the blocks that leave their copy, and their values in each scene, read before they go */
    const target = new Map(), fresh = [], moving = [], leaving = [], sceneVals = new Map();
    want.forEach((x, c) => { for (const b of PQ) for (const e of x[b]) for (const it of e.items) { if (it.stand) continue; if (it.vid == null) fresh.push({ c, b, it }); else target.set(it.vid, { c, b }); } });
    for (const [vid, v] of CC.vids) { const t = target.get(vid); if (!t || t.c !== v.c) { leaving.push(v); if (t) moving.push({ vid, from: v, to: t }); } }
    let cur = -1;
    for (const s of new Set(moving.map(m => m.from.c))) {
      const sc = await scenesOf(s);
      if (!sc.list.length) continue;
      const was = working(s);
      cur = sc.cur;
      for (const k of sc.list) {
        await ask(s, `SNAP ${k}`, "SNAP", 3000);
        const fx = parse(await ask(s, "FXS", FXS_END, 3000)), all = [...fx.chain.P, ...fx.chain.Q];
        for (const m of moving) if (m.from.c === s) {
          const it = all.find(x => x.id === m.from.id);
          if (it) { if (!sceneVals.has(m.vid)) sceneVals.set(m.vid, new Map()); sceneVals.get(m.vid).set(k, { p: it.p.slice(), on: it.on }); }
        }
      }
      await putBack(s, was, sc.cur);
    }
    for (const v of leaving) { const r = await ask(v.c, `FXR ${v.id}`, "FXR", 3000); if (/^ERR/.test(r[0] || "")) err = err || r[0]; }
    /* into the copies they go, with their settings */
    const newId = new Map();
    for (const m of [...moving, ...fresh.map(f => ({ vid: null, from: null, to: f, type: f.it.type }))]) {
      const type = m.from ? m.from.it.type : m.type, lines = await ask(m.to.c, `FXA ${m.to.b} 99 ${type}`, l => l.startsWith("FX cpu") || l.startsWith("ERR"), 4000);
      const got = lines.map(l => /^FXA id=(\d+)/.exec(l)).find(Boolean);
      if (!got) { err = err || lines.find(l => l.startsWith("ERR")) || "ERR FXA"; continue; }
      const id = +got[1];
      if (m.from) {
        newId.set(m.vid, { c: m.to.c, id });
        const it = m.from.it;
        for (let k = 0; k < it.p.length; k++) await setRow(m.to.c, it.type, id, k, it.p[k]);
        if (!it.on) await ask(m.to.c, `FXE ${id} 0`, "FXE", 2000);
      } else { made = VID(m.to.c, id); m.to.it.made = id; }
    }
    /* their scenes, in the copies they went to: each scene recalled there (a copy that has it not yet keeps what plays), the
     * blocks set to their values in it, and saved; then the copy as it was */
    if (sceneVals.size) {
      await read();
      for (const t of new Set(moving.filter(m => sceneVals.has(m.vid) && newId.has(m.vid)).map(m => m.to.c))) {
        const was = working(t), mine = moving.filter(m => m.to.c === t && sceneVals.has(m.vid) && newId.has(m.vid));
        const ks = [...new Set(mine.flatMap(m => [...sceneVals.get(m.vid).keys()]))].sort((a, b) => a - b);
        for (const k of ks) {                         /* every scene: the copy they went to may not have it yet */
          const need = mine.filter(m => sceneVals.get(m.vid).has(k));
          await ask(t, `SNAP ${k}`, "SNAP", 3000);
          for (const m of need) {
            const v = sceneVals.get(m.vid).get(k), id = newId.get(m.vid).id;
            for (let j = 0; j < v.p.length; j++) await setRow(t, m.from.it.type, id, j, v.p[j]);
            await ask(t, `FXE ${id} ${v.on ? 1 : 0}`, "FXE", 2000);
          }
          await ask(t, `SNAPSAVE ${k}`, "SNAPSAVE", 3000);
        }
        await putBack(t, was, cur);
      }
    }
    /* the blocks that stand for branches: one that stands in that copy's bank already is kept, else one is made; their rows (in
     * every scene too, so that no scene brings another chain back) say which copies play the branch; one not wanted goes */
    await read();
    for (let c = 0; c < CC.n; c++) {
      const need = [], have = CC.stands.filter(x => x.c === c), used = new Set(), set = [];
      for (const b of PQ) for (const e of want[c][b]) for (const it of e.items) if (it.stand) need.push({ b, it });
      for (const nd of need) {
        const st = nd.it.stand, rows = [STAND.low, st.first - c - 16, STAND.hz + st.count, STAND.low];
        const same = h => h.first === st.first && h.count === st.count;
        const h = have.find(x => !used.has(x.id) && x.bank === nd.b && same(x)) || have.find(x => !used.has(x.id) && x.bank === nd.b);
        let id;
        if (h) { used.add(h.id); id = h.id; } else {
          const r = await ask(c, `FXA ${nd.b} 99 ${STAND.type}`, l => l.startsWith("FX cpu") || l.startsWith("ERR"), 4000), got = r.map(l => /^FXA id=(\d+)/.exec(l)).find(Boolean);
          if (!got) { err = err || r.find(l => l.startsWith("ERR")) || "ERR FXA"; continue; }
          id = +got[1];
        }
        nd.it.made = id;
        if (!h || !same(h)) set.push({ id, rows });
      }
      for (const x of have) if (!used.has(x.id)) { const r = await ask(c, `FXR ${x.id}`, "FXR", 3000); if (/^ERR/.test(r[0] || "")) err = err || r[0]; }
      if (!set.length) continue;
      const rowsIn = async () => { for (const x of set) { for (let k = 0; k < 4; k++) await ask(c, `FXP ${x.id} ${k} ${x.rows[k]}`, "FXP", 2000); await ask(c, `FXE ${x.id} 1`, "FXE", 2000); } };
      await rowsIn();
      const sc = await scenesOf(c);
      if (sc.list.length) {
        const was = workingOf(parse(await ask(c, "FXS", FXS_END, 3000)));
        for (const k of sc.list) { await ask(c, `SNAP ${k}`, "SNAP", 3000); await rowsIn(); await ask(c, `SNAPSAVE ${k}`, "SNAPSAVE", 3000); }
        await putBack(c, was, sc.cur);
      }
    }
    /* each copy's order, splits and their mixes, as the page plans them */
    await read();
    for (let c = 0; c < CC.n; c++) {
      const x = want[c], now = flatCurrent(CC.parts[c].chain), tgt = { P: [], Q: [] };
      for (const b of PQ) for (const e of x[b]) for (const it of e.items) {
        const moved = it.vid != null ? newId.get(it.vid) : null;
        const id = it.vid == null ? (it.made != null ? it.made : null) : moved ? moved.id : local(it.vid) ? local(it.vid).id : null;
        if (id != null && (moved ? moved.c : it.vid == null ? c : local(it.vid).c) === c) tgt[b].push({ id, lane: it.lane });
      }
      for (const cmd of planCommands(now, tgt)) { const w = cmd.split(" ")[0], r = await ask(c, cmd, w + " ", 3000); if (/^ERR/.test(r[0] || "")) err = err || r[0]; }
      const ord = { P: 0, Q: 0 };
      for (const b of PQ) for (const e of x[b]) if (e.k === "grp") {
        const k = ord[b]++;
        if (e.mix) await ask(c, `FXMIX ${b} ${k} ${e.mix[0]} ${e.mix[1]}`, l => FXMIX_DONE(l), 2000);
        if (S.xoOk) await ask(c, `FXXO ${b} ${k} ${e.xo || 0} ${e.eq ? 1 : 0}`, l => FXXO_DONE(l), 2000);
      }
    }
    await read();
    if (CC.n > 1) await serviceLine("HRPI remap");      /* MIDI's blocks: each copy's share for the chain as it is now */
    return { err, made, madeAmp };
  }

  /* The page's segments as they stand, with one block more or one moved: for FXA and FXM, which the page sends by themselves too. */
  function withBlock(segs, bank, pos, seg) {
    const a = segs.findIndex(s => s.k === "amp");
    const before = a < 0 ? [] : segs.slice(0, a), after = a < 0 ? segs : segs.slice(a + 1), list = bank === "P" ? before : after;
    const at = Math.max(0, Math.min(list.length, pos >= 99 ? list.length : pos));
    list.splice(at, 0, seg);
    return a < 0 ? list : [...before, segs[a], ...after];
  }

  /* --- the page's lines, routed --- */
  const AMP_LINES = /^(?:AMP|AMPX|AMPEQ|CTRIM|CLOAD|MODEL|CALIB|LDBEGIN|LDB|LDEND|CSAVE|CLIST|SNAPCAP)(?: |$)/;
  /* to every copy: an IR sent or loaded is the cab IR of every copy, which an IR block needs to be added there */
  const EVERY = /^(?:PLOAD|PSAVE|PNEW|PDEL|PNAME|PCOLOR|SNAP|SNAPSAVE|SNAPDEL|SNAPNAME|GAIN|STW|BPM|SPILL|GLIDE|GEQ|LIM|HPF|SPUR|GTR|HRSET|GSAVE|MIDI|IRBEGIN|IRB|IREND|ILOAD)(?: |$)/;
  const BY_ID = /^(FXP|FXE|FXOS|FXIR|FXL|FXC|FXR) \{?(\d+)\}?( .*)?$/;
  let pageCmd = null;
  const routed = new Set();                             /* the page's lines answered here, not by pageCmd */
  const stopOf = until => (typeof until === "string" ? (l => l.startsWith(until) || l.startsWith("ERR")) : until || (() => true));
  const renamed = (c, lines) => lines.map(l => l.replace(/\bid=(\d+)/g, (_, id) => "id=" + VID(c, +id)));

  async function route(line, until, timeout) {
    const lines = await routeOf(line, until, timeout);
    if (lines !== passed) return lines;
    return pageCmd(line, until, timeout);
  }
  const passed = [];                                    /* what routeOf gives for a line that goes to the first copy as it is */
  const pass = line => { routed.delete(line); return passed; };
  async function routeOf(line, until, timeout) {
    routed.add(line);
    const stop = stopOf(until), w = line.split(" ")[0];
    if (line === "FXS") { if (!(await read())) return pass(line); return merged(); }
    if (line === "FXMIX" || line === "FXXO") { await read(); return [...merged().filter(l => l.startsWith(w + " ")), w + " end"]; }
    let m = BY_ID.exec(line);
    if (m) {
      const vid = +m[2], rest = m[3] || "";
      if (isAmpVid(vid)) {
        const c = copyOf(vid);
        if (m[1] === "FXR") { const r = await ask(c, "AMPX 0", "AMPX", 3000); if (CC.ampCopy === c) CC.ampCopy = -1; return r.length && !r[0].startsWith("ERR") ? [`FXR ok ${vid}`] : r; }
        if (m[1] === "FXE") { const r = await ask(c, `AMP${rest}`, "AMP ", 2000); return r.length && !r[0].startsWith("ERR") ? [`FXE ok ${vid}${rest}`] : r; }
        const x = /^ (\d) (-?\d+)$/.exec(rest), q = x && AMP_TYPE.params[+x[1]];
        if (m[1] === "FXP" && q) {
          const v = Math.max(q.min, Math.min(q.max, +x[2])), rows = (CC.rows[c] || [-1, 0, 0, 0, 0, 0, 0]).slice();
          let r;
          if (q.idx === 0) r = v >= 0 ? await ask(c, `CLOAD ${v}`, "CLOAD", 8000) : ["CLOAD ok"];
          else { rows[q.idx] = v; r = await ask(c, "AMPEQ " + rows.slice(1).join(" "), l => AEQ_PRE.some(y => l.startsWith(y)) || l.startsWith("ERR"), 2000); }
          if (/^ERR/.test(r[0] || "")) return [`ERR FXP ${r[0]}`];
          rows[q.idx] = v;
          CC.rows[c] = rows;
          return [`FXP ok ${v}`];
        }
        return [`ERR ${m[1]} the AMP block has no such row here`];
      }
      const v = local(vid);
      if (!v) return [`ERR ${m[1]} no such block`];
      const lines = await ask(v.c, `${m[1]} ${v.id}${rest}`, l => stop(l), timeout || 3000);
      return renamed(v.c, lines).map(l => l.replace(new RegExp(`^(${m[1]} ok )${v.id}\\b`), `$1${vid}`));
    }
    m = /^FXA ([PQ]) (\d+) (\S+)$/.exec(line);
    if (m) {
      const seg = m[3] === "amp" ? { k: "fx", id: "new-amp" } : { k: "fx", id: "new", fresh: m[3] };
      const r = await apply(layAll(entries(withBlock(await segsNow(), m[1], +m[2], seg))));
      if (r.err && r.made == null && m[3] !== "amp") return [r.err];
      const a = merged().find(l => l.startsWith("FXS cpu="));
      if (m[3] === "amp" && !(r.madeAmp >= 0)) return [r.err || "ERR FXA no room for the AMP block"];
      return m[3] === "amp" ? ["FXA id=" + AMP_VID(r.madeAmp) + " amp", a.replace("FXS ", "FX ")]
        : [`FXA id=${r.made} ${m[3]}`, a.replace("FXS ", "FX ")];
    }
    m = /^FXM (\d+) ([PQ]) (\d+)$/.exec(line);
    if (m) {
      const segs = await segsNow(), vid = +m[1], at = segs.findIndex(s => (s.k === "fx" && s.id === vid) || (s.k === "grp" && hrIds(s).includes(vid)));
      if (at < 0) return ["ERR FXM no such block"];
      const seg = segs[at].k === "fx" ? segs.splice(at, 1)[0] : (segs[at].A = segs[at].A.filter(x => x !== vid), segs[at].B = segs[at].B.filter(x => x !== vid), { k: "fx", id: vid });
      const r = await apply(layAll(entries(withBlock(normalize(segs), m[2], +m[3], seg))));
      return r.err ? [r.err] : [`FXM ok ${vid} ${m[2]} ${m[3]}`];
    }
    m = /^(FXMIX|FXXO) ([PQ]) (\d+)( .*)?$/.exec(line);
    if (m) {
      const g = (CC.groups[m[2]] || [])[+m[3]];
      if (!g) return [`ERR ${m[1]} no such split`];
      const lines = await ask(g.c, `${m[1]} ${g.b} ${g.g}${m[4] || ""}`, l => stop(l.replace(/^(FXMIX|FXXO) [PQ] \d+/, `$1 ${m[2]} ${m[3]}`)), timeout || 3000);
      return lines.map(l => l.replace(/^(FXMIX|FXXO) [PQ] \d+/, `$1 ${m[2]} ${m[3]}`));
    }
    /* The list of presets: on a Pi whose flash is new the application says that a preset is current that is not there, which
     * the page's checks take for a list they cannot trust (and refuse to save any preset): said as none current. */
    if (line === "PLIST") {
      const lines = await pageCmd(line, until, timeout), end = lines.findIndex(l => /^PLIST (?:end|fin) (?:current|actual)=\d+$/.test(l));
      if (end >= 0) {
        const cur = /=(\d+)$/.exec(lines[end])[1];
        if (!lines.some(l => l.startsWith(`PRE ${cur} `))) lines[end] = lines[end].replace(/=\d+$/, "=-1");
      }
      return lines;
    }
    /* MIDI's settings and map: the service keeps them as they are written and gives each copy its share of the chain's blocks
     * (hr_service.c, "MIDI of a line whose chain is copies"); read, they are the service's, with the first copy's own words */
    if (line === "MIDI" || /^MIDI =[0-9a-f]{60}$/.test(line)) {
      if (line !== "MIDI" && !/^HRPI cmidi /.test(await serviceLine("HRPI cmidi " + line.slice(5)))) return ["ERR MIDI the Raspberry Pi did not take it"];
      const own = /^HRPI cmidi ([0-9a-f]{60})/.exec(await serviceLine("HRPI cmidi")), lines = await pageCmd("MIDI", until, timeout);
      return own ? lines.map(l => l.replace(/^(MIDI [0-3] [01] )[0-9a-f]{60}/, `$1${own[1]}`)) : lines;
    }
    if (line === "MAP") {
      const own = /^HRPI cmap ([0-9a-f]{384})/.exec(await serviceLine("HRPI cmap"));
      if (!own) return pass(line);
      return [...own[1].match(/.{16}/g).map((x, k) => (/^0{16}$/.test(x) ? "" : `MAP ${k} ${x}`)).filter(Boolean), "MAP end"];
    }
    m = /^MAP (\d+) =([0-9a-f]{16})$/.exec(line);
    if (m) return /^HRPI cmap /.test(await serviceLine(`HRPI cmap ${m[1]} =${m[2]}`)) ? [`MAP ${m[1]} ${m[2]}`] : ["ERR MAP the Raspberry Pi did not take it"];
    if (AMP_LINES.test(line)) {
      if (CC.n === 1) return pass(line);
      return ask(ampAt(), line, l => stop(l), timeout || 8000);
    }
    if (EVERY.test(line) && CC.n > 1) {
      const all = await askAll(line, l => stop(l), (timeout || 3000) + 2000);
      if (w === "PLOAD")                                /* a copy that has no part in this preset plays nothing of it */
        for (let c = 1; c < CC.n; c++) if (!all[c].some(l => l.startsWith("PLOAD ok"))) { await ask(c, "PNEW", l => true, 3000); await ask(c, "AMPX 0", "AMPX", 3000); }
      if (w === "PNEW")                                 /* a new preset is the first copy's AMP block alone */
        for (let c = 1; c < CC.n; c++) await ask(c, "AMPX 0", "AMPX", 3000);
      return all[0];
    }
    if (w === "LVLSUB") {                               /* the live meter: the first copy's, its output the last copy's */
      CC.sub = line.split(" ")[1] || "0";
      CC.lastL = null;
      if (CC.n > 1) await ask(CC.n - 1, line, "LVLSUB", 800).catch(() => {});
      return pass(line);
    }
    if (w === "LVL" && CC.n > 1) {
      const all = await askAll(line, l => stop(l), timeout || 1500), first = all[0].find(l => l.startsWith("LVL")), last = all[CC.n - 1].find(l => l.startsWith("LVL"));
      if (!first || !last) return all[0];
      let used = 0;
      all.forEach((ls, c) => { const f = (ls.find(l => l.startsWith("LVL")) || "").match(/ fx=(\d+)\/\d+/); if (f) used += +f[1]; const p = CC.parts[c]; if (p && p.amp.present && p.amp.on !== 0) used += CC.ampTicks; });
      const budget = load()[1];
      const take = k => (last.match(new RegExp(` ${k}=(\\S+)`)) || [])[1];
      let out = first;
      for (const k of ["out", "co", "lim", "ovl", "und"]) { const v = take(k); if (v != null) out = out.replace(new RegExp(` ${k}=\\S+`), ` ${k}=${v}`); }
      out = out.replace(/ fx=\d+\/\d+/, ` fx=${used}/${budget}`);
      return [out];
    }
    return pass(line);
  }

  /* The page's commit of a chain, on a Pi: laid over the copies. */
  async function commit(segs, o = {}) {
    const gone = o.remove || [];
    txn++;
    let r = { err: "" };
    try {
      for (const id of gone) { const x = await route(`FXR ${id}`, "FXR"); if (/^ERR/.test(x[0] || "")) r.err = r.err || x[0]; }
      await read();
      if (!r.err) r = await apply(layAll(entries(segs.filter(s => !(s.k === "fx" && gone.includes(s.id))))));
      if (o.sel !== undefined) S.sel = o.sel;
      if (r.err) toast("Couldn't rearrange the chain: " + errText(r.err), "err");
      edMark("other");
      await loadChain();
    } catch (e) { toast("The Raspberry Pi is not connected.", "err"); render(true); return false; } finally { txn--; }
    return !r.err;
  }

  /* The AMP block that stands as a block: chosen, its panel is the AMP's, for its copy. */
  async function ampChosen(vid) {
    CC.ampCopy = copyOf(vid);
    S.sel = "amp";
    await loadChain({ quiet: true }).catch(() => {});
    if (typeof loadModel === "function") await loadModel().catch(() => {});
    if (S.aeqOk && typeof loadAmpEq === "function") await loadAmpEq().catch(() => {});
    $("editor").dataset.id = "";
    render(true);
  }
  /* The AMP blocks that stand as blocks drawn as the AMP block is, and which AMP block is chosen where the page marks the first. */
  function marks() {
    if (!onPi()) return;
    const other = S.sel === "amp" && CC.ampCopy >= 0 && CC.ampCopy !== CC.A;
    const main = document.querySelector("#chain .amp.seg");
    if (main && S.sel === "amp") main.classList.toggle("sel", !other);
    for (const d of document.querySelectorAll("#chain [data-id]")) {
      const v = +d.dataset.id;
      if (!isAmpVid(v)) continue;
      const c = copyOf(v), p = CC.parts[c], look = `AMP|${CC.models[c] || ""}|${p && p.amp.on === 0 ? 0 : 1}`;
      if (d.dataset.look !== look) {
        d.dataset.look = look;
        d.classList.add("amp", "amps");
        d.classList.toggle("off", !!p && p.amp.on === 0);
        d.innerHTML = `<span class="aled"></span><div class="lab"><b>AMP</b></div><div class="mdl" data-noi18n>${esc(CC.models[c] || "—")}</div><div class="asub">NAM CAPTURE</div>`;
      }
      d.classList.toggle("sel", other && c === CC.ampCopy);
    }
  }

  const begin = () => {
    if (typeof Pedal !== "object" || typeof parseFxs !== "function") return;
    /* the page's own checks of a change of the chain before it is sent are a pedal's: on a Pi the copies hold it */
    if (typeof HyperRigMiniFX === "object" && HyperRigMiniFX) {
      const first = HyperRigMiniFX;
      globalThis.HyperRigMiniFX = Object.freeze({ appendLocation: first.appendLocation,
        add: (...a) => (onPi() ? { allowed: true } : first.add(...a)), compound: (...a) => (onPi() ? { allowed: true } : first.compound(...a)) });
    }
    pageCmd = Pedal.cmd.bind(Pedal);
    Pedal.cmd = function (line, until, timeout) {
      if (!onPi() || typeof line !== "string") return pageCmd(line, until, timeout);
      return route(line, until, timeout).then(lines => {
        /* the page's list of lines follows the pedal by its answers: these, which it did not see go by, too */
        if (!routed.has(line)) return lines;
        routed.delete(line);
        try { HyperRigMini.observeReply(line, lines, false, Pedal.tr === SerialTransport ? "usb-cdc" : "ble-nus"); } catch (e) { /* it keeps what it had */ }
        return lines;
      });
    };
    const pageOnLine = Pedal.onLine;
    Pedal.onLine = function (ln) {
      if (/^@\d+ @L /.test(ln)) {                    /* the last copy's live meter: its output and limiter, for the first copy's */
        const m = /^@(\d+) @L (-?\d+) (-?\d+) \d+\/\d+ \d+\/\d+ (-?\d+) /.exec(ln);
        if (m && +m[1] === CC.n - 1) CC.lastL = { o: m[3], lr: m[4], t: Date.now() };
        return;
      }
      if (/^@L /.test(ln) && onPi() && CC.n > 1 && CC.lastL && Date.now() - CC.lastL.t < 1000) {
        const [used, budget] = load(), m = /^@L (-?\d+) -?\d+ \d+\/\d+ (\d+\/\d+) -?\d+ (.*)$/.exec(ln);
        if (m) ln = `@L ${m[1]} ${CC.lastL.o} ${used}/${budget} ${m[2]} ${CC.lastL.lr} ${m[3]}`;
      }
      if (/^@\d+ /.test(ln)) {
        const c = this.cur;
        if (c && c.raw) { S.misses = 0; c.lines.push(ln); if (c.until(ln)) { clearTimeout(c.t); this.cur = null; c.resolve(c.lines); } }
        return;
      }
      if (/^HRPI /.test(ln) && this.cur && this.cur.raw) { const c = this.cur; c.lines.push(ln); if (c.until(ln)) { clearTimeout(c.t); this.cur = null; c.resolve(c.lines); } return; }
      return pageOnLine.call(this, ln);
    };
    /* Preset files and backups: an AMP block that stands as a block keeps its capture by the capture's name and size, as an IR
     * block keeps its IR, and a file's chain is not cut to a pedal's limits on a Pi. */
    if (typeof PIO_MAX === "object" && PIO_MAX) {
      const own = { ...PIO_MAX };
      for (const k of ["perBank", "total", "groups"]) Object.defineProperty(PIO_MAX, k, { configurable: true, enumerable: true, get: () => (onPi() ? 999 : own[k]) });
    }
    const ampBlocks = (list, fn) => { for (const b of list || []) { if (b && b.split) { ampBlocks(b.split.a, fn); ampBlocks(b.split.b, fn); } else if (b && b.type === "amp") fn(b); } };
    if (typeof pioPresetOut === "function") {
      const first = pioPresetOut;
      pioPresetOut = function (st, types, o = {}) {   // eslint-disable-line no-global-assign
        const out = first.apply(this, arguments);
        if (!onPi() || !out || !out.sound) return out;
        const att = (o && o.att) || {}, needs = [];
        ampBlocks(out.sound.chain, b => {
          const r = b.params && b.params.capture >= 0 ? pioRef(st && st.caps, b.params.capture, att.cap) : null;
          if (r) { b.capture = r; needs.push(r); }
        });
        if (needs.length && out.compat && out.compat.needs) {
          const have = (out.compat.needs.captures || []).slice();
          for (const r of needs) if (!have.some(x => x && x.name === r.name && x.bytes === r.bytes)) have.push(r);
          out.compat.needs.captures = have;
        }
        return out;
      };
    }
    if (typeof pioPlan === "function") {
      const first = pioPlan;
      pioPlan = function (pre, ctx) {                   // eslint-disable-line no-global-assign
        if (onPi() && pre && pre.sound && Array.isArray(pre.sound.chain)) {
          pre = JSON.parse(JSON.stringify(pre));
          ampBlocks(pre.sound.chain, b => {
            if (!b.capture || typeof b.capture !== "object") return;
            const a = b.capture.attachment, m = typeof a === "string" && ctx && ctx.att && Object.prototype.hasOwnProperty.call(ctx.att, a) ? { slot: ctx.att[a] } : pioMatch(b.capture, ctx && ctx.caps);
            b.params = { ...(b.params || {}), capture: m ? m.slot : -1 };
          });
        }
        return first.apply(this, [pre, ...[...arguments].slice(1)]);
      };
    }
    if (typeof commitSegs === "function") { const first = commitSegs; commitSegs = function (segs, o) { return onPi() ? commit(segs, o) : first.apply(this, arguments); }; }
    if (typeof loadTypes === "function") {
      const first = loadTypes;
      loadTypes = async function () {
        await first.apply(this, arguments);
        if (onPi() && S.types && !S.types.amp) S.types.amp = AMP_TYPE;
      };
    }
    if (typeof render === "function") {
      const first = render;
      render = function () {
        if (onPi() && isAmpVid(S.sel)) { const v = S.sel; S.sel = "amp"; void ampChosen(v); }
        const r = first.apply(this, arguments);
        marks();
        return r;
      };
    }
    /* The block menus on a Pi: the AMP block has one entry, the page's own ("Capture (NAM/AM)"), never shut for being in the
     * chain already: with an AMP block there it adds another. The type that AMP blocks standing as blocks have in the editor is
     * not listed as a type of its own. */
    if (typeof addMenu === "function" && typeof typeList === "function") {
      let at = null;
      const firstMenu = addMenu;
      addMenu = function (ev, loc) { at = loc; return firstMenu.apply(this, arguments); };   // eslint-disable-line no-global-assign
      const firstList = typeList;
      typeList = function (m, onPick, o = {}) {           // eslint-disable-line no-global-assign
        if (!onPi() || !S.types || !S.types.amp) return firstList.apply(this, arguments);
        const amp = S.types.amp;
        let opts = o;
        if (o && o.amp && at && (at.t === "lane" || at.t === "newgrp")) {
          /* Place the AMP directly in the branch. Adding a serial AMP first would also turn on the hidden main AMP. */
          const loc = at;
          opts = { ...o, amp: { fn: () => mutate(segs => placeNode(segs, "new-amp", loc), { sel: null }), disabled: false, note: "", title: "" } };
        } else if (o && o.amp && S.ampPresent)
          opts = { ...o, amp: { fn: () => onPick("amp"), disabled: false, note: "", title: "" } };
        delete S.types.amp;
        try { return firstList.call(this, m, onPick, opts); } finally { S.types.amp = amp; }
      };
    }
    /* A preset that is not whole after its load (product-ui.js): the list of presets is the first copy's, whose stored blocks have
     * the EQ blocks that stand for branches, which the page does not see. */
    if (typeof hrLeftOutNow === "function") {
      const first = hrLeftOutNow;
      hrLeftOutNow = function () {                       // eslint-disable-line no-global-assign
        const left = first.apply(this, arguments);
        if (!onPi()) return left;
        for (const st of CC.stands) if (st.c === 0) { const k = left.indexOf(STAND.type); if (k >= 0) left.splice(k, 1); }
        return left;
      };
    }
    /* The page's own AMP block chosen again (a click, a key, its menu) after another one: its panel's lines go to its copy. */
    const mainAmp = e => {
      if (!onPi() || !(CC.ampCopy >= 0 && CC.ampCopy !== CC.A)) return;
      const t = e.target && e.target.closest ? e.target.closest("[data-id]") : null;
      if (!t || t.dataset.id !== "amp" || !t.closest("#chain")) return;
      CC.ampCopy = -1;
      void (async () => {
        if (typeof loadModel === "function") await loadModel().catch(() => {});
        if (S.aeqOk && typeof loadAmpEq === "function") await loadAmpEq().catch(() => {});
        render(true);
      })();
    };
    for (const k of ["pointerdown", "keydown", "contextmenu"]) document.addEventListener(k, mainAmp, true);
    if (typeof connUi === "function") { const first = connUi; connUi = function (on) { if (!on) { CC.ready = false; CC.ampCopy = -1; CC.n = 1; CC.sub = "0"; CC.lastL = null; } return first.apply(this, arguments); }; }
  };
  /* for product-ui.js: no limits of a pedal on a Pi */
  globalThis.hrPiCopies = () => onPi();
  /* what each copy holds, as last read: for a look and for the diagnostics */
  globalThis.hrPiChainParts = () => CC.parts.map((p, c) => ({ P: p.chain.P.map(x => x.type), amp: p.amp.present ? (p.amp.on === 0 ? "off" : CC.models[c] || "on") : null,
    Q: p.chain.Q.map(x => x.type), cpu: p.cpu })).concat([{ copies: CC.n, most: CC.most, ampCopy: CC.ampCopy, load: CC.parts.length ? load() : null }]);
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", begin); else begin();
  /* eslint-enable no-undef */
})();
