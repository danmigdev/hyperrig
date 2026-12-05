"""The Bluetooth parts of the TANK-MINI firmware with Bluetooth audio, built from the AC79 SDK's libraries.

The JieLi AC79 SDK (release/ac79-sdk.lock.json: V1.2.13 at a pinned commit, Apache License 2.0)
ships its Bluetooth controller and host as libraries of LLVM bitcode. This tool makes of them, and
of HyperRig's own C (firmware/mini_bt_audio), the one relocatable object that
tools/mini_bt_runtime.py takes:

1. the libraries, fetched by the lock and checked by SHA-256;
2. the A2DP media module with a getter that does not wait (firmware/mini_bt_audio/sdk/media_nowait.ll,
   added to the SDK's a2dp_media_codec member);
3. one LTO link of HyperRig's Bluetooth application (the BLE editor and MIDI service, stored pairings,
   the profile and controller options, the start-up sequence: firmware/mini_bt_audio and its sdk/
   folder) with the A2DP sink, AVDTP, L2CAP and SDP members of btstack, the buffer and crypto members
   it needs, and the two libraries btstack and btctrler, kept from the roots in sdk/roots.txt. The link
   leaves the application's own functions unresolved, as it must; its optimized bitcode is the output;
4. that bitcode as IR text, with the changes of firmware/mini_bt_audio/sdk/runtime.patch: the SDK's
   task, semaphore, timer, heap, interrupt and AES-lock calls go to the application's own services;
   the controller's task queue and fine counter; the AVDTP capture and receiver hooks; the Classic
   pairing window; the controller's radio table in the application's own RAM; the configuration
   constants of the product; and the SDK's log and print functions made empty in the module, so
   that their calls, their texts and the formatter behind them are left out (nothing reads the
   pedal's Bluetooth logs);
5. compiled for size, and linked (ld -r, without debugging information, which the compiler does not
   write the same way twice) with the small objects of firmware/mini_bt_audio/glue and the
   application's services in firmware/mini_bt_audio, three objects taken from SDK members
   (delay, the Wi-Fi/Bluetooth coexistence, the RF deep-sleep register save), and the toolchain's
   compiler runtime.

    python -B tools/mini_bt_sdk.py --output build/bt-sdk-NN [--archives DIR]

writes OUTPUT/bt-runtime-input.o. Offline apart from the download of the libraries; no device is opened.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'tools'), str(ROOT)]

LOCK = ROOT / 'release/ac79-sdk.lock.json'
AUDIO = 'firmware/mini_bt_audio'
SDK_DIR = f'{AUDIO}/sdk'
GLUE = f'{AUDIO}/glue'
T = 'tools/vendor/jieli-linux-toolchains-20260730.1/'
CLANG, LD = T + 'common/bin/clang', T + 'pi32v2/bin/ld'
TARGET = ['-target', 'pi32v2', '-mcpu=r3']
SIZE = [*TARGET, '-Oz', '-mllvm', '-pi32v2-large-program=true']
LTO_C = [*TARGET, '-std=c11', '-Oz', '-ffreestanding', '-fno-common', '-flto', '-mllvm', '-pi32v2-large-program=true',
         '-Wall', '-Wextra', '-Werror']
OWNED_LTO = [f'{AUDIO}/profile.c', f'{AUDIO}/controller_profile.c', f'{SDK_DIR}/startup-probe.c', f'{AUDIO}/ble_profile.c',
             f'{AUDIO}/ble_app.c', f'{AUDIO}/ble_app_boot.c', f'{AUDIO}/ble_app_config.c', f'{AUDIO}/ble_app_owner.c',
             f'{AUDIO}/ble_app_product.c', f'{AUDIO}/ble_app_product_lock.c', f'{AUDIO}/ble_app_table.c',
             f'{AUDIO}/ble_command_bridge.c', f'{AUDIO}/ble_persistence.c', f'{AUDIO}/controller_options.c',
             f'{SDK_DIR}/le-peripheral-policy.c', f'{SDK_DIR}/controller-trace-policy.c']
BTSTACK = ['a2dp', 'a2dp_sink', 'MEDIA', 'avdtp', 'l2cap', 'l2cap_signaling', 'sdp', 'sdp_util']
SUPPORT = {'system.a': ['circular_buf', 'lbuf'],
           'crypto_toolbox_Osize.a': ['endian', 'uECC_new', 'ecdh', 'bigint', 'Crypto_hash', 'hmac', 'sha256', 'rijndael', 'aes_cmac'],
           'lib_ccm_aes.a': ['aes', 'aes_tab', 'ccm_memory']}
OPTIMIZE = ['-pi32v2-large-program=true', '-pi32v2-tailcall-opt=true', '-pi32v2-enable-djnz-peephole-opt=true',
            '-pi32v2-use-free-low-reg=true', '-pi32v2-late-peephole=true', '-pi32v2-enable-rep-memop=true',
            '-pi32v2-indexed-ldst=true', '-tail-dup-placement=false']
STRICT = ['-std=c11', '-Wall', '-Wextra', '-Werror']
SERVICE = [*SIZE, '-ffreestanding', '-fno-builtin', '-ffunction-sections', '-fdata-sections', *STRICT]
# The application's services that the Bluetooth parts call, as each was built and checked.
SERVICES = {'resident_os': SERVICE, 'resident_timer': SERVICE, 'resident_os_extra': SERVICE,
            'resident_aes_lock': [*SIZE, '-ffreestanding', '-fno-builtin', *STRICT],
            'resident_ram_heap': SERVICE,
            'resident_irq': [*TARGET, '-Os', '-ffreestanding', '-ffunction-sections', '-fdata-sections', *STRICT]}
GLUE_C = {'sdk-required-log-tags': [], 'resident-p33-reset': [], 'sdk-clock-rf-defaults': [], 'sdk-power-hooks': [],
          'resident-timer-ops-all': [], 'resident-flash-id': [], 'resident-osc-type': [],
          'sdk-wlc-log-tag': [], 'classic-update-policy': ['-fno-common'], 'resident-power-registration': [],
          'sdk-default-osc-type': [], 'resident-classic-vm': [], 'resident-rf-startup': ['-I', AUDIO],
          'audio-avdtp-capture': ['-I', AUDIO], 'audio-avdtp-receiver': ['-ffunction-sections', '-fdata-sections',
          '-DHYPERRIG_MINI_PRODUCT_AUDIO', '-I', f'{AUDIO}/decoder', '-I', 'third_party/bluedroid-sbc/srce',
          '-I', 'third_party/bluedroid-sbc/include', '-I', AUDIO, '-I', '.', '-I', f'{AUDIO}/freestanding'],
          'classic-pairing-window': ['-I', AUDIO]}
ORDER = [*(f'service:{n}' for n in SERVICES), 'stack', 'sdk:delay', 'glue:sdk-required-log-tags', 'glue:resident-p33-reset', 'pools',
         'glue:sdk-clock-rf-defaults', 'glue:sdk-power-hooks', 'glue:resident-timer-ops-all', 'glue:resident-flash-id',
         'glue:resident-osc-type', 'sdk:wlc', 'glue:sdk-wlc-log-tag', 'glue:classic-update-policy',
         'glue:resident-power-registration', 'glue:sdk-default-osc-type', 'glue:resident-classic-vm', 'glue:resident-rf-startup',
         'sdk:rf-sleep', 'glue:audio-avdtp-capture', 'avdtp', 'glue:audio-avdtp-receiver', 'glue:classic-pairing-window']


def sha(data):
    return hashlib.sha256(data).hexdigest()


def rel(path):
    return Path(path).resolve().relative_to(ROOT).as_posix()


def require(ok, message):
    if not ok:
        raise SystemExit('bt sdk: ' + message)


# ---- the libraries

def fetch(directory=None):
    """{archive name: path}, each as the lock pins it; downloaded once into the lock's directory."""
    lock = json.loads(LOCK.read_bytes())
    folder = ROOT / (directory or lock['directory'])
    folder.mkdir(parents=True, exist_ok=True)
    out = {}
    for name, pin in lock['archives'].items():
        path = folder / name
        if not path.is_file() or sha(path.read_bytes()) != pin['sha256']:
            with urllib.request.urlopen(pin['url'], timeout=120) as response:
                data = response.read()
            require(len(data) == pin['bytes'] and sha(data) == pin['sha256'], f'{name} is not the pinned one')
            path.write_bytes(data)
        out[name] = path
    return out


