# tastydesk

Local tastytrade copilot desk for premium-selling **process** (positions, campaigns, buying power, risk). This is not a yield product and does not send orders in Phase 1.

Premium captured, buying-power usage, and campaign cash-flow are descriptive. They are not a promised return.

## Setup

```bash
cd tastydesk
python3.12 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env
```

Put OAuth values in `.env` (`TT_SECRET`, `TT_REFRESH`, `TASTYDESK_ACCOUNT_ID`) from [tastytrade API access](https://tastyworks-api.readthedocs.io/en/latest/sessions.html). Never commit `.env`.

## Commands

```bash
tastydesk seed-demo    # load golden book into SQLite (no broker)
tastydesk serve        # http://127.0.0.1:8477
tastydesk snapshot     # read-only pull of live book (requires credentials)
pytest                 # offline; does not call the broker
```

Kill switch: set `TASTYDESK_KILL=1` or create `config/kill.switch`. Phase 1 never calls `place_order`.
