from dataclasses import dataclass

from protocol.cards import interface
from settings import endpoint

POLICIES = ("none", "protocol", "card", "fallback")
DEFAULT = {"order": "validate", "picking": "pick", "routing": "route",
           "packing": "pack", "billing": "bill"}


@dataclass
class Plan:
    decision: str
    protocol: str
    operation: str
    reason: str = ""


def requested(target, version, order):
    if target == "inventory":
        return "reserve_inventory_v2" if version == 2 else "hold_one"
    if target == "picking" and version == 2 and order["priority"] == "urgent":
        return "priority"
    if target == "routing" and version == 2 and order["zone"] != "A":
        return "zone"
    return DEFAULT[target]


def choose(target, wanted, card, policy, *, recorded_url=None):
    wire, url = interface(card)
    if policy == "none":
        return Plan("unchecked", "1.0", wanted)
    if url != (recorded_url or endpoint(target)) or wire not in ("1.0", "0.3"):
        return Plan("incompatible", "1.0", wanted, "No known JSON-RPC interface")
    if wire != "1.0" and policy != "fallback":
        return Plan("incompatible", wire, wanted, "Protocol differs")
    if policy == "protocol":
        return Plan("compatible", wire, wanted, "Protocol only")

    skills = {s["id"] for s in card["skills"]}
    if not isinstance(card.get("capabilities"), dict) or "application/json" not in card["defaultInputModes"]:
        return Plan("incompatible", wire, wanted, "Missing JSON support or capabilities")
    if "application/json" not in card["defaultOutputModes"]:
        return Plan("incompatible", wire, wanted, "Missing JSON response mode")
    if wanted in skills:
        if wire == "0.3":
            return Plan("fallback", wire, wanted, "Use legacy message/send")
        return Plan("compatible", wire, wanted)

    alternatives = {"hold_one": "reserve_inventory_v2", "reserve_inventory_v2": "hold_one",
                    "priority": "pick", "zone": "route"}
    alternative = alternatives.get(wanted)
    if policy == "fallback" and alternative in skills:
        return Plan("fallback", wire, alternative, f"{wanted} → {alternative}")
    if wanted in ("priority", "zone", "reserve_inventory_v2"):
        return Plan("unsafe", wire, wanted, f"May silently ignore {wanted}")
    return Plan("incompatible", wire, wanted, f"Missing skill {wanted}")


def payload_for(operation, order, extra):
    payload = {"skill": operation, "order": order, **extra}
    if operation == "reserve_inventory_v2":
        payload.update(skill="check", reserve=True)
    elif operation == "priority":
        payload.update(skill="pick", priority=order["priority"])
    elif operation == "pick":
        payload.update(rush=order["priority"] == "urgent")
    elif operation == "zone":
        payload.update(skill="route", zone=order["zone"])
    elif operation == "route":
        payload.update(aisle=order["zone"])
    return payload
