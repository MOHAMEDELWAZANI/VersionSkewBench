import json
import os
import subprocess
import sys
from contextlib import ExitStack
from http.client import parse_headers
from pathlib import Path
from select import select
from threading import Lock

from settings import AGENTS, WORKERS

ROOT = Path(__file__).resolve().parents[1]


class Channel:
    def __init__(self, reader, writer):
        self.reader = os.fdopen(reader, "rb")
        self.writer = os.fdopen(writer, "wb")
        self.lock = Lock()

    def close(self):
        self.writer.close()
        self.reader.close()

    def send(self, path, data=None, protocol="1.0"):
        method = "GET" if data is None else "POST"
        body = b"" if data is None else json.dumps(data).encode()
        headers = [
            f"{method} {path} HTTP/1.1", "Host: warehouse", "Connection: close",
            f"A2A-Version: {protocol}", "Content-Type: application/json",
            f"Content-Length: {len(body)}", "", "",
        ]
        with self.lock:
            self.writer.write("\r\n".join(headers).encode() + body)
            self.writer.flush()
            if not select([self.reader], [], [], 25)[0]:
                raise TimeoutError("Agent did not respond")
            status = self.reader.readline().split()
            if not status:
                raise ConnectionError("Agent pipe closed")
            length = int(parse_headers(self.reader)["Content-Length"])
            reply = json.loads(self.reader.read(length))
            if int(status[1]) >= 400 and path != "/rpc":
                raise OSError(f"{status[1]} {reply}")
            return reply


def pair():
    request_read, request_write = os.pipe()
    reply_read, reply_write = os.pipe()
    return (reply_read, request_write), (request_read, reply_write)


class Cluster:
    def __init__(self):
        self.stack = ExitStack()
        self.channels = {}
        self.processes = {}

    def spawn(self, name, inbound, outbound):
        config = dict(name=name, inbound=inbound, outbound=outbound)
        descriptors = [fd for pair in [*inbound, *outbound.values()] for fd in pair]
        child = subprocess.Popen(
            [sys.executable, "-m", "lab.worker", json.dumps(config)],
            cwd=ROOT, pass_fds=descriptors, stdin=subprocess.DEVNULL,
        )
        self.processes[name] = child
        for fd in descriptors:
            os.close(fd)

    def __enter__(self):
        links = {}
        try:
            for name in AGENTS:
                local, control = pair()
                self.channels[name] = Channel(*local)
                self.stack.callback(self.channels[name].close)
                if name in WORKERS:
                    links[name], inbound = pair()
                    self.spawn(name, [control, inbound], {})
                else:
                    intake, coordinator = pair()
                    self.intake = Channel(*intake)
                    self.stack.callback(self.intake.close)
                    extra, second = pair()
                    self.extra = Channel(*extra)
                    self.stack.callback(self.extra.close)
                    controls = [control, coordinator, second]
            self.spawn("coordinator", controls, links)
            return self
        except BaseException:
            self.close()
            raise

    def __call__(self, name, path, data=None, protocol="1.0"):
        channel = self.intake if (name, path) == ("coordinator", "/rpc") else self.channels[name]
        return channel.send(path, data, protocol)

    def close(self):
        self.stack.close()
        for child in self.processes.values():
            if child.poll() is None:
                child.terminate()
        for child in self.processes.values():
            child.wait(timeout=5)

    def __exit__(self, *_):
        self.close()
