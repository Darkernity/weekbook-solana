# Weekbook — Your Solana week, in plain English

## Judge quick start (synthetic; no API key)

```sh
python3 -m unittest discover -s tests -v
PORT=8404 python3 app.py
```

Open http://127.0.0.1:8404/?fixture=1 for a frozen offline example. Data shown
there is synthetic and does not demonstrate live provider access.
`/api/demo.csv` downloads synthetic summary metrics without a wallet or API key. `/api/week.csv?address=<solana-address>` remains the live per-record export (swaps and direct transfers), alongside `/api/week`. Neither route substitutes the other on failure.


**Live demo: https://weekbook.162-35-56-112.sslip.io**

Paste any Solana wallet address (no login, no wallet connection, nothing to sign) and get a clear 7-day recap a newcomer can actually read:

- **Your week in 3 sentences** — actions and holdings only, never invented weekly profit
- **What you swapped** — distinct swap transactions plus reported legs (a routed swap can have several legs), with Solscan receipts
- **Money sent & received** — direct transfers only; movements sharing a transaction with a swap are removed so nothing is counted twice, and the bundled-payment caveat is stated
- **A quick check-up on smaller coins you bought** — up to your 5 biggest smaller-token buys: ease of selling, who holds it, creator controls, how new it is
- **What you hold now**, **all-time profit & loss (clearly labelled NOT THIS WEEK)**, and **what we couldn't check**
- Per-number provenance (CoinGecko endpoint, field, fetch time), a snapshot SHA-256 fingerprint, share link, records CSV, Markdown/JSON download, and print/PDF

![Active week](docs/screenshots/01-active-week.png)
![Home](docs/screenshots/02-home.png)
![Check-up](docs/screenshots/03-checkup.png)

## Setup

Python 3.10+ standard library only — no dependencies to install.

```bash
cp .env.example .env   # then export the values, or set them inline:
COINGECKO_API_KEY=your_key_here PORT=8404 python3 app.py
# open http://127.0.0.1:8404
python3 -m unittest discover -s tests -v   # offline tests, no key needed
```

The API key is read only from the server-side `COINGECKO_API_KEY` environment variable, sent only as the `x-cg-pro-api-key` header, and never logged, returned, or shipped to the browser. Responses are cached for 5 minutes and rate-limited per IP. Upstream failures are returned loudly — sample data is never substituted for live data.

The suite has 19 offline tests, including CSV download and validation using mocked reports.

## Weekbook API

| Endpoint | Response |
|---|---|
| `GET /api/health` | Health, rules version, and whether a CoinGecko key is configured |
| `GET /api/week?address=<solana-address>` | Rolling 7-day report as JSON |
| `GET /api/week.csv?address=<solana-address>` | UTF-8 transaction records download (`weekbook-<solana-address>-records.csv`) |

Both report endpoints share address validation, the per-IP limit, and the report cache. An invalid address returns HTTP 400 with a JSON error. A week with zero records returns HTTP 200 with just the CSV header.

## Records CSV

Choose **Download records CSV** in the report to get records for your accountant or tax software. This is not tax advice. The export provides transaction data without calculating cost basis, gains, fees, or tax treatment.

The CSV uses the report's rolling 7-day UTC window. It includes each reported swap leg and each loaded direct transfer, including small and unpriced transfers hidden in the dashboard. A routed swap can produce multiple rows with the same transaction hash. Transfers sharing a hash with a loaded swap are excluded, including any separate payments bundled in that transaction. The report's pagination limits apply to the export.

- **Swap `valuation_basis`** is `CoinGecko-reported trade USD`, the trade leg's `volume_in_usd`.
- **Transfer `valuation_basis`** is `Today's token price`. Its USD value is the amount multiplied by the current token price used when Weekbook generated the report.

Unavailable values and fields that don't apply are empty. Symbol columns use report labels, which can be shortened mints when the symbol is unavailable. Text that resembles a spreadsheet formula is prefixed with an apostrophe.

## How CoinGecko API is used

CoinGecko API is the entire data layer; removing it removes the product. All calls are live REST calls to the Pro API:

| Endpoint | What it drives |
|---|---|
| `GET /onchain/networks/solana/wallets/{address}/trades?from&to` (cursor pagination, 3×300 cap, truncation stated) | 7-day swaps, legs, reported volume, smaller-token buys |
| `GET /onchain/networks/solana/wallets/{address}/transfers?from&to` (cursor pagination) | Direct transfers, deduplicated against swap transaction hashes |
| `GET /onchain/wallets/{address}/balances?networks=solana` | Current holdings, values, 24h change |
| `GET /onchain/wallets/{address}/pnl?networks=solana` | Cumulative all-time PnL only — never presented as weekly PnL |
| `GET /onchain/networks/solana/tokens/{mint}` | Token names, current prices, pool reserves |
| `GET /onchain/networks/solana/tokens/{mint}/pools` | Pool depth and age for the check-up |
| `GET /onchain/networks/solana/tokens/{mint}/info` | Holder distribution, mint/freeze authority |
| `GET /onchain/networks/solana/tokens/{mint}/top_holders` | Holder snapshot freshness |

This goes well beyond a wallet-interface recipe: a frozen UTC 7-day window with local filtering, swap/transfer deduplication with stated caveats, multi-hop leg accounting, plain-English narrative with hard honesty rules (unpriced is never $0, truncated totals say "at least", weekly PnL is refused), a long-tail buy check-up, explicit data gaps, and a verifiable snapshot fingerprint.

Data by CoinGecko API. Check-up labels and thresholds (`weekbook-rules-1.0.0`) are Weekbook's own rules, not CoinGecko fields or ratings.

## How Solana is used

Weekbook is Solana-native: input is a base58 Solana address validated to exactly 32 bytes, all onchain calls use CoinGecko's `solana` network, swaps cover Solana DEXes (PumpSwap, Humidifi, etc.), the check-up inspects Solana-specific mint/freeze authority and SPL holder distribution, majors are matched by mint (wrapped/native SOL, USDC, USDT) not by symbol, and every swap/transfer links to its Solscan receipt. It is deliberately read-only: a weekly summary should never ask a newcomer to connect a wallet or sign anything.

## Honesty rules

- The PnL endpoint is cumulative, so weekly profit/loss is intentionally omitted and the all-time card is visually separated and labelled.
- Transfer dollar values use today's prices (the transfer feed has amounts, not historical prices) and say so.
- Tiny/unpriced transfers under $1 are hidden from totals with the count disclosed; unpriced holdings are listed without a dollar value.
- Check-up figures are current observations, not conditions at purchase; stale holder data (>24h) is not scored; "couldn't verify" is never shown as safe.
- Empty, quiet, invalid, and Ethereum-address inputs all have plain-English states.

## Built during the hackathon

Built from scratch on 11 Dec 2026, during the Long Tail window (1–15 Dec 2026), for the Consumer Apps track. Honest reuse disclosure: the generic CoinGecko client shape (env-only key, loud failures, call trace) and the check-up threshold approach were adapted from TailCheck, our own team's separate AI Agents entry built earlier the same day. The wallet data layer, weekly engine, narrative, deduplication, UI, exports, and tests are new for Weekbook. No pre-December code or product is included.

Example wallets in the UI are public addresses found as recent traders in trending Solana pools via CoinGecko on 11 Dec 2026; their data is live and keeps changing.

## License

MIT. Not financial advice.
