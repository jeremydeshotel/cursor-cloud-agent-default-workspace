CREATE TABLE IF NOT EXISTS snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    taken_at TEXT NOT NULL,
    account_number TEXT NOT NULL,
    source TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS positions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    snapshot_id INTEGER NOT NULL,
    account_number TEXT NOT NULL,
    symbol TEXT NOT NULL,
    instrument_type TEXT NOT NULL,
    underlying_symbol TEXT NOT NULL,
    quantity TEXT NOT NULL,
    quantity_direction TEXT NOT NULL,
    average_open_price TEXT NOT NULL,
    close_price TEXT NOT NULL,
    mark TEXT,
    mark_price TEXT,
    multiplier TEXT NOT NULL,
    cost_effect TEXT NOT NULL,
    realized_day_gain TEXT NOT NULL,
    realized_today TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    expires_at TEXT,
    raw_json TEXT NOT NULL,
    FOREIGN KEY (snapshot_id) REFERENCES snapshots(id)
);

CREATE TABLE IF NOT EXISTS balances (
    snapshot_id INTEGER PRIMARY KEY,
    account_number TEXT NOT NULL,
    cash_balance TEXT NOT NULL,
    derivative_buying_power TEXT NOT NULL,
    used_derivative_buying_power TEXT NOT NULL,
    net_liquidating_value TEXT NOT NULL,
    maintenance_excess TEXT NOT NULL,
    raw_json TEXT NOT NULL,
    FOREIGN KEY (snapshot_id) REFERENCES snapshots(id)
);

CREATE TABLE IF NOT EXISTS trading_status (
    snapshot_id INTEGER PRIMARY KEY,
    account_number TEXT NOT NULL,
    is_frozen INTEGER NOT NULL,
    is_closing_only INTEGER NOT NULL,
    is_closed INTEGER NOT NULL,
    short_calls_enabled INTEGER NOT NULL,
    options_level TEXT,
    raw_json TEXT NOT NULL,
    FOREIGN KEY (snapshot_id) REFERENCES snapshots(id)
);

CREATE TABLE IF NOT EXISTS transactions (
    id INTEGER PRIMARY KEY,
    account_number TEXT NOT NULL,
    executed_at TEXT NOT NULL,
    transaction_type TEXT NOT NULL,
    transaction_sub_type TEXT NOT NULL,
    description TEXT NOT NULL,
    symbol TEXT,
    instrument_type TEXT,
    underlying_symbol TEXT,
    action TEXT,
    quantity TEXT,
    price TEXT,
    net_value TEXT NOT NULL,
    order_id INTEGER,
    raw_json TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS campaigns (
    id TEXT PRIMARY KEY,
    account_number TEXT NOT NULL,
    underlying_symbol TEXT NOT NULL,
    strategy_plugin TEXT NOT NULL,
    status TEXT NOT NULL,
    opened_at TEXT NOT NULL,
    closed_at TEXT,
    realized_cash TEXT NOT NULL,
    opening_credit TEXT NOT NULL,
    shares_qty TEXT NOT NULL,
    share_avg_price TEXT,
    effective_basis TEXT
);

CREATE TABLE IF NOT EXISTS campaign_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    campaign_id TEXT NOT NULL,
    event_type TEXT NOT NULL,
    transaction_id INTEGER,
    order_id INTEGER,
    symbol TEXT,
    action TEXT,
    quantity TEXT,
    price TEXT,
    net_value TEXT NOT NULL,
    executed_at TEXT NOT NULL,
    FOREIGN KEY (campaign_id) REFERENCES campaigns(id)
);

CREATE TABLE IF NOT EXISTS greeks (
    snapshot_id INTEGER NOT NULL,
    symbol TEXT NOT NULL,
    streamer_symbol TEXT,
    delta TEXT,
    gamma TEXT,
    theta TEXT,
    vega TEXT,
    rho TEXT,
    volatility TEXT,
    price TEXT,
    PRIMARY KEY (snapshot_id, symbol),
    FOREIGN KEY (snapshot_id) REFERENCES snapshots(id)
);

CREATE TABLE IF NOT EXISTS quotes (
    snapshot_id INTEGER NOT NULL,
    symbol TEXT NOT NULL,
    bid TEXT,
    ask TEXT,
    mark TEXT,
    PRIMARY KEY (snapshot_id, symbol),
    FOREIGN KEY (snapshot_id) REFERENCES snapshots(id)
);

