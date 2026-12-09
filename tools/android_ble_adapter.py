"""Strict, Android-only derivation of the checked web editor's BLE lifecycle."""
from pathlib import Path


_RUNTIME = Path(__file__).resolve().parents[1] / "app" / "android" / "ble-mobile.js"
_INSTALL = """
const hrAndroidBle = window.HyperRigAndroidBle.install(BleTransport, {
  bluetooth: capBle, platform: () => blePlatform(window.Capacitor),
  app: () => window.Capacitor && window.Capacitor.Plugins && window.Capacitor.Plugins.App,
  nus: NUS, bytes: hex2u8, bonded: devices => bleBondedPick(devices, null),
  scan: () => bleScanOpts("android", NUS.svc),
  pair: async (B, id) => { const r = await blePairRun(B, id, "android", t => setStatusNote(t), T); Log.ev("ble_pair", { r, plat: "android" }); },
  setTimeout, clearTimeout,
  ownsTransport: () => !DEMO && Pedal.tr === BleTransport,
  connected: () => S.connected,
  allowed: () => !DEMO && Pedal.tr === BleTransport && !S.connecting && !ctlReleased && !Tabs.busy,
  isRecovery: a => autoRe === a,
  clearRecovery: a => { if (autoRe === a) autoRe = null; },
  refresh: () => setLock(),
  exhausted: () => { waitEnd(); setLock(); toast("Couldn't reconnect over Bluetooth. Keep the pedal near and tap Connect.", "err"); },
  connect: (device, options) => connect(device, options),
  canProbe: () => S.connected && !S.connecting && !Pedal.busy,
  probe: async () => { const lines = await Pedal.cmd("PING", "PONG", 2000); if (!lines.some(line => line.startsWith("PONG"))) throw new Error("no PONG"); }
});
"""


def _once(source: str, old: str, new: str) -> str:
    if source.count(old) != 1:
        raise ValueError(f"Unexpected Android BLE source shape: {old[:90]!r}")
    return source.replace(old, new, 1)


def adapt(name: str, source: bytes) -> bytes:
    """Adapt relative web names; never touch the immutable source bundle in place."""
    if name not in {"index.html", "product-ui.js"}:      # index.html: the editor's page
        return source
    try:
        text = source.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError(f"Unexpected Android BLE encoding: {name}") from exc
    if "hrAndroidBle" in text or 'src="ble-mobile.js"' in text:
        raise ValueError(f"Android BLE source is already adapted: {name}")
    if name == "product-ui.js":
        text = _once(text, "function hrAirBack(a) {", "function hrAirBack(a) {\n  if (hrAndroidBle && hrAndroidBle.recover(a)) return;")
        # Fail closed if the native exclusion moves or changes underneath the shim.
        guard = 'if (!a || DEMO || APP || capBle() || Pedal.tr !== BleTransport || !dev) return;'
        if text.count(guard) != 1:
            raise ValueError("Unexpected Android BLE recovery guard")
    else:
        for anchor in ('const BleTransport = {', 'async function connect(known, opt = {}) {',
                       'const capBle = () => APP && window.Capacitor.Plugins',
                       'if (typeof hrAirBack === "function") hrAirBack(autoRe);'):
            if text.count(anchor) != 1:
                raise ValueError(f"Unexpected Android BLE source shape: {anchor}")
        text = _once(text, '<script src="nam2chip.js"></script>',
                     '<script src="ble-mobile.js"></script>\n<script src="nam2chip.js"></script>')
        text = _once(text, 'const pickTransport = () =>', _INSTALL + '\nconst pickTransport = () =>')
        text = _once(text, 'const otherTransport = () =>', 'const otherTransport = () => APP ? null :')
        text = _once(text, '  let pong = "";', '  let pong = "", hrBleSession = null;')
        text = _once(text, '    await Pedal.connect(kn ? known : undefined, { auto: !!opt.auto });',
                     '    await Pedal.connect(kn ? known : undefined, { auto: !!opt.auto });\n'
                     '    if (hrAndroidBle && Pedal.tr === BleTransport) { hrBleSession = hrAndroidBle.snapshot(); hrAndroidBle.check(hrBleSession); }')
        text = _once(text, '  if (!pong) { Log.ev("connect_fail", { stage: "ping" });',
                     '  if (hrBleSession) hrAndroidBle.check(hrBleSession);\n  if (!pong) { Log.ev("connect_fail", { stage: "ping" });')
        text = _once(text, '  S.connected = true; S.connAt = Date.now(); autoRe = null;',
                     '  if (hrBleSession) hrAndroidBle.check(hrBleSession);\n  S.connected = true; S.connAt = Date.now(); autoRe = null;')
        for suffix in ('return new Error("no PONG");', 'return new Error(miniIdentity.reason);'):
            old = 'await Pedal.disconnect(); ' + suffix
            new = 'await (hrAndroidBle && Pedal.tr === BleTransport ? hrAndroidBle.failedClose() : Pedal.disconnect()); ' + suffix
            text = _once(text, old, new)
    return text.encode("utf-8")


def extra_files() -> dict[str, bytes]:
    return {"ble-mobile.js": _RUNTIME.read_bytes()}
