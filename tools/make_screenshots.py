"""The picture of the editor in README.md (docs/images/editor.png), made again for a release.

The desktop program (--program) runs outside the screens, as tools/check_desktop_editor.py runs it, with the simulated pedal of
tools/check_mini_dev_editor.py: three presets with names, scenes and a chain, the first one playing and its delay chosen. So the
picture is the program as people have it, with what only the program shows (Browse Patchstorage beside Try from files). Without
--program the editor of the bundle runs in a browser, which has none of the program's own parts. Offline; no device is opened, and
the program does not ask Patchstorage or TONE3000 anything. The picture is of the program and of a simulated pedal, not of a
pedal. The installer's picture (docs/images/installer.png) is the one that tools/check_desktop_installer.py takes of the pedal that
is ready for HyperRig (2-ready.png).

Usage, from the repository root:
    python -B tools/make_screenshots.py --bundle build/release-parts/editor --program build/program --output build/screenshots
--program is the folder of HyperRig.exe, or the one above it (the extracted Windows archive of a release). The picture is
OUTPUT/editor.png, 1416 by 861 pixels; it goes to docs/images/ by hand, after a look.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
import check_mini_dev_editor as check  # noqa: E402

SIZE = (1416, 861)                                                # the picture, as the README has had it

# The presets, as a player might have them: name, scenes, the chain before the amp (P) and after it (Q).
PRESETS = [
    ('Glass', ['Verse', 'Chorus', 'Solo', 'Ambient'], ['gate', 'comp'], ['ir', 'chorus', 'delay', 'plate']),
    ('Edge', ['Rhythm', 'Lead', 'Clean'], ['gate', 'ts9'], ['ir', 'delay', 'spring']),
    ('Twelve', ['Intro', 'Full'], ['comp'], ['ir', 'chorus', 'hybrid']),
]
QUIET = 'S.connected && !refreshing && !txn && !saveRun && !Pedal.busy'


def defaults(identity):
    """{type: its seven parameters at their defaults}, from the lines the simulated pedal answers FXT with."""
    out, cur = {}, None
    for line in check.answers(identity)['FXT']:
        m = re.match(r'^FXT (\d+) (\S+) cost=', line)
        if m:
            cur = out[m.group(2)] = [0] * 7
            continue
        m = re.match(r'^FXT\s+(\d+) (\S+) -?\d+\.\.-?\d+ \((-?\d+)\)$', line)
        if m and cur is not None and int(m.group(1)) < 7:
            cur[int(m.group(1))] = int(m.group(3))
    return out


def program_of(folder):
    """HyperRig.exe in the folder, or in its folder HyperRig."""
    folder = Path(folder).resolve()
    for exe in (folder / 'HyperRig.exe', folder / 'HyperRig' / 'HyperRig.exe'):
        if exe.is_file():
            return exe
    raise ValueError(f'no HyperRig.exe in {folder}')


def make(bundle, output, program=None):
    output = Path(output).resolve()
    check.require(output.is_relative_to(ROOT / 'build') and not output.exists(), 'use a fresh directory under build/')
    output.mkdir(parents=True)
    product = json.loads((Path(bundle) / 'editor/profile.json').read_bytes())['development'].get('product')
    identity = f"HRID 1 {product['version']} {product['build_id']} banks=3" if product else None
    if program:
        import check_desktop_editor as desktop
        desktop.Window.program = program_of(program)
        page = desktop.Window(bundle, output, identity)
        page.cdp.call('Emulation.setDeviceMetricsOverride', {'width': SIZE[0], 'height': SIZE[1], 'deviceScaleFactor': 1, 'mobile': False})
    else:
        page = check.Page(bundle, output, identity)
    cdp = page.cdp
    try:
        page.opened('!!document.getElementById("miniPortStatus")')
        if program:
            page.wait('!!document.getElementById("hrShare")', 'Browse Patchstorage, which the program shows')
            # The program's zoom at 100 %, as the editor is in a browser: at this size it would take a smaller one by itself.
            zoom = 'fetch("zoom", {cache: "no-store"}).then(r => r.json()).then(z => z.percent)'
            for _ in range(10):
                now = cdp.evaluate(zoom)
                if now == 100:
                    break
                cdp.click('.hrzoom button:last-child' if now < 100 else '.hrzoom button:first-child')
                page.wait(f'{zoom}.then(p => p !== {now})', 'the zoom of the program')
            check.require(cdp.evaluate(zoom) == 100, 'the program at 100 %')
        # The presets are put into the simulated pedal before the page connects, as a pedal that has them: the editor changes only what
        # the pedal reported, and reads all of it when it connects. Each block with the defaults the pedal lists for its type.
        cdp.evaluate('''(() => {
          const P = __pedal, defaults = %s, presets = %s, eight = a => [...a, ...Array(8).fill("")].slice(0, 8);
          presets.forEach(([name, scenes, pre, post], n) => {
            let id = 0; const block = type => ({id: id++, type, on: 1, p: defaults[type].slice()});
            Object.assign(P, {chain: {P: pre.map(block), Q: post.map(block)}, ampx: 1, amp: 1, bpm: 1200, scene: 0,
                              scenes: eight(scenes.map(() => "1")).map(x => x || "0").join(""), names: eight(scenes)});
            P.presets[n] = name; P.store[n] = P.keep();
          });
          P.load(0);
        })()''' % (json.dumps(defaults(identity)), json.dumps(PRESETS)))
        cdp.evaluate('document.querySelector(".ccall .tskip")?.click()')
        cdp.evaluate('void connect()')
        page.wait('S.connected && typeof lvlTimer !== "undefined" && !!lvlTimer', 'the connection', 60)
        page.wait(QUIET + ' && curPreset === 0', 'the first preset', 30)
        cdp.evaluate('document.querySelector(".ccall .tskip")?.click()')
        stored = len(PRESETS)
        cdp.evaluate('document.querySelectorAll(".toast, .toasts > *, #toasts > *").forEach(e => e.remove())')
        delay = cdp.evaluate('(() => { const e = [...document.querySelectorAll("[data-id]")].find(x => /delay/i.test(x.innerText || "")); '
                             'return e ? e.getAttribute("data-id") : null; })()')
        check.require(delay is not None, 'no delay block on the page')
        cdp.click(f'[data-id="{delay}"]')
        page.wait(QUIET, 'a quiet page')
        time.sleep(1.5)
        cdp.evaluate('document.querySelectorAll(".toast, .toasts > *, #toasts > *").forEach(e => e.remove())')
        shot = cdp.screenshot(output / 'editor.png')['path']
        errors = cdp.evaluate('__errors')
        check.require(not errors, f'page errors: {errors}')
        print(json.dumps({'kind': 'hyperrig-screenshots', 'editor': str(shot), 'presets': stored, 'device_io': False}, indent=1))
    finally:
        page.close()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--bundle', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--program', type=Path, help='the desktop program: the picture as people see it')
    args = parser.parse_args(argv)
    make(args.bundle, args.output, args.program)


if __name__ == '__main__':
    main()
