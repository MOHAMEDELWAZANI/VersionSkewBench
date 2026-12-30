def route(order, version, payload):
    zone = payload.get("aisle", "A")
    if version == 2:
        zone = payload.get("zone", zone)
    return {"dock": zone, "lane": f"{zone}-{order['sku']}"}
