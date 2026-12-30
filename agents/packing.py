def pack(order, version, payload):
    pick = payload["picked"]
    routed = payload["routed"]
    valid = (
        pick["pick"] == "PK-" + order["id"]
        and pick["units"] == order["qty"]
        and routed["lane"] == routed["dock"] + "-" + order["sku"]
    )
    result = {"packed": valid, "units": pick["units"], "destination": routed["dock"]}
    if version == 2:
        result["label"] = order["id"] + "-" + routed["lane"]
    return result
