import json
from http.client import HTTPConnection, HTTPException
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

from settings import BIND, PORTS, address


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        self.dispatch(None)

    def do_POST(self):
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 65536 or self.headers.get_content_type() != "application/json":
                return self.reply(400, {"error": "Expected a small JSON request"})
            data = json.loads(self.rfile.read(size))
        except (ValueError, RecursionError):
            return self.reply(400, {"error": "Invalid JSON"})
        if not isinstance(data, dict):
            return self.reply(400, {"error": "Expected an object"})
        self.dispatch(data)

    def dispatch(self, data):
        path = urlsplit(self.path).path
        try:
            status, value = self.server.app(path, data, self.headers.get("A2A-Version", "0.3"))
        except (KeyError, ValueError, TypeError) as exc:
            status, value = 400, {"error": str(exc)}
        except OSError as exc:
            status, value = 503, {"error": str(exc)}
        self.reply(status, value)

    def reply(self, status, value):
        if isinstance(value, tuple):
            mime, content = value
        else:
            mime = "application/json"
            content = json.dumps(value, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)


def serve(name, app):
    with ThreadingHTTPServer((BIND, PORTS[name]), Handler) as server:
        server.app = app
        server.serve_forever()


def network(name, path, data=None, protocol="1.0"):
    conn = HTTPConnection(*address(name), timeout=35 if name == "coordinator" else 10)
    headers = {"Content-Type": "application/json", "A2A-Version": protocol}
    try:
        payload = json.dumps(data).encode() if data is not None else None
        conn.request("GET" if data is None else "POST", path, payload, headers)
        reply = conn.getresponse()
        value = json.load(reply)
        if reply.status >= 400 and path != "/rpc":
            raise OSError(f"{name} HTTP {reply.status} {value}")
        return value
    except (HTTPException, ValueError) as exc:
        raise OSError(f"Unusable response from {name}") from exc
    finally:
        conn.close()
