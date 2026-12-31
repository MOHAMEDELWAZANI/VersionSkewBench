import os
from uuid import uuid4

from protocol import legacy
from settings import CARDS, endpoint

SKILLS = {
    "diagnose_order_failure": "Investigate an audited warehouse order",
    "diagnose_silent_failure": "Check a technical success against the business audit",
    "inspect_version_skew": "Inspect versions and cached metadata at one stage",
    "analyze_agent_compatibility": "Review protocol and operation mismatches",
    "compare_compatibility_strategies": "Compare the policies in one batch",
    "explain_experiment": "Explain the experiment from recorded outcomes",
    "recommend_fallback": "Recommend a known compatible operation",
    "generate_diagnostic_report": "Produce a structured report with evidence",
}


def enabled():
    return os.getenv("DIAGNOSTIC_ENABLED", "true").lower() == "true"


def delegate(link, command):
    if not enabled():
        return 503, {"error": "Diagnostics disabled"}
    action = command["action"]
    if action == "start":
        skill = command["skill"]
        card = link("diagnostic", CARDS, protocol="0.3")
        if (card.get("url") != endpoint("diagnostic") or card.get("protocolVersion") != "0.3.0"
                or skill not in SKILLS or skill not in {s["id"] for s in card["skills"]}):
            return 409, {"error": "Incompatible diagnostic agent"}
        packet = legacy.request(str(uuid4()), {k: v for k, v in command.items() if k != "action"})
    else:
        method = {"get": "tasks/get", "cancel": "tasks/cancel"}[action]
        packet = {"jsonrpc": "2.0", "id": str(uuid4()), "method": method,
                  "params": {"id": command["id"]}}
    response = link("diagnostic", "/rpc", packet, "0.3")
    if response.get("id") != packet["id"] or response.get("jsonrpc") != "2.0":
        return 502, {"error": "Invalid A2A response"}
    if "error" in response:
        return 400, {"error": response["error"]["message"]}
    return 200, response["result"]
