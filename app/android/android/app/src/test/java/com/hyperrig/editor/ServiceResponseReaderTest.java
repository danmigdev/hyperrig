package com.hyperrig.editor;

import static org.junit.Assert.*;
import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.io.InputStream;
import org.junit.Test;

public class ServiceResponseReaderTest {
    private byte[] read(byte[] bytes, long length, int limit) throws IOException {
        return ServiceResponseReader.read(new ByteArrayInputStream(bytes), length, limit, System.nanoTime() + 1_000_000_000L);
    }

    @Test public void acceptsExactlyTheLimitAndUnknownLengths() throws Exception {
        byte[] bytes = {1, 2, 3, 4};
        assertArrayEquals(bytes, read(bytes, 4, 4));
        assertArrayEquals(bytes, read(bytes, -1, 4));
        assertArrayEquals(new byte[0], read(new byte[0], 0, 4));
    }

    @Test public void rejectsDeclaredOverflowBeforeReading() throws Exception {
        InputStream input = new InputStream() {
            public int read() { throw new AssertionError("Oversized body must not be read"); }
        };
        assertThrows(IOException.class, () -> ServiceResponseReader.read(input, 5, 4, Long.MAX_VALUE));
    }

    @Test public void rejectsStreamingOverflowWithMissingOrFalseLength() {
        byte[] bytes = {1, 2, 3, 4, 5};
        assertThrows(IOException.class, () -> read(bytes, -1, 4));
        assertThrows(IOException.class, () -> read(bytes, 1, 4));
    }

    @Test public void boundsLimitsAndDeadlines() {
        assertThrows(IOException.class, () -> read(new byte[] {1}, 1, 0));
        assertThrows(IOException.class, () -> read(new byte[] {1}, 1, ServiceResponseReader.MAX_BYTES + 1));
        assertThrows(IOException.class, () -> ServiceResponseReader.read(new ByteArrayInputStream(new byte[] {1}), 1, 1, System.nanoTime() - 1));
    }

    @Test public void interruptedReadDoesNotConsumeData() {
        Thread.currentThread().interrupt();
        try {
            assertThrows(IOException.class, () -> read(new byte[] {1}, 1, 1));
        } finally { Thread.interrupted(); }
    }

    @Test public void rejectsAStreamWithoutProgress() {
        InputStream input = new InputStream() {
            public int read() { return 0; }
            public int read(byte[] b, int off, int len) { return 0; }
        };
        assertThrows(IOException.class, () -> ServiceResponseReader.read(input, -1, 4, Long.MAX_VALUE));
    }

    @Test public void allowsOnlySafeHttpsAddresses() throws Exception {
        assertEquals("patchstorage.com", ServiceResponseReader.httpsUrl("https://patchstorage.com/api/beta/patches").getHost());
        for (String address : new String[] {"http://patchstorage.com/", "file:///private", "https://" + "user:password" + "@tone3000.com/",
                "https://tone3000.com:444/", "https://tone3000.com/#private", "not-a-url"}) {
            assertThrows(address, IOException.class, () -> ServiceResponseReader.httpsUrl(address));
        }
    }

    @Test public void bearerTokensStayOnToneDomains() throws Exception {
        assertTrue(ServiceResponseReader.allowsAuthorization(ServiceResponseReader.httpsUrl("https://tone3000.com/")));
        assertTrue(ServiceResponseReader.allowsAuthorization(ServiceResponseReader.httpsUrl("https://www.tone3000.com/")));
        for (String address : new String[] {"https://patchstorage.com/", "https://tone3000.com.invalid/", "https://nottone3000.com/"}) {
            assertFalse(ServiceResponseReader.allowsAuthorization(ServiceResponseReader.httpsUrl(address)));
        }
    }
}
