"""Derive Android Patchstorage assets without changing the checked editor or desktop."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _once(source: str, old: str, new: str) -> str:
    if source.count(old) != 1:
        raise ValueError(f"unexpected Android Patchstorage source shape: {old[:90]!r}")
    return source.replace(old, new, 1)


_SAVE_OLD = 'await pioSaveFile(pioFileName(got.title), fileOf(r.items, got)); told.textContent = "Saved, with its creator and its licence inside.";'
_SAVE_NEW = '''try {
              const how = await pioSaveFile(pioFileName(got.title), fileOf(r.items, got));
              if (how === "cancel") told.textContent = "Save cancelled. No file was saved.";
              else if (how === "file") told.textContent = "Saved, with its creator and its licence inside.";
              else told.textContent = "Android did not confirm the file was saved.";
            } catch (e) { told.textContent = "No file was saved: " + String(e && e.message || e); }'''


def adapt(name: str, source: bytes) -> bytes:
    if name not in {"index.html", "product-share.js"}:      # index.html: the editor's page
        return source
    text = source.decode("utf-8")
    if name == "index.html":
        if "patchstorage-mobile.js" in text or "patchstorage-core.js" in text:
            raise ValueError("Android Patchstorage scripts are already installed")
        if text.count('src="product-share.js"') != 1:
            raise ValueError("unexpected Android Patchstorage interface inclusion")
        text = _once(text, "<head>", '<head>\n<script src="patchstorage-core.js"></script>\n<script src="patchstorage-mobile.js"></script>')
    else:
        text = _once(text, '  if (location.protocol !== "hyperrig:") return;',
                     '  if (!globalThis.hyperrigPatchstorageMobile) return;')
        text = _once(text, _SAVE_OLD, _SAVE_NEW)
    return text.encode("utf-8")


def _browser_core(source: str) -> bytes:
    # Keep one service implementation; only adapt Node's byte containers and export.
    source = _once(source, "Buffer.from(await response.arrayBuffer())", "new Uint8Array(await response.arrayBuffer())")
    source = _once(source, "Buffer.concat(parts)", "joinBytes(parts)")
    source = _once(source, "Buffer.from(part.value)", "new Uint8Array(part.value)")
    if source.count('raw.toString("utf8")') != 2:
        raise ValueError("unexpected Patchstorage UTF-8 reads")
    source = source.replace('raw.toString("utf8")', 'new TextDecoder().decode(raw)')
    source = _once(source,
                   "module.exports = { SERVICE, UPLOAD, LIMIT, PAGE, ShareError, isPlatform, text, shortOf, licenceOf, filesOf, connect };",
                   "globalThis.hyperrigPatchstorageCore = { SERVICE, UPLOAD, LIMIT, PAGE, ShareError, isPlatform, text, shortOf, licenceOf, filesOf, connect };")
    if "Buffer." in source or "module.exports" in source:
        raise ValueError("unexpected Node dependency in Patchstorage core")
    prefix = '''/* Derived from app/desktop/patchstorage.js; shared read-only service semantics. */
(() => {
"use strict";
function joinBytes(parts) {
  const out = new Uint8Array(parts.reduce((n, part) => n + part.length, 0));
  let at = 0;
  for (const part of parts) { out.set(part, at); at += part.length; }
  return out;
}
'''
    return (prefix + source + "\n})();\n").encode("utf-8")


def extra_files() -> dict[str, bytes]:
    return {
        "patchstorage-core.js": _browser_core((ROOT / "app/desktop/patchstorage.js").read_text(encoding="utf-8")),
        "patchstorage-mobile.js": (ROOT / "app/android/patchstorage-mobile.js").read_bytes(),
    }
