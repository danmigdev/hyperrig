package com.hyperrig.editor;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.net.URL;
import java.util.Locale;

final class ServiceResponseReader {
    static final int MAX_BYTES = 24 * 1024 * 1024;

    private ServiceResponseReader() {}

    static URL httpsUrl(String address) throws IOException {
        URL url = new URL(address);
        if (!"https".equals(url.getProtocol()) || url.getHost().isEmpty() || url.getUserInfo() != null ||
            url.getRef() != null || (url.getPort() != -1 && url.getPort() != 443)) {
            throw new IOException("Only HTTPS service addresses without credentials or fragments are allowed.");
        }
        return url;
    }

    static boolean allowsAuthorization(URL url) {
        String host = url.getHost().toLowerCase(Locale.ROOT);
        return host.equals("tone3000.com") || host.endsWith(".tone3000.com");
    }

    static byte[] read(InputStream stream, long declaredLength, int limit, long deadline) throws IOException {
        if (limit < 1 || limit > MAX_BYTES || declaredLength > limit) {
            throw new IOException("The service response exceeds its size limit.");
        }
        ByteArrayOutputStream output = new ByteArrayOutputStream(Math.min(limit, 16384));
        byte[] buffer = new byte[Math.min(limit + 1, 8192)];
        for (;;) {
            if (Thread.currentThread().isInterrupted() || System.nanoTime() > deadline) {
                throw new IOException("The service request was interrupted or timed out.");
            }
            int count = stream.read(buffer, 0, Math.min(buffer.length, limit - output.size() + 1));
            if (count < 0) return output.toByteArray();
            if (count == 0) throw new IOException("The service response made no progress.");
            if (count > limit - output.size()) throw new IOException("The service response exceeds its size limit.");
            output.write(buffer, 0, count);
        }
    }
}
