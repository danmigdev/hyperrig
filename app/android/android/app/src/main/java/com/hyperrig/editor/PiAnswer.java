package com.hyperrig.editor;

import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Set;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * What a HyperRig on a Raspberry Pi answers to "HRPI?" (platform/rpi/tools/hr_service.c): "HRPI! KEYED PORT VERSION NAME",
 * read as the desktop program reads it (app/desktop/pi.js, find), and where the question goes on a network.
 */
final class PiAnswer {
    static final int PORT = 5155;
    static final int MOST_BYTES = 200;
    private static final Pattern ANSWER =
        Pattern.compile("HRPI! ([01]) ([0-9]{1,5}) ([0-9A-Za-z.+-]{1,39}) ([0-9A-Za-z.-]{1,63})[\\r\\n]*");
    private static final Pattern IPV4 =
        Pattern.compile("(25[0-5]|2[0-4][0-9]|1[0-9][0-9]|[1-9]?[0-9])(\\.(25[0-5]|2[0-4][0-9]|1[0-9][0-9]|[1-9]?[0-9])){3}");

    final String address;
    final int port;
    final boolean keyed;
    final String version;
    final String name;

    private PiAnswer(String address, int port, boolean keyed, String version, String name) {
        this.address = address;
        this.port = port;
        this.keyed = keyed;
        this.version = version;
        this.name = name;
    }

    /** The answer in LENGTH bytes that came from ADDRESS, or null when it is not a HyperRig's. */
    static PiAnswer parse(byte[] bytes, int length, String address) {
        if (bytes == null || length <= 0 || length > MOST_BYTES || length > bytes.length || !isIpv4(address)) return null;
        Matcher m = ANSWER.matcher(new String(bytes, 0, length, StandardCharsets.ISO_8859_1));
        if (!m.matches()) return null;
        int port = Integer.parseInt(m.group(2));
        if (port < 1 || port >= 65535) return null;
        return new PiAnswer(address, port, m.group(1).equals("1"), m.group(3).equals("-") ? "" : m.group(3),
            m.group(4).equals("-") ? "" : m.group(4));
    }

    /** Its place as the page names one: the address, with the port when it is not the first line's. */
    String place() {
        return port == PORT ? address : address + ":" + port;
    }

    static boolean isIpv4(String text) {
        return text != null && IPV4.matcher(text).matches();
    }

    /** Where "HRPI?" goes: every machine of each network (an IPv4 address and its prefix), and the addresses asked by name. */
    static List<String> everyone(List<byte[]> addresses, List<Integer> prefixes, List<String> asked) {
        Set<String> to = new LinkedHashSet<>();
        to.add("255.255.255.255");
        for (int k = 0; k < addresses.size() && k < prefixes.size(); k++) {
            byte[] a = addresses.get(k);
            int prefix = prefixes.get(k);
            if (a == null || a.length != 4 || prefix < 8 || prefix > 30 || (a[0] & 255) == 127) continue;
            int host = ((a[0] & 255) << 24) | ((a[1] & 255) << 16) | ((a[2] & 255) << 8) | (a[3] & 255);
            int all = host | (int) (0xFFFFFFFFL >>> prefix);
            to.add(((all >>> 24) & 255) + "." + ((all >>> 16) & 255) + "." + ((all >>> 8) & 255) + "." + (all & 255));
        }
        if (asked != null)
            for (String one : asked)
                if (isIpv4(one)) to.add(one);
        return new ArrayList<>(to);
    }
}
