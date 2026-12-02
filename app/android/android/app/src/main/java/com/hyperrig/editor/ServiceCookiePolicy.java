package com.hyperrig.editor;

import java.io.IOException;
import java.net.CookieHandler;
import java.net.URI;
import java.util.Collections;
import java.util.List;
import java.util.Map;

/** Suppress the framework's ambient cookie handler only on service worker threads. */
final class ServiceCookiePolicy extends CookieHandler {
    private static final ThreadLocal<Boolean> isolated = new ThreadLocal<>();
    private final CookieHandler delegate;

    private ServiceCookiePolicy(CookieHandler delegate) {
        this.delegate = delegate;
    }

    static synchronized void enter() {
        CookieHandler current = CookieHandler.getDefault();
        if (!(current instanceof ServiceCookiePolicy)) CookieHandler.setDefault(new ServiceCookiePolicy(current));
        isolated.set(Boolean.TRUE);
    }

    static void leave() {
        isolated.remove();
    }

    @Override
    public Map<String, List<String>> get(URI uri, Map<String, List<String>> headers) throws IOException {
        if (Boolean.TRUE.equals(isolated.get()) || delegate == null) return Collections.emptyMap();
        return delegate.get(uri, headers);
    }

    @Override
    public void put(URI uri, Map<String, List<String>> headers) throws IOException {
        if (!Boolean.TRUE.equals(isolated.get()) && delegate != null) delegate.put(uri, headers);
    }
}
