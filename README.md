# Weekbook — Your Solana week, in plain English

**Why did an unfamiliar token, TSLAx, appear in this wallet's history?**

On **December 9, 2026 at 12:44:52 UTC**, one swap in a public wallet left three records. The pairs were USDT → USDC, USDC → TSLAx and TSLAx → TI. They shared a signature. The wallet received 1.54353407 TSLAx and sent 1.52447808 in that transaction. Counting each row as another purchase would tell the wrong story.

Was any TSLAx still there? The balance page didn't list it. **ANT shows why that question needs a separate check.** In all six swaps that received ANT, the same mint also went out. The balance page still showed 0.010528 ANT, about $1.25. A separate incoming transfer matched that quantity. Its contribution to the remaining balance is unproven.

These are historical observations from **J8DF…TLxs at 2026-12-14 01:49:18 UTC**, covering Dec 7 01:49 through Dec 14 01:49 UTC. TSLAx occupied CSV rows 46–48 and the ANT transfer was on row 228, counting the header as row 1. The records preserve groups without guessing execution order. **Live windows roll forward.** Your example may have completely different tokens.

![Earlier Weekbook review of the December 14 01:49 UTC TSLAx example](docs/screenshots/03-checkup.png)

![Deployed saved snapshot from 2026-12-14 08:01:51 UTC, marked Not live, with 78 swaps and 108 reported legs](docs/screenshots/05-snapshot.png)

## Try one question in 30 seconds

