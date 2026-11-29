"""A local server for a check, on a port the browser loads. Offline; no device is opened.

Chromium, and Edge with it, refuses to load an address on some ports (ERR_UNSAFE_PORT: the list of restricted ports of
Chromium's net/base/port_util.cc, which Firefox and the Fetch standard's "bad ports" share in good part). A server on port 0
gets the operating system's choice, and where that range starts low (Windows can be set so) it is now and then one of
these: the page then never opens. Here another port is asked for, holding the refused one until a good one came."""
from __future__ import annotations

REFUSED = frozenset({1, 7, 9, 11, 13, 15, 17, 19, 20, 21, 22, 23, 25, 37, 42, 43, 53, 69, 77, 79, 87, 95, 101, 102, 103, 104, 109, 110,
                     111, 113, 115, 117, 119, 123, 135, 137, 139, 143, 161, 179, 389, 427, 465, 512, 513, 514, 515, 526, 530, 531, 532,
                     540, 548, 554, 556, 563, 587, 601, 636, 989, 990, 993, 995, 1719, 1720, 1723, 2049, 3659, 4045, 4190, 5060, 5061,
                     6000, 6566, 6665, 6666, 6667, 6668, 6669, 6679, 6697, 10080})


def server(cls, handler, host='127.0.0.1', tries=50):
    """cls((host, port), handler) on a port of the operating system's choice that the browser loads."""
    held = []
    try:
        for _ in range(tries):
            made = cls((host, 0), handler)
            if made.server_address[1] not in REFUSED:
                return made
            held.append(made)
        raise OSError(f'no port that the browser loads in {tries} tries')
    finally:
        for refused in held:
            refused.server_close()
