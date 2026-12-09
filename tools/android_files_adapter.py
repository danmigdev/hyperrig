"""Android-only acknowledged exports and USB-only feature gates.

The checked source bundle stays unchanged; unexpected source shapes fail closed.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _once(source: str, old: str, new: str) -> str:
    if source.count(old) != 1:
        raise ValueError(f"unexpected Android file adapter source shape: {old[:90]!r}")
    return source.replace(old, new, 1)


_SAVE_OLD = '''async function pioSaveFile(name, text) {
  const nat = window.HyperRigNative;
  if (APP && nat && typeof nat.saveFile === "function") { pioNativeName = name; nat.saveFile(name, "application/json", text); return "native"; }
  if (APP && typeof File === "function" && navigator.canShare) {
    try { const f = new File([text], name, { type: "application/json" }); if (navigator.canShare({ files: [f] })) { await navigator.share({ files: [f] }); return "share"; } }
    catch (e) { if (e && e.name === "AbortError") return "cancel"; }
  }
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([text], { type: "application/json" })); a.download = name; a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 5000);
  return "file";
}'''
_SAVE_NEW = '''async function pioSaveFile(name, text) {
  const nat = window.HyperRigNative;
  if (!nat || typeof nat.saveFile !== "function") throw new Error("Android file saving is unavailable. No file was saved.");
  const status = await nat.saveFile(name, "application/json", text);
  if (status === "cancel") return "cancel";
  if (status !== "saved") throw new Error("Android did not confirm the file was saved.");
  return "file";
}'''
_EXPORT_OLD = '  const how = await pioSaveFile(file, JSON.stringify(doc, null, 2));'
_EXPORT_NEW = '''  let how;
  try { how = await pioSaveFile(file, JSON.stringify(doc, null, 2)); }
  catch (e) { toast("Couldn't save the file: " + errText(String(e && e.message || e)), "err"); return; }
  if (how === "cancel") { Log.act("preset_export_cancel", {}); return; }'''
_BACKUP_OLD = '  const file = pioFileName("HyperRig backup " + now.slice(0, 10)), how = await pioSaveFile(file, text);'
_BACKUP_NEW = '''  const file = pioFileName("HyperRig backup " + now.slice(0, 10));
  let how;
  try { how = await pioSaveFile(file, text); }
  catch (e) {
    Log.act("backup_failed", { err: String(e && e.message || e) });
    toast("No backup was saved: " + errText(String(e && e.message || e)), "err");
    return false;
  }
  if (how === "cancel") { Log.act("backup_cancel", {}); toast("Backup cancelled. No backup was saved.", "warn"); return false; }
  if (how !== "file") { toast("Android did not confirm the backup was saved.", "err"); return false; }'''
_USB_ONLY = '''/* Android does not expose the USB diagnostic transport required by Level volumes. */
(function () {
  "use strict";
  const why = "Level volumes requires the desktop editor over USB. It is not available in the Android Bluetooth editor.";
  const presets = document.getElementById("pList"), pop = document.getElementById("gainPop");
  const button = id => {
    const b = document.createElement("button");
    b.type = "button"; b.className = "btn mini"; b.id = id;
    b.textContent = "Level volumes (USB only)"; b.disabled = true; b.title = why;
    b.setAttribute("aria-describedby", "hrVolumeUsbNote");
    b.onclick = () => toast(why, "warn");
    return b;
  };
  if (presets) {
    const note = document.createElement("p");
    note.id = "hrVolumeUsbNote"; note.className = "spill"; note.textContent = why;
    presets.after(button("hrVolume"), note);
  }
  if (pop) pop.append(button("hrVolGain"));
})();
'''


def adapt(name: str, source: bytes) -> bytes:
    if name not in {"index.html", "product-backup.js", "product-loudness-ui.js"}:      # index.html: the editor's page
        return source
    text = source.decode("utf-8")
    if name == "index.html":
        text = _once(text, "<head>", '<head>\n<script src="files-mobile.js"></script>')
        text = _once(text, _SAVE_OLD, _SAVE_NEW)
        text = _once(text, _EXPORT_OLD, _EXPORT_NEW)
    elif name == "product-backup.js":
        # The existing pre-restore check already aborts when hrBackup returns false.
        guard = 'if (want.first && (!await hrBackup() || !await uiConfirm('
        if text.count(guard) != 1:
            raise ValueError("unexpected Android backup restore guard")
        text = _once(text, _BACKUP_OLD, _BACKUP_NEW)
    else:
        for anchor in ('  function open() {', '  presets.after(button("Level volumes',
                       '  if (pop) pop.append(button("Level volumes'):
            if text.count(anchor) != 1:
                raise ValueError("unexpected Android Level volumes interface")
        text = _USB_ONLY
    return text.encode("utf-8")


def extra_files() -> dict[str, bytes]:
    return {"files-mobile.js": (ROOT / "app/android/files-mobile.js").read_bytes()}
