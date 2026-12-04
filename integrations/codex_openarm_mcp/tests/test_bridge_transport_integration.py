"""Actual HTTP against a loopback MOCK server on an ephemeral test port.

Only the test substitutes the connection constructor. Production origin/port
remain literal and cannot be supplied through configuration or tool arguments.
"""
import http.client
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from threading import Thread
from unittest.mock import patch

from openarm_mcp.bridge_reader import BridgeReader
from test_bridge_reader import payload


def test_http10_response_closes_connection_and_decodes_without_socket_leak():
    paths = []
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            paths.append(self.path)
            body = json.dumps(payload()).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers(); self.wfile.write(body)
        def log_message(self, *args):pass
    server = HTTPServer(("127.0.0.1", 0), Handler)
    thread = Thread(target=server.serve_forever, daemon=True); thread.start()
    original, connections = http.client.HTTPConnection, []
    def factory(host, port, timeout):
        assert (host, port) == ("127.0.0.1", 18765)
        c = original("127.0.0.1", server.server_port, timeout=timeout)
        connections.append(c); return c
    try:
        with patch("openarm_mcp.bridge_reader.http.client.HTTPConnection", side_effect=factory):
            for _ in range(3):
                assert BridgeReader().read("D435")["status"] == "complete"
        assert paths == ["/observation/local_rgbd"] * 3
        assert all(c.sock is None for c in connections)
    finally:
        server.shutdown(); server.server_close(); thread.join(timeout=3)
