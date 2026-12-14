"""Join only by full mint and transaction signature. Indices refer to report order."""
from collections import defaultdict


def reconcile(report, majors):
    swaps = report["swaps"]
    groups, by_hash = [], {}
    appearances = defaultdict(list)
    labels, balances = {}, defaultdict(list)
    checks = {c["mint"]: c for c in report["checkups"] if c.get("mint")}
    for index, row in enumerate(swaps):
        signature = row.get("tx_hash")
        if not isinstance(signature, str) or not signature.strip():
            signature = None
        if not signature or signature not in by_hash:
            if signature:
                by_hash[signature] = len(groups)
            groups.append({"tx_hash": signature, "legs": []})
        group = groups[by_hash[signature]] if signature else groups[-1]
        group["legs"].append(index)

    for i, group in enumerate(groups):
        counts = defaultdict(lambda: {"received": 0, "sent": 0})
        for index in group["legs"]:
            row = swaps[index]
            for side, direction in (("from", "sent"), ("to", "received")):
                mint = row.get(side + "_mint")
                if mint:
                    labels.setdefault(mint, row.get(side + "_symbol"))
                    counts[mint][direction] += 1
        for mint, sides in counts.items():
            appearances[mint].append({
                "group": i, **sides,
                "both_sides": bool(sides["received"] and sides["sent"]) if group["tx_hash"] else None,
            })

    for h in report["holdings"]:
        if h.get("mint"):
            balances[h["mint"]].append(h)
            labels.setdefault(h["mint"], h["symbol"])
    available = report["metrics"]["holdings_count"]["value"] is not None
    tokens = []
    for mint, symbol in labels.items():
        history = appearances[mint]
        matches = balances[mint]
        reasons = sorted({r for h in matches for r in h["review_reasons"]})
        incoming = sum(a["received"] for a in history)
        receiving = [a for a in history if a["received"]]
        known_receipts = [a for a in receiving if a["both_sides"] is not None]
        if (mint in majors or not history) and not reasons:
            continue
        matched = matches[0] if len(matches) == 1 and available else None
        amount = matched["amount"] if matched else None
        state = "unknown"
        if available and not matches:
            state = "not_returned"
        elif amount is not None and amount >= 0:
            state = "positive" if amount > 0 else "zero"
        tier = checks.get(mint, {}).get("tier")
        flagged = tier == "headsup"
        if state == "unknown":
            action = "Verify the balance for this mint"
        elif state == "positive":
            action = "Inspect the returned balance"
        else:
            action = "Inspect the swap records"
        tokens.append({
            "mint": mint, "symbol": symbol, "appearances": history,
            "received_legs": incoming, "sent_legs": sum(a["sent"] for a in history),
            "received_transactions": len(known_receipts),
            "unmatched_receipts": len(receiving) - len(known_receipts),
            "both_sides_count": sum(a["both_sides"] for a in known_receipts),
            "balance": {"status": state, "amount": amount,
                        "usd": matched["usd"] if matched else None,
                        "matches": len(matches)},
            "check_tier": tier, "holding_reasons": reasons,
            "needs_review": flagged or bool(reasons), "next_step": action,
        })

    # The main transfer totals stay unchanged. Expose omitted rows separately
    # so each quiet period and export position can be verified without a guess.
    omitted = []
    for pos, row in enumerate(report["all_direct_transfers"], 2 + len(swaps)):
        value = row["usd_at_todays_price"]
        if value is None or value < 1:
            omitted.append({"csv_row": pos, **{k: row.get(k) for k in (
                "time", "mint", "symbol", "tx_hash", "amount", "direction", "usd_at_todays_price")}})
    return {"transactions": groups, "tokens": tokens, "omitted_transfers": omitted,
            "review_count": sum(t["needs_review"] for t in tokens),
            "flagged_in_balances": sum(t["check_tier"] == "headsup" and
                                       t["balance"]["status"] == "positive" for t in tokens),
            "balance_fetched_at": report["metrics"]["holdings_count"].get("fetched_at"),
            "balances_available": available, "balance_page_limit": 1,
            "partial_swaps": report["swaps_truncated"]}
