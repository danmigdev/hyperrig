/* Android exports are acknowledged only after the document provider closes the file. */
(function (root) {
  "use strict";
  const MAX_BYTES = 4 * 1024 * 1024;
  let saving = false;
  const native = root.HyperRigNative || {};
  native.saveFile = async function (name, mimeType, text) {
    if (saving) throw new Error("Another file save is already open.");
    const cap = root.Capacitor;
    const plugin = cap && cap.Plugins && cap.Plugins.FileSave;
    if (!cap || typeof cap.isNativePlatform !== "function" || !cap.isNativePlatform() ||
        typeof cap.isPluginAvailable !== "function" || !cap.isPluginAvailable("FileSave") ||
        !plugin || typeof plugin.saveFile !== "function") {
      throw new Error("Android file saving is unavailable. No file was saved.");
    }
    if (typeof text !== "string" || text.length > MAX_BYTES) throw new Error("The export is too large.");
    saving = true;
    try {
      const bytes = new TextEncoder().encode(text);
      if (bytes.length > MAX_BYTES) throw new Error("The export is too large.");
      let binary = "";
      for (let at = 0; at < bytes.length; at += 8192) binary += String.fromCharCode(...bytes.subarray(at, at + 8192));
      const result = await plugin.saveFile({ name, mimeType, data: root.btoa(binary) });
      if (!result || (result.status !== "saved" && result.status !== "cancel")) {
        throw new Error("Android did not confirm the file was saved.");
      }
      return result.status;
    } finally { saving = false; }
  };
  root.HyperRigNative = native;
})(globalThis);
