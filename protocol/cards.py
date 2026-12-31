from settings import endpoint

SKILLS = {
    "coordinator": (["fulfill"], ["fulfill", "negotiate"]),
    "order": (["validate"], ["validate", "normalize_sku"]),
    "inventory": (["check", "hold_one"], ["check", "reserve_inventory_v2"]),
    "picking": (["pick"], ["pick", "priority"]),
    "routing": (["route"], ["route", "zone"]),
    "packing": (["pack"], ["pack", "package_label"]),
    "billing": (["bill"], ["bill", "receipt"]),
}


def agent_card(name, version, protocol):
    skills = SKILLS[name][version - 1]
    url = endpoint(name)
    card = {
        "name": name,
        "description": f"Warehouse {name} agent",
        "version": f"{version}.0.0",
        "capabilities": {"streaming": False, "pushNotifications": False},
        "defaultInputModes": ["application/json"],
        "defaultOutputModes": ["application/json"],
        "skills": [
            {"id": s, "name": s, "description": s.replace("_", " "), "tags": [name]}
            for s in skills
        ],
    }
    if name == "inventory" and version == 2:
        reserve = next(s for s in card["skills"] if s["id"] == "reserve_inventory_v2")
        reserve["description"] = "Reserve stock once per order ID. Also accepts check with reserve=true."
        reserve["examples"] = [
            '{"skill":"reserve_inventory_v2","order":{"id":"Amal","sku":"P17","qty":1}}',
            '{"skill":"check","reserve":true,"order":{"id":"Amal","sku":"P17","qty":1}}',
        ]
    if protocol == "0.3":
        card.update(url=url, protocolVersion="0.3.0", preferredTransport="JSONRPC")
    else:
        card["supportedInterfaces"] = [
            {"url": url, "protocolBinding": "JSONRPC", "protocolVersion": "1.0"}
        ]
    return card


def interface(card):
    if "supportedInterfaces" in card:
        for item in card["supportedInterfaces"]:
            if item["protocolBinding"] == "JSONRPC":
                return item["protocolVersion"], item["url"]
        return None, None
    if card.get("preferredTransport") == "JSONRPC":
        return ".".join(card["protocolVersion"].split(".")[:2]), card["url"]
    return None, None