def members(archive: Path) -> dict:
    """{member name: bytes} of a System V ar archive (GNU long names)."""
    data = archive.read_bytes()
    require(data[:8] == b'!<arch>\n', f'{archive.name} is not an archive')
    at, names, out = 8, b'', {}
    while at + 60 <= len(data):
        head = data[at:at + 60]
        size, name = int(head[48:58]), head[:16].rstrip()
        body = data[at + 60:at + 60 + size]
        if name == b'//':
            names = body
        elif name not in (b'/', b'/SYM64/'):
            if name.startswith(b'/') and name[1:].isdigit():
                start = int(name[1:])
                name = names[start:names.index(b'\n', start)]
            out[name.rstrip(b'/').decode()] = body
        at += 60 + size + (size & 1)
    return out


# ---- the IR patch

def apply_patch(text: str, patch: str) -> str:
    """text with a unified diff applied; every hunk must match exactly where it says."""
    lines = text.split('\n')
    out, at = [], 0
    hunks = re.split(r'^(?=@@ )', patch, flags=re.M)
    for hunk in hunks:
        if not hunk.startswith('@@ '):
            continue
        head, *body = hunk.split('\n')
        start = int(re.match(r'@@ -(\d+)', head).group(1)) - 1
        if head.startswith('@@ -0,0') or re.match(r'@@ -\d+,0 ', head):
            start += 1
        require(start >= at, 'hunks out of order')
        out += lines[at:start]
        at = start
        for row in body:
            if row == '' or row.startswith('\\'):
                continue
            kind, content = row[0], row[1:]
            if kind in ' -':
                require(lines[at] == content, f'the IR differs from the patch at line {at + 1}')
                at += 1
                if kind == ' ':
                    out.append(content)
            elif kind == '+':
                out.append(content)
    out += lines[at:]
    return '\n'.join(out)


