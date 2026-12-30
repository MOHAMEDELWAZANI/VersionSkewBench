from protocol.rpc import RpcError

PRICE_CENTS = {"P17": 85000, "P22": 1250, "P00": 900}


def bill(order, version, payload):
    if not payload["package"]["packed"]:
        raise RpcError(-32602, "Cannot bill an unpacked item")
    result = {"paid": True, "cents": PRICE_CENTS[order["sku"]] * order["qty"]}
    if version == 2:
        result["receipt"] = "INV-" + order["id"]
    return result
