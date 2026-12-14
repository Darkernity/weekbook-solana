# Weekbook — Your Solana week, in plain English

Weekbook turns a public wallet into a seven-day recap. Read three sentences, check what came in, and take the records with you. No login, wallet connection or signature.

[Live demo](https://weekbook.162-35-56-112.sslip.io/) · [Read a real wallet](https://weekbook.162-35-56-112.sslip.io/?a=J8DF274FN8GHueeaYAAkU4Nk8awP4ZJeVozsJH7ATLxs) · [Earlier video, 2:42](https://youtu.be/ERmV4OLxsrU)

**Why count swaps and legs separately?** In the Dec 4–11, 2026 UTC report below, J8DF…TLxs made **60 swaps across 89 reported legs**. The $20,936 was leg volume. A route can move the same funds through several pools. The report also showed 24 direct transfers. [Powered by CoinGecko API](https://www.coingecko.com/en/api). The link opens a rolling week, so the numbers will change.

![Earlier real-wallet report for J8DF…TLxs showing 60 swaps and 89 reported legs](docs/screenshots/01-active-week.png)

The screenshot and video show an earlier interface. The video predates records CSV and the synthetic example. The public demo may differ from this checkout.

## Read a week

1. Paste a public Solana address or choose a public example. The two addresses were found among traders in Solana pools via CoinGecko on Dec 11, 2026. Activity can change or go quiet.
2. Follow the first review prompt in the report, then check the largest priced swap leg, direct transfers shown and current holdings. Open **Buy check-up** for smaller tokens or **Holdings now** for balances worth reviewing.
3. Choose **Records CSV & share** for the transaction file, a link, Markdown, JSON or print/PDF. The share link reveals the wallet address and requests a rolling report. Save JSON for the report you saw.

## Setup and offline tests

Python 3.10+ and its standard library are sufficient. Run from the repository root.

```sh
python3 -m unittest discover -s tests -v
PORT=8404 python3 app.py
```

For live reads, set `COINGECKO_API_KEY` in the server environment before starting. Use a key with access to the CoinGecko Pro wallet and token endpoints. [`.env.example`](.env.example) documents the settings. Python does not automatically load that file. Keep credentials out of the browser and repository. The client sends the key in the `x-cg-pro-api-key` request header.

- [Local public wallet](http://127.0.0.1:8404/?wallet=J8DF274FN8GHueeaYAAkU4Nk8awP4ZJeVozsJH7ATLxs) · [Buy check-up](http://127.0.0.1:8404/?wallet=J8DF274FN8GHueeaYAAkU4Nk8awP4ZJeVozsJH7ATLxs#checkup) · [Exports](http://127.0.0.1:8404/?wallet=J8DF274FN8GHueeaYAAkU4Nk8awP4ZJeVozsJH7ATLxs#exports). The older `?a=` address parameter still works.
- [Synthetic example](http://127.0.0.1:8404/?demo=1) · [Sample export](http://127.0.0.1:8404/?demo=1#exports). The older `?fixture=1` still works. [sample_week.json](fixtures/sample_week.json) is fictional and makes no provider calls. It contains one swap leg, one direct transfer and no check-up payload. The missing check is shown explicitly. Its CSV contains **synthetic summary metrics only**.
- Both routes support `#report`, `#checkup`, `#swaps`, `#transfers`, `#holdings`, `#alltime`, `#sources` and `#exports` after the query.

**31 offline tests passed** on this checkout. They cover the report engine, provider error handling, in-memory HTTP requests, CSV text safety, snapshot matching and separation of sample and live data. They do not test a deployed server, browser rendering or real provider access.

## What the numbers mean

- **Activity.** Both feeds use a seven-day UTC window ending at the request minute. Each feed loads up to three pages of 300 requested rows. When another cursor remains, the report and export panel flag a partial week. Unpriced swap legs stay out of volume. A multi-leg route can inflate volume. The largest priced leg compares single loaded rows only.
- **Direct transfers.** Transfers sharing a loaded swap hash are excluded. A bundled payment can disappear with a swap, and missing hashes or unloaded swaps can leave duplicates. Unmatched swap legs without hashes count separately. Transfers below $1 or without a price are hidden from the main totals. Transfer USD uses prices at report time.
- **Buy check-up.** Up to five distinct received mints outside SOL, USDC and USDT are ranked by reported leg volume. Intermediate tokens may appear. The checks use current reserves, holder concentration, mint and freeze permissions, and recent pool creation dates. A stale (over 24 hours) or undated holder split is left ungraded. The reserve figure uses reported token reserves where present, otherwise the largest reported pool on page one. Reserves cannot establish executable depth.
- **Holdings to review.** A positive balance is counted once if its USD value is unavailable or its known reported reserves fall below $25,000. Missing reserves alone do not trigger a flag. These signals cannot prove a token is worthless or unsellable. Holdings use the provider total where supplied, otherwise the sum of known values. Missing valuations stay missing.
- **Profit and loss.** CoinGecko's PnL feed is cumulative. The separate all-time section shows available realized and unrealized values. Weekbook does not infer seven-day returns.

## How CoinGecko API is used

[Powered by CoinGecko API](https://www.coingecko.com/en/api). CoinGecko supplies all live wallet activity, prices, balances and token details. Weekbook applies its own rules (`weekbook-rules-1.1.0`). Expand **Trace the numbers** or the sources in a check-up to inspect fields, fetch times and formulas.

| GET endpoint | Use |
|---|---|
| `/onchain/networks/solana/wallets/{address}/trades?from&to` | Swap transactions, legs, volume, smaller buys |
| `/onchain/networks/solana/wallets/{address}/transfers?from&to` | Direct transfers after comparing transaction hashes |
| `/onchain/wallets/{address}/balances?networks=solana` | Holdings, current values, 24h price changes and reserves when available |
| `/onchain/wallets/{address}/pnl?networks=solana` | All-time PnL and available token labels |
| `/onchain/networks/solana/tokens/{mint}` | Missing names and prices, reported reserves. Up to 60 additional token lookups |
| `/onchain/networks/solana/tokens/{mint}/pools` | First-page pool reserves and age |
| `/onchain/networks/solana/tokens/{mint}/info` | Holder distribution and mint/freeze authority fields when present |
| `/onchain/networks/solana/tokens/{mint}/top_holders` | Fallback timestamp for holder data |

## How Solana is used

Weekbook validates a base58 address decoding to 32 bytes and reads Solana activity only. It matches native SOL, wrapped SOL, USDC and USDT by address to avoid symbol collisions. Live records with a transaction hash link to Solscan. Weekbook never requests a wallet connection or a signature.

## API and CSV contract

| GET path | Response |
|---|---|
| `/api/health` | Version, time, server key configuration flag |
| `/api/week?address=<public-address>` | Rolling report JSON with visible transfers, source snapshot SHA-256 and coverage gaps |
| `/api/week.csv?address=<public-address>` | UTF-8 records CSV for the latest loaded week |
| `/api/demo` | Frozen synthetic report JSON |
| `/api/demo.csv` | Synthetic metric rows, named `weekbook-synthetic.csv` |

The two live endpoints share validation, an in-memory cache (default 300 seconds) and an IP rate limit (default 30 requests per five minutes). Configure a trusted reverse proxy to overwrite `X-Forwarded-For` and keep the origin private. Missing configuration, provider errors and throttling surface as errors. Weekbook never silently loads sample data. Cancel and the 45-second UI timeout stop the browser wait. Work already in flight on the server may continue.

The dashboard sends `snapshot=<snapshot_sha256>` with records CSV requests. A changed snapshot returns HTTP 409 and asks for a reload. Omitting that optional parameter requests the latest available report. The fingerprint covers source data, not the exported JSON bytes. Invalid addresses return HTTP 400. A week with zero records returns only the CSV header.

Each loaded swap leg has a row, as does each retained direct transfer, **including small and unpriced transfers hidden from the dashboard**. The same pagination and hash exclusions apply. Swap `usd_value` comes from CoinGecko's reported trade volume. Transfer `usd_value` uses the token amount times its price at report time. Missing values stay blank. Text beginning like a spreadsheet formula is escaped. The records response credits CoinGecko API in the HTTP `Link` header and retains the 17-column format. This export omits cost basis, fees, gains calculations and tax treatment.

## Built during the hackathon

Weekbook was built from scratch starting Dec 11, 2026 for the Consumer Apps track. The generic client pattern and the check-up threshold approach were adapted from the team's separate TailCheck entry created during the event. The wallet feeds, weekly narrative, swap/transfer reconciliation, report UI, exports and tests were built for Weekbook. This checkout adds direct report links, loading and recovery controls, the largest leg, holdings review and snapshot-matched downloads. No pre-December product code is included.

<details>
<summary>Earlier home and check-up screenshots</summary>

![Earlier Weekbook address entry](docs/screenshots/02-home.png)
![Earlier check-up with token-level source disclosures](docs/screenshots/03-checkup.png)

</details>

[MIT license](LICENSE). Not financial advice.
