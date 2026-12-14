"""Pure Weekbook report builder: no network, deterministic given a snapshot.
Friendly check-up labels/thresholds are Weekbook's own rules, NOT CoinGecko
fields. Weekly profit/loss is never computed: the PnL endpoint is cumulative.
Check-up threshold approach adapted from our team's TailCheck (2026-12-11)."""
from __future__ import annotations
import hashlib, json, math
from collections import defaultdict
from datetime import datetime, timezone

from review import reconcile

RULES_VERSION="weekbook-rules-1.2.0"; MAX_CHECKUP=5
THIN_RESERVE_USD = 25_000
MAJORS={"So11111111111111111111111111111111111111112":"SOL",
        "11111111111111111111111111111111":"SOL",
        "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v":"USDC",
        "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB":"USDT"}
def _f(v):
    try:
        if v is None or v=="" or isinstance(v,bool): return None
        x=float(v); return x if math.isfinite(x) else None
    except (TypeError,ValueError,OverflowError): return None
def _ts(s):
    try:
        parsed=datetime.fromisoformat(str(s).replace("Z","+00:00"))
        return parsed.astimezone(timezone.utc) if parsed.tzinfo is not None else None
    except (TypeError,ValueError,OverflowError): return None
def snapshot_hash(s): return hashlib.sha256(json.dumps(s,sort_keys=True,separators=(",",":"),default=str).encode()).hexdigest()
def money(v):
    if v is None: return None
    a=abs(v); s=f"${a:,.0f}" if a>=100 else f"${a:,.2f}"
    return ("-"+s) if v<0 else s
def short(a): return f"{a[:4]}…{a[-4:]}" if a and len(a)>10 else a
def counted(n, noun): return f"{n} {noun}{'' if n == 1 else 's'}"

def in_window(rows, start, end):
    out=[]
    for r in rows:
        t=_ts(r.get("block_timestamp"))
        if t and start <= t <= end: out.append(r)
    return sorted(out, key=lambda r: _ts(r["block_timestamp"]), reverse=True)

def dedupe_transfers(transfers, trades):
    """A transfer whose tx_hash appears in trades was part of a swap (legs,
    fees, routing) and is never counted again. Missing hash = kept, flagged."""
    txs={t.get("tx_hash") for t in trades if t.get("tx_hash")}
    kept=[t for t in transfers if not t.get("tx_hash") or t["tx_hash"] not in txs]
    return kept, len(transfers)-len(kept)

def bought_tokens(trades):
    """Received side (to_token) outside SOL/USDC/USDT, by USD volume.
    Multi-hop intermediate major legs are excluded by the majors set."""
    agg=defaultdict(lambda: {"usd":0.0,"swaps":0,"unpriced":0})
    for t in trades:
        m=t.get("to_token_address")
        if not m or m in MAJORS: continue
        v=_f(t.get("volume_in_usd")); agg[m]["swaps"]+=1
        if v is None: agg[m]["unpriced"]+=1
        else: agg[m]["usd"]+=v
    return sorted(agg.items(), key=lambda kv:(-kv[1]["usd"],-kv[1]["swaps"]))