1. Open **Active week** on a configured server. No sign-in, wallet connection or signature. The [public rolling example](https://weekbook.162-35-56-112.sslip.io/?a=J8DF274FN8GHueeaYAAkU4Nk8awP4ZJeVozsJH7ATLxs) and [earlier video](https://youtu.be/ERmV4OLxsrU) are live; the earlier video predates the snapshot work.
2. In **Your week, day by day**, follow **Trace** or pick a flagged day and **Review** a mint. Count the legs under one signature. Weekbook chooses a group from the loaded data, preferring a multi-leg example. Quiet weeks point you to the available records or balances.
3. Compare **Holding value**, **Token reserves** and **Top 10 share**. Open the Solscan mint or a related receipt, or continue in TailCheck. Mark the item viewed or ignored. **Find in CSV** downloads the full file and gives the matching row numbers.
4. **Share week → Save snapshot & copy link** freezes that report for seven days. A second reader can open the identical window and download the original CSV. The image and text show the check count **and** the number of smaller tokens received, plus the data source, times and repeat-counting warning.

**Deployed snapshot evidence.** On 2026-12-14 the public server generated the public example uncached at **08:01:51 UTC** (78 swap groups, 108 legs, 235 CSV lines including the header), explicitly saved it, and returned the same ID on a repeat save. After a service restart, the snapshot link reopened the identical window and report marked **Not live**, and its CSV was byte-for-byte identical (SHA-256 `4d83a27051308816762e3c0fcf7e36cb80cbb93054c35e3925dafc285de03440`); a fresh rolling report then succeeded at 08:02:19 UTC. The snapshot expires 2026-12-21 08:01:51 UTC, so this is a dated deployment check, not a permanent link. Read-only exit quotes were **not** enabled or verified in this deployment (`quote_enabled=false`).

### Why open Weekbook?

| When comparing with | What Weekbook lets you verify | Where the other approach goes further |
| --- | --- | --- |
| [Solana Wrapped](https://github.com/frosimanuel/solana-wrapped) | Revisit a specific week and trace a surprising token to every leg in its swap and the balance response. | Its annual story cards and comparisons suit a year-end retrospective. Weekbook has no annual narrative or SOL benchmark. |
| [TailSweep](https://github.com/ethochain-rgb/tailsweep) | Distinguish an intermediate token, an outstanding balance and an unpriced holding before deciding what to investigate. | Its project describes account triage, exit quotes and simulated cleanup. Weekbook stops at evidence and optional read-only indications. It cannot close accounts or submit trades. |

The comparison uses project descriptions reviewed on **2026-12-14**, without independent verification of their execution or adoption.

## Quick start

Python 3.10+ with SQLite and a browser are sufficient. The app uses the standard library and plain JavaScript. Run from this directory.

```sh
python3 -B -m unittest discover -s tests -v
python3 -B tests/smoke_local.py
python3 -B app.py
```

- **No key** — Open the [synthetic sample](http://127.0.0.1:8404/?demo=1). Its [fixture](fixtures/sample_week.json) contains fictional activity and no deep-check payload. Its CSV is a synthetic metrics summary. Its link reopens the fixture. Saving it as a public wallet snapshot is blocked. Live requests without configuration return 503.
- **Offline tests** — The suite uses injected reports, transports and temporary SQLite files. If Node 18+ is present it also runs the inline page script against DOM, storage and canvas doubles. The separate smoke command starts an empty-environment loopback listener, checks the page and API, then closes it. Use `--in-process` for HTTP handler checks where listening is unavailable. Neither mode contacts a provider.
- **Live wallet reads** — Set `COINGECKO_API_KEY` in the server environment with access to the Pro wallet and token feeds, then restart. [Open Active week locally](http://127.0.0.1:8404/?wallet=J8DF274FN8GHueeaYAAkU4Nk8awP4ZJeVozsJH7ATLxs). The client sends the key in an unredirected request header. [Environment settings](.env.example) are documentation. Python doesn't load this file automatically.
- **Verify a saved week** — Download the rolling CSV, then save before the report cache expires. Copy the link again. It should be identical. Restart with the same database and open the snapshot in another browser. Compare UTC bounds, report time, source fingerprint, leg groups and CSV bytes. No CoinGecko key is needed to reopen it. A missing or expired ID returns 404. No live week is substituted.

### Two observations, two windows

| Report time in UTC | What was observed |
| --- | --- |
| 2026-12-14 01:49:18 | 78 swaps produced 108 legs. 18 signatures had several legs. Of 19 distinct smaller received mints, five were checked and four flagged Heads up. Eight holdings needed review, one overlapping with those flags, for 11 distinct mints. Two mints shared the label ASAMI. |
| 2026-12-14 06:50:22.659 | A separate uncached read of Dec 7 06:50 to Dec 14 06:50 UTC took 3.084 seconds. Its 78 swaps and 108 legs totalled $24,107.81 in leg volume. The matching CSV had 234 records, including 126 direct transfers, 76 of them in the main view and four without USD prices. Separately, four holdings lacked prices. One of 40 upstream calls returned 404. |

The later CSV had SHA-256 `18b98b5522ebbcf0371a6a06aad5144195f07ae606006b63fe05d12581048f9d`. These figures describe the recorded runs. The image above shows an earlier UI. This checkout starts with an empty archive.

## What each CoinGecko call makes possible

[Powered by CoinGecko API](https://www.coingecko.com/en/api). Live wallet evidence comes from the following GET requests in [app.py](app.py) and [coingecko.py](coingecko.py). **Trace the numbers** exposes source fields and fetch times. Weekbook owns the labels and rules.

| Endpoint | What would be lost without it |
| --- | --- |
| `/onchain/networks/solana/wallets/{address}/trades?from&to` | Signatures, legs, reported volume, the received-mint denominator and the link between swap activity and transfer exclusions. |
| `/onchain/networks/solana/wallets/{address}/transfers?from&to` | Independent receipts like the ANT clue, transfer directions and the small or unpriced rows in the CSV. |
| `/onchain/wallets/{address}/balances?networks=solana` | The separate balance observation, holding values, price changes and available reserve fields. Swap legs alone cannot establish what remains. |
| `/onchain/wallets/{address}/pnl?networks=solana` | Cumulative realized and unrealized values and a source of token labels. Weekly cost basis is unavailable. |
| `/onchain/networks/solana/tokens/{mint}` | Missing names, transfer prices and reported token reserves that the wallet responses didn't supply. Up to 60 supplementary lookups. |
| `/onchain/networks/solana/tokens/{mint}/pools?page=1` | Pool ages and the largest reported pool on page one when token-level reserves are unavailable. |
| `/onchain/networks/solana/tokens/{mint}/info` | Top-ten concentration and mint and freeze authority evidence. |
| `/onchain/networks/solana/tokens/{mint}/top_holders` | A fallback freshness timestamp for the distribution from `info`. An unverified or stale split stays unknown. |

## Reading the evidence

[engine.py](engine.py) applies `weekbook-rules-1.2.0`. [review.py](review.py) joins by complete mint and transaction signature. The UI shows seven 24-hour periods beginning at the UTC window's start minute, which can span eight calendar dates.

- **Coverage** — Each activity feed requests up to three pages of 300 rows. A remaining cursor marks a partial week. Missing prices stay blank. The largest leg compares single priced rows. Summing legs can count routed funds more than once. Weekbook never infers weekly profit.
- **Transfers** — A transfer sharing a loaded swap signature is excluded. This can also exclude a bundled payment. Missing signatures or truncated history can leave duplicates. Transfer USD uses prices at report time. Values below $1 and unknown prices are outside the main totals.
- **Checks** — Up to five distinct received mints outside SOL, USDC and USDT are selected by leg volume. Missing checks offer no clearance. Holder data older than 24 hours lacks a usable freshness basis. Pool reserves cannot guarantee a sale.
- **Balances** — One page is requested. Positive, zero, absent from the response and unknown are separate states. A positive holding is flagged once for missing USD value or known reserves below $25,000. Missing reserves alone do not trigger the rule. Ambiguous matches never establish an amount.

## API, storage and privacy

`GET /api/health` exposes the rule version, time and a key-configured boolean. `GET /api/demo` and `/api/demo.csv` stay offline. Legacy links `?a=`, `?wallet=`, `?demo=1`, `?fixture=1` and section anchors like `#token-<mint>` remain available.

| Request | Contract |
| --- | --- |
| `GET /api/week?address=…` | Rolling public report, coverage, source SHA-256 and review groups. Solana base58 addresses must decode to 32 bytes. |
| `GET /api/week.csv?address=…&snapshot=…` | A changed fingerprint returns 409. Omitting the fingerprint requests the latest available file. This guard alone never archives a week. |
| `POST /api/snapshots` | JSON containing only `address` and `snapshot_sha256`. A fresh server cache match is required. A stale reference returns 409 without fetching another report. Success returns `id`, `saved_at` and `expires_at`. |
| `GET /api/snapshots/{id}` and `GET /api/snapshots/{id}.csv` | The saved report with snapshot metadata and the exact stored CSV. The page uses `/?snapshot={id}`. |
| `POST /api/quote` | A mint plus either the rolling report reference or `snapshot_id`. Client amounts, destinations and provider URLs are rejected. |

Public report JSON omits `all_direct_transfers`. The `review` object preserves group indices and omitted transfer positions. The 17-column UTF-8 CSV includes every loaded leg and retained direct transfer. Text resembling a spreadsheet formula is escaped. Transfer values refer to the original report time even when a saved file is downloaded later. Exports omit tax treatment and cost basis.

**Saving is explicit.** The page abbreviates the address. Anyone with the link can read the full public wallet address and the entire saved report, including the CSV. Even abbreviated addresses can be recognizable. A link is a bearer capability. Keep it out of access logs and public posts unless you intend to share it. Viewed and ignored marks live in this browser's local storage keyed by address and mint across weeks. Undo them in the card or clear site data. They never change counts or travel in the saved report.

[snapshots.py](snapshots.py) stores full JSON and the CSV bytes together in SQLite. It uses a random 128-bit ID, a unique source fingerprint and a digest of the stored content. Retries while the report is cached reuse the ID and original expiry. Each save is limited to 4 MiB combined, with 500 rows and 256 MiB of payload overall. Oversized saves return 413 and a full store returns 507. Storage errors return 503 independently of live reads. Saved weeks expire after seven days. The service deletes due rows at startup, on access and on a timer. After downtime, expired records are removed before serving them. Copies already downloaded remain with their recipients.

Use a private persistent directory for `WEEKBOOK_SNAPSHOT_DB` (default `state/snapshots.sqlite3` beside the app). The service needs directory write access for SQLite journals. Restrict the directory to 0700 and the file to 0600. Keep the origin private and have the trusted proxy **overwrite** `X-Forwarded-For`. This is a single-process design with a 300-second rolling cache. Default per-IP budgets per five minutes are 30 rolling JSON/CSV requests combined, 30 snapshot reads, six save attempts and ten quote attempts. The budgets are independent and reset on process restart.

## Optional read-only quote

**Off by default.** No Jupiter host, provider limit or live response was verified for this checkout. [quotes.py](quotes.py) has no default URL. Before enabling, check the official documentation for the current read-only endpoint, access requirements, rate policy and response units. Perform one authorized read-only GET with an exact amount, verify the result, then set `JUPITER_QUOTE_URL` only if the contract matches. This adapter accepts a credential-free HTTPS URL ending in a `quote` path segment without query parameters. If verification fails, leave it unset.

The adapter accepts a unique positive holding with an explicit integer `balance_raw` and `decimals` matching the returned balance. **Availability of these fields on the live feed remains unverified.** The report preserves `amount_atomic` as a string. No floating-point balance is converted back to atoms. Missing precision, a missing route, a timeout, 403, 429 or an invalid response means **unknown**.

**Check read-only quote** requests one current indication for that report's quantity. The outgoing GET contains only `inputMint`, `outputMint` (Solana USDC) and `amount`. There is a three-second connection/read timeout with no retries or redirects. Check the displayed conversion, timestamp and, when supplied, the provider's raw `priceImpactPct`. The quote stays separate from the saved week. There is no wallet parameter, transaction building, signing, custody or execution.

[MIT license](LICENSE) · Read-only research. No financial advice.
