/* HyperRig for TANK-MINI, product builds: a knob's value typed. A click on the value under a knob makes it a field: a number in the unit the value is
 * written in (ms, s, Hz, kHz, dB, %, BPM), or one of its words (Off, On, a note value); Enter or leaving the field sets the nearest value the knob
 * has, Escape leaves it as it was. With Shift, the arrow keys and the wheel move a knob by its finest step. */
function hrValueNumber(text) {
  const t = String(text).replace(/−/g, "-").replace(/,/g, ".").trim(), m = /(-?\d+(?:\.\d+)?)/.exec(t);
  return m ? parseFloat(m[1]) * (/\d\s*k\s*hz/i.test(t) ? 1000 : 1) : null;
}

/* The value of a knob, min to max, whose words are the ones typed, or whose number is nearest; null for none. show writes a value as the knob does. */
function hrKnobNearest(text, min, max, show) {
  const word = String(text).trim().toLowerCase(), want = hrValueNumber(text), span = max - min, step = span > 200000 ? Math.ceil(span / 200000) : 1;
  let best = null, gap = Infinity;
  for (let r = min; r <= max; r += step) {
    const shown = String(show(r));
    if (want == null && shown.trim().toLowerCase() === word) return r;     // a word: Off, On, a note value
    const n = want == null ? null : hrValueNumber(shown);
    if (n == null) continue;
    const d = Math.abs(n - want);                      // values written alike (2.45 to 2.54 kHz as "2.5 kHz"): the one nearest to the number itself
    if (d < gap || d === gap && Math.abs(r - want) < Math.abs(best - want)) { gap = d; best = r; }
  }
  return best;
}

function hrKnobType(vt, set, min, max, unit) {
  if (vt.querySelector("input")) return;
  const was = vt.textContent, field = document.createElement("input");
  field.type = "text";
  field.className = "hrtyped";
  field.value = was;
  field.setAttribute("aria-label", "Type a value");
  vt.textContent = "";
  vt.appendChild(field);
  field.focus();
  field.select();
  let done = false;
  const end = keep => {
    if (done) return;
    done = true;
    const text = field.value;
    vt.textContent = was;
    if (!keep || text.trim() === was.trim()) return;
    const best = hrKnobNearest(text, min, max, r => fmtVal(r, unit));
    if (best == null) { toast(`"${text}" is not a value of this knob.`, "err"); return; }
    set(best);
  };
  field.onkeydown = e => {
    e.stopPropagation();
    if (e.key === "Enter") { e.preventDefault(); end(true); } else if (e.key === "Escape") { e.preventDefault(); end(false); }
  };
  field.onblur = () => end(true);
  field.onpointerdown = e => e.stopPropagation();
  field.onclick = e => e.stopPropagation();
}
