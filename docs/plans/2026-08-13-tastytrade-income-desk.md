# Tastytrade Options-Income Desk — Implementation Plan

> **For later Agent Mode:** Phase 1 is the only implementation target of the first build. Do not scaffold Phase 2–5 code, do not send live orders, and do not put an LLM on the order path. This document is architecture, data model, risk policy, file tree, and a phased build. It is not application source.

**Goal:** A local tastytrade-native copilot desk for high-probability premium selling: campaign-aware positions, deterministic risk, alerts, screener, and human-confirmed tickets.

**Architecture:** Broker adapter → campaign graph + risk engine + strategy plugins → alerts → optional analyst LLM (rank/explain only) → human confirm → execution gateway (dry_run first, live off until Phase 5).

**Tech stack:** Python 3.12+, tastyware `tastytrade` SDK **v13.2.3**, FastAPI + HTMX/Jinja local web desk, SQLite, YAML config, env-var secrets. No Kubernetes, no vector DB, no multi-broker, no mobile.

## Global constraints

- Never promise consistent income, monthly return targets, or “set and forget” profits in product copy, success metrics, or UI strings.
- Deterministic risk engine owns sizing-adjacent gates (DTE, delta, BP, concentration, caps). LLM never sizes, never computes BP as source of truth, never calls `place_order`, never relaxes a failed hard check.
- Live `place_order(..., dry_run=False)` is off until Phase 5 on an isolated account number.
- One orchestrator with tools. No LangGraph/CrewAI trading committee.
- Cite only SDK types/methods verified against tastyware v13.2.3 source and docs. Do not invent endpoints.

---

## Clarifying questions (defaults used below)

These are the only items that would change the file tree or risk policy. Everything else is decided.

1. **Sector concentration source.** tastyware `MarketMetricInfo` has no sector/industry field. Default: local `config/sectors.yaml` (symbol → sector). Unknown symbol → **warn**, not hard-block; per-underlying cap still hard-blocks.
2. **Underlying universe.** Default: listed **equities and ETFs**. Cash-settled index options (check `Option.settlement_type`) may enter short-put and credit-spread plugins but the **wheel plugin hard-blocks** (no shares to take). Futures options are out of v1 (`PaperSession` also does not support them).
3. **Per-name contract cap.** Default: **4** short contracts per underlying (hard-block a fifth). Change `risk.max_contracts_per_underlying` if you want a different number.
4. **Desk UI toolkit.** Default: **FastAPI + Jinja/HTMX** (one Python runtime, local browser). Say so if you instead want a Vite/React SPA; that adds `web/` and a Node toolchain.

If you edit any of these before Agent Mode, update §4, §8, and §9 to match.

---

## 1. Verdict and scope

Ship **Idea A** (portfolio/risk copilot + watchlist/screener + alerts + proposed tickets you confirm). Idea B (isolated auto-trading) is **Phase 5 only**, behind the same risk engine, on a separate account number, after Phases 1–4 have been used on the live book without sending orders and after paper-trading the identical playbooks.

