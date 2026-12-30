import json
from http.client import HTTPResponse
from io import BytesIO
from types import SimpleNamespace

from agents.service import Agent
from protocol.http import Handler
from settings import AGENTS


class MemorySocket:
    def __init__(self, data):
        self.incoming = BytesIO(data)
        self.outgoing = BytesIO()

    def makefile(self, *args):
        return self.incoming

    def sendall(self, chunk):
        self.outgoing.write(chunk)


def exchange(app, path, data=None, protocol="1.0"):
    method = "GET" if data is None else "POST"
    body = b"" if data is None else json.dumps(data).encode()
    headers = [
        f"{method} {path} HTTP/1.1", "Host: offline", "Content-Type: application/json",
        f"A2A-Version: {protocol}", f"Content-Length: {len(body)}", "", "",
    ]
    sock = MemorySocket("\r\n".join(headers).encode() + body)
    Handler(sock, ("offline", 0), SimpleNamespace(app=app))
    response = HTTPResponse(MemorySocket(sock.outgoing.getvalue()))
    response.begin()
    return response.status, response.read()


class Offline:
    def __init__(self):
        self.services = {name: Agent(name, self) for name in AGENTS}

    def __call__(self, name, path, data=None, protocol="1.0"):
        status, content = exchange(self.services[name], path, data, protocol)
        if status >= 400 and path != "/rpc":
            raise OSError(f"{name} HTTP {status}")
        return json.loads(content)
