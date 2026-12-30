def pick(order, version, payload):
    priority = "urgent" if payload.get("rush") else "normal"
    if version == 2:
        priority = payload.get("priority", priority)
    return {"pick": "PK-" + order["id"], "units": order["qty"], "priority": priority}
