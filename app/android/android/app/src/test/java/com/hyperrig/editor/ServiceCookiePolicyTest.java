package com.hyperrig.editor;

import static org.junit.Assert.*;
import java.net.CookieHandler;
import java.net.URI;
import java.util.Collections;
import java.util.List;
import java.util.Map;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicReference;
import org.junit.After;
import org.junit.Before;
import org.junit.Test;

public class ServiceCookiePolicyTest {
    private CookieHandler original;
    private final AtomicInteger reads = new AtomicInteger();
    private final AtomicInteger writes = new AtomicInteger();
    private final URI uri = URI.create("https://example.invalid/");
    private final Map<String, List<String>> headers = Collections.emptyMap();

    @Before public void setup() {
        original = CookieHandler.getDefault();
        CookieHandler.setDefault(new CookieHandler() {
            public Map<String, List<String>> get(URI target, Map<String, List<String>> request) {
                reads.incrementAndGet();
                return Collections.singletonMap("Cookie", Collections.singletonList("fixture=value"));
            }
            public void put(URI target, Map<String, List<String>> response) { writes.incrementAndGet(); }
        });
    }

    @After public void cleanup() {
        ServiceCookiePolicy.leave();
        CookieHandler.setDefault(original);
    }

    @Test public void suppressesBothDirectionsOnlyInsideServiceScope() throws Exception {
        ServiceCookiePolicy.enter();
        assertTrue(CookieHandler.getDefault().get(uri, headers).isEmpty());
        CookieHandler.getDefault().put(uri, headers);
        assertEquals(0, reads.get());
        assertEquals(0, writes.get());
        ServiceCookiePolicy.leave();
        assertFalse(CookieHandler.getDefault().get(uri, headers).isEmpty());
        CookieHandler.getDefault().put(uri, headers);
        assertEquals(1, reads.get());
        assertEquals(1, writes.get());
    }

    @Test public void doesNotChangeOtherThreadsCookieBehavior() throws Exception {
        ServiceCookiePolicy.enter();
        AtomicReference<Throwable> failed = new AtomicReference<>();
        Thread other = new Thread(() -> {
            try {
                assertFalse(CookieHandler.getDefault().get(uri, headers).isEmpty());
                CookieHandler.getDefault().put(uri, headers);
            } catch (Throwable error) { failed.set(error); }
        });
        other.start();
        other.join();
        assertNull(failed.get());
        assertEquals(1, reads.get());
        assertEquals(1, writes.get());
        assertTrue(CookieHandler.getDefault().get(uri, headers).isEmpty());
    }

    @Test public void reusesInstalledPolicyAndHandlesNoDelegate() throws Exception {
        CookieHandler.setDefault(null);
        ServiceCookiePolicy.enter();
        CookieHandler policy = CookieHandler.getDefault();
        ServiceCookiePolicy.leave();
        ServiceCookiePolicy.enter();
        assertSame(policy, CookieHandler.getDefault());
        ServiceCookiePolicy.leave();
        assertTrue(policy.get(uri, headers).isEmpty());
        policy.put(uri, headers);
    }

    @Test public void cleanupAfterFailureRestoresDelegation() throws Exception {
        try {
            ServiceCookiePolicy.enter();
            throw new IllegalStateException("synthetic failure");
        } catch (IllegalStateException expected) {
            assertEquals("synthetic failure", expected.getMessage());
        } finally { ServiceCookiePolicy.leave(); }
        assertFalse(CookieHandler.getDefault().get(uri, headers).isEmpty());
    }
}
