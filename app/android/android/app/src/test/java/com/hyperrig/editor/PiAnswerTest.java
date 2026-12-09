package com.hyperrig.editor;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertNull;
import static org.junit.Assert.assertTrue;

import java.nio.charset.StandardCharsets;
import java.util.Arrays;
import java.util.Collections;
import java.util.List;
import org.junit.Test;

public class PiAnswerTest {
    private static PiAnswer read(String text, String from) {
        byte[] bytes = text.getBytes(StandardCharsets.ISO_8859_1);
        return PiAnswer.parse(bytes, bytes.length, from);
    }

    @Test
    public void readsTheServicesAnswer() {
        PiAnswer one = read("HRPI! 0 5155 1.4.0-dev.6 hyperrig\n", "192.168.1.99");
        assertEquals("192.168.1.99", one.place());
        assertEquals(5155, one.port);
        assertFalse(one.keyed);
        assertEquals("1.4.0-dev.6", one.version);
        assertEquals("hyperrig", one.name);
        PiAnswer second = read("HRPI! 1 5157 - -", "10.0.0.7");
        assertEquals("10.0.0.7:5157", second.place());
        assertTrue(second.keyed);
        assertEquals("", second.version);
        assertEquals("", second.name);
    }

    @Test
    public void passesOverWhatIsNotAHyperRig() {
        assertNull(read("HRPI? \n", "192.168.1.99"));
        assertNull(read("HRPI! 2 5155 1.0 x", "192.168.1.99"));
        assertNull(read("HRPI! 0 99999 1.0 x", "192.168.1.99"));
        assertNull(read("HRPI! 0 5155 1.0 x y", "192.168.1.99"));
        assertNull(read("HRPI! 0 5155 1.0 x", "fe80::1"));
        assertNull(read("HRPI! 0 5155 1.0 x", "999.1.1.1"));
        byte[] long_ = new byte[PiAnswer.MOST_BYTES + 1];
        Arrays.fill(long_, (byte) 'x');
        assertNull(PiAnswer.parse(long_, long_.length, "192.168.1.99"));
    }

    @Test
    public void asksEveryMachineOfEachNetwork() {
        List<String> to = PiAnswer.everyone(Arrays.asList(new byte[] {(byte) 192, (byte) 168, 1, 23}, new byte[] {10, 0, 2, 16},
                new byte[] {127, 0, 0, 1}), Arrays.asList(24, 24, 8),
            Arrays.asList("192.168.1.99", "hyperrig.local", "192.168.1.255"));
        assertEquals(Arrays.asList("255.255.255.255", "192.168.1.255", "10.0.2.255", "192.168.1.99"), to);
        assertEquals(Collections.singletonList("255.255.255.255"),
            PiAnswer.everyone(Collections.<byte[]>emptyList(), Collections.<Integer>emptyList(), null));
        assertEquals(Arrays.asList("255.255.255.255", "172.16.15.255"),
            PiAnswer.everyone(Collections.singletonList(new byte[] {(byte) 172, 16, 1, 1}), Collections.singletonList(20), null));
    }
}
