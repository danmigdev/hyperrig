/* One input editor and calibration for every instrument. A device adapter
 * supplies the pre-filter peaks and trim, independently of the preset or amp. */
(() => {
  "use strict";
  const MIN = -30, MAX = 12, TARGET = -12, FULL = 8388608;
  const dB = v => (v > 0 ? "+" : "") + v + " dB";
  const dbfs = peak => 20 * Math.log10(peak / FULL);

  function suggestion(peak) {
    if (peak >= FULL - 1) return { text: "The input clipped. Lower the interface gain and measure again." };
    if (!Number.isFinite(peak) || peak <= 0 || dbfs(peak) < -60) return { text: "Signal too low. Check the input and measure again." };
    const wanted = Math.round(TARGET - dbfs(peak));
    const value = Math.max(MIN, Math.min(MAX, wanted));
    return { value, text: "Peak " + dbfs(peak).toFixed(1) + " dBFS. " +
      (value === wanted ? "Target " + TARGET + " dBFS." : "Trim limit reached.") };
  }
  if (typeof module !== "undefined" && module.exports) { module.exports = { suggestion }; return; }

  globalThis.hrInputJack = () => {
    const jack = document.querySelector("#chain .jack, #chain .vjack");
    if (!jack) return;
    jack.classList.add("hr-input");
    jack.classList.toggle("sel", S.sel === "input");
    jack.dataset.id = "input";
    jack.tabIndex = 0;
    jack.setAttribute("role", "button");
    jack.setAttribute("aria-label", "Input settings");
    jack.setAttribute("aria-pressed", String(S.sel === "input"));
    jack.title = "Input settings";
    jack.innerHTML = "<div></div><b>Input</b>";
    jack.onclick = e => {
      e.stopPropagation();
      S.sel = "input";
      render(true);
      keepVisible();
      document.querySelector("#chain .hr-input")?.focus({ preventScroll: true });
    };
    jack.onkeydown = e => {
      if (e.key === "Enter" || e.key === " ") { e.preventDefault(); e.stopPropagation(); jack.click(); }
    };
    scheduleLayout();
  };

  // Use the firmware's controls and save path. A gate belongs to the active
  // profile, so opening the input never creates or activates a profile.
  function filters(panel) {
    const high = panel.querySelector("#inHigh"), low = panel.querySelector("#inLow"), gate = panel.querySelector("#inGate");
    const save = panel.querySelector("#inSave"), profile = panel.querySelector("#inProfile");
    high.innerHTML = $("hpf").innerHTML;
    for (const hz of HR_LPF_STEPS) low.add(new Option(hrLpfText(hz), hz));
    for (const db of HR_GTR_GATES) gate.add(new Option(db ? dB(db) : "Off", db));
    let changing = false;
    function show() {
      const state = HR_GTR.is, p = state?.profiles[state.active];
      high.disabled = changing || S.hpf == null;
      low.disabled = changing || !HR_SET.is || HR_SET.busy;
      gate.disabled = changing || !p || HR_GTR.busy;
      profile.disabled = changing || !state;
      save.disabled = changing || !gdDirty || HR_SET.busy || HR_GTR.busy;
      if (!changing) {
        high.value = String(S.hpf ?? 0);
        low.value = String(HR_SET.is?.lpf ?? 0);
        gate.value = String(p?.gate ?? 0);
      }
      const title = p ? (p.name || "Profile " + (state.active + 1)) + " · " + dB(p.offset) : "Choose profile";
      if (profile.textContent !== title) profile.textContent = title;
      gate.title = p ? "Quiets pickup noise when you stop playing. Lower the threshold if notes fade too soon." :
        "Choose a guitar profile to set its noise gate.";
    }
    async function apply(action) {
      changing = true; show();
      try { await action(); }
      catch (e) { toast("Couldn't update the input settings.", "err"); }
      finally { changing = false; show(); }
    }
    high.onchange = () => apply(() => { $("hpf").value = high.value; return $("hpf").onchange(); });
    low.onchange = () => apply(() => hrLpfTurn(+low.value));
    gate.onchange = () => apply(() => {
      const state = HR_GTR.is;
      if (!state || state.active < 0 || HR_GTR.busy) return;
      return hrGtrSet({ ...state, profiles: state.profiles.map((p, i) => i === state.active ? { ...p, gate: +gate.value } : p) });
    });
    profile.onclick = () => $("hrGtrBtn").click();
    save.onclick = () => apply(gdSave);
    show();
    return show;
  }

  function meter(panel, key) {
    const bar = panel.querySelector("#" + key), value = bar.nextElementSibling;
    let hold = 0;
    return peak => {
      const db = dbfs(peak);
      if (peak >= FULL - 1) hold = Date.now() + 1200;
      const clip = Date.now() < hold;
      const width = Math.max(0, Math.min(1, (db + 60) / 60));
      bar.firstElementChild.style.transform = "scaleX(" + width + ")";
      value.textContent = clip ? "CLIP" : peak ? db.toFixed(1) : "–";
      value.classList.toggle("clipped", clip);
    };
  }

  function inputDevice(pi) {
    if (pi) return {
      supported: () => hrPiInputTrim(),
      refresh: () => hrPiSoundRead(),
      missing: "Update HyperRig on your Pi to enable input trim. Click the top meters for preset gain.",
      description: "Trim applies before the filters and is saved automatically for this input.",
      saved: "Trim saved for every preset on this input.",
      async trim(db) {
        const answer = await hrPiService("HRPI inputtrim" + (db == null ? "" : " " + db));
        const match = /^HRPI inputtrim (-?\d+)$/.exec(answer);
        return match ? +match[1] : null;
      },
      async peaks() {
        return /^HRPI inputpeak (\d+) (\d+)$/.exec(await hrPiService("HRPI inputpeak"));
      },
    };
    return {
      supported: () => HR_SET.is?.trim != null,
      missing: "Update the pedal and editor together to enable input trim. Guitar profiles are still available.",
      description: "Trim applies before the filters in every preset. Save global settings to keep it on the pedal.",
      saved: "Trim applied.",
      current: () => HR_SET.is?.trim,
      async trim(db) {
        if (db != null && !await hrInputTrimTurn(db)) return null;
        return HR_SET.is?.trim;
      },
      async peaks() {
        const lines = await hrPollCommand("HRSET peak", l => /^HRSET |^ERR/.test(l), 1500);
        return lines && /^HRSET peak=(\d+),(\d+)$/.exec(lines[0]);
      },
    };
  }

  function input(panel, connected, device) {
    const measure = panel.querySelector("#inMeasure"), use = panel.querySelector("#inApply");
    const say = panel.querySelector("#inSay"), info = panel.querySelector("#inInfo");
    const before = meter(panel, "inBefore"), after = meter(panel, "inAfter");
    let confirmed = null, pending = null, writing = false, measuring = null, proposed = null;
    let reset = true, last = 0, failed = false, capability, retryAt = 0;
    const ready = () => {
      measure.disabled = confirmed == null || writing || failed;
      use.hidden = proposed == null || proposed === confirmed;
      if (!use.hidden) use.textContent = "Apply " + dB(proposed);
    };
    const cancel = text => {
      measuring = null; proposed = null;
      measure.textContent = "Calibrate";
      say.textContent = text;
      ready();
    };
    const trim = knob(panel.querySelector("#inDial"), { min: MIN, max: MAX, val: 0, def: 0, unit: "dB",
      label: "Input trim", rate: 120, onChange: save });
    trim.el.inert = true;
    function accept(value) {
      if (!Number.isInteger(value) || value < MIN || value > MAX) throw new Error("Invalid trim");
      confirmed = value;
      trim.el.inert = false;
    }
    // Keep at most one write in flight per line. A late reply cannot change a
    // newly connected instrument or move the knob back while it is being dragged.
    async function save(db) {
      if (!connected() || confirmed == null) return;
      pending = db;
      if (writing) return;
      writing = true;
      reset = true;
      cancel("Setting trim…");
      try {
        while (pending != null && connected()) {
          const next = pending;
          pending = null;
          const value = await device.trim(next);
          if (!connected()) return;
          accept(value);
          if (confirmed !== next) throw new Error("Trim refused");
        }
        cancel(device.saved);
      } catch (e) {
        pending = null;
        confirmed = null; trim.el.inert = true;
        cancel("Couldn't confirm trim. Checking the input…");
      } finally { writing = false; ready(); }
    }
    measure.onclick = () => {
      if (measuring) { cancel("Measurement cancelled."); return; }
      cancel("Play or sing at your loudest for 5 seconds.");
      measuring = { start: 0, peak: 0 };
      reset = true;
      measure.textContent = "Cancel";
    };
    use.onclick = () => {
      if (proposed == null) return;
      trim.show(proposed);
      void save(proposed);
    };
    return async () => {
      const supported = device.supported();
      if (supported === undefined) {
        if (performance.now() > retryAt) { retryAt = performance.now() + 5000; await device.refresh?.(); }
        return;
      }
      if (supported !== capability) {
        capability = supported;
        panel.querySelector(".in-level").hidden = !supported;
        info.textContent = supported ? device.description : device.missing;
      }
      if (!supported) return;
      if (globalThis.hrTwinShown?.() === false || document.hidden) {
        reset = true;
        if (measuring) cancel("Measurement cancelled.");
        return;
      }
      if (writing || HR_SET.busy || gdRestoring || typeof pioBusy !== "undefined" && pioBusy) return;
      try {
        if (confirmed == null || (device.current && device.current() !== confirmed)) {
          const value = await device.trim();
          if (!connected() || writing) return;
          accept(value);
          trim.show(confirmed);
          cancel("Calibrate for a peak of " + TARGET + " dBFS.");
        }
        if (!connected()) return;
        const m = await device.peaks();
        if (!m || +m[1] > FULL || +m[2] > FULL) throw new Error("Invalid peak");
        if (!connected()) return;
        const now = performance.now();
        if (failed) cancel("Calibrate for a peak of " + TARGET + " dBFS.");
        failed = false;
        ready();
        if (reset || now - last > 1500) {
          if (measuring) { measuring.start = now; measuring.peak = 0; }
          reset = false; last = now;
          return;
        }
        last = now;
        before(+m[1]); after(+m[2]);
        if (!measuring) return;
        measuring.peak = Math.max(measuring.peak, +m[1]);
        const left = Math.ceil((5000 - now + measuring.start) / 1000);
        if (left > 0) { measure.textContent = "Cancel (" + left + " s)"; return; }
        const result = suggestion(measuring.peak);
        cancel(result.text + (result.value === confirmed ? " Trim is already set." : ""));
        proposed = result.value;
        ready();
      } catch (e) {
        failed = true; reset = true;
        cancel("No input reading. Retrying…");
      }
    };
  }

  globalThis.hrInputDevice = () => inputDevice(globalThis.hrPiPlace?.());
  globalThis.hrInputEditor = ed => {
    const place = globalThis.hrPiPlace?.(), generation = Pedal.gen;
    if (ed.dataset.id === "input" && ed.querySelector("#hrInput")?.generation === generation) return;
    ed.dataset.id = "input";
    ed.innerHTML = SHEETBAR + '<div id="hrInput">' +
      '<div class="in-title"><h3>Input</h3><span id="inInfo">Reading input settings…</span></div>' +
      '<div class="in-controls"><div class="in-level"><div id="inDial"></div><div class="in-readings">' +
      '<div class="in-scale">dBFS<span><i>−60</i><i>−36</i><i>−12</i><i>0</i></span></div>' +
      '<div class="in-meter">Raw<span id="inBefore"><i></i></span><b>–</b></div>' +
      '<div class="in-meter">Trimmed<span id="inAfter"><i></i></span><b>–</b></div>' +
      '<div class="in-actions"><button type="button" class="btn mini" id="inMeasure" disabled>Calibrate</button>' +
      '<button type="button" class="btn primary mini" id="inApply" hidden></button><span id="inSay" role="status">Reading input…</span></div></div></div>' +
      '<div class="in-filters"><label>High-pass<select id="inHigh"></select></label><label>Low-pass<select id="inLow"></select></label>' +
      '<label>Profile gate<select id="inGate"></select></label><div class="in-actions"><button type="button" class="btn mini" id="inProfile"></button>' +
      '<button type="button" class="btn mini" id="inSave">Save global settings</button></div></div></div></div>';
    const panel = ed.querySelector("#hrInput");
    panel.generation = generation;
    const connected = () => S.connected && Pedal.gen === generation && globalThis.hrPiPlace?.() === place;
    const update = filters(panel), read = input(panel, connected, hrInputDevice());
    async function tick() {
      if (!connected() || !panel.isConnected) return;
      update();
      await read();
      if (panel.isConnected) setTimeout(tick, 160);
    }
    void tick();
  };
})();