# The SDK's log and print functions, as the linked IR declares them: each becomes an empty function of the module.
QUIET = ('puts', 'printf', 'putchar', 'put_buf', 'log_print', 'printf_buf')


def quiet(text: str) -> str:
    """The IR with each function of QUIET defined empty and internal, so that the compiler drops its calls."""
    for name in QUIET:
        pattern = re.compile(r'^declare (i32|void) @' + name + r'\(([^)]*)\) local_unnamed_addr #\d+$', re.M)
        found = pattern.findall(text)
        require(len(found) == 1, f'the IR does not declare {name} once')
        kind, params = found[0]
        body = 'ret i32 0' if kind == 'i32' else 'ret void'
        text = pattern.sub(lambda m: f'define internal {kind} @{name}({params}) {{\n  {body}\n}}', text)
    return text


MODULE = "; ModuleID = 'bluetooth-stack'"


def normalized(text: str) -> str:
    """The IR with its ModuleID comment, the only line that names the build's folder, fixed."""
    first, rest = text.split('\n', 1)
    require(first.startswith('; ModuleID = '), 'the IR has no ModuleID line')
    return MODULE + '\n' + rest


def make_patch(before: str, after: str) -> str:
    import difflib
    return ''.join(difflib.unified_diff(before.splitlines(keepends=True), after.splitlines(keepends=True),
                                        'selected.ll', 'compiled.ll', n=3))


# ---- the build

