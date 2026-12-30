CATALOG = {"P17": 1, "P22": 2, "P00": 0}


def validate(order, version):
    sku = order.get("sku", "")
    if version == 2 and isinstance(sku, str):
        sku = sku.strip().upper()
    quantity = order.get("qty")
    valid = (
        isinstance(sku, str) and sku in CATALOG
        and type(quantity) is int and quantity > 0
        and order.get("zone") in ("A", "B")
        and order.get("priority") in ("normal", "urgent")
    )
    return {"valid": valid, "sku": sku}
