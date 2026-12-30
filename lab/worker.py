import json
import os
import sys
from threading import Thread
from types import SimpleNamespace
from uuid import uuid4

from agents.service import Agent
from lab.pipes import Channel
from protocol.http import Handler


class PipeHandler(Handler):
    def setup(self):
        self.rfile, self.wfile = self.request

    def finish(self):
        self.wfile.flush()


def listen(app, descriptors):
    reader, writer = descriptors
    with os.fdopen(reader, "rb") as source, os.fdopen(writer, "wb") as sink:
        while source.peek(1):
            PipeHandler((source, sink), ("pipe", 0), SimpleNamespace(app=app))


def run(config):
    channels = {name: Channel(*pair) for name, pair in config["outbound"].items()}
    instance = str(uuid4())

    def link(name, path, data=None, protocol="1.0"):
        return channels[name].send(path, data, protocol)

    agent = Agent(config["name"], link)

    def application(path, data, header):
        code, result = agent(path, data, header)
        if path == "/control":
            result.update(pid=os.getpid(), instance=instance)
        return code, result

    servers = [Thread(target=listen, args=(application, pair)) for pair in config["inbound"]]
    for server in servers:
        server.start()
    for server in servers:
        server.join()


if __name__ == "__main__":
    run(json.loads(sys.argv[1]))