class Build:
    def __init__(self, toolchain, out: Path, archives: dict):
        self.tools, self.out, self.archives = toolchain, out, archives
        self.lib = {name: members(path) for name, path in archives.items()}

    def run(self, args, cwd=None, check=True):
        if check:
            self.tools.run(args, cwd)
            return
        import subprocess
        return subprocess.run([*self.tools.prefix, 'sh', '-c', 'cd . && ' + ' '.join(map(str, args))], cwd=ROOT,
                              capture_output=True, text=True, timeout=900)

    def member(self, archive, name, folder):
        path = self.out / folder / f'{name}.c.o.bc'
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(self.lib[archive][f'{name}.c.o'])
        return path

    def ir_text(self, bitcode: Path, output: Path, extra=()):
        self.run([CLANG, *TARGET, *extra, '-S', '-emit-llvm', rel(bitcode), '-o', rel(output)])
        return output.read_text(encoding='utf-8')

    def media(self):
        raw = self.member('btstack.a', 'a2dp_media_codec', 'media')
        text = self.ir_text(raw, self.out / 'media/a2dp_media_codec.raw.ll', ['-x', 'ir'])
        fragment = (ROOT / SDK_DIR / 'media_nowait.ll').read_text()
        require('@hr_audio_sdk_get_packet_nowait' not in text, 'the SDK module already has the getter')
        at = text.index('\nattributes #')
        derived = self.out / 'media/a2dp_media_codec.owner.ll'
        derived.write_text(text[:at] + '\n' + fragment + text[at:], encoding='utf-8')
        bitcode = self.out / 'media/a2dp_media_codec.owner.bc'
        self.run([CLANG, *TARGET, '-emit-llvm', '-c', '-x', 'ir', rel(derived), '-o', rel(bitcode)])
        return bitcode

    def lto(self):
        lto = self.out / 'lto'
        lto.mkdir()
        owned = []
        for source in OWNED_LTO:
            bitcode = lto / (Path(source).stem + '.bc')
            self.run([CLANG, *LTO_C, '-c', source, '-o', rel(bitcode)])
            owned.append(bitcode)
        media = self.media()
        stack = [self.member('btstack.a', n, 'btstack') if n != 'MEDIA' else media for n in BTSTACK]
        support = [self.member(archive, n, f'support-{Path(archive).stem}') for archive, names in SUPPORT.items() for n in names]
        roots = (ROOT / SDK_DIR / 'roots.txt').read_text().split()
        args = ['python3', '-I', T + 'pi32v2/bin/lto-wrapper', '-o', rel(lto / 'strict.elf'), '--plugin-opt=mcpu=r3',
                '--plugin-opt=-pi32v2-large-program=true', '--plugin-opt=save-temps',
                '--gc-sections', '-T', f'{SDK_DIR}/registries.ld',
                '-e', 'hr_bt_combined_startup_probe', *(f'--undefined={r}' for r in roots),
                *map(rel, owned + stack + support), '--start-group', rel(self.archives['btstack.a']),
                rel(self.archives['btctrler.a']), '--end-group']
        self.run(args, check=False)               # the application's own functions stay unresolved: the link fails, as it must
        optimized = lto / 'strict.elf.0.4.opt.bc'
        require(optimized.is_file(), 'the LTO link gave no optimized bitcode')
        return optimized

    def stack(self, optimized):
        selected = normalized(self.ir_text(optimized, self.out / 'selected.ll'))
        compiled = quiet(apply_patch(selected, (ROOT / SDK_DIR / 'runtime.patch').read_text(encoding='utf-8')))
        source = self.out / 'compiled.ll'
        source.write_text(compiled, encoding='utf-8', newline='\n')
        obj = self.out / 'stack.o'
        self.run([CLANG, *TARGET, '-Oz', '-c', rel(source), '-o', rel(obj), *(x for f in OPTIMIZE for x in ('-mllvm', f))])
        return obj, sha(selected.encode()), sha(compiled.encode())

    def small(self):
        objs = self.out / 'objects'
        objs.mkdir()
        made = {}
        for name, flags in SERVICES.items():
            made[f'service:{name}'] = obj = objs / f'{name}.o'
            self.run([CLANG, *flags, '-c', f'{AUDIO}/{name}.c', '-o', rel(obj)])
        for name, extra in GLUE_C.items():
            made[f'glue:{name}'] = obj = objs / f'{name}.o'
            self.run([CLANG, *SIZE, *extra, '-c', f'{GLUE}/{name}.c', '-o', rel(obj)])
        made['pools'] = obj = objs / 'acl-pools.o'
        self.run([CLANG, *TARGET, '-c', f'{GLUE}/acl-pools.s', '-o', rel(obj)])
        made['avdtp'] = obj = objs / 'audio_avdtp.o'
        self.run([CLANG, *SIZE, '-c', f'{AUDIO}/audio_avdtp.c', '-o', rel(obj)])
        made['sdk:delay'] = self.roots_only('cpu.a', 'delay', ['delay'])
        made['sdk:wlc'] = self.gc_roots('cpu.a', 'wlc', ['wlc_init', 'wlc_main'])
        made['sdk:rf-sleep'] = self.rf_sleep()
        return made

    def roots_only(self, archive, name, roots):
        """The member with every other function internal and no debugging information, compiled."""
        text = self.ir_text(self.member(archive, name, 'sdk-members'), self.out / f'sdk-members/{name}.ll', ['-x', 'ir'])
        text = re.sub(r'^define (?!internal)(.*?@([\w.$]+)\()',
                      lambda m: m.group(0) if m.group(2) in roots else 'define internal ' + m.group(1), text, flags=re.M)
        text = re.sub(r'^!llvm\.dbg\.cu = .*\n', '', text, flags=re.M)
        source = self.out / f'sdk-members/{name}-roots.ll'
        source.write_text(text, encoding='utf-8', newline='\n')
        obj = self.out / f'objects/{name}-roots.o'
        self.run([CLANG, *SIZE, '-ffunction-sections', '-c', rel(source), '-o', rel(obj)])
        return obj

    def gc_roots(self, archive, name, roots):
        """The member compiled with a section per function and datum, and only what the roots reach kept."""
        whole = self.out / f'objects/{name}-whole.o'
        self.run([CLANG, *SIZE, '-ffunction-sections', '-fdata-sections', '-c',
                  rel(self.member(archive, name, 'sdk-members')), '-o', rel(whole)])
        obj = self.out / f'objects/{name}-roots.o'
        self.run([LD, '-r', '--gc-sections', *(x for r in roots for x in ('-u', r)), '-o', rel(obj), rel(whole)])
        return obj

    def rf_sleep(self):
        """wf_deepsl_reg_pop and deepsl_corr_wr of the SDK's wf_deep_sleep, their register writes inline."""
        sdk = self.ir_text(self.member('wl_rf_common.a', 'wf_deep_sleep', 'sdk-members'),
                               self.out / 'sdk-members/wf_deep_sleep.ll', ['-x', 'ir'])
        parts = sdk.splitlines()[:7]
        parts += ['@wlan_nvram_var = internal global %struct.wlan_nvram zeroinitializer, align 4']
        for name in ('wf_deepsl_reg_pop', 'deepsl_corr_wr'):
            body = re.search(r'^define [^\n]*@' + name + r'\([^\n]*\n.*?^}', sdk, re.M | re.S)[0]
            body = re.sub(r'^.*@llvm.dbg.value.*\n', '', body, flags=re.M)
            body = re.sub(r'(?:, )?![a-z]+ !\d+| #\d+', '', body)
            require(set(map(int, re.findall(r'@sdio_mac_wreg\(i32 (\d+)', body))) <= {4484, 4488},
                    f'{name} writes other registers')
            parts.append(body)
        parts.append('\ndefine internal void @sdio_mac_wreg(i32 %addr, i32 %data) {\n  %offset = add i32 %addr, 196608\n'
                     '  %reg = inttoptr i32 %offset to i32*\n  store volatile i32 %data, i32* %reg, align 4\n  ret void\n}\n')
        source = self.out / 'sdk-members/rf-sleep-selected.ll'
        source.write_text('\n\n'.join(parts), encoding='utf-8', newline='\n')
        obj = self.out / 'objects/rf-sleep-selected.o'
        self.run([CLANG, *SIZE, '-c', rel(source), '-o', rel(obj)])
        return obj

    def link(self, made, stack):
        made = {**made, 'stack': stack}
        output = self.out / 'bt-runtime-input.o'
        self.run([LD, '-r', '--strip-debug', '-o', rel(output), *(rel(made[key]) for key in ORDER),
                  T + 'pi32v2/lib/r3/libcompiler-rt.a'])
        return output


def build(out: Path, archives: dict, toolchain=None) -> dict:
    from build_hyperrig_mini_image import Toolchain
    out.mkdir(parents=True, exist_ok=True)
    b = Build(toolchain or Toolchain('Ubuntu'), out, archives)
    optimized = b.lto()
    stack, selected_sha, compiled_sha = b.stack(optimized)
    output = b.link(b.small(), stack)
    return {'runtime_input': rel(output), 'runtime_input_sha256': sha(output.read_bytes()),
            'optimized_bitcode_sha256': sha(optimized.read_bytes()), 'selected_ir_sha256': selected_sha,
            'compiled_ir_sha256': compiled_sha}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--archives', help='where the libraries are kept (default: the lock\'s directory)')
    args = parser.parse_args(argv)
    out = (ROOT / args.output).resolve()
    if out.exists() or not out.is_relative_to(ROOT / 'build'):
        parser.error('use a fresh directory under build/')
    out.mkdir(parents=True)
    report = build(out, fetch(args.archives))
    (out / 'report.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
