package com.hyperrig.editor;

import android.app.Activity;
import android.content.Intent;
import android.net.Uri;
import android.util.Base64;
import androidx.activity.result.ActivityResult;
import com.getcapacitor.JSObject;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.ActivityCallback;
import com.getcapacitor.annotation.CapacitorPlugin;
import java.io.IOException;
import java.io.OutputStream;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.RejectedExecutionException;

@CapacitorPlugin(name = "FileSave")
public class FileSavePlugin extends Plugin {
    private static final int MAX_BYTES = 4 * 1024 * 1024;
    private static final int MAX_BASE64 = ((MAX_BYTES + 2) / 3) * 4;
    private final ExecutorService writer = Executors.newSingleThreadExecutor();
    private byte[] pendingData;
    private String pendingCallId;

    @PluginMethod
    public synchronized void saveFile(PluginCall call) {
        if (pendingCallId != null) {
            call.reject("Another file save is already open.");
            return;
        }
        String encoded = call.getString("data");
        String mime = call.getString("mimeType", "application/octet-stream");
        if (encoded == null || encoded.length() > MAX_BASE64 || encoded.length() % 4 != 0 ||
            !encoded.matches("[A-Za-z0-9+/]*={0,2}")) {
            call.reject("Invalid or oversized export data.");
            return;
        }
        byte[] data;
        try {
            data = Base64.decode(encoded, Base64.NO_WRAP);
        } catch (IllegalArgumentException error) {
            call.reject("Invalid export data.", error);
            return;
        }
        if (data.length > MAX_BYTES) {
            call.reject("The export is too large.");
            return;
        }
        if (!mime.matches("[A-Za-z0-9!#$&^_.+-]+/[A-Za-z0-9!#$&^_.+-]+")) {
            call.reject("Invalid export file type.");
            return;
        }
        String name = call.getString("name", "HyperRig export").replaceAll("[\\p{Cntrl}\\\\/:*?\"<>|]", "_");
        name = name.replaceAll("^[ .]+|[ .]+$", "");
        if (name.length() > 120) name = name.substring(0, 120);
        if (name.isEmpty()) name = "HyperRig export";
        Intent intent = new Intent(Intent.ACTION_CREATE_DOCUMENT);
        intent.addCategory(Intent.CATEGORY_OPENABLE);
        intent.setType(mime);
        intent.putExtra(Intent.EXTRA_TITLE, name);
        pendingData = data;
        // Capacitor persists pending activity calls: never put the payload in saved instance state.
        call.getData().remove("data");
        pendingCallId = call.getCallbackId();
        try {
            getActivity().runOnUiThread(() -> {
                try {
                    startActivityForResult(call, intent, "documentChosen");
                } catch (RuntimeException error) {
                    clearPending();
                    call.reject("Could not open the Android file picker.", error);
                }
            });
        } catch (RuntimeException error) {
            clearPending();
            call.reject("Could not open the Android file picker.", error);
        }
    }

    @ActivityCallback
    private void documentChosen(PluginCall call, ActivityResult result) {
        if (call == null) {
            clearPending();
            return;
        }
        if (result.getResultCode() == Activity.RESULT_CANCELED) {
            clearPending();
            resolveStatus(call, "cancel");
            return;
        }
        final byte[] data;
        synchronized (this) {
            data = pendingCallId != null && pendingCallId.equals(call.getCallbackId()) ? pendingData : null;
        }
        Intent intent = result.getData();
        Uri uri = intent == null ? null : intent.getData();
        if (result.getResultCode() != Activity.RESULT_OK || uri == null || data == null || !"content".equals(uri.getScheme())) {
            clearPending();
            call.reject("The file save was interrupted or no document was selected. Try again.");
            return;
        }
        // A slow document provider must not block the shared Bluetooth/plugin queue.
        try {
            writer.execute(() -> {
                try {
                    try (OutputStream stream = getContext().getContentResolver().openOutputStream(uri, "wt")) {
                        if (stream == null) throw new IOException("The document provider did not open the file.");
                        stream.write(data);
                        stream.flush();
                    }
                } catch (Exception error) {
                    clearPending();
                    call.reject("Could not save the file. The selected document may be incomplete.", error);
                    return;
                }
                clearPending();
                resolveStatus(call, "saved");
            });
        } catch (RejectedExecutionException error) {
            clearPending();
            call.reject("The file save was interrupted. Try again.", error);
        }
    }

    @Override
    protected void handleOnDestroy() {
        writer.shutdownNow();
        clearPending();
    }

    private synchronized void clearPending() {
        pendingData = null;
        pendingCallId = null;
    }

    private static void resolveStatus(PluginCall call, String status) {
        JSObject result = new JSObject();
        result.put("status", status);
        call.resolve(result);
    }
}
