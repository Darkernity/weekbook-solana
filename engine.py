"""Pure Weekbook report builder: no network, deterministic given a snapshot.
Friendly check-up labels/thresholds are Weekbook's own rules, NOT CoinGecko
fields. Weekly profit/loss is never computed: the PnL endpoint is cumulative.
Check-up threshold approach adapted from our team's TailCheck (2026-12-11)."""
from __future__ import annotations
import hashlib, json, math
from collections import defaultdict
from datetime import datetime, timezone

RULES_VERSION="weekbook-rules-1.0.0"; MAX_CHECKUP=5
MAJORS={"So11111111111111111111111111111111111111112":"SOL",
        "11111111111111111111111111111111":"SOL",
        "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v":"USDC",
        "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB":"USDT"}
def _f(v):
    try:
        if v is None or v=="": return None
        x=float(v); return x if math.isfinite(x) else None
    except (TypeError,ValueError): return None
def _ts(s):
    try: return datetime.fromisoformat(str(s).replace("Z","+00:00"))
    except Exception: return None
def snapshot_hash(s): return hashlib.sha256(json.dumps(s,sort_keys=True,separators=(",",":"),default=str).encode()).hexdigest()
def money(v):
    if v is None: return None
    a=abs(v); s=f"${a:,.0f}" if a>=100 else f"${a:,.2f}"
    return ("-"+s) if v<0 else s
def short(a): return f"{a[:4]}…{a[-4:]}" if a and len(a)>10 else a

