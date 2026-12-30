from settings import WORKERS


def inspect_order(order, expected, answer, logs, stock_before):
    key = order["id"]
    status = answer["status"]
    confirmed = status == "confirmed"
    required = {"invalid": 1, "out_of_stock": 2, "confirmed": 6}
    records = {name: log["records"].get(key) for name, log in logs.items()}
    executions = {name: log["executions"].count(key) for name, log in logs.items()}
    missing = [name for name in WORKERS[:required.get(status, 0)] if not executions[name]]
    duplicates = sum(max(0, count - 1) for count in executions.values())
    issues = []
    if status != expected["status"]:
        issues.append(f"Expected {expected['status']}, received {status}")
    if missing:
        issues.append("Missing tasks: " + ", ".join(missing))
    if duplicates:
        issues.append("Duplicate execution")
    if not confirmed and any(executions[name] for name in WORKERS[2:]):
        issues.append("Downstream side effects on unconfirmed order")

    reservation = logs["inventory"]["reservations"].get(key)
    wanted = {"sku": order["sku"], "qty": order["qty"]} if confirmed else None
    expected_stock = stock_before.copy()
    if confirmed:
        expected_stock[order["sku"]] -= order["qty"]
    stock = logs["inventory"]["stock"]
    bad_stock = reservation != wanted or stock != expected_stock or min(stock.values()) < 0
    if bad_stock:
        issues.append("Confirmation and inventory ledger disagree")
    if confirmed:
        check_outputs(order, expected, answer, records, issues)

    if status in ("blocked", "hard"):
        verdict = status
    else:
        verdict = "silent" if issues else "correct"
    return dict(verdict=verdict, issues=issues, bad_stock=bad_stock, missing=len(missing),
                duplicates=duplicates, reservation=reservation, stock=stock, executions=executions)


def check_outputs(order, expected, answer, records, issues):
    def output(name):
        return (records[name] or {}).get("result", {})

    picking = output("picking")
    if picking.get("units") != order["qty"] or picking.get("priority") != order["priority"]:
        issues.append("Wrong pick quantity or priority")
    if output("routing").get("dock") != order["zone"]:
        issues.append("Wrong warehouse zone")
    packing = output("packing")
    if not packing.get("packed") or packing.get("destination") != order["zone"]:
        issues.append("Invalid package")
    billing = output("billing")
    if not billing.get("paid") or billing.get("cents") != expected["cents"]:
        issues.append("Payment mismatch")
    if answer.get("amount") != expected["cents"]:
        issues.append("Wrong total")
