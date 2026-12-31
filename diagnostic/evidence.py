import json
from hashlib import sha256
from pathlib import Path

from diagnostic.grounding import inventory_evidence
from protocol.compatibility import choose
from protocol.cards import interface
from protocol.http import network
from settings import AGENTS, CARDS, PORTS

ROOT = Path(__file__).resolve().parents[1]


def run_key(row, batch="reference"):
    return f"{batch}/{row['scenario']}/{row['policy']}/{row['stage']}"


def dataset(batch):
    if batch == "reference":
        path = ROOT / "results/traces.json"
    elif batch.startswith("latest-"):
        path = ROOT / "runs/traces.json"
    else:
        raise ValueError("Unknown batch")
    raw = path.read_bytes()
    if batch != "reference" and batch != "latest-" + sha256(raw).hexdigest():
        raise ValueError("Batch replaced")
    return json.loads(raw)


def find(run_id, order_id):
    report = dataset(run_id.split("/")[0])
    matches = [r for r in report["rows"] if run_key(r, run_id.split("/")[0]) == run_id
               and r["order"]["id"] == order_id]
    if len(matches) != 1:
        raise ValueError("Select exactly one recorded order and stage")
    return report, matches[0]


def get_agent_versions() -> dict:
    """Current live versions. Never use these as historical evidence."""
    versions = {}
    for name in AGENTS:
        status = network(name, "/control")
        versions[name] = [status["version"], status["protocol"]]
    return versions


def get_agent_card(agent: str) -> dict:
    """Read a warehouse agent's live public card."""
    if agent not in AGENTS:
        raise ValueError("Unknown agent")
    return network(agent, CARDS)


def get_cached_agent_card(agent: str) -> dict:
    """Read the coordinator's cache without refreshing it."""
    if agent not in AGENTS:
        raise ValueError("Unknown agent")
    return {"cached": network("coordinator", "/cache").get(agent)}


def compare_agent_cards(agent: str) -> dict:
    """Compare live metadata and the cached card. Null means no cache."""
    cached = get_cached_agent_card(agent)["cached"]
    current = get_agent_card(agent)
    return dict(cached=cached, current=current, stale=cached != current if cached else None)


def get_order_trace(run_id: str, order_id: str) -> dict:
    """Read the A2A route and operation fields, omitting customer payloads."""
    _, row = find(run_id, order_id)
    hops = []
    for h in row["answer"]["trace"]:
        hop = {k: h[k] for k in ("agent", "wanted", "operation", "decision", "sent", "protocol")}
        hop["answered"] = "reply" in h
        hop["fields"] = {k: v for k, v in h.get("request", {}).items()
                         if k in ("skill", "reserve", "zone", "aisle", "priority", "rush")}
        hops.append(hop)
    return {"hops": hops}


def get_order_status(run_id: str, order_id: str) -> dict:
    """Technical outcome and independent business audit for one order."""
    _, row = find(run_id, order_id)
    return dict(status=row["answer"]["status"], code=row["answer"].get("code"),
                expected=row["expected"]["status"], verdict=row["verdict"],
                issues=row["issues"], bad_stock=row["bad_stock"],
                missing=row["missing"], duplicates=row["duplicates"])


def get_inventory_reservation(run_id: str, order_id: str) -> dict:
    """Requested quantity, recorded reservation and remaining stock."""
    _, row = find(run_id, order_id)
    sku = row["order"]["sku"]
    return dict(sku=sku, requested=row["order"]["qty"], reserved=row["reservation"],
                remaining=row["stock"].get(sku))


def inspect_version_skew(run_id: str, order_id: str) -> dict:
    """Recorded stage versions and inspected card revisions, never live values."""
    report, row = find(run_id, order_id)
    hops = {}
    for hop in row["answer"]["trace"]:
        name = hop["agent"]
        card = report["cards"][name + row["versions"][name]]
        hops[name] = dict(source=hop["source"], inspected=hop["inspected"],
                          used=hop["card"], stage=card["version"],
                          changed=hop["inspected"] != card["version"],
                          stale_at_use=hop["card"] != card["version"])
    return dict(versions=row["versions"], cards=hops, target=row["target"])


def recommend_fallback(run_id: str, order_id: str) -> dict:
    """Re-evaluate known alternatives on recorded cards without executing one."""
    report, row = find(run_id, order_id)
    plans = {}
    result = {"plans": plans}
    for hop in row["answer"]["trace"]:
        name = hop["agent"]
        card = report["cards"][name + row["versions"][name]]
        _, url = interface(card)
        allowed = {f"http://{host}:{PORTS[name]}/rpc" for host in (name, "127.0.0.1")}
        if url not in allowed:
            raise ValueError("Unexpected recorded service address")
        plan = choose(name, hop["wanted"], card, "fallback", recorded_url=url)
        if plan.decision != "compatible":
            plans[name] = {"decision": plan.decision, "operation": plan.operation,
                           "protocol": plan.protocol, "reason": plan.reason}
        if name == "inventory":
            facts = inventory_evidence(row, hop, plan, report["rows"])
            if facts:
                result["stock_contract"] = facts
    return result


def compare_compatibility_strategies(run_id: str, order_id: str) -> dict:
    """Aggregate metrics by strategy over the selected batch, not the single order."""
    report, _ = find(run_id, order_id)
    fields = ("orders", "mixed", "mixed_correct", "S_pct", "silent", "hard", "blocked", "fallbacks")
    return {policy: {key: metrics[key] for key in fields} for policy, metrics in report["summary"].items()}


HISTORICAL = (get_order_status, get_order_trace, get_inventory_reservation, inspect_version_skew,
              recommend_fallback, compare_compatibility_strategies)
LIVE = (get_agent_versions, get_agent_card, get_cached_agent_card, compare_agent_cards)