def checkup(mint, buy, meta, raw, now):
    meta=meta or {}; raw=raw or {}; info=raw.get("info") or {}; pools=raw.get("pools") or []
    ep=raw.get("endpoints") or {}; ft=raw.get("fetched") or {}; checks=[]; gaps=[]
    def add(name,label,tier,detail,section,field,value):
        checks.append({"check":name,"label":label,"tier":tier,"detail":detail,"value":value,
            "endpoint":ep.get(section) or f"/onchain/networks/solana/tokens/{mint}/{section}",
            "field":field,"fetched_at":ft.get(section)})

    reserve=_f(meta.get("total_reserve_in_usd"))
    if reserve is not None and reserve >= 0:
        source=meta.get("reserve_source") or {"endpoint":f"/onchain/networks/solana/tokens/{mint}",
                "field":"data.attributes.total_reserve_in_usd","fetched_at":ft.get("token")}
        description="in reported token reserves"
    else:
        values=(_f(p.get("reserve_in_usd")) for p in pools)
        reserve=max((v for v in values if v is not None and v>=0),default=None)
        source={"endpoint":ep.get("pools") or f"/onchain/networks/solana/tokens/{mint}/pools",
                "field":"max(data[].attributes.reserve_in_usd) on page 1","fetched_at":ft.get("pools")}
        description="in the largest pool on page 1"
    if reserve is None:
        label,tier="Couldn't verify","unknown"
        gaps.append("pool size")
    elif reserve<THIN_RESERVE_USD: label,tier="Thin market","headsup"
    elif reserve<100000: label,tier="Small market","caution"
    else: label,tier="Larger reserves","typical"
    checks.append({"check":"Pool reserves","label":label,"tier":tier,"value":reserve,
                   "detail":f"{money(reserve)} {description}" if reserve is not None else "Pool size unavailable",
                   **source})
    holders=info.get("holders") or {}; top10=_f((holders.get("distribution_percentage") or {}).get("top_10"))
    hu=_ts(holders.get("last_updated") or (raw.get("top_holders") or {}).get("last_updated_at"))
    # The report window ends at the start of the current minute.
    if top10 is None or not 0<=top10<=100 or not hu or not -60<=(now-hu).total_seconds()<=86400:
        add("Who holds it","Couldn't verify","unknown","Holder split or its freshness could not be verified","info","data.attributes.holders.distribution_percentage.top_10",None)
        gaps.append("holder split or its freshness")
    elif top10>=50: add("Who holds it","Top-heavy","headsup",f"Top 10 wallets hold {top10:.0f}%","info","data.attributes.holders.distribution_percentage.top_10",top10)
    elif top10>=25: add("Who holds it","Fairly concentrated","caution",f"Top 10 wallets hold {top10:.0f}%","info","data.attributes.holders.distribution_percentage.top_10",top10)
    else: add("Who holds it","Widely held","typical",f"Top 10 wallets hold {top10:.0f}%","info","data.attributes.holders.distribution_percentage.top_10",top10)
    ma,fa=info.get("mint_authority"),info.get("freeze_authority")
    controls="data.attributes.mint_authority / freeze_authority"
    if ma=="yes" or fa=="yes":
        if ma==fa: detail="Minting and token-account freezing are enabled"
        elif ma=="yes": detail="More tokens can be minted"
        else: detail="Token accounts can be frozen"
        add("Mint controls","Enabled","headsup",detail,"info",controls,f"{ma}/{fa}")
    elif ma==fa=="no":
        add("Mint controls","Both off","typical","No mint or freeze authority reported","info",controls,"no/no")
    else:
        add("Mint controls","Couldn't verify","unknown","Permissions unavailable","info",controls,f"{ma}/{fa}")
    if ma not in ("yes","no") or fa not in ("yes","no"): gaps.append("mint or freeze authority")
    ages=[(now-t).total_seconds()/86400 for t in (_ts(p.get("pool_created_at")) for p in pools) if t and t<=now]
    age=max(ages) if ages else None
    if age is not None and age<7:
        add("How new it is","Brand new","caution",f"Oldest pool on page 1 is {age:.1f} days old","pools","data[].attributes.pool_created_at",round(age,2))
    tiers=[c["tier"] for c in checks]
    if "headsup" in tiers: overall,tier=f"Heads up · {tiers.count('headsup')} item{'s' if tiers.count('headsup')>1 else ''}","headsup"
    elif "caution" in tiers: overall,tier="Worth a closer look","caution"
    elif "unknown" in tiers: overall,tier="Partially checked","unknown"
    else: overall,tier="No flags found","typical"
    flagged=[c for c in checks if c["tier"] in ("headsup","caution")]
    if flagged:
        take=" ".join(c["detail"]+"." for c in flagged[:2])
    elif tier=="typical":
        take="Nothing in the checks stood out. This is not a safety guarantee."
    else:
        take="Some checks could not be verified."
    return {"mint":mint,"name":meta.get("name"),"symbol":meta.get("symbol") or short(mint),
        "bought_usd":round(buy["usd"],2) if buy.get("unpriced",0)<buy["swaps"] else None,
        "buy_swaps":buy["swaps"],"unpriced_legs":buy.get("unpriced",0),"overall":overall,"tier":tier,
        "checks":checks,"takeaway":take,"gaps":gaps,"pools_on_page_1":len(pools),
        "note":"Labels are Weekbook's own rules, not CoinGecko fields. Holder split may include exchange or trading-pool wallets."}

