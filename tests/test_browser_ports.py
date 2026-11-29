"""The checks' local servers are on ports the browser loads (tools/browser_ports.py)."""
from __future__ import annotations

import http.server
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools import browser_ports  # noqa: E402


class BrowserPorts(unittest.TestCase):
    def test_a_refused_port_is_passed_over_and_closed(self):
        given, made = iter([3659, 6000, 51000]), []

        class Fake:
            def __init__(self, address, handler):
                self.server_address, self.closed = (address[0], next(given)), False
                made.append(self)

            def server_close(self):
                self.closed = True

        chosen = browser_ports.server(Fake, None)
        self.assertEqual(chosen.server_address[1], 51000)
        self.assertEqual([m.closed for m in made], [True, True, False])

    def test_only_refused_ports_for_ever_is_an_error(self):
        class Fake:
            def __init__(self, address, handler):
                self.server_address = (address[0], 10080)

            def server_close(self):
                pass

        with self.assertRaises(OSError):
            browser_ports.server(Fake, None, tries=3)

    def test_a_real_server(self):
        s = browser_ports.server(http.server.ThreadingHTTPServer, http.server.SimpleHTTPRequestHandler)
        try:
            self.assertNotIn(s.server_address[1], browser_ports.REFUSED)
            self.assertEqual(s.server_address[0], '127.0.0.1')
        finally:
            s.server_close()

    def test_the_ports_seen_refused(self):
        self.assertIn(3659, browser_ports.REFUSED)       # ERR_UNSAFE_PORT in the page check, 29 Nov 2026
        self.assertNotIn(8080, browser_ports.REFUSED)


if __name__ == '__main__':
    unittest.main()
