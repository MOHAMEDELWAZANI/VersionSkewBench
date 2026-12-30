def percent(count, total):
    return round(100 * count / total, 2) if total else None


def summarize(rows):
    mixed = [r for r in rows if r["mixed"]]
    traces = [hop for r in rows for hop in r["answer"]["trace"]]
    counts = {v: sum(r["verdict"] == v for r in rows)
              for v in ("correct", "hard", "blocked", "silent")}
    recoveries = [r["recovery_ms"] for r in rows if r.get("recovery_ms") is not None]
    return {
        "orders": len(rows), **counts,
        "correct_pct": percent(counts["correct"], len(rows)),
        "confirmed_pct": percent(sum(r["answer"]["status"] == "confirmed" for r in rows), len(rows)),
        "mixed": len(mixed),
        "mixed_correct": sum(r["verdict"] == "correct" for r in mixed),
        "S_pct": percent(sum(r["verdict"] == "correct" for r in mixed), len(mixed)),
        "bad_reservations": sum(r["bad_stock"] for r in rows),
        "duplicates": sum(r["duplicates"] for r in rows),
        "lost": sum(r["missing"] for r in rows),
        "protocol_errors": sum(r["answer"].get("code") in (-32009, -32601, -32602, -32006) for r in rows),
        "negotiation_failures": counts["blocked"],
        "failed_delegations": sum(h["sent"] and "reply" not in h for h in traces),
        "fallbacks": sum(h["decision"] == "fallback" for h in traces),
        "messages": 2 * sum(h["sent"] for h in traces),
        "card_reads": sum(r["answer"]["discoveries"] for r in rows),
        "llm_tokens": 0,
        "observed_recoveries": len(recoveries),
        "upgrades": sum(r["transition"] for r in rows),
        "mean_recovery_ms": round(sum(recoveries) / len(recoveries), 2) if recoveries else None,
    }
