import argparse
import os
import subprocess
import sys
from pathlib import Path
from time import sleep

from agents.service import Agent
from benchmark.cases import SCENARIOS
from benchmark.report import ROOT, export
from benchmark.runner import Runner
from benchmark.session import Session, choices
from console.dashboard import Dashboard
from protocol import legacy
from protocol.compatibility import POLICIES
from protocol.http import network, serve
from protocol.offline import Offline
from settings import AGENTS


def dashboard():
    session = Session(network)
    for attempt in range(60):
        try:
            session.refresh()
            break
        except OSError:
            if attempt == 59:
                raise
            sleep(0.25)
    print("VersionSkewBench → http://127.0.0.1:8080", flush=True)
    serve("dashboard", Dashboard(session))


def local():
    processes = []
    try:
        for name in AGENTS:
            processes.append(subprocess.Popen([sys.executable, __file__, "serve", name]))
        dashboard()
    finally:
        for process in processes:
            process.terminate()
        for process in processes:
            process.wait()


def run(args):
    if args.processes:
        from lab.pipes import Cluster
        with Cluster() as cluster:
            return batch_run(args, cluster, "pipes")
    return batch_run(args, Offline() if args.offline else network, "offline" if args.offline else "http")


def batch_run(args, link, mode):
    runner = Runner(link)
    scenarios, policies = choices(args.scenario, args.policy)
    rows = []
    for name in scenarios:
        for policy in policies:
            rows.extend(runner.run(name, policy, args.seed))
    folder = args.output or ROOT / "runs"
    summary = export(rows, folder, mode, args.seed)
    print(mode, legacy.ENGINE, folder)
    print("policy      orders   silent    hard   blocked   S (%)")
    for policy, m in summary.items():
        print(f"{policy:10} {m['orders']:7} {m['silent']:8} {m['hard']:7} {m['blocked']:9}   {m['S_pct']}")


def main():
    parser = argparse.ArgumentParser(prog="VersionSkewBench")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("local")
    commands.add_parser("dashboard")
    commands.add_parser("serve").add_argument("agent", choices=AGENTS)
    batch = commands.add_parser("run")
    transport = batch.add_mutually_exclusive_group()
    transport.add_argument("--offline", action="store_true")
    transport.add_argument("--processes", action="store_true")
    batch.add_argument("--scenario", choices=(*SCENARIOS, "all"), default="all")
    batch.add_argument("--policy", choices=(*POLICIES, "all"), default="all")
    batch.add_argument("--seed", type=int, default=42)
    batch.add_argument("--output", type=Path)
    args = parser.parse_args()
    if os.getenv("REQUIRE_SDK") and legacy.SendMessageRequest is None:
        parser.error("The mixed-SDK profile requires a2a-sdk==0.3.22")
    if args.command == "run":
        run(args)
    elif args.command == "local":
        local()
    elif args.command == "dashboard":
        dashboard()
    else:
        serve(args.agent, Agent(args.agent, network))


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
