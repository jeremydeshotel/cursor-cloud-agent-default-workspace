# tastydesk

Local tastytrade copilot desk for premium-selling **process** (positions, campaigns, buying power, risk, alerts, screener, dry-run tickets). This is not a yield product and does not send live orders.

Premium captured, buying-power usage, ROC estimates, and campaign cash-flow are descriptive. They are not a promised return.

## Setup

```bash
cd tastydesk
python3.12 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

`tastydesk serve` creates `.env` from `.env.example` if the file is missing. Demo defaults:

- `TASTYDESK_ACCOUNT_ID=DEMO0001`
- `TASTYDESK_DEMO=1`
- empty `TT_SECRET` / `TT_REFRESH` (offline book)

Put live OAuth values in `.env` only when you want `tastydesk snapshot`. Never commit `.env`.

## Commands

```bash
tastydesk seed-demo    # load golden book + alerts/screener/tickets
tastydesk serve        # http://127.0.0.1:8477 (polls the book on `poll_seconds`)
tastydesk refresh      # rebuild alerts, screener, dry-run tickets
tastydesk snapshot     # read-only pull of live book (requires credentials)
pytest                 # offline; does not call the broker
```

Kill switch: set `TASTYDESK_KILL=1` or create `config/kill.switch`. The gateway always calls `place_order(..., dry_run=True)`. Confirm on a ticket stores intent only. Live send is off.