def in_window(rows, start, end):
    out=[]
    for r in rows:
        t=_ts(r.get("block_timestamp"))
        if t and start <= t <= end: out.append(r)
    return sorted(out, key=lambda r: r.get("block_timestamp") or "", reverse=True)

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
    reserve=_f(meta.get("total_reserve_in_usd"))
    if reserve is None and pools: reserve=max((_f(p.get("reserve_in_usd")) or 0) for p in pools) or None
    def add(name,label,tier,detail,section,field,value):
        checks.append({"check":name,"label":label,"tier":tier,"detail":detail,"value":value,
            "endpoint":ep.get(section) or f"/onchain/networks/solana/tokens/{mint}",
            "field":field,"fetched_at":ft.get(section)})
    if reserve is None:
        add("Ease of selling","Couldn't verify","unknown","Pool size unavailable","pools","data.attributes.total_reserve_in_usd",None); gaps.append("pool size")
    elif reserve<25000: add("Ease of selling","Thin market","headsup",f"{money(reserve)} ready in pools","pools","data.attributes.total_reserve_in_usd",reserve)
    elif reserve<100000: add("Ease of selling","Small market","caution",f"{money(reserve)} ready in pools","pools","data.attributes.total_reserve_in_usd",reserve)
    else: add("Ease of selling","Active market","typical",f"{money(reserve)} ready in pools","pools","data.attributes.total_reserve_in_usd",reserve)
    holders=info.get("holders") or {}; top10=_f((holders.get("distribution_percentage") or {}).get("top_10"))
    hu=_ts(holders.get("last_updated") or (raw.get("top_holders") or {}).get("last_updated_at"))
    if hu and (now-hu).total_seconds()>86400: gaps.append("holder split is over a day old, so it is not scored"); top10=None
    if top10 is None:
        add("Who holds it","Couldn't verify","unknown","Holder split unavailable or stale","info","data.attributes.holders.distribution_percentage.top_10",None)
        if "holder split is over a day old, so it is not scored" not in gaps: gaps.append("holder split")
    elif top10>=50: add("Who holds it","Top-heavy","headsup",f"Top 10 wallets hold {top10:.0f}%","info","data.attributes.holders.distribution_percentage.top_10",top10)
    elif top10>=25: add("Who holds it","Fairly concentrated","caution",f"Top 10 wallets hold {top10:.0f}%","info","data.attributes.holders.distribution_percentage.top_10",top10)
    else: add("Who holds it","Widely held","typical",f"Top 10 wallets hold {top10:.0f}%","info","data.attributes.holders.distribution_percentage.top_10",top10)
    ma,fa=info.get("mint_authority"),info.get("freeze_authority")
    if ma not in ("yes","no") or fa not in ("yes","no"):
        add("Creator controls","Couldn't verify","unknown","Creator permissions unavailable","info","data.attributes.mint_authority / freeze_authority",f"{ma}/{fa}"); gaps.append("creator controls")
    elif ma=="yes" and fa=="yes": add("Creator controls","Can print & freeze","headsup","Creator holds both controls","info","data.attributes.mint_authority / freeze_authority","yes/yes")
    elif ma=="yes": add("Creator controls","Can print more","headsup","Creator can make new coins","info","data.attributes.mint_authority","yes")
    elif fa=="yes": add("Creator controls","Can pause wallets","headsup","Creator can freeze wallets","info","data.attributes.freeze_authority","yes")
    else: add("Creator controls","Supply locked","typical","Can't print or freeze","info","data.attributes.mint_authority / freeze_authority","no/no")
    ages=[(now-t).total_seconds()/86400 for t in (_ts(p.get("pool_created_at")) for p in pools) if t]
    age=max(ages) if ages else None
    if age is not None and age<7:
        add("How new it is","Brand new","caution",f"Oldest pool is {age:.1f} days old","pools","data[].attributes.pool_created_at",round(age,2))
    tiers=[c["tier"] for c in checks]
    if "headsup" in tiers: overall,tier=f"Heads up · {tiers.count('headsup')} item{'s' if tiers.count('headsup')>1 else ''}","headsup"
    elif "caution" in tiers: overall,tier="Worth a closer look","caution"
    elif "unknown" in tiers: overall,tier="Partially checked","unknown"
    else: overall,tier="No flags found","typical"
    flagged=[c for c in checks if c["tier"] in ("headsup","caution")]
    take=(" ".join(c["detail"]+"." for c in flagged[:2])+" That does not mean it is a bad coin — it means size and timing matter more here.") if flagged else \
         ("Nothing in these three checks stood out. That is not a safety guarantee." if tier=="typical" else "Some checks could not be verified, so treat this one as unfinished homework.")
    return {"mint":mint,"name":meta.get("name"),"symbol":meta.get("symbol") or short(mint),
        "bought_usd":round(buy["usd"],2),"buy_swaps":buy["swaps"],"overall":overall,"tier":tier,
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
    if trunc: gaps.append(f"This wallet made more swaps than we loaded ({len(trades)} most recent shown), so swap totals say 'at least' and older swaps are missing.")
    if ttrunc: gaps.append("Direct transfers hit our loading limit too, so the oldest transfers this week may be missing.")
    if trunc and transfers: gaps.append("Because earlier swaps were not loaded, some older direct transfers might really be part of swaps we could not see.")
    vols=[_f(t.get("volume_in_usd")) for t in trades]; priced=[v for v in vols if v is not None]
    unpriced_swaps=len(vols)-len(priced)
    if unpriced_swaps: gaps.append(f"{unpriced_swaps} swap(s) had no reliable dollar value and are left out of dollar totals, never counted as $0.")
    swap_rows=[{"time":t.get("block_timestamp"),"kind":t.get("kind"),"dex":t.get("pool_dex"),
        "from_symbol":sym(t.get("from_token_address")),"to_symbol":sym(t.get("to_token_address")),
        "from_mint":t.get("from_token_address"),"to_mint":t.get("to_token_address"),
        "from_amount":_f(t.get("from_token_amount")),"to_amount":_f(t.get("to_token_amount")),
        "usd":_f(t.get("volume_in_usd")),"tx_hash":t.get("tx_hash"),
        "source":{"endpoint":ep["trades"],"field":"data[].attributes.volume_in_usd","fetched_at":ft["trades"]}} for t in trades]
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
    if hidden: gaps.append(f"{hidden} tiny or unpriced transfer(s) (under $1 at today's price, often spam) are hidden from the main list and totals.")
    if removed: gaps.append("Transfers sharing a transaction with a swap are treated as part of that swap; a separate payment bundled into the same transaction would be excluded too.")
    gaps.append("Check-up figures are current observations, not conditions at the moment of purchase.")
    gaps.append("Transfer dollar values use today's token price — CoinGecko's transfer feed has amounts, not prices at the time.")
    ins=[r for r in shown if r["direction"]=="in"]; outs=[r for r in shown if r["direction"]=="out"]
    bal=snap.get("balances") or {}; holdings=[]
    for b in bal.get("balances") or []:
        holdings.append({"symbol":b.get("symbol") or short(b.get("address") or "?"),"name":b.get("name"),
            "mint":b.get("address"),"amount":_f(b.get("balance")),"usd":_f(b.get("value_usd")),
            "price_usd":_f(b.get("price_usd")),"h24_change_pct":_f(b.get("h24_price_change_percentage")),
            "source":{"endpoint":ep["balances"],"field":"data.attributes.balances[].value_usd","fetched_at":ft["balances"]}})
    holdings.sort(key=lambda h:-(h["usd"] or 0))
    total=_f(bal.get("total_value_usd"))
    if total is None: total=sum(h["usd"] or 0 for h in holdings) if holdings else 0.0
    unpriced_hold=[h for h in holdings if h["usd"] is None]
    if unpriced_hold: gaps.append(f"{len(unpriced_hold)} holding(s) have no known price and are not in the dollar total.")
    dust=[h for h in holdings if h["usd"] is not None and h["usd"]<1]
    buys=bought_tokens(trades); checked=snap.get("checkups") or {}
    checkups=[checkup(m,b,meta.get(m),checked.get(m),now) for m,b in buys[:MAX_CHECKUP] if m in checked]
    if len(buys)>MAX_CHECKUP: gaps.append(f"You bought {len(buys)} smaller tokens this week. We ran the check-up on your {MAX_CHECKUP} biggest buys by value.")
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
    metrics={}
    def metric(n,v,sec,field,formula=None):
        metrics[n]={"value":v,"endpoint":ep[sec],"field":field,"fetched_at":ft[sec],**( {"formula":formula} if formula else {})}; return v
    swap_count=len({t.get("tx_hash") for t in trades if t.get("tx_hash")})+sum(1 for t in trades if not t.get("tx_hash"))
    metric("swap_count",swap_count,"trades","data[].attributes.tx_hash","distinct transactions in 7-day window; a routed swap can have several legs"+(" (truncated)" if trunc else ""))
    metric("swap_legs",len(trades),"trades","data[]","reported trade rows (legs)")
    metric("swap_usd",round(sum(priced),2) if priced else None,"trades","data[].attributes.volume_in_usd","sum of reported leg volume; routed swaps can count capital on more than one leg; unpriced excluded")
    metric("direct_transfers_shown",len(shown),"transfers","data[]","after tx_hash dedupe vs swaps, >=$1 at today's price")
    metric("swap_transfers_removed",removed,"transfers","data[].attributes.tx_hash","transfers sharing a tx_hash with a swap")
    metric("received_usd_today",round(sum(r['usd_at_todays_price'] for r in ins),2),"transfers","data[].attributes.amount","amount x today's price")
    metric("sent_usd_today",round(sum(r['usd_at_todays_price'] for r in outs),2),"transfers","data[].attributes.amount","amount x today's price")
    metric("holdings_usd",round(total,2),"balances","data.attributes.total_value_usd")
    metric("holdings_count",len(holdings),"balances","data.attributes.balances[]")
    metric("smaller_tokens_bought",len(buys),"trades","data[].attributes.to_token_address","distinct received tokens outside SOL/USDC/USDT")
    # 3 sentences, never weekly PnL
    d=lambda t:t.strftime("%b %-d")
    top_syms=[]
    for r in swap_rows:
        for s in (r["to_symbol"],r["from_symbol"]):
            if s and s not in top_syms: top_syms.append(s)
    hold_phrase=(f"{money(total)} across {len(holdings)} token{'s' if len(holdings)!=1 else ''}"+(f", led by {holdings[0]['symbol']} ({holdings[0]['usd']/total*100:.0f}%)" if holdings and total and holdings[0]['usd'] else "")) if holdings else "nothing yet"
    if not trades and not shown and not holdings:
        sentences=["This is a valid Solana address, but it has no swaps, no transfers, and no tokens on record yet.",
          "That is completely normal for a brand-new wallet or a spare address you have not funded.",
          "Once you receive funds or make a swap on Solana, paste this address again and your 7-day summary will appear here."]
        hero,sub="A quiet week","0 swaps and 0 direct transfers"
    elif not trades and not shown:
        sentences=[f"Between {d(start)} and {d(end)}, nothing moved in this wallet — no swaps and no direct transfers worth $1 or more.",
          "Because you did not buy any new tokens this week, there are no check-up warnings to review.",
          f"Your current balance sits at {hold_phrase}."]
        hero,sub="A quiet week","0 swaps and 0 direct transfers"
    else:
        if trades:
            s1=f"Between {d(start)} and {d(end)}, this wallet made {pre}{swap_count} swap{'s' if swap_count!=1 else ''}"+(f" ({len(trades)} reported legs) totaling {pre}{money(sum(priced))}" if priced else "")+(f", mostly involving {', '.join(top_syms[:3])}" if top_syms else "")+"."
            hero=f"{swap_count}{'+' if trunc else ''} swaps"; sub=(f"{pre}{money(sum(priced))} of reported swap volume ({len(trades)} legs)" if priced else "this week")
        else:
            s1=f"Between {d(start)} and {d(end)}, this wallet made no swaps and recorded {len(shown)} direct transfer{'s' if len(shown)!=1 else ''} ({len(ins)} received, {len(outs)} sent)."
            hero=f"{len(shown)} direct transfers"; sub="this week"
        bits=[]
        if ins: bits.append(f"received {money(sum(r['usd_at_todays_price'] for r in ins))} across {len(ins)} transfer{'s' if len(ins)!=1 else ''}")
        if outs: bits.append(f"sent {money(sum(r['usd_at_todays_price'] for r in outs))} across {len(outs)}")
        tphrase=("Outside of swaps, you "+" and ".join(bits)+" (at today's prices)") if bits else "There were no separate transfers in or out worth $1 or more"
        heads=[c for c in checkups if c["tier"]=="headsup"]
        if buys and heads: cphrase=f"you also bought {len(buys)} smaller token{'s' if len(buys)!=1 else ''}, and {len(heads)} triggered a “Heads up” in the check-up below"
        elif buys: cphrase=f"the {len(checkups)} smaller token{'s' if len(checkups)!=1 else ''} we checked showed no major red flags"
        else: cphrase="every swap stayed within major coins, so there was nothing smaller to check"
        s2=f"{tphrase}; {cphrase}."
        s3=f"Right now the wallet holds {hold_phrase}." if not trunc else f"Right now the wallet holds {hold_phrase} — and the swap list hit our loading limit, so earlier swaps are not in the totals above."
        sentences=[s1,s2,s3]
    return {"rules_version":RULES_VERSION,"window":snap["window"],"hero":hero,"hero_sub":sub,
        "sentences":sentences,"metrics":metrics,"swaps":swap_rows,"swaps_truncated":trunc,
        "transfers":shown,"all_direct_transfers":trows,"transfers_hidden":hidden,"swap_transfers_removed":removed,
        "holdings":holdings,"holdings_usd":round(total,2),"dust_holdings":len(dust),
        "checkups":checkups,"smaller_tokens_bought":len(buys),"all_time_pnl":alltime,"gaps":gaps}