CREATE TABLE IF NOT EXISTS option_meta (
    snapshot_id INTEGER NOT NULL,
    symbol TEXT NOT NULL,
    strike_price TEXT NOT NULL,
    expiration_date TEXT NOT NULL,
    days_to_expiration INTEGER NOT NULL,
    option_type TEXT NOT NULL,
    settlement_type TEXT NOT NULL,
    exercise_style TEXT NOT NULL,
    streamer_symbol TEXT NOT NULL,
    shares_per_contract INTEGER NOT NULL,
    PRIMARY KEY (snapshot_id, symbol),
    FOREIGN KEY (snapshot_id) REFERENCES snapshots(id)
);

CREATE TABLE IF NOT EXISTS metrics (
    snapshot_id INTEGER NOT NULL,
    symbol TEXT NOT NULL,
    tw_implied_volatility_index_rank TEXT,
    implied_volatility_percentile TEXT,
    liquidity_rating INTEGER,
    beta TEXT,
    earnings_expected_report_date TEXT,
    dividend_ex_date TEXT,
    raw_json TEXT NOT NULL,
    PRIMARY KEY (snapshot_id, symbol),
    FOREIGN KEY (snapshot_id) REFERENCES snapshots(id)
);

CREATE TABLE IF NOT EXISTS net_liq_history (
    snapshot_id INTEGER NOT NULL,
    time TEXT NOT NULL,
    total_close TEXT NOT NULL,
    raw_json TEXT NOT NULL,
    FOREIGN KEY (snapshot_id) REFERENCES snapshots(id)
);

CREATE TABLE IF NOT EXISTS margin_entries (
    snapshot_id INTEGER NOT NULL,
    underlying_symbol TEXT,
    buying_power TEXT NOT NULL,
    margin_requirement TEXT NOT NULL,
    raw_json TEXT NOT NULL,
    FOREIGN KEY (snapshot_id) REFERENCES snapshots(id)
);

CREATE TABLE IF NOT EXISTS audit_log (
    id TEXT PRIMARY KEY,
    ts TEXT NOT NULL,
    actor TEXT NOT NULL,
    action TEXT NOT NULL,
    account_number TEXT,
    request_json TEXT,
    response_json TEXT,
    dry_run INTEGER,
    broker_order_id INTEGER
);

CREATE TABLE IF NOT EXISTS alerts (
    id TEXT PRIMARY KEY,
    snapshot_id INTEGER,
    account_number TEXT NOT NULL,
    kind TEXT NOT NULL,
    severity TEXT NOT NULL,
    symbol TEXT,
    underlying_symbol TEXT,
    campaign_id TEXT,
    message TEXT NOT NULL,
    inputs_json TEXT NOT NULL,
    acked INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    UNIQUE (snapshot_id, kind, symbol)
);

CREATE TABLE IF NOT EXISTS watchlists (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    source TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS watchlist_entries (
    watchlist_id INTEGER NOT NULL,
    symbol TEXT NOT NULL,
    PRIMARY KEY (watchlist_id, symbol),
    FOREIGN KEY (watchlist_id) REFERENCES watchlists(id)
);

CREATE TABLE IF NOT EXISTS screener_rows (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    scanned_at TEXT NOT NULL,
    underlying_symbol TEXT NOT NULL,
    option_symbol TEXT,
    long_symbol TEXT,
    strategy_plugin TEXT,
    dte INTEGER,
    delta TEXT,
    iv_rank TEXT,
    liquidity_rating INTEGER,
    earnings_expected_report_date TEXT,
    credit TEXT,
    roc_estimate TEXT,
    roc_source TEXT NOT NULL,
    raw_json TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS tickets (
    ticket_id TEXT PRIMARY KEY,
    account_number TEXT NOT NULL,
    strategy_plugin TEXT NOT NULL,
    intent TEXT NOT NULL,
    campaign_id TEXT,
    underlying_symbol TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    hard_block INTEGER NOT NULL,
    dry_run_status TEXT NOT NULL,
    broker_order_id INTEGER,
    confirmed_at TEXT,
    created_at TEXT NOT NULL,
    analyst_stance TEXT,
    analyst_rank INTEGER
);
