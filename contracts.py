"""Public HTTP discovery. The cross-site draft handoff is an explicit browser link."""
LLMS = """# Weekbook
Seven days of Solana wallet activity with CoinGecko receipts and coverage limits.
GET /api/health
GET /api/week?address=<base58> and /api/week.csv?address=<base58>&snapshot=<sha256>
  UTC rolling report, public wallet. A mismatched CSV fingerprint returns 409.
GET /api/demo and /api/demo.csv
  Synthetic, no live quotes, snapshots or drafts.
POST /api/snapshots {address,snapshot_sha256}
  Requires a matching cached report. Anyone with the link can read the full report for seven days.
GET /api/snapshots/{id} and /api/snapshots/{id}.csv
  Saved records only. Missing or expired returns 404.
POST /api/cleanup-plan {address,snapshot_sha256} or {snapshot_id}
  Group one recorded balance page. No quote is requested.
POST /api/quote same reference plus mint
  Jupiter Lite V1 read-only indication from the exact recorded quantity. ok or unknown.
Only eligible cleanup rows offer an external TailCheck link with mint and atomic amount.
No wallet or snapshot is in that link. TailCheck asks for a public wallet and runs a fresh gate.
No connection, signing, execution, account closure or broadcast. No financial advice.
"""

ADDRESS = {"type":"string","minLength":32,"maxLength":44}
REFERENCE = {"address":ADDRESS,"snapshot_sha256":{"type":"string","pattern":"^[0-9a-f]{64}$"}}
SAVED = {"snapshot_id":{"type":"string","minLength":22,"maxLength":22}}


def operation(summary, *, params=(), bodies=()):
    spec = {"summary":summary, "responses":{"200":{"description":summary},
            "default":{"description":"Invalid input, missing or expired reference, rate limit or service failure"}}}
    if params:
        spec["parameters"] = [{"name":k,"in":"path" if k=="id" else "query","required":k!="snapshot",
                               "schema":ADDRESS if k=="address" else {"type":"string"}} for k in params]
    if bodies:
        options = [{"type":"object","additionalProperties":False,"properties":b,"required":list(b)} for b in bodies]
        spec["requestBody"] = {"required":True,"content":{"application/json":{"schema":{"oneOf":options}}}}
    return {"post" if bodies else "get":spec}


OPENAPI = {"openapi":"3.0.3","info":{"title":"Weekbook","version":"1.2.0"},"paths":{
    "/api/health":operation("Service configuration and rules version"),
    "/api/demo":operation("Synthetic week"),
    "/api/demo.csv":operation("Synthetic metrics CSV"),
    "/api/week":operation("Rolling Solana report",params=["address"]),
    "/api/week.csv":operation("Records CSV with optional fingerprint check",params=["address","snapshot"]),
    "/api/snapshots":operation("Explicit seven-day save of cached report",bodies=[REFERENCE]),
    "/api/snapshots/{id}":operation("Saved report and timestamps",params=["id"]),
    "/api/snapshots/{id}.csv":operation("Saved records CSV",params=["id"]),
    "/api/cleanup-plan":operation("Recorded holding groups and per-row quote eligibility. Only eligible rows get a browser link for a separate TailCheck check.",bodies=[REFERENCE,SAVED]),
    "/api/quote":operation("Read-only Jupiter indication to USDC or unknown",bodies=[{**b,"mint":ADDRESS} for b in (REFERENCE,SAVED)])
}}
