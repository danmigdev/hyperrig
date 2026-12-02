package com.hyperrig.editor;

import android.util.Base64;
import com.getcapacitor.JSObject;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.Iterator;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.RejectedExecutionException;
import java.util.concurrent.Semaphore;
import javax.net.ssl.HttpsURLConnection;

/** Bounded service responses without automatic redirects, cookies or request logging. */
@CapacitorPlugin(name = "ServiceHttp")
public class ServiceHttpPlugin extends Plugin {
    private final ExecutorService workers = Executors.newFixedThreadPool(2);
    private final Semaphore slots = new Semaphore(2);
    private final Set<HttpsURLConnection> connections = ConcurrentHashMap.newKeySet();

    @PluginMethod
    public void request(PluginCall call) {
        final URL url;
        final int limit = call.getInt("maxBytes", 2 * 1024 * 1024);
        final String method = call.getString("method", "GET");
        final String responseType = call.getString("responseType", "json");
        final String data = call.getString("data", "");
        final JSObject headers = call.getObject("headers", new JSObject());
        try {
            url = ServiceResponseReader.httpsUrl(call.getString("url", ""));
            if (!(method.equals("GET") || method.equals("POST")) ||
                !(responseType.equals("json") || responseType.equals("arraybuffer")) ||
                limit < 1 || limit > ServiceResponseReader.MAX_BYTES || data.length() > 65536 ||
                (method.equals("GET") && !data.isEmpty())) {
                throw new IOException("Invalid service request.");
            }
            for (Iterator<String> it = headers.keys(); it.hasNext();) {
                String name = it.next();
                String normalized = name.toLowerCase(Locale.ROOT);
                Object value = headers.opt(name);
                if (!(normalized.equals("accept") || normalized.equals("content-type") ||
                      normalized.equals("authorization") || normalized.equals("user-agent")) ||
                    !(value instanceof String) || ((String) value).length() > 8192 ||
                    ((String) value).contains("\r") || ((String) value).contains("\n") ||
                    (normalized.equals("authorization") && !ServiceResponseReader.allowsAuthorization(url))) {
                    throw new IOException("Invalid service request header.");
                }
            }
        } catch (Exception error) {
            call.reject("Invalid service request.", "SERVICE_REQUEST_INVALID");
            return;
        }
        if (!slots.tryAcquire()) {
            call.reject("Wait for the current service request to finish.", "SERVICE_BUSY");
            return;
        }
        try {
            workers.execute(() -> perform(call, url, method, headers, data, responseType, limit));
        } catch (RejectedExecutionException error) {
            slots.release();
            call.reject("The service request was interrupted.", "SERVICE_INTERRUPTED");
        }
    }

    private void perform(PluginCall call, URL url, String method, JSObject headers, String data, String responseType, int limit) {
        HttpsURLConnection connection = null;
        try {
            ServiceCookiePolicy.enter();
            long deadline = System.nanoTime() + 90_000_000_000L;
            connection = (HttpsURLConnection) url.openConnection();
            connections.add(connection);
            connection.setInstanceFollowRedirects(false);
            connection.setConnectTimeout(30000);
            connection.setReadTimeout(60000);
            connection.setUseCaches(false);
            connection.setRequestMethod(method);
            connection.setRequestProperty("Accept-Encoding", "identity");
            for (Iterator<String> it = headers.keys(); it.hasNext();) {
                String name = it.next();
                connection.setRequestProperty(name, headers.getString(name));
            }
            if (method.equals("POST")) {
                byte[] body = data.getBytes(StandardCharsets.UTF_8);
                if (body.length > 65536) throw new IOException("Request body too large.");
                connection.setDoOutput(true);
                connection.setFixedLengthStreamingMode(body.length);
                try (OutputStream output = connection.getOutputStream()) {
                    output.write(body);
                }
            }
            int status = connection.getResponseCode();
            JSObject responseHeaders = new JSObject();
            int headerBytes = 0;
            for (Map.Entry<String, List<String>> entry : connection.getHeaderFields().entrySet()) {
                if (entry.getKey() == null) continue;
                StringBuilder joined = new StringBuilder();
                for (String part : entry.getValue()) {
                    if (joined.length() > 0) joined.append(", ");
                    joined.append(part);
                }
                String value = joined.toString();
                headerBytes += entry.getKey().length() + value.length();
                if (headerBytes > 65536) throw new IOException("Response headers too large.");
                // Cookies are not shared with the webview or subsequent service requests.
                if (!entry.getKey().equalsIgnoreCase("Set-Cookie") && !entry.getKey().equalsIgnoreCase("Set-Cookie2")) {
                    responseHeaders.put(entry.getKey(), value);
                }
            }
            JSObject result = new JSObject();
            result.put("status", status);
            result.put("headers", responseHeaders);
            if (status >= 300 && status < 400) {
                result.put("data", "");
            } else {
                String encoding = connection.getContentEncoding();
                if (encoding != null && !encoding.equalsIgnoreCase("identity")) throw new IOException("Unsupported response encoding.");
                byte[] bytes;
                InputStream incoming = status >= 400 ? connection.getErrorStream() : connection.getInputStream();
                if (incoming == null) {
                    bytes = new byte[0];
                } else {
                    try (InputStream input = incoming) {
                        bytes = ServiceResponseReader.read(input, connection.getContentLengthLong(), limit, deadline);
                    }
                }
                if (responseType.equals("arraybuffer")) {
                    result.put("data", Base64.encodeToString(bytes, Base64.NO_WRAP));
                } else {
                    // Preserve the text for strict JSON.parse in the service adapters;
                    // Android's JSONTokener accepts non-JSON syntax and trailing input.
                    result.put("data", new String(bytes, StandardCharsets.UTF_8));
                }
            }
            call.resolve(result);
        } catch (Exception error) {
            // Do not expose URLs, authorization headers, codes or tokens through error logs.
            call.reject("The service request failed, timed out or exceeded its size limit.", "SERVICE_REQUEST_FAILED");
        } finally {
            try {
                if (connection != null) {
                    connections.remove(connection);
                    connection.disconnect();
                }
            } finally {
                ServiceCookiePolicy.leave();
                slots.release();
            }
        }
    }

    @Override
    protected void handleOnDestroy() {
        workers.shutdownNow();
        for (HttpsURLConnection connection : connections) connection.disconnect();
        connections.clear();
    }
}
