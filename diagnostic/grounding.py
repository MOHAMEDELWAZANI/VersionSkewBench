def inventory_evidence(row, hop, plan, rows):
    request = hop.get("request", {})
    versions = row["versions"]
    if not (row["bad_stock"] and row["answer"]["status"] == "confirmed"
            and row["reservation"] is None and versions["inventory"] == "v1/1.0"
            and versions["coordinator"] == "v2/1.0" and hop["protocol"] == "1.0"
            and hop["sent"] and plan.protocol == hop["protocol"]
            and request.get("skill") == "check" and request.get("reserve") is True
            and hop.get("reply", {}).get("available") is True
            and plan.decision == "fallback" and plan.operation == "hold_one"):
        return None
    sku = row["order"]["sku"]
    facts = dict(coordinator="V2", inventory="V1", protocol="1.0", skill="check",
                 reserve=True, available=True, sku=sku, reserved=None, remaining=row["stock"][sku])
    matches = [r for r in rows if r["policy"] == "fallback" and all(
        r[key] == row[key] for key in ("scenario", "stage", "versions", "order"))]
    if len(matches) == 1:
        other = matches[0]
        used = any(h["agent"] == "inventory" and h["sent"] and h["protocol"] == plan.protocol
                   and h.get("request", {}).get("skill") == plan.operation and "reply" in h
                   for h in other["answer"]["trace"])
        if used:
            facts["comparison"] = dict(status=other["answer"]["status"], verdict=other["verdict"],
                                       reserved=other["reservation"], remaining=other["stock"][sku])
    return facts


def verified_stock(facts, french):
    stock = f"{facts['sku']} = {facts['remaining']}"
    if french:
        proof = ("Coordinateur V2 et stock V1 communiquent en A2A 1.0. "
                 "En V1, check ignore reserve=true. La réponse available=true indique une "
                 f"disponibilité sans réservation. Stock restant : {stock}.")
        action = ("Pour les prochaines commandes, négocier hold_one avec le stock V1. "
                  "Vérifier les réservations et les paiements avant toute reprise.")
        limit = "Le repli est une comparaison entre exécutions. Le stock initial de la commande peut différer."
    else:
        proof = ("Coordinator V2 and inventory V1 both use A2A 1.0. "
                 "In V1, check ignores reserve=true. The available=true reply indicates "
                 f"availability without a reservation. Remaining stock is {stock}.")
        action = ("Negotiate hold_one with inventory V1 for future orders. "
                  "Check reservations and payments before any retry.")
        limit = "Fallback compares separate runs. Stock at the start of this order may differ."
    other = facts.get("comparison")
    if other:
        qty = (other["reserved"] or {}).get("qty", 0)
        label = "Avec hold_one" if french else "With hold_one"
        unit = "quantité réservée" if french else "reserved quantity"
        left = "stock restant" if french else "remaining stock"
        proof += f" {label} ({other['status']}), {unit} = {qty}, {left} = {other['remaining']}."
    else:
        limit = ("Aucune exécution comparable de hold_one disponible."
                 if french else "No matching hold_one run available.")
    return dict(diagnosis=proof, recommendation=action, limitations=limit)


STOCK_FIELDS = {
    "cause": ("Inventory failure mechanism", ["protocol_mismatch", "availability_only", "stock_exhausted"]),
    "sent_skill": ("Actual request.skill sent to inventory, not the intended operation",
                   ["check", "hold_one", "reserve_inventory_v2"]),
    "protocol": ("A2A protocol on the inventory hop", ["0.3", "1.0"]),
    "reservation": ("Ledger entry for the original order", ["present", "absent"]),
    "fallback": ("Inventory operation supported by the card for reservation",
                 ["check", "hold_one", "reserve_inventory_v2", "none"]),
    "comparison": ("Recorded paired order status, or unavailable without a matching run",
                   ["confirmed", "out_of_stock", "invalid", "unavailable", "other"]),
}


def validate_stock(claims, evidence):
    plan = evidence["recommend_fallback"]
    facts = plan["stock_contract"]
    paired = facts.get("comparison", {}).get("status", "unavailable")
    expected = dict(
        cause="availability_only",
        sent_skill=facts["skill"],
        protocol=facts["protocol"],
        reservation="absent" if facts["reserved"] is None else "present",
        fallback=plan["plans"]["inventory"]["operation"],
        comparison=paired if paired in STOCK_FIELDS["comparison"][1] else "other",
    )
    values = claims if isinstance(claims, dict) else {}
    errors = [key for key in expected if values.get(key) != expected[key]]
    if values.keys() - expected.keys():
        errors.append("unexpected_fields")
    safe = {key: value for key, value in values.items()
            if key in STOCK_FIELDS and value in STOCK_FIELDS[key][1]}
    return dict(schema="stock_v1", accepted=not errors, mismatches=errors, claims=safe)


def describe_finding(claims, french):
    skill = claims["sent_skill"]
    protocol = claims["protocol"]
    if french:
        return (f"Sur A2A {protocol}, le stock V1 a traité {skill} comme une consultation. "
                "Il a ignoré reserve=true et la commande a été confirmée sans réservation.")
    return (f"Over A2A {protocol}, inventory V1 treated {skill} as an availability check. "
            "It ignored reserve=true and the order was confirmed without a reservation.")
