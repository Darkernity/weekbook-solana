# Weekbook — Your Solana week, in plain English

**Why did an unfamiliar token, TSLAx, appear in this wallet's history?**

On **December 9, 2026 at 12:44:52 UTC**, one swap in a public wallet left three records. The pairs were USDT → USDC, USDC → TSLAx and TSLAx → TI. They shared a signature. The wallet received 1.54353407 TSLAx and sent 1.52447808 in that transaction. Counting each row as another purchase would tell the wrong story.

Was any TSLAx still there? The balance page didn't list it. **ANT shows why that question needs a separate check.** In all six swaps that received ANT, the same mint also went out. The balance page still showed 0.010528 ANT, about $1.25. A separate incoming transfer matched that quantity. Its contribution to the remaining balance is unproven.

These are historical observations from **J8DF…TLxs at 2026-12-14 01:49:18 UTC**, covering Dec 7 01:49 through Dec 14 01:49 UTC. TSLAx occupied CSV rows 46–48 and the ANT transfer was on row 228, counting the header as row 1. The records preserve groups without guessing execution order. **Live windows roll forward.** Your example may have completely different tokens.

![Earlier Weekbook review of the December 14 01:49 UTC TSLAx example](docs/screenshots/03-checkup.png)

![Deployed saved snapshot from 2026-12-14 08:01:51 UTC, marked Not live, with 78 swaps and 108 reported legs](docs/screenshots/05-snapshot.png)

