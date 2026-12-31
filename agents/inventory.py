from agents.order import CATALOG
from protocol.rpc import RpcError


class Inventory:
    def __init__(self):
        self.stock = CATALOG.copy()
        self.reservations = {}

    def allocate(self, order, version, payload):
        sku, qty = order["sku"], order["qty"]
        if sku not in self.stock or type(qty) is not int or qty < 1:
            raise RpcError(-32602, "Invalid stock request")
        if order["id"] in self.reservations:
            if self.reservations[order["id"]] != {"sku": sku, "qty": qty}:
                raise RpcError(-32602, "Order ID reused for another reservation")
            return {"available": True}
        if self.stock[sku] < qty:
            return {"available": False}
        reserve = payload["skill"] == "hold_one" or (
            version == 2 and (payload["skill"] == "reserve_inventory_v2" or payload.get("reserve") is True)
        )
        if reserve:
            self.stock[sku] -= qty
            self.reservations[order["id"]] = {"sku": sku, "qty": qty}
        return {"available": True}
