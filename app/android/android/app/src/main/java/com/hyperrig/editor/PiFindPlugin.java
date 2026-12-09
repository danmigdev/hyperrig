package com.hyperrig.editor;

import android.content.Context;
import android.net.ConnectivityManager;
import android.net.LinkAddress;
import android.net.LinkProperties;
import android.net.Network;
import com.getcapacitor.JSArray;
import com.getcapacitor.JSObject;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;
import java.net.DatagramPacket;
import java.net.DatagramSocket;
import java.net.Inet4Address;
import java.net.InetAddress;
import java.net.InterfaceAddress;
import java.net.NetworkInterface;
import java.net.SocketTimeoutException;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.RejectedExecutionException;
import org.json.JSONArray;

/**
 * The HyperRigs on a Raspberry Pi of the networks the phone is in, found as the desktop program finds them: "HRPI?" in one
 * datagram to every machine of each network (and to the addresses the page names, such as the Pi it used last), and who
 * answers as HyperRig's service does within the time given is listed. Nothing else is sent, and nothing is kept here.
 */
@CapacitorPlugin(name = "PiFind")
public class PiFindPlugin extends Plugin {
    private static final int MOST = 16;
    private static final byte[] QUESTION = "HRPI?\n".getBytes(StandardCharsets.US_ASCII);
    private final ExecutorService looker = Executors.newSingleThreadExecutor();

    @PluginMethod
    public void find(PluginCall call) {
        int wait = Math.max(300, Math.min(3000, call.getInt("wait", 1200)));
        List<String> asked = new ArrayList<>();
        JSArray names = call.getArray("to", new JSArray());
        for (int k = 0; k < names.length() && k < 4; k++) asked.add(names.optString(k, ""));
        try {
            looker.execute(() -> look(call, wait, asked));
        } catch (RejectedExecutionException error) {
            call.reject("Could not look for a Raspberry Pi.", error);
        }
    }

    private void look(PluginCall call, int wait, List<String> asked) {
        Map<String, PiAnswer> found = new LinkedHashMap<>();
        List<byte[]> addresses = new ArrayList<>();
        List<Integer> prefixes = new ArrayList<>();
        networks(addresses, prefixes);
        try (DatagramSocket socket = new DatagramSocket()) {
            socket.setBroadcast(true);
            for (String to : PiAnswer.everyone(addresses, prefixes, asked)) {
                try {
                    socket.send(new DatagramPacket(QUESTION, QUESTION.length, InetAddress.getByName(to), PiAnswer.PORT));
                } catch (Exception error) {
                    // a network that takes no datagram (no route, broadcasts refused): the others are asked still
                }
            }
            byte[] room = new byte[PiAnswer.MOST_BYTES + 1];
            long end = System.nanoTime() + wait * 1_000_000L;
            while (found.size() < MOST) {
                long left = (end - System.nanoTime()) / 1_000_000L;
                if (left <= 0) break;
                socket.setSoTimeout((int) Math.max(1, left));
                DatagramPacket got = new DatagramPacket(room, room.length);
                try {
                    socket.receive(got);
                } catch (SocketTimeoutException over) {
                    break;
                }
                InetAddress from = got.getAddress();
                PiAnswer one = from instanceof Inet4Address ? PiAnswer.parse(got.getData(), got.getLength(), from.getHostAddress()) : null;
                if (one != null && !found.containsKey(one.place())) found.put(one.place(), one);
            }
        } catch (Exception error) {
            // no socket at all: nothing is found
        }
        JSONArray list = new JSONArray();
        for (PiAnswer one : found.values()) {
            JSObject item = new JSObject();
            item.put("place", one.place());
            item.put("address", one.address);
            item.put("port", one.port);
            item.put("keyed", one.keyed);
            item.put("version", one.version);
            item.put("name", one.name);
            list.put(item);
        }
        JSObject result = new JSObject();
        result.put("found", list);
        call.resolve(result);
    }

    /** The IPv4 addresses of the phone and their prefixes: of each network Android knows, else of each interface that is up. */
    private void networks(List<byte[]> addresses, List<Integer> prefixes) {
        try {
            ConnectivityManager manager = (ConnectivityManager) getContext().getSystemService(Context.CONNECTIVITY_SERVICE);
            if (manager != null)
                for (Network network : manager.getAllNetworks()) {
                    LinkProperties link = manager.getLinkProperties(network);
                    if (link == null) continue;
                    for (LinkAddress one : link.getLinkAddresses())
                        if (one.getAddress() instanceof Inet4Address) {
                            addresses.add(one.getAddress().getAddress());
                            prefixes.add(one.getPrefixLength());
                        }
                }
        } catch (RuntimeException error) {
            // without the network state the interfaces below are asked
        }
        if (!addresses.isEmpty()) return;
        try {
            for (NetworkInterface face : Collections.list(NetworkInterface.getNetworkInterfaces())) {
                if (!face.isUp() || face.isLoopback()) continue;
                for (InterfaceAddress one : face.getInterfaceAddresses())
                    if (one.getAddress() instanceof Inet4Address) {
                        addresses.add(one.getAddress().getAddress());
                        prefixes.add((int) one.getNetworkPrefixLength());
                    }
            }
        } catch (Exception error) {
            // no interface to name: the broadcast to all and the named addresses are left
        }
    }

    @Override
    protected void handleOnDestroy() {
        looker.shutdownNow();
        super.handleOnDestroy();
    }
}