def build(snap, now=None):
    now=now or _ts(snap["window"]["end"]) or datetime.now(timezone.utc)
    start,end=_ts(snap["window"]["start"]),_ts(snap["window"]["end"])
    ep,ft=snap["endpoints"],snap["fetched"]; gaps=list(snap.get("gaps") or [])
    trades=in_window(snap.get("trades") or [],start,end)
    transfers_all=in_window(snap.get("transfers") or [],start,end)
    transfers,removed=dedupe_transfers(transfers_all,trades)
    meta=snap.get("token_meta") or {}
    def sym(m,row=None):
        return MAJORS.get(m) or (meta.get(m) or {}).get("symbol") or (row or {}).get("symbol") or short(m or "?")
    def price(m):
        return _f((meta.get(m) or {}).get("price_usd"))
    trunc=bool(snap.get("trades_truncated")); ttrunc=bool(snap.get("transfers_truncated"))
    if trunc: gaps.append(f"There may be more swaps than we loaded ({counted(len(trades), 'leg')} shown). Older legs may be missing.")
    if ttrunc: gaps.append("Direct transfers hit our loading limit, so the oldest transfers this week may be missing.")
    if trunc and transfers: gaps.append("Because earlier swaps were not loaded, some older direct transfers might really be part of swaps we could not see.")
    vols=[_f(t.get("volume_in_usd")) for t in trades]; priced=[v for v in vols if v is not None]
    unpriced_swaps=len(vols)-len(priced)
    if unpriced_swaps: gaps.append(f"We excluded {counted(unpriced_swaps, 'swap leg')} without a reliable dollar value from dollar totals (never counted as $0).")
    swap_rows=[{"time":t.get("block_timestamp"),"kind":t.get("kind"),"dex":t.get("pool_dex"),
        "from_symbol":sym(t.get("from_token_address")),"to_symbol":sym(t.get("to_token_address")),
        "from_mint":t.get("from_token_address"),"to_mint":t.get("to_token_address"),
        "from_amount":_f(t.get("from_token_amount")),"to_amount":_f(t.get("to_token_amount")),
        "usd":_f(t.get("volume_in_usd")),"tx_hash":t.get("tx_hash"),
        "source":{"endpoint":ep["trades"],"field":"data[].attributes.volume_in_usd","fetched_at":ft["trades"]}} for t in trades]
    # Several legs can share a transaction. Summing them would overstate the largest swap.
    largest_leg=max((r for r in swap_rows if r["usd"] is not None), key=lambda r:r["usd"], default=None)
    # transfers: current-price value only, clearly labelled; hide dust/spam < $1 or unpriced in main list
    trows=[]
    for t in transfers:
        p=price(t.get("token_address")); amt=_f(t.get("amount"))
        if t.get("token_address") in ("11111111111111111111111111111111",): p=p or price("So11111111111111111111111111111111111111112")
        usd=amt*p if (amt is not None and p is not None) else None
        trows.append({"time":t.get("block_timestamp"),"direction":t.get("direction"),
            "symbol":sym(t.get("token_address"),t),"name":t.get("name"),"mint":t.get("token_address"),
            "amount":amt,"usd_at_todays_price":usd,"counterparty":t.get("from_address") if t.get("direction")=="in" else t.get("to_address"),
            "tx_hash":t.get("tx_hash"),"source":{"endpoint":ep["transfers"],"field":"data[].attributes.amount (USD uses today's token price)","fetched_at":ft["transfers"]}})
    shown=[r for r in trows if r["usd_at_todays_price"] is not None and r["usd_at_todays_price"]>=1]
    hidden=len(trows)-len(shown)
    if hidden: gaps.append(f"We hid {counted(hidden, 'transfer')} from the main list and totals because the value was under $1 at report-time prices or unavailable.")
    if any(not row["tx_hash"] for row in swap_rows+trows):
        gaps.append("Records without a transaction hash cannot be matched. Each such swap leg counts separately and unmatched transfers are retained.")
    if removed: gaps.append("Transfers sharing a transaction with a swap are treated as part of that swap; a separate payment bundled into the same transaction would be excluded too.")
    gaps.append("Check-up figures are current observations, not conditions at the moment of a swap.")
    gaps.append("Transfer dollar values use prices at report time — CoinGecko's transfer feed has amounts, not prices at the time.")
    ins=[r for r in shown if r["direction"]=="in"]; outs=[r for r in shown if r["direction"]=="out"]
    bal=snap.get("balances") or {}; holdings=[]
    if not isinstance(bal, dict) or not isinstance(bal.get("balances", []), list):
        bal = {}
        gaps.append("Balance list unavailable.")
    for b in bal.get("balances") or []:
        if not isinstance(b, dict):
            gaps.append("An unreadable holding was skipped.")
            continue
        amount, usd = _f(b.get("balance")), _f(b.get("value_usd"))
        reserve = _f(b.get("total_reserve_in_usd"))
        review = []
        if amount is not None and amount > 0:
            if usd is None: review.append("unvalued")
            if reserve is not None and 0 <= reserve < THIN_RESERVE_USD: review.append("thin_reserve")
        holdings.append({"symbol":b.get("symbol") or short(b.get("address") or "?"),"name":b.get("name"),
            "mint":b.get("address"),"amount":amount,"usd":usd,
            "total_reserve_in_usd":reserve,"review_reasons":review,
            "price_usd":_f(b.get("price_usd")),"h24_change_pct":_f(b.get("h24_price_change_percentage")),
            "source":{"endpoint":ep["balances"],"field":"data.attributes.balances[].value_usd","fetched_at":ft["balances"]}})
    holdings.sort(key=lambda h:-(h["usd"] or 0))
    total=_f(bal.get("total_value_usd"))
    fallback=total is None
    if fallback:
        known=[h["usd"] for h in holdings if h["usd"] is not None]
        if known: total=sum(known)
        elif bal.get("balances")==[]: total=0.0
    total=round(total,2) if total is not None else None
    unpriced_hold=[h for h in holdings if h["usd"] is None]
    if unpriced_hold: gaps.append(f"CoinGecko did not provide a dollar value for {counted(len(unpriced_hold),'holding')}.")
    dust=[h for h in holdings if h["usd"] is not None and h["usd"]<1]
    buys=bought_tokens(trades); checked=snap.get("checkups") or {}
    checkups=[checkup(m,b,meta.get(m),checked.get(m),now) for m,b in buys[:MAX_CHECKUP] if m in checked]
    if len(buys)>MAX_CHECKUP: gaps.append(f"The check-up covers up to {MAX_CHECKUP} of the {len(buys)} smaller tokens received, ranked by reported volume.")
    if len(checkups)<min(len(buys), MAX_CHECKUP):
        gaps.append("Some smaller tokens received are missing check-up data. Missing checks do not count as a pass.")
    for c in checkups:
        if c["gaps"]: gaps.append(f"For {c['symbol']}, we could not verify: {', '.join(c['gaps'])}.")
    pnl=snap.get("pnl") or {}
    alltime={"realized_usd":_f(pnl.get("total_realized_pnl_usd")),"unrealized_usd":_f(pnl.get("total_unrealized_pnl_usd")),
        "tokens":pnl.get("total_tokens"),"label":"ALL-TIME · NOT THIS WEEK",
        "note":"This covers the wallet's full tracked history, not the last 7 days. Weekbook does not estimate 7-day profit or loss. Transfers in/out or older untracked trades can make it incomplete.",
        "source":{"endpoint":ep["pnl"],"field":"data.attributes.total_realized_pnl_usd / total_unrealized_pnl_usd","fetched_at":ft["pnl"]}}
    if not pnl: gaps.append("All-time profit & loss is not available for this wallet right now.")
    gaps.append("Weekly profit/loss is intentionally omitted: cost basis a week ago is not in this data, and a made-up number would be worse than none.")
    pre="at least " if trunc else ""
    volume_pre="at least " if trunc or unpriced_swaps else ""
    metrics={}
    def metric(n,v,sec,field,formula=None):
        metrics[n]={"value":v,"endpoint":ep[sec],"field":field,"fetched_at":ft[sec],**( {"formula":formula} if formula else {})}; return v
    swap_count=len({t.get("tx_hash") for t in trades if t.get("tx_hash")})+sum(1 for t in trades if not t.get("tx_hash"))
    metric("swap_count",swap_count,"trades","data[].attributes.tx_hash","distinct transactions in 7-day window; a routed swap can have several legs"+(" (truncated)" if trunc else ""))
    metric("swap_legs",len(trades),"trades","data[]","reported trade rows (legs)")
    metric("swap_usd",round(sum(priced),2) if priced else None,"trades","data[].attributes.volume_in_usd","sum of reported leg volume; routed swaps can count capital on more than one leg; unpriced excluded")
    metric("direct_transfers_shown",len(shown),"transfers","data[]","after tx_hash dedupe vs swaps, >=$1 at report-time prices")
    metric("swap_transfers_removed",removed,"transfers","data[].attributes.tx_hash","transfers sharing a tx_hash with a swap")
    metric("received_usd_today",round(sum(r['usd_at_todays_price'] for r in ins),2),"transfers","data[].attributes.amount","amount x today's price")
    metric("sent_usd_today",round(sum(r['usd_at_todays_price'] for r in outs),2),"transfers","data[].attributes.amount","amount x today's price")
    metric("largest_swap_leg_usd",largest_leg["usd"] if largest_leg else None,"trades","data[].attributes.volume_in_usd",
           "largest single priced leg loaded in the window, without summing routed legs")
    if fallback:
        metric("holdings_usd",total,"balances","data.attributes.balances[].value_usd","sum of known balances, unavailable if all are unpriced or balances are missing")
    else:
        metric("holdings_usd",total,"balances","data.attributes.total_value_usd")
    known_list=isinstance(bal.get("balances"),list)
    metric("holdings_to_review",sum(bool(h["review_reasons"]) for h in holdings) if known_list else None,"balances",
           "data.attributes.balances[] · balance, value_usd, total_reserve_in_usd",
           f"positive balance with no USD value or reported reserves below ${THIN_RESERVE_USD:,}. Each holding counted once.")
    metric("holdings_count",len(holdings) if known_list else None,"balances","data.attributes.balances[]")
    metric("smaller_tokens_bought",len(buys),"trades","data[].attributes.to_token_address","distinct received tokens outside SOL/USDC/USDT")
    # Three sentences in the report and Markdown. A missing check is not a clean check.
    dates = f"{start.strftime('%b %-d')} to {end.strftime('%b %-d')}"
    if holdings:
        value = f"{money(total)} across " if total is not None else ""
        holding_line = f"The returned balances show {value}{counted(len(holdings), 'token')}"
        top = holdings[0]
        if total and top["usd"] and 0 < top["usd"] <= total:
            holding_line += f", led by {top['symbol']} ({top['usd']/total*100:.0f}% of reported value)"
        elif total is None:
            holding_line += " with no reported dollar value"
    elif bal.get("balances")==[]:
        holding_line = "The balance snapshot shows no tokens"
    else:
        holding_line = "Current holdings are unavailable"

    if trades:
        hero = pre + counted(swap_count, "swap")
        sub = counted(len(trades), "reported leg")
        if priced:
            sub += f" · {volume_pre}{money(sum(priced))} in reported volume"
        activity = f"From {dates}, this wallet made {pre}{counted(swap_count, 'swap')} ({counted(len(trades), 'reported leg')})"
        if priced:
            activity += f" with {volume_pre}{money(sum(priced))} in reported volume"
    elif shown:
        hero, sub = counted(len(shown), "direct transfer")+" shown", "No swaps loaded"
        activity = f"From {dates}, we found no swaps in the loaded records"
    else:
        hero, sub = ("Small or unpriced transfers" if transfers else "A quiet week"), "No swaps or direct transfers shown"
        if transfers or trunc or ttrunc:
            activity = f"From {dates}, we found no swaps or direct transfers to display in the loaded records"
        else:
            activity = f"From {dates}, nothing moved in the available records (no swaps or direct transfers)"

    bits = []
    if ins: bits.append(f"received {money(metrics['received_usd_today']['value'])}")
    if outs: bits.append(f"sent {money(metrics['sent_usd_today']['value'])}")
    if bits:
        transfer_line = f"The wallet {' and '.join(bits)} across {counted(len(ins)+len(outs), 'direct transfer')} shown at report-time prices"
    elif shown:
        transfer_line = "We could not verify which way the direct transfers went"
    elif trades or transfers:
        transfer_line = "No direct transfers with a known value of at least $1 appear at report-time prices"
    else:
        transfer_line = "There are no smaller tokens received to check in these records"

    heads = sum(c["tier"]=="headsup" for c in checkups)
    if buys:
        if checkups:
            scope = counted(len(buys), "smaller token")
            if len(buys)>len(checkups): scope = f"{len(checkups)} of {scope}"
            result = f"we checked {scope}"
            if heads: result += f" ({heads} flagged “Heads up”)"
        else:
            result = f"check-up data is missing for {counted(len(buys), 'smaller token')} received"
        transfer_line += f", and {result}"
    sentences = [activity+".", transfer_line+".", holding_line+"."]
    report = {"rules_version":RULES_VERSION,"window":snap["window"],"hero":hero,"hero_sub":sub,
        "sentences":sentences,"metrics":metrics,"swaps":swap_rows,"swaps_truncated":trunc,
        "transfers":shown,"all_direct_transfers":trows,"transfers_hidden":hidden,"swap_transfers_removed":removed,
        "holdings":holdings,"holdings_usd":total,"dust_holdings":len(dust),
        "largest_swap_leg":largest_leg,"transfers_truncated":ttrunc,
        "checkups":checkups,"smaller_tokens_bought":len(buys),"all_time_pnl":alltime,"gaps":gaps}
    report["review"] = reconcile(report, MAJORS)
    return report