**Earlier features** · [Share stories](#share-a-story-or-the-whole-set) · [Cleanup plan and Jupiter](#read-only-cleanup-plan-and-jupiter). The dated deployment evidence below predates these additions.

## From one receipt to a dry run in 60 seconds

1. Choose **Active week**. The landing status shows configuration and, when available, the time and leg count of the cached Active week example. It never requests a wallet before you click. Check the returned window and any cache, partial, synthetic or saved labels. Find **Routes** for a contrast of single- and multi-leg signatures, or **In transit** to open the exact legs of a mint received and sent under the same signature but absent from balance page one. The page alone cannot prove its final balance.
2. Choose **Dry run**. Every returned holding gets an action, quote status and report-time comparison gate. Optional **Get quote** asks for one indication. Choose **Keep** to remove that row from both sums, then **Save dry run JSON** to inspect the decision and exact units locally. A plan preview builds zero transactions. No simulation, wallet access, signature, broadcast, sale, burn or account close.
3. Choose **Share a card**. Pick one PNG or the whole ZIP. New story types use the same saved-report links, timestamps, partial coverage and synthetic labels as the original deck. All stories cover the loaded rolling seven-day UTC period. There is no annual extrapolation.

**Candidate evidence.** In a local replay of the public Dec 14 11:32 UTC report, 18 of 78 swap signatures had multiple legs, TSLAx appeared on both sides of a three-leg signature and the deck produced seven cards. The 13 balance rows yielded two keep, nine blocked and two unknown comparison gates. The historical 1.236012 USDC indication for ANT counted in the quote sum but stayed out of the filtered comparison because the check-up flagged concentration and controls. No other indication was required. The filtered sum remained null. This is a re-analysis of the recorded input, with no new live requests.

### What the dry run filters

`POST /api/cleanup-plan` keeps its original reference, group and eligibility contract. The response adds `dry_run.policy=balance-review-v1`, `gate_counts` and `trade_authorized=false`, plus `risk_gate` and `gate_reason` on each ordered row. The comparison uses only the report. Missing checks cannot grant clearance.

| Comparison gate | Meaning |
|---|---|
| `keep` | Excluded major mint or an explicit Keep choice in this view. |
| `blocked` | Example, unpriced balance, holding review flag or a caution / heads-up check-up. |
| `unknown` | Missing precision or coverage, quotes disabled, no unique check-up, unsupported or incomplete evidence. |
| `review_only` | Eligible row with one complete, typical report-time check-up of reserves, concentration and mint controls. A fresh review is still necessary. |

The indicative total adds non-kept verified indications in integer USDC millionths. The filtered comparison additionally requires `review_only`. Neither sum predicts combined proceeds. No qualifying quotes gives null. Report and quote times are separate. Each JSON row keeps the mint, exact atoms and units when known, next review action, gate reason, quote status and inclusion in each sum. Keep choices and indications last only in the current view. No wallet or snapshot ID field is exported in this file. Treat the holdings and amounts as sensitive. Independent read-only quotes and the link to a separate fresh TailCheck assessment remain available under their original conditions.

## Try one question in 30 seconds

1. Open **Active week** on a configured server. No sign-in, wallet connection or signature. The [public rolling example](https://weekbook.162-35-56-112.sslip.io/?a=J8DF274FN8GHueeaYAAkU4Nk8awP4ZJeVozsJH7ATLxs) and [earlier video](https://youtu.be/ERmV4OLxsrU) are live; the earlier video predates the snapshot work.
2. In **Your week, day by day**, follow **Trace** or pick a flagged day and **Review** a mint. Count the legs under one signature. Weekbook chooses a group from the loaded data, preferring a multi-leg example. Quiet weeks point you to the available records or balances.
3. Compare **Holding value**, **Token reserves** and **Top 10 share**. Open the Solscan mint or a related receipt, or continue in TailCheck. Mark the item viewed or ignored. **Find in CSV** downloads the full file and gives the matching row numbers.
4. **Share story → Save snapshot & copy story link** freezes that report for seven days. A second reader can open the identical window and download the original CSV. The image and text show the check count **and** the number of smaller tokens received, plus the data source, times and repeat-counting warning.

**Deployed snapshot evidence.** On 2026-12-14 the public server generated the public example uncached at **08:01:51 UTC** (78 swap groups, 108 legs, 235 CSV lines including the header), explicitly saved it, and returned the same ID on a repeat save. After a service restart, the snapshot link reopened the identical window and report marked **Not live**, and its CSV was byte-for-byte identical (SHA-256 `4d83a27051308816762e3c0fcf7e36cb80cbb93054c35e3925dafc285de03440`); a fresh rolling report then succeeded at 08:02:19 UTC. The snapshot expires 2026-12-21 08:01:51 UTC, so this is a dated deployment check, not a permanent link. Read-only exit quotes were **not** enabled or verified in this deployment (`quote_enabled=false`).

## Verified on the live server, 2026-12-14 (UTC)

- The public example regenerated uncached at 11:32:36 UTC: **78 swap groups, 108 legs, 13 holdings**, 39 of 40 upstream calls HTTP 200 (one 404 kept visible). The cleanup plan grouped 13 rows into 7 quotable, 2 keep (SOL/USDC) and 4 unpriced.
- **One real read-only quote in the product:** 10,528 ANT atoms (0.010528 ANT, the exact reported balance) returned **1.236012 USDC** at 11:32:51 UTC after pair, atomic-input, route and positive-output checks. A second in-page quote at 12:42:01 UTC returned 1.232524 USDC for the same exact amount. Other rows were not quoted and stay unknown; a quote is an indication at a moment, not proceeds. Separately, the TailCheck draft pipeline simulated an unsigned ANT order successfully in a test harness (mainnet `simulateTransaction`, slot 481409181), while ANT's fresh risk decision itself paused on a supply conflict — so the product gate would stop it. Nothing was signed, sold or closed.
- An explicitly saved snapshot reopened marked **Not live** with the identical window and byte-identical CSV (235 lines); snapshots expire after seven days.
- That build ran 75 offline tests. The candidate runs 82 tests in an empty environment. No account, wallet connection or signature. We claim no real users or retention.

![Live public week, 2026-12-14: 78 swaps, 108 legs, story cards](docs/screenshots/08-live-week.png)

![In-page read-only ANT quote, 2026-12-14 12:42 UTC: 0.010528 units to 1.232524 USDC, no trade placed](docs/screenshots/07-ant-quote.png)

### Why open Weekbook?

| When comparing with | What Weekbook lets you verify | Where the other approach goes further |
| --- | --- | --- |
| [Solana Wrapped](https://github.com/frosimanuel/solana-wrapped) | Revisit a specific week and trace a surprising token to every leg in its swap and the balance response. | Its annual story cards and comparisons suit a year-end retrospective. Weekbook has no annual narrative or SOL benchmark. |
| [TailSweep](https://github.com/ethochain-rgb/tailsweep) | Distinguish an intermediate token, an outstanding balance and an unpriced holding before deciding what to investigate. | Its project describes account triage, exit quotes and simulated cleanup. Weekbook stops at evidence and optional read-only indications. It cannot close accounts or submit trades. |

The comparison uses project descriptions reviewed on **2026-12-14**, without independent verification of their execution or adoption.

## Quick start

Python 3.10+ with SQLite and a browser are sufficient. The app uses the standard library and plain JavaScript. Run from this directory. Include Node 18+ on PATH for the complete offline suite.

```sh
python3 -B -m unittest discover -s tests -v
python3 -B tests/smoke_local.py
# HTTP handlers over memory streams on hosts without loopback access
python3 -B tests/smoke_local.py --in-process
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

`GET /api/health` exposes the rule version, time, configuration flags and `active_week_cache`. This hint is null or contains only `as_of` and `loaded_legs` for the one built-in public example. It never triggers a lookup or scans other wallets. A timed-out health check leaves the status unknown. `GET /api/demo` and `/api/demo.csv` stay offline. Legacy links `?a=`, `?wallet=`, `?demo=1`, `?fixture=1` and section anchors like `#token-<mint>` remain available.

| Request | Contract |
| --- | --- |
| `GET /api/week?address=…` | Rolling public report, coverage, source SHA-256 and review groups. Solana base58 addresses must decode to 32 bytes. |
| `GET /api/week.csv?address=…&snapshot=…` | A changed fingerprint returns 409. Omitting the fingerprint requests the latest available file. This guard alone never archives a week. |
| `POST /api/snapshots` | JSON containing only `address` and `snapshot_sha256`. A fresh server cache match is required. A stale reference returns 409 without fetching another report. Success returns `id`, `saved_at` and `expires_at`. |
| `GET /api/snapshots/{id}` and `GET /api/snapshots/{id}.csv` | The saved report with snapshot metadata and the exact stored CSV. The page uses `/?snapshot={id}`. |
| `POST /api/cleanup-plan` | Send only `address` and `snapshot_sha256`, or only `snapshot_id`. Returns the matching fingerprint, balance time, coverage and ordered per-holding eligibility rows. The UI groups these with per-mint indication results. |
| `POST /api/quote` | A mint plus either the rolling report reference or `snapshot_id`. Client amounts, destinations and provider URLs are rejected. |

Public report JSON omits `all_direct_transfers`. The `review` object preserves group indices and omitted transfer positions. The 17-column UTF-8 CSV includes every loaded leg and retained direct transfer. Text resembling a spreadsheet formula is escaped. Transfer values refer to the original report time even when a saved file is downloaded later. Exports omit tax treatment and cost basis.

**Saving is explicit.** The page abbreviates the address. Anyone with the link can read the full public wallet address and the entire saved report, including the CSV. Even abbreviated addresses can be recognizable. A link is a bearer capability. Keep it out of access logs and public posts unless you intend to share it. Viewed and ignored marks live in this browser's local storage keyed by address and mint across weeks. Undo them in the card or clear site data. They never change counts or travel in the saved report.

[snapshots.py](snapshots.py) stores full JSON and the CSV bytes together in SQLite. It uses a random 128-bit ID, a unique source fingerprint and a digest of the stored content. Retries while the report is cached reuse the ID and original expiry. Each save is limited to 4 MiB combined, with 500 rows and 256 MiB of payload overall. Oversized saves return 413 and a full store returns 507. Storage errors return 503 independently of live reads. Saved weeks expire after seven days. The service deletes due rows at startup, on access and on a timer. After downtime, expired records are removed before serving them. Copies already downloaded remain with their recipients.

Use a private persistent directory for `WEEKBOOK_SNAPSHOT_DB` (default `state/snapshots.sqlite3` beside the app). The service needs directory write access for SQLite journals. Restrict the directory to 0700 and the file to 0600. Keep the origin private and have the trusted proxy **overwrite** `X-Forwarded-For`. This is a single-process design with a 300-second rolling cache. Default per-IP budgets per five minutes are 30 rolling JSON/CSV requests combined, 30 snapshot reads, 30 plan requests, six save attempts and ten quote attempts. The budgets are independent and reset on process restart.

## Share a story or the whole set

[Try the busiest-day story](http://127.0.0.1:8404/?demo=1&story=day) in the fixed example. Cards follow the available receipts. The set can contain a weekly summary, busiest 24 hours, largest priced leg, smaller tokens, received mints still held, mixed route lengths and mints seen on both sides of one signature but absent on balance page one. Swipe, use the arrow keys or choose a progress marker. Select a card to inspect its records.

**Share story** previews the current card. Switch cards with the numbered illustrations inside the dialog. Download its 1200 × 1040 PNG or every available card as one numbered ZIP. On supported devices the share sheet can receive all PNGs. The images and text abbreviate the address, retain report time and mark synthetic or saved material. File creation happens locally. Image files contain no snapshot link. If file sharing fails, use the ZIP or text summary.

**Save snapshot & copy story link** explicitly saves a rolling week under the same seven-day sharing policy as the original export. The dialog copies `/?snapshot=<id>&story=held`, for example. A selected 24-hour period adds `&day=0` through `&day=6`. A busiest-day card uses its own interval. The separate Exports link opens the complete report. Card selection uses stable names `week`, `day`, `leg`, `token`, `held`, `routes` and `transit`. Reopening rebuilds the deck from stored records without a live wallet request. If a card is unavailable the page discloses that and shows the report. Missing or expired snapshots never fall back to a rolling week. Sharing an individual story link gives access to the **entire saved report and CSV**, including the wallet address.

## Share a story or check an unsigned draft

The card header, day summary and export section open the same share dialog. Public previews use a fixed 1200 × 630 illustration. It contains no wallet information or invented results. The link grants access to the whole saved week. Use a locally exported card when you only want to share the picture.

**Check unsigned draft** appears only on unique, priced, quote-eligible cleanup rows with an exact positive atomic amount. Kept rows, missing precision, unknown and no-route indications, synthetic examples and replays have no draft link. Existing preflight and Lite V1 indication paths are unchanged. Selecting the new link opens TailCheck with just `#draft?mint=…&amount_atomic=…` and a no-referrer policy. It never includes the wallet, snapshot ID or report fingerprint. The receiving page removes the fragment parameters after reading them. Anyone with the original link can see the amount. No wallet balance is refreshed. Verify the amount, especially in a saved week. Enter a public address only in TailCheck. A fresh decision there can stop the request before any order. No trading, account closure, signing or broadcast in Weekbook.

On Dec 14, 2026 at 11:32:51 UTC the deployed Lite adapter returned one observed ANT indication for 10528 atoms (0.010528 ANT) of 1.236012 USDC. The corresponding plan had seven quotable rows, two kept and four unpriced. That point-in-time response does not establish today's liquidity or validate the new handoff. The new link was tested locally with synthetic data. Discover the API via [OpenAPI](http://127.0.0.1:8404/api/openapi.json) and [llms.txt](http://127.0.0.1:8404/llms.txt).

## Read-only cleanup plan and Jupiter

Choose **Cleanup plan** in the report and group the holdings. Grouping reads one balance page from the selected report, with no wallet refresh or Jupiter calls. It preserves each row, even repeated symbols. The plan is independent of the check-up rules. Any keep choices and quotes are temporary and excluded from saved reports.

| Group | Meaning |
|---|---|
| Keep | SOL, USDC and USDT by mint, plus rows you explicitly keep in this view. Undo restores the previous group. |
| Quote eligible | A unique, positive holding with a verified atomic quantity can be checked. Only a timestamped indication counts in the sum. |
| Unpriced | No positive USD value or unit price on the balance page. An exact quantity may still be submitted for a read-only check. |
| No route | Jupiter explicitly returned `NO_ROUTES_FOUND` or `COULD_NOT_FIND_ANY_ROUTE` for this quantity. The quote remains unknown. [Routing errors](https://developers.jup.ag/docs/swap/v1/common-errors) |
| Unknown | Insufficient quantity evidence, an ambiguous holding, disabled provider, timeout, access failure, throttling or an unverified response. A missing route field alone cannot establish no route. |

Choose **Get quote** on one row or check up to three unchecked amounts in order, with a pause between requests. A provider failure stops the batch. The total adds validated USDC output in integer millionths and excludes kept rows. When no indication qualifies the total is blank. Separate observations at different times cannot establish combined proceeds. **Trade preflight** opens the TailCheck project with only the mint prefilled. Enter a USD amount there to inspect a separate model estimate and research pause decision.

[quotes.py](quotes.py) defaults to `https://lite-api.jup.ag/swap/v1/quote` when `JUPITER_QUOTE_URL` is **unset**. An explicit blank or invalid URL disables lookups. Operators can supply a verified, credential-free HTTPS endpoint ending in `/quote` without a query or fragment. An older environment file may explicitly set a blank value. Health and report `quote_enabled` indicate configuration only.

**Recheck before relying on current availability.** [Jupiter's V1 documentation](https://developers.jup.ag/docs/api-reference/swap/v1/quote) describes a legacy interface, shows a different host with an API key and points to V2. The Dec 14 11:32 UTC check above is historical. Tests in this checkout use injected responses. A retired or restricted Lite endpoint returns unknown. No automatic host switching or credential handling is implemented.

Only a unique positive holding with an explicit unsigned `balance_raw` and `decimals` matching the supplied balance gets an `amount_atomic` string. No float is converted back to atoms. See [CoinGecko's balance schema](https://docs.coingecko.com/reference/wallet-token-balances). Old snapshots missing precision remain ineligible. Exact input mint, output mint, input amount, nonempty route and positive integer output must match. The server sends one GET containing only `inputMint`, `outputMint` (Solana USDC) and `amount`. It never sends the wallet, snapshot ID or a key. The UI shows quote time separately from report time and displays the raw optional `priceImpactPct`.

The transport has a three-second socket timeout, a 128 KiB response limit, no redirects and no retries. Per process, one upstream request may be outstanding and at most 30 may start in five minutes. Matching indications retain their original timestamp for 30 seconds. Unknown results cache for 60 seconds. Provider failures pause new requests for 30 seconds, or five minutes after HTTP 429. A confirmed no-route result affects only that quantity. There is no transaction building, signing, custody, account closing or execution.

[MIT license](LICENSE) · Read-only research. No financial advice.