This split is **not** falsified by the APIs. Official Open API write access exists (`POST /accounts/{id}/orders`, dry-run, complex OCO/OTO/OTOCO), but: (a) the official sandbox is a weak test bed (24-hour reset, 15-minute delayed quotes, limited symbols — [sandbox](https://developer.tastytrade.com/sandbox/), [paper docs](https://tastyworks-api.readthedocs.io/en/latest/paper.html)); (b) tastyware **removed REST order-chain support** because Tasty stopped those endpoints ([tastyware#297](https://github.com/tastyware/tastytrade/issues/297)), so campaign P/L must be rebuilt locally before any auto loop is trustworthy; (c) FINRA 15-09-style controls (pre-trade checks, kill switch, post-trade monitoring, hard caps) argue for a human-in-the-loop desk first. “It would be cooler to auto-trade” is not a reason to invert this.

**v1 (Phase 1, first Agent Mode pass):** read-only local desk — positions, streamed Greeks, buying power, reconstructed campaign/roll P/L, net delta. No alerts engine, no screener, no tickets, no LLM, no `dry_run=False`.

**v1 will not:** send orders, auto-trade, predict price/direction, ingest news sentiment, price options from scratch, support multiple brokers, or run as a chatbot wrapper.

This Harbor Vite/React demo repo is **unrelated**. Implementation creates a new Python package `tastydesk/` (see §9). Do not bolt this onto `src/App.tsx`.

---

## 2. Architecture

### 2.1 Components and trust boundaries

```
tastytrade REST + DXLink + account streamer
        │
        ▼
┌───────────────────┐     secrets never leave this process
│  Broker adapter   │  Session / Account / streamers only
│  (read + later    │  No LLM import. No plugin imports.
│   gated write)    │
└─────────┬─────────┘
          ▼
┌───────────────────┐
│  Snapshot store   │  SQLite: positions, balances, fills, campaigns
└─────────┬─────────┘
          ▼
┌───────────────────┐     ┌──────────────────┐
│  Campaign graph   │────▶│  Risk engine     │  pure functions + YAML
└─────────┬─────────┘     │  (deterministic) │  hard block vs warn
          │               └────────┬─────────┘
          ▼                        ▼
┌───────────────────┐     ┌──────────────────┐
│  Strategy plugins │────▶│  Alert engine    │  Phase 2+
│  (allowlisted)    │     └────────┬─────────┘
└─────────┬─────────┘              ▼
          │               ┌──────────────────┐
          │               │  Analyst LLM     │  Phase 4: rank/explain
          │               │  (no credentials)│  cannot pass a hard fail
          │               └────────┬─────────┘
          ▼                        ▼
┌───────────────────────────────────────────┐
│  ProposedTicket (schema) + Ticket preview │
└─────────────────────┬─────────────────────┘
                      ▼
┌───────────────────┐
│ Execution gateway │  always dry_run first; account allowlist;
│                   │  kill switch; caps; audit log
│                   │  live send: Phase 5 only
└───────────────────┘
```

**Trust boundaries**

| Boundary | Who may cross it | Who may not |
|---|---|---|
| Broker credentials (`TT_SECRET`, `TT_REFRESH`, later `TW_API_KEY`) | Broker adapter + execution gateway | LLM, plugins, UI templates, tests fixtures |
| Risk verdict | Risk engine only | LLM cannot override `hard_block` |
| Order construction | Strategy plugin → gateway (`LimitOrder` / `MarketOrder` / complex types) | LLM may not emit legs that the plugin did not propose |
| `place_order` / `place_complex_order` | Execution gateway only | Orchestrator tools for the LLM are read-only |

### 2.2 Cited SDK wiring (v13.2.3)

Verified against [tastyware/tastytrade](https://github.com/tastyware/tastytrade) (`VERSION = "13.2.3"`), [SDK docs](https://tastyworks-api.readthedocs.io/en/latest/), and [tastytrade.com/api](https://tastytrade.com/api/) marketing surface (read: balances, positions, history, quotes, chains, market metrics, watchlists, sandbox, multi-leg; marketing still lists order chains — **REST order chains are not in the SDK**; see §3.2).

| Need | Cited type / method | Source |
|---|---|---|
| Auth | `Session(provider_secret, refresh_token, is_test=False)` env `TT_SECRET`, `TT_REFRESH`; token refresh is automatic | `tastytrade/session.py`, [sessions.html](https://tastyworks-api.readthedocs.io/en/latest/sessions.html) |
| Official sandbox | `Session(..., is_test=True)` → `https://api.cert.tastyworks.com` | `CERT_URL`, sandbox page (24h reset, delayed quotes) |
| Paper rehearsal | `PaperSession(api_key)` env `TW_API_KEY`; `PAPER_URL = "https://tastyware.dev/api"`; **Account-class endpoints only** | `tastytrade/paper.py`, [paper.html](https://tastyworks-api.readthedocs.io/en/latest/paper.html) |
| Account | `Account.get(session)` / `Account.get(session, account_number)` | `tastytrade/account.py` |
| Positions | `Account.get_positions(session, include_marks=True, ...)` → `list[CurrentPosition]` | same |
| Balances / BP | `Account.get_balances(session)` → `AccountBalance` (`derivative_buying_power`, `used_derivative_buying_power`, `net_liquidating_value`, `cash_balance`, `maintenance_excess`, …) | same |
| NL history | `Account.get_net_liquidating_value_history(session, time_back="1m")` → `list[NetLiqOhlc]` | same; **not available on certification** (docstring: “can't be certification”) |
| Margin breakdown | `Account.get_margin_requirements(session)` → `MarginReport` / `MarginReportEntry` | same |
| History | `Account.get_history(session, ...)` → `list[Transaction]` | same |
| Orders | `get_live_orders`, `get_order_history`, `get_order` | same |
| Dry-run | `Account.place_order(session, order, dry_run=True)` → `PlacedOrderResponse[UnplacedOrder]` (**no `id`**) | same; [orders.rst](https://github.com/tastyware/tastytrade/blob/master/docs/orders.rst) |
| BP-only dry-run | `Account.get_order_buying_power_effect(session, order)` → `BuyingPowerEffect` | `account.py` |
| Live send (Phase 5) | `place_order(..., dry_run=False)` → `PlacedOrderResponse[PlacedLimitOrder\|…]` with `id: int` | same |
| Complex | `OCOOrder`, `OTOOrder`, `OTOCOOrder`; `place_complex_order(..., dry_run=True)` → `PlacedComplexOrderResponse[UnplacedComplexOrder]` | `tastytrade/order.py` |
| Order types | `LimitOrder`, `MarketOrder`, `StopOrder`, `StopLimitOrder`; `OrderAction`; `Leg`; `build_leg` | same |
| Paper fills | `FillBehavior` (`IMMEDIATE`, `DELAYED`, `NEVER`, `SCHEDULED`, `REJECT`, `PARTIAL`) on `BaseOrder` | same; paper docs |
| Chains | `get_option_chain(session, symbol) -> dict[date, list[Option]]`; `NestedOptionChain.get`; `Option.get` | `tastytrade/instruments.py` |
| Greeks / quotes | `DXLinkStreamer.subscribe(Greeks, streamer_symbols)`; `subscribe(Quote, …)` | `tastytrade/streamer.py`, `tastytrade/dxfeed/greeks.py` |
| Account stream | `AlertStreamer.subscribe_accounts(accounts)`; `listen(CurrentPosition \| AccountBalance \| PlacedOrder \| TradingStatus \| …)` | `streamer.py` (`AlertType`) |
| Metrics | `get_market_metrics(session, symbols) -> list[MarketMetricInfo]` (IV rank/percentile, beta, earnings, liquidity) | `tastytrade/metrics.py` |
| REST quotes | `get_market_data` / `get_market_data_by_type` → `MarketData` (bid/ask/mark/open_interest; combined limit 100) | `tastytrade/market_data.py` |
| Watchlists | `PrivateWatchlist.get/upload/update/add_symbol/remove_symbol` | `tastytrade/watchlists.py` |
| Status | `Account.get_trading_status` → `TradingStatus` (`is_closing_only`, `is_frozen`, `options_level`, `short_calls_enabled`, …) | `account.py` |

**Struck (do not invent):** `Account.get_order_chains`, `OrderChain` REST client, broker-native campaign P/L, `MarketMetricInfo.sector`, a POP field on metrics, Greeks on `CurrentPosition`.

### 2.3 Sequence: challenged short put → roll vs accept assignment

Happy path for **management**, not entry. Phase 1 implements the left half (snapshot + campaign + risk flags on the desk). Phases 2–4 add alerts, proposals, dry_run preview.

```
1. AlertStreamer.listen(CurrentPosition) and/or poll get_positions(include_marks=True)
2. Resolve Option via Option.get(session, position.symbol)
   → strike_price, expiration_date, days_to_expiration, option_type, settlement_type,
     streamer_symbol, shares_per_contract
3. DXLinkStreamer.subscribe(Greeks, [option.streamer_symbol])
   → delta, theta, vega, volatility, price
4. DXLinkStreamer.subscribe(Quote, [option.streamer_symbol, underlying])
   → bid/ask for mark and roll pricing
5. get_market_metrics([underlying]) → earnings.expected_report_date, IV rank, liquidity_rating
6. Campaign graph: attach this short put to open campaign for underlying
   (reconstructed from Transaction history; see §3.2)
7. Risk engine.evaluate_open_position(snapshot, campaign, risk.yaml)
   → flags: DTE, |delta|, credit_captured_pct, earnings blackout, BP%, concentration
8. short_put plugin.manage():
   a. CLOSE if credit_captured_pct ≥ close threshold (warn/propose, not auto)
   b. ROLL_OUT / ROLL_DOWN if challenged (spot ≤ strike or |delta| ≥ manage_delta)
      Build multi-leg LimitOrder:
        BTC existing put + STO later/lower put (same quantity)
      Price = net credit (positive) or debit (negative) per SDK sign convention
   c. HOLD_FOR_ASSIGNMENT if trader prefers wheel and DTE/ITM policy matches
      (no order; desk shows assignment gap risk — see §12)
9. For each proposed order: execution gateway.dry_run()
   → persist UnplacedOrder + BuyingPowerEffect (no broker id)
10. Analyst LLM (Phase 4) ranks surviving tickets with why / why-not
    If risk engine returned hard_block, ticket is not shown as sendable
11. Human confirms on Ticket preview
    Phase 4: persist confirmation only
    Phase 5: gateway may place_order(dry_run=False) on isolated account
```

Roll construction uses **one** `LimitOrder` with two (or more) `Leg`s — the SDK explicitly allows multiple legs on `LimitOrder` ([orders.rst](https://github.com/tastyware/tastytrade/blob/master/docs/orders.rst)). Do not invent a “RollOrder” type.

---

## 3. Data model

SQLite is the system of record for campaigns, alerts, tickets, and audit. Broker payloads are stored as JSON snapshots for replay; typed columns are those we query.

### 3.1 Positions (broker-bound)

Bind to `CurrentPosition` (`tastytrade.account.CurrentPosition`):

| Column | Source field | Notes |
|---|---|---|
| account_number | `account_number` | Must match config allowlist |
| symbol | `symbol` | OCC option or equity symbol |
| instrument_type | `instrument_type` | `InstrumentType.EQUITY_OPTION` / `EQUITY` |
| underlying_symbol | `underlying_symbol` | Campaign key |
| quantity | `quantity` | |
| quantity_direction | `quantity_direction` | `"Long"` / `"Short"` |
| average_open_price | `average_open_price` | Credit received for shorts (with `cost_effect`) |
| close_price / mark | `close_price`, `mark`, `mark_price` | `include_marks=True` |
| multiplier | `multiplier` | Usually 100 for equity options |
| cost_effect | `cost_effect` | `"Credit"` / `"Debit"` |
| realized_day_gain, realized_today | same | Signed via SDK validator |
| created_at, updated_at | same | |
| expires_at | `expires_at` | May be null; prefer `Option.expiration_date` |

**Joined, not on CurrentPosition:** `Option` fields; `Greeks.delta|theta|vega|gamma|rho|volatility|price`; `Quote` bid/ask; `MarketMetricInfo` IV/earnings/liquidity/beta.

**Derived (local):** `dte` from `Option.days_to_expiration`; `credit_captured_pct` = `(avg_open - current_mark) / avg_open` for short premium when `cost_effect` is Credit and mark is the option price; `notional` = `strike_price * shares_per_contract * quantity` for short puts; `delta_dollars` = `greeks.delta * multiplier * quantity * signed_direction`.

### 3.2 Campaigns / rolls (local graph — order chains are gone)

**Fact:** tastyware maintainer removed the `OrderChain` class because “Tasty stopped supporting the order chain endpoints.” The account streamer can still emit an unknown `OrderChain` message ([issue 297](https://github.com/tastyware/tastytrade/issues/297)). Official marketing at tastytrade.com/api still lists order chains. **Do not call a REST order-chain API.** Ignore unknown streamer `OrderChain` payloads until the SDK models them again.

**Lesson from TastyMechanics (steal, don’t clone):** a campaign is the unit of P/L (open → rolls → close/assignment → covered calls), cash-flow based, with a gap rule so a new short put days later is a new chain. TastyMechanics uses CSV; we use `Account.get_history` → `Transaction`.

**Campaign** (SQLite `campaigns`)

| Field | Type | Rule |
|---|---|---|
| id | uuid | Local |
| account_number | str | |
| underlying_symbol | str | |
| strategy_plugin | enum | `short_put` \| `wheel` \| `credit_spread` \| `pmcc` |
| status | enum | `open` \| `assigned` \| `closed` |
| opened_at | datetime | First STO fill |
| closed_at | datetime? | |
| realized_cash | decimal | Sum of `Transaction.net_value` attributed to this campaign |
| opening_credit | decimal | First short premium credit |
| shares_qty | decimal | 0 unless assigned / stock sleeve |
| share_avg_price | decimal? | From equity `CurrentPosition.average_open_price` or Receive Deliver |
| effective_basis | decimal? | share cost − premiums (wheel) |

**CampaignEvent** (`campaign_events`)

| Field | Type | Bind |
|---|---|---|
| campaign_id | fk | |
| event_type | enum | `open` \| `roll` \| `close` \| `assignment` \| `exercise` \| `cc_open` \| `cc_close` \| `dividend` \| `fee` |
| transaction_id | int? | `Transaction.id` |
| order_id | int? | `Transaction.order_id` / `PlacedOrder.id` |
| symbol | str? | |
| action | str? | `Transaction.action` (`OrderAction` values) |
| quantity | decimal? | |
| price | decimal? | |
| net_value | decimal | `Transaction.net_value` (signed) |
| executed_at | datetime | `Transaction.executed_at` |

**Reconstruction algorithm (deterministic, tested with golden histories):**

1. Pull `get_history` for the account (paginated; `page_offset=None` fetches all).
2. Filter `instrument_type` in `{Equity Option, Equity}` and money movements that are dividends/assignment-related (`transaction_type` / `transaction_sub_type` as present on `Transaction` — persist raw JSON; do not assume a closed enum beyond what the SDK types).
3. Group by `underlying_symbol`.
4. Walk chronologically. A new **short_put** campaign starts on `Sell to Open` put with no open campaign. A **roll** is a same-day (or ≤ `roll_gap_days`, default 3) pair of `Buy to Close` + `Sell to Open` on that underlying’s put (or a single multi-leg fill). **Assignment** is inferred when a short put disappears and an equity long of `quantity * 100` appears (and/or a Receive Deliver-style transaction). That **converts** the campaign to `wheel` / `assigned` and subsequent `Sell to Open` calls are `cc_open`. Campaign **closes** when share qty hits 0 and no short option remains.
5. Credit spreads: pair short + long same expiry/type; PMCC: long LEAP call + short near-term call, same underlying.

Do not use TastyMechanics “Days to Free” or annualized-return copy in the UI.

### 3.3 Alerts (Phase 2)

| Field | Type |
|---|---|
| id | uuid |
| created_at | datetime |
| campaign_id / position_symbol | fk / str |
| rule_id | str (matches risk rule ids in §4) |
| severity | `hard_block` \| `warn` |
| payload_json | snapshot used to fire |
| acknowledged_at | datetime? |
| proposed_ticket_id | fk? |

### 3.4 Proposed tickets (Phase 4)

See JSON schema in §6. SQLite `tickets` stores the schema plus dry-run result.

### 3.5 Audit log (all phases that touch the gateway; Phase 1 logs reads)

| Field | Type |
|---|---|
| id | uuid |
| ts | datetime |
| actor | `system` \| `human` \| `gateway` (never `llm` as actor for sends) |
| action | `snapshot` \| `risk_eval` \| `dry_run` \| `confirm` \| `place` \| `kill_switch` \| `reject` |
| account_number | str |
| request_json | redacted (no secrets) |
| response_json | `UnplacedOrder` / `PlacedOrder` / errors |
| dry_run | bool |
| broker_order_id | int? **null on dry_run** |

### 3.6 Watchlists (Phase 3)

Bind to `PrivateWatchlist`: `name`, `watchlist_entries` (`symbol`, `instrument-type`), `group_name`, `order_index`. Local table caches last sync and screener scores.

### 3.7 What to store when dry_run returns `UnplacedOrder`

`UnplacedOrder` has **no `id`**. Persist:

- Full `PlacedOrderResponse` JSON: `buying_power_effect` (`change_in_buying_power`, `current_buying_power`, `new_buying_power`, `change_in_margin_requirement`, `isolated_order_margin_requirement`, `impact`, `effect`, `is_spread`), `order` (`UnplacedOrder`: account_number, tif, order_type, underlying_symbol, status, legs, size, price, source, …), `fee_calculation`, `warnings`, `errors`
- Local `ticket_id` (uuid) as the stable key
- Hash of legs+price+account for idempotency
- `dry_run=true`, `broker_order_id=null`

If `errors` is non-empty, ticket status = `broker_rejected_dry_run` (not sendable).

---

## 4. Risk engine

Pure functions: `evaluate_entry(ctx) -> list[Finding]`, `evaluate_open(ctx) -> list[Finding]`, `evaluate_ticket(ctx, ticket) -> list[Finding]`. Config: `config/risk.yaml`. Fail-closed on missing market data for **hard** rules (cannot prove the check → `hard_block` with reason `data_unavailable:<rule_id>`). Warn-rules may skip if data missing and log `data_unavailable`.

`Finding`: `{rule_id, severity: hard_block|warn, message, inputs, threshold, actual}`.

A ticket with any `hard_block` cannot be confirmed-to-send. Warn findings display and are included in LLM why/why-not.

### 4.1 Rules

| rule_id | Input | Threshold source | Fail |
|---|---|---|---|
| `plugin_allowlist` | `ticket.strategy_plugin` | `risk.plugins` list | **hard_block** if not in `{short_put, wheel, credit_spread, pmcc}` |
| `account_allowlist` | `Account.account_number` | `config.account_id` (Phase 5 adds `isolated_account_id`) | **hard_block** mismatch |
| `kill_switch` | `config/kill.switch` file or `TASTYDESK_KILL=1` | present/true | **hard_block** all tickets; Phase 1 shows banner |
| `trading_status` | `TradingStatus.is_frozen`, `is_closing_only`, `is_closed` | n/a | **hard_block** new risk if frozen/closed; closing-only → **hard_block** STO, allow BTC |
| `dte_entry` | `Option.days_to_expiration` | `short_premium.dte_min=21`, `dte_max=45` (PMCC long: `pmcc.long_dte_min=300`) | **hard_block** entry outside band |
| `dte_manage` | same | `manage.dte_warn=21`, `dte_hard=7` | **warn** / **hard_block** (hard = force propose close/roll, still human) |
| `short_delta` | `abs(Greeks.delta)` of short leg | entry `delta_max=0.30`; manage `delta_warn=0.25`, `delta_challenge=0.40` | entry **hard_block** if `> delta_max`; open **warn** / challenged flag |
| `credit_captured` | `(opening_credit - mark) / opening_credit` | `close_warn=0.50` | **warn** propose close (not a hard block to stay open) |
| `bp_usage` | `used_derivative_buying_power / derivative_buying_power` from `AccountBalance`; ticket uses `BuyingPowerEffect.new_buying_power` after dry_run | `bp_warn=0.50`, `bp_hard=0.70` | **warn** / **hard_block** risk-increasing orders |
| `max_contracts_order` | sum of short-leg `Leg.quantity` | `max_contracts_per_order=5` | **hard_block** |
| `max_contracts_underlying` | open short qty + ticket qty per `underlying_symbol` | `max_contracts_per_underlying=4` | **hard_block** (blocks a fifth) |
| `max_notional_order` | `strike * shares_per_contract * qty` (naked put); spread = max loss; PMCC = long debit + short margin | `max_notional_per_order=50000` | **hard_block** |
| `duplicate_position` | existing campaign same underlying + same plugin + overlapping expiry window | `duplicate_expiry_window_days=7` | **hard_block** new **entry**; rolls exempt |
| `earnings_blackout` | `MarketMetricInfo.earnings.expected_report_date` | `earnings_blackout_days=7` | **hard_block** new entry if report in window; **warn** on open |
| `liquidity` | `MarketMetricInfo.liquidity_rating`, `MarketData` bid/ask size | `min_liquidity_rating=2` (SDK is `int \| None`; treat None as fail-closed for entry) | **hard_block** entry; **warn** manage |
| `iv_rank_entry` | `tw_implied_volatility_index_rank` (Decimal) falling back to parsed `implied_volatility_index_rank` | `iv_rank_min=0.30` | **warn** only (IV is not a hard safety cap) |
| `concentration_underlying_bp` | `MarginReportEntry.buying_power` share vs `AccountBalance.derivative_buying_power` | `max_underlying_bp_pct=0.15` | **hard_block** |
| `concentration_sector_bp` | same, grouped via `config/sectors.yaml` | `max_sector_bp_pct=0.25` | **hard_block** if mapped; **warn** if unmapped |
| `net_liq_drawdown` | `AccountBalance.net_liquidating_value` vs peak `NetLiqOhlc.total_close` over `time_back=1m` | `dd_warn=0.10`, `dd_hard=0.15` | **warn** / **hard_block** new risk-increasing; **not** available in official sandbox |
| `defined_risk_max_loss` | spread width × 100 × qty − credit | `credit_spread.max_loss_per_contract=500` | **hard_block** |
| `pmcc_structure` | long DTE, short DTE, long delta > short delta, both calls | `pmcc.*` | **hard_block** if not a call calendar debit |
| `settlement_wheel` | `Option.settlement_type` | equity-style only for wheel | **hard_block** wheel on cash-settled |
| `index_vs_equity` | `Option.option_chain_type`, `settlement_type` | config `allow_cash_settled_premium=true` | **warn** on AM-settled / cash-settled; wheel still hard |
| `early_exercise_div` | `MarketMetricInfo.dividend_ex_date` vs DTE for **short calls** | `div_ex_warn_days=2` | **warn** (American `exercise_style`) |
| `gateway_live_disabled` | phase flag | `live_sends=false` until Phase 5 | **hard_block** `dry_run=False` |

LLM output is **not an input** to any rule.

---

## 5. Strategy plugins

No plugin → no proposed trade. Each plugin exposes `screen_entry`, `manage`, `required_fields`.

### 5.1 Short put (incl. roll out/down)

**Entry screen:** `OptionType.PUT`, `OrderAction.SELL_TO_OPEN`; DTE 21–45; `abs(delta)` ≤ 0.30; IV rank warn gate; liquidity; earnings blackout; notional = cash-secured or naked per `Account.margin_or_cash` (`Cash` → require `strike*100*qty ≤ cash_balance` **hard_block**); ROC = credit / `BuyingPowerEffect.impact` (Phase 4 dry_run; Phase 3 screener may estimate with `get_order_buying_power_effect` without persisting a ticket).

**Management:** credit_captured ≥ 50% → propose BTC close; challenged (`delta` or spot vs strike) → propose roll **out** (later `expiration_date`, similar delta) and/or roll **down** (lower `strike_price`); never propose a roll that fails `max_contracts_underlying` or BP hard rules.

**Required fields:** `CurrentPosition`, `Option` (strike, expiry, dte, settlement, streamer_symbol), `Greeks.delta`, `Quote` or `MarketData` mark, `MarketMetricInfo` earnings/IV/liquidity, `AccountBalance`, campaign opening_credit.

### 5.2 Assignment → covered call / wheel

**Entry:** not a screener entry; **event-driven** from campaign conversion (short put gone + long equity).

**Management:** sell calls `DTE` 21–45, `delta` ≤ 0.30, strike ≥ effective_basis **warn** if below basis (trader may still accept); earnings/div ex **warn**; `TradingStatus.short_calls_enabled` must be true else **hard_block**.

**Assignment specifics:** American equity can be assigned early; cash-settled index **hard_block**. Gap risk overnight is displayed, not “managed away.”

**Required fields:** equity `CurrentPosition` (qty, average_open_price), call chain via `get_option_chain` / `NestedOptionChain`, Greeks on candidate shorts, dividend_ex_date, campaign effective_basis.

### 5.3 Credit spread (defined risk)

**Entry:** vertical: STO OTM short + BTO further OTM long, same `expiration_date` and `option_type`; width → max loss; `is_spread` on dry_run `BuyingPowerEffect` should be true (**warn** if false). Put credit spread is the primary; call credit spread allowed if plugin config `allow_call_spreads=true` (default false).

**Management:** 50% credit captured close; challenged short delta → propose close (not naked the long); do not roll a spread by dropping the long (**hard_block** if ticket would leave a naked short unless short_put plugin and BP/notional pass — still a **different** plugin, so refuse).

**Required fields:** two `Option`s, two Greeks, width, credit, `BuyingPowerEffect`.

### 5.4 PMCC (long LEAP call + short near-term call)

**Entry:** BTO call `dte ≥ 300`, STO call `dte` 21–45, short strike typically ≥ long strike (warn if inverted), net debit; short `abs(delta)` ≤ 0.30; long delta should exceed short delta (**hard_block** if structure is not long call + short call).

**Management:** manage the **short** like a covered call; do not sell the LEAP as a “close 50%” without a dedicated close ticket; assignment on short call → **warn** (share delivery / exercise of long is a different campaign event).

**Required fields:** both `Option`s, both Greeks, net debit, `BuyingPowerEffect`, `settlement_type`.

---

## 6. Agent topology

**One orchestrator** (`tastydesk.orchestrator`). Tools are Python callables the LLM may invoke in Phase 4. The LLM process **does not** receive `Session`, refresh tokens, or gateway write methods.

### 6.1 Tool list (LLM-visible)

| Tool | Returns | Write? |
|---|---|---|
| `get_desk_snapshot()` | positions + greeks + BP + net delta + campaign summaries | no |
| `get_campaign(campaign_id)` | events + cash-flow P/L | no |
| `get_risk_findings(scope)` | engine findings | no |
| `get_alerts(status)` | Phase 2+ | no |
| `get_screener_rows(filters)` | Phase 3+ | no |
| `get_proposed_tickets()` | plugin tickets + dry_run BP already computed by gateway | no |
| `explain_ticket(ticket_id)` | structured facts only | no |

**Not tools:** `place_order`, `place_complex_order`, `set_kill_switch` (human/UI only), `update_risk_yaml`, `size_position`.

### 6.2 Allowed LLM output

A JSON array of ranked recommendations. No legs the plugin did not emit. No size changes. No “override risk.”

```json
{
  "recommendations": [
    {
      "ticket_id": "uuid",
      "rank": 1,
      "stance": "prefer" | "acceptable" | "avoid",
      "why": ["…"],
      "why_not": ["…"],
      "risk_findings_acknowledged": ["credit_captured", "dte_manage"]
    }
  ],
  "notes": "plain-language summary of the book, no return promises"
}
```

If a ticket has `hard_block`, the model may only explain the block (`stance: "avoid"`). The UI already hides Send.

### 6.3 ProposedTicket JSON schema

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "title": "ProposedTicket",
  "type": "object",
  "additionalProperties": false,
  "required": [
    "ticket_id", "account_number", "strategy_plugin", "intent",
    "campaign_id", "underlying_symbol", "legs", "order_type",
    "time_in_force", "limit_price", "quantity_unit", "risk",
    "dry_run", "created_at"
  ],
  "properties": {
    "ticket_id": { "type": "string", "format": "uuid" },
    "account_number": { "type": "string" },
    "strategy_plugin": {
      "enum": ["short_put", "wheel", "credit_spread", "pmcc"]
    },
    "intent": {
      "enum": ["open", "roll", "close", "cc_open", "cc_close"]
    },
    "campaign_id": { "type": ["string", "null"] },
    "underlying_symbol": { "type": "string" },
    "legs": {
      "type": "array",
      "minItems": 1,
      "items": {
        "type": "object",
        "required": ["symbol", "instrument_type", "action", "quantity"],
        "properties": {
          "symbol": { "type": "string" },
          "instrument_type": { "enum": ["Equity Option", "Equity"] },
          "action": {
            "enum": [
              "Buy to Open", "Buy to Close",
              "Sell to Open", "Sell to Close"
            ]
          },
          "quantity": { "type": "integer", "minimum": 1 }
        }
      }
    },
    "order_type": { "enum": ["Limit", "Market"] },
    "time_in_force": { "enum": ["Day", "GTC"] },
    "limit_price": {
      "type": ["string", "null"],
      "description": "Decimal string; SDK: positive=credit, negative=debit"
    },
    "quantity_unit": { "type": "integer", "minimum": 1 },
    "complex": {
      "type": ["object", "null"],
      "description": "If set, maps to OCOOrder/OTOOrder/OTOCOOrder; v1 plugins default null (simple multi-leg LimitOrder)"
    },
    "risk": {
      "type": "object",
      "required": ["findings", "hard_block"],
      "properties": {
        "findings": { "type": "array" },
        "hard_block": { "type": "boolean" }
      }
    },
    "dry_run": {
      "type": "object",
      "required": ["status"],
      "properties": {
        "status": {
          "enum": ["not_run", "ok", "broker_rejected_dry_run"]
        },
        "buying_power_effect": { "type": ["object", "null"] },
        "unplaced_order": { "type": ["object", "null"] },
        "fee_calculation": { "type": ["object", "null"] },
        "warnings": { "type": "array" },
        "errors": { "type": "array" },
        "broker_order_id": { "type": "null" }
      }
    },
    "created_at": { "type": "string", "format": "date-time" },
    "confirmed_at": { "type": ["string", "null"] }
  }
}
```

Gateway maps `legs` → `Option.build_leg` / `Equity.build_leg` + `LimitOrder(price=Decimal(limit_price))`. Default v1 tickets are **not** OCO; OCO take-profit/stop on short puts is optional Phase 4 config (`use_oco_on_entry: false` by default) because short-option stops have gap risk and must not be implied as protection.

---

## 7. Execution gateway

Always:

1. Load kill switch → fail closed.
2. Assert `account_number` ∈ allowlist (`config.account_id` only in Phases 1–4).
3. Assert plugin allowlist + risk `evaluate_ticket` with no `hard_block`.
4. Caps: contracts, notional (repeat of engine; defense in depth).
5. `await account.place_order(session, order, dry_run=True)` (or `place_complex_order`).
6. Persist audit row. Store `UnplacedOrder` **without** fabricating an id.
7. If `live_sends` and human confirmed and Phase 5 isolated account: `dry_run=False`, persist `PlacedOrder.id`.
8. On `TradingStatus.is_frozen` or streamer disconnect during send: kill switch auto-trip.

Phase 1–4: step 7 is unreachable (`live_sends=false` is a hard rule).

Paper (Phase 5 rehearsal): `PaperSession` + `FillBehavior` to script fills; still run the same gateway. Official sandbox is optional smoke only, never the quality gate.

---

## 8. UI

Local web desk at `http://127.0.0.1:8477` (configurable). No marketing landing page, no chatbot chrome, no mobile layout work.

| Screen | Phase | Contents |
|---|---|---|
| **Positions / Campaigns** | 1 | Table of positions with delta, DTE, mark, credit captured %, campaign P/L (realized cash + open mark), net delta header, BP used / derivative BP, net liq. Expand campaign timeline (events). Copy: “premium received / captured — not a yield target.” |
| **Risk** | 1 (read-only findings) | Findings list, kill-switch state, concentration by underlying (and sector if mapped), drawdown vs 1m peak. |
| **Screener** | 3 | Watchlist symbols + IV rank, liquidity, earnings date, candidate delta/DTE/ROC. Sync `PrivateWatchlist`. |
| **Alerts** | 2 | Roll / close / assignment / DTE / delta / 50% captured. Ack. |
| **Ticket preview** | 4 | Legs, limit (credit+/debit−), dry_run BP delta, fees, warnings/errors, risk findings. Confirm = persist intent. Send disabled until Phase 5. |

Header always: account number, `live_sends=off`, kill switch.

---

## 9. File tree

New package root `tastydesk/` (do not use Harbor `src/`).

```
tastydesk/
  pyproject.toml
  README.md                          # operator setup, no return claims
  .env.example                       # TT_SECRET, TT_REFRESH, TASTYDESK_ACCOUNT_ID, TASTYDESK_KILL
  config/
    desk.yaml                        # account_id, poll_seconds, host/port, live_sends: false
    risk.yaml                        # all thresholds in §4
    sectors.yaml                     # SYMBOL: sector
    plugins.yaml                     # per-plugin DTE/delta bands
  src/tastydesk/
    __init__.py
    config.py                        # load YAML + env; never log secrets
    db/
      schema.sql
      migrate.py
      models.py                      # dataclasses / SQL rows
    broker/
      session.py                     # Session factory (is_test flag)
      accounts.py                    # Account.get, get_positions, get_balances, get_history, get_trading_status, get_margin_requirements, get_net_liquidating_value_history
      instruments.py                 # Option.get, get_option_chain, NestedOptionChain.get
      metrics.py                     # get_market_metrics
      market_data.py                 # get_market_data_by_type
      streamer_dxlink.py             # DXLinkStreamer Greeks/Quote
      streamer_alerts.py             # AlertStreamer.subscribe_accounts
      watchlists.py                  # PrivateWatchlist (Phase 3)
      paper.py                       # PaperSession wrapper (Phase 5 only)
    campaign/
      reconstruct.py                 # history → campaigns
      graph.py                       # attach live positions
      pnl.py                         # cash-flow P/L
    risk/
      engine.py
      rules.py                       # one function per rule_id
      findings.py
    plugins/
      base.py                        # Protocol: screen_entry, manage, required_fields
      short_put.py
      wheel.py
      credit_spread.py
      pmcc.py
      registry.py                    # allowlist
    alerts/
      engine.py                      # Phase 2
      rules.py
    screener/
      scan.py                        # Phase 3
    analyst/
      orchestrator.py                # Phase 4
      tools.py                       # read-only tools
      schema.py                      # ProposedTicket
    gateway/
      dry_run.py                     # Phase 4
      caps.py
      killswitch.py
      audit.py
      live.py                        # Phase 5; importable but live_sends gated
    desk/
      app.py                         # FastAPI
      routes_positions.py
      routes_risk.py
      routes_alerts.py               # Phase 2
      routes_screener.py             # Phase 3
      routes_tickets.py              # Phase 4
      templates/
        base.html
        positions.html
        risk.html
        alerts.html
        screener.html
        ticket.html
      static/
        desk.css
    cli.py                           # `tastydesk serve`, `tastydesk snapshot`
  tests/
    golden/positions/                # anonymized CurrentPosition JSON
    golden/history/                  # Transaction lists for reconstruction
    golden/risk/                     # input snapshot + expected findings
    test_campaign_reconstruct.py
    test_risk_rules.py
    test_plugins_short_put.py
    test_gateway_dry_run_persist.py  # Phase 4; UnplacedOrder has no id
    conftest.py                      # no live network; fixtures only
  scripts/
    snapshot_book.py                 # opt-in: pull live read-only JSON into golden/ (never commits secrets)
```

No `utils.py` dumping ground. No Docker/CI in Phase 1 unless the later agent is explicitly asked.

---

## 10. Phased delivery

### Phase 1 — Desk (FIRST Agent Mode pass — only this)

Read-only: OAuth `Session`, `Account.get_positions(include_marks=True)`, `get_balances`, `get_history` → campaign reconstruction, `Option.get` + `DXLinkStreamer` Greeks/Quote, net delta, BP usage, campaign/roll P/L, Risk screen (findings only), kill-switch banner, SQLite snapshots.

**Out of scope for the first pass:** alerts engine, screener, watchlist sync, tickets, dry_run, LLM, PaperSession, live sends, official sandbox as a requirement.

### Phase 2 — Alerts

Poll/stream positions; fire roll / close / assignment / DTE / delta / 50% credit captured; persist + Alerts screen.

### Phase 3 — Screener + watchlist sync

`get_market_metrics` + nested chain + Greeks for watchlist names; IV rank, liquidity, earnings, delta, DTE, ROC estimate via `get_order_buying_power_effect`; `PrivateWatchlist` pull/push.

### Phase 4 — Tickets

Plugins emit `ProposedTicket`; gateway **always** `place_order(..., dry_run=True)`; Ticket preview; human confirm persists intent; **no live send**. Optional analyst LLM ranks. OCO/OTO/OTOCO only if explicitly enabled in config.

### Phase 5 — Isolated auto (later gated milestone — not in the first build)

1. Paper: `PaperSession` + `temporary_account` / dedicated paper account; `FillBehavior`; same playbooks; same risk engine.
2. Tiny live caps on **`config.isolated_account_id`** (second account number). Never from the LLM. Kill switch, post-trade `AlertStreamer.listen(PlacedOrder)`, daily notional/contract caps.
3. Official sandbox is **not** the rehearsal environment.

---

## 11. Testing

Phase 1 tests are **offline**:

- Golden `CurrentPosition` + `Transaction` JSON → campaign graph (open, two rolls, assignment, covered call, close).
- Golden risk cases: fifth contract same name → `max_contracts_underlying` hard_block; DTE 5 → `dte_manage` hard; earnings in 3 days → entry hard; kill switch on → all tickets blocked (even if tickets don’t exist yet, unit-test the rule).
- Greeks/delta netting math with fixture `Greeks` payloads (`delta`, `multiplier`, `quantity_direction`).
- **Never** call `place_order` against production in Phase 1 tests. Do not require `TT_REFRESH` for CI.
- Optional operator script `scripts/snapshot_book.py` writes local golden files from a live **read** session; those files stay gitignored unless anonymized.

Phase 4+: mock `place_order` to return `PlacedOrderResponse[UnplacedOrder]` without `id`; assert audit `broker_order_id is None`.

Phase 5: `PaperSession.temporary_account` if `TW_API_KEY` present; skip otherwise. Never test live orders as a default.

---

## 12. Non-goals and risks

**Non-goals:** multi-broker, mobile, price prediction, news-sentiment, custom options pricer, autonomous hedge fund, Kubernetes, vector DB, multi-tenancy, social copy-trading, LangGraph councils, cloning TastyMechanics/QuantWheel/Option Alpha UI.

**Existing tools — lessons only**

| Tool | Lesson | Do not copy |
|---|---|---|
| TastyMechanics | Campaign as cash-flow graph; roll gap; assignment converts the story | CSV-only, “Days to Free,” scorecards that look like yield |
| wheel-it / AllYouNeedIsWheel | Human-on-trigger is the right default | IB-specific auto wheel |
| QuantWheel “LLM council” | LLM as idea layer is a product risk | Multi-model debate, copy-trading, return marketing |
| Option Alpha / Trade Steward | No-code bots hide the risk engine | Opaque automation on the live book |

**Operational risks**

- **Assignment gap:** ITM short puts can assign overnight; desk can warn, not prevent.
- **Early exercise:** American short calls near ex-div (`exercise_style`, `dividend_ex_date`).
- **Index vs equity:** cash-settled / AM-settled (`settlement_type`, `option_chain_type`) — no share wheel.
- **Sandbox vs PaperSession:** sandbox resets 24h, delayed quotes, limited symbols, NL history disallowed on cert. PaperSession: paid tastyware API, Account endpoints only, equities/index options only, controllable `FillBehavior`. Prefer PaperSession for Phase 5.
- **Order chains missing:** campaign bugs will look like P/L bugs; golden histories are mandatory.
- **Secrets:** `TT_SECRET` / `TT_REFRESH` (and later `TW_API_KEY`) in env only; `.env` gitignored; never pass to LLM tools; never write into SQLite audit.
- **You remain responsible** for every live order. This desk does not make the book “supervised” in a FINRA-member sense; 15-09 is used as a **control checklist** (pre-trade, kill switch, post-trade, caps, change management), not a claim of compliance.

---

## 13. Success criteria

Operational process metrics only. No monthly return, win-rate, or “income” targets.

**Phase 1 (first build)**

- Desk shows all open option/equity positions for `config.account_id` with streamed `Greeks.delta` and DTE within 5s of page load on a normal book (≤ ~50 option rows).
- Header shows `derivative_buying_power`, `used_derivative_buying_power`, `net_liquidating_value`, and portfolio net delta.
- A rolled put (BTC+STO in golden history) appears as **one** campaign with two events and combined `realized_cash`, not two unrelated trades.
- Risk screen flags a synthetic fifth short contract in the same underlying as `max_contracts_underlying` **hard_block**.
- Kill switch file/env paints a persistent banner; no code path in Phase 1 calls `place_order`.
- UI strings contain no yield/income promises (checklist grep: `guaranteed`, `monthly return`, `set and forget`, `target %`).

**Later phases (not first pass)**

- Phase 2: challenged put (`|delta| ≥ 0.40` or DTE ≤ 21) creates a `warn` alert without sending an order.
- Phase 4: challenged put surfaces a roll `ProposedTicket` with dry_run `BuyingPowerEffect` (change in BP) in **under 8 seconds**; `broker_order_id` is null.
- Phase 4: LLM cannot make a `hard_block` ticket sendable.
- Phase 5: live send refused if account ≠ `isolated_account_id` or `TASTYDESK_KILL=1`.

---

## 14. Open questions

Only items that still change file tree or risk policy if you override the defaults in the questions at the top:

1. Sector YAML vs drop sector rule (unmapped = warn is the default).
2. Include cash-settled index premium in the short-put universe (default yes, wheel no).
3. `max_contracts_per_underlying: 4` vs another cap.
4. HTMX desk vs React SPA.

Not open: copilot-first vs auto-first; LLM placing orders; Phase 5 in the first Agent Mode pass.

---

## Research citations (fetched, not recalled)

- [tastytrade Open API marketing](https://tastytrade.com/api/) — read/write surface; order chains advertised.
- [Developer sandbox](https://developer.tastytrade.com/sandbox/) — `api.cert.tastyworks.com`, 24h reset, delayed quotes.
- [Developer FAQ](https://developer.tastytrade.com/faq/) — 15-minute access tokens; sandbox vs production hosts.
- [tastyware SDK docs](https://tastyworks-api.readthedocs.io/en/latest/) and module refs: account, order, metrics, streamer, paper, watchlists, session, instruments.
- GitHub source (v13.2.3): `tastytrade/{account,order,metrics,session,paper,watchlists,instruments,streamer,market_data,__init__}.py`.
- [tastyware#297](https://github.com/tastyware/tastytrade/issues/297) — OrderChain REST removed; streamer still emits.
- [Paper API guide](https://tastyworks-api.readthedocs.io/en/latest/paper.html) — sandbox weaknesses; `PaperSession`; `FillBehavior`.
- [FINRA Notice 15-09](https://www.finra.org/rules-guidance/notices/15-09) — pre-trade, kill switch, post-trade monitoring, code change control (checklist, not a compliance attestation).

---

## First Agent Mode pass — task outline (Phase 1 only)

When you explicitly say to build, implement in this order. Do not start Phase 2+.

1. Scaffold `tastydesk/` package, `pyproject.toml` (`tastytrade>=13.2.3`, `fastapi`, `jinja2`, `uvicorn`, `pydantic`, `pyyaml`, `httpx` as needed), `.env.example`, `config/*.yaml`, SQLite schema.
2. Broker session + read methods with typed wrappers; no writes.
3. Snapshot job: positions, balances, trading status, history → SQLite.
4. Campaign reconstruction + golden tests.
5. DXLink Greeks/Quote attach; net delta.
6. Risk engine + golden tests (including fifth-position hard block); Risk screen.
7. Positions/Campaigns + Risk HTML; `tastydesk serve`.
8. Grep UI for forbidden yield copy; `pytest` offline.

Stop there.
