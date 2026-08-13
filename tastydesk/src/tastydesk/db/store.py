from __future__ import annotations

import json
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

from tastydesk.campaign.graph import attach_positions
from tastydesk.campaign.reconstruct import reconstruct_campaigns
from tastydesk.db.migrate import init_db
from tastydesk.db.models import (
    AlertRow,
    BalanceRow,
    CampaignEventRow,
    CampaignRow,
    GreeksRow,
    MetricsRow,
    OptionMetaRow,
    PositionRow,
    QuoteRow,
    ScreenerRow,
    TradingStatusRow,
    TransactionRow,
    dec,
    parse_dt,
)


def _dt(value: datetime | None) -> str | None:
    if value is None:
        return None
    return value.isoformat()


def _dumps(payload: dict[str, Any]) -> str:
    return json.dumps(payload, default=str)


class BookStore:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.conn = init_db(db_path)

    def close(self) -> None:
        self.conn.close()

    def replace_book(
        self,
        *,
        account_number: str,
        source: str,
        positions: list[PositionRow],
        balance: BalanceRow | None,
        trading_status: TradingStatusRow | None,
        transactions: list[TransactionRow],
        option_meta: list[OptionMetaRow],
        greeks: list[GreeksRow],
        quotes: list[QuoteRow],
        metrics: list[MetricsRow],
        net_liq: list[tuple[str, Decimal, dict[str, Any]]],
        margin_entries: list[tuple[str | None, Decimal, Decimal, dict[str, Any]]],
        roll_gap_days: int,
    ) -> int:
        taken_at = datetime.now(timezone.utc).isoformat()
        cur = self.conn.cursor()
        cur.execute(
            "INSERT INTO snapshots (taken_at, account_number, source) VALUES (?, ?, ?)",
            (taken_at, account_number, source),
        )
        snapshot_id = int(cur.lastrowid)
        for pos in positions:
            cur.execute(
                """
                INSERT INTO positions (
                    snapshot_id, account_number, symbol, instrument_type, underlying_symbol,
                    quantity, quantity_direction, average_open_price, close_price, mark,
                    mark_price, multiplier, cost_effect, realized_day_gain, realized_today,
                    created_at, updated_at, expires_at, raw_json
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    snapshot_id,
                    pos.account_number,
                    pos.symbol,
                    pos.instrument_type,
                    pos.underlying_symbol,
                    str(pos.quantity),
                    pos.quantity_direction,
                    str(pos.average_open_price),
                    str(pos.close_price),
                    None if pos.mark is None else str(pos.mark),
                    None if pos.mark_price is None else str(pos.mark_price),
                    str(pos.multiplier),
                    pos.cost_effect,
                    str(pos.realized_day_gain),
                    str(pos.realized_today),
                    _dt(pos.created_at),
                    _dt(pos.updated_at),
                    _dt(pos.expires_at),
                    _dumps(pos.raw_json),
                ),
            )
        if balance is not None:
            cur.execute(
                """
                INSERT INTO balances (
                    snapshot_id, account_number, cash_balance, derivative_buying_power,
                    used_derivative_buying_power, net_liquidating_value, maintenance_excess,
                    raw_json
                ) VALUES (?,?,?,?,?,?,?,?)
                """,
                (
                    snapshot_id,
                    balance.account_number,
                    str(balance.cash_balance),
                    str(balance.derivative_buying_power),
                    str(balance.used_derivative_buying_power),
                    str(balance.net_liquidating_value),
                    str(balance.maintenance_excess),
                    _dumps(balance.raw_json),
                ),
            )
        if trading_status is not None:
            cur.execute(
                """
                INSERT INTO trading_status (
                    snapshot_id, account_number, is_frozen, is_closing_only, is_closed,
                    short_calls_enabled, options_level, raw_json
                ) VALUES (?,?,?,?,?,?,?,?)
                """,
                (
                    snapshot_id,
                    trading_status.account_number,
                    int(trading_status.is_frozen),
                    int(trading_status.is_closing_only),
                    int(trading_status.is_closed),
                    int(trading_status.short_calls_enabled),
                    trading_status.options_level,
                    _dumps(trading_status.raw_json),
                ),
            )
        cur.execute("DELETE FROM transactions WHERE account_number = ?", (account_number,))
        for txn in transactions:
            cur.execute(
                """
                INSERT INTO transactions (
                    id, account_number, executed_at, transaction_type, transaction_sub_type,
                    description, symbol, instrument_type, underlying_symbol, action,
                    quantity, price, net_value, order_id, raw_json
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    txn.id,
                    txn.account_number,
                    _dt(txn.executed_at),
                    txn.transaction_type,
                    txn.transaction_sub_type,
                    txn.description,
                    txn.symbol,
                    txn.instrument_type,
                    txn.underlying_symbol,
                    txn.action,
                    None if txn.quantity is None else str(txn.quantity),
                    None if txn.price is None else str(txn.price),
                    str(txn.net_value),
                    txn.order_id,
                    _dumps(txn.raw_json),
                ),
            )
        for meta in option_meta:
            cur.execute(
                """
                INSERT INTO option_meta (
                    snapshot_id, symbol, strike_price, expiration_date, days_to_expiration,
                    option_type, settlement_type, exercise_style, streamer_symbol,
                    shares_per_contract
                ) VALUES (?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    snapshot_id,
                    meta.symbol,
                    str(meta.strike_price),
                    meta.expiration_date.isoformat(),
                    meta.days_to_expiration,
                    meta.option_type,
                    meta.settlement_type,
                    meta.exercise_style,
                    meta.streamer_symbol,
                    meta.shares_per_contract,
                ),
            )
        for greek in greeks:
            cur.execute(
                """
                INSERT INTO greeks (
                    snapshot_id, symbol, streamer_symbol, delta, gamma, theta, vega, rho,
                    volatility, price
                ) VALUES (?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    snapshot_id,
                    greek.symbol,
                    greek.streamer_symbol,
                    None if greek.delta is None else str(greek.delta),
                    None if greek.gamma is None else str(greek.gamma),
                    None if greek.theta is None else str(greek.theta),
                    None if greek.vega is None else str(greek.vega),
                    None if greek.rho is None else str(greek.rho),
                    None if greek.volatility is None else str(greek.volatility),
                    None if greek.price is None else str(greek.price),
                ),
            )
        for quote in quotes:
            cur.execute(
                """
                INSERT INTO quotes (snapshot_id, symbol, bid, ask, mark)
                VALUES (?,?,?,?,?)
                """,
                (
                    snapshot_id,
                    quote.symbol,
                    None if quote.bid is None else str(quote.bid),
                    None if quote.ask is None else str(quote.ask),
                    None if quote.mark is None else str(quote.mark),
                ),
            )
        for metric in metrics:
            cur.execute(
                """
                INSERT INTO metrics (
                    snapshot_id, symbol, tw_implied_volatility_index_rank,
                    implied_volatility_percentile, liquidity_rating, beta,
                    earnings_expected_report_date, dividend_ex_date, raw_json
                ) VALUES (?,?,?,?,?,?,?,?,?)
                """,
                (
                    snapshot_id,
                    metric.symbol,
                    None
                    if metric.tw_implied_volatility_index_rank is None
                    else str(metric.tw_implied_volatility_index_rank),
                    metric.implied_volatility_percentile,
                    metric.liquidity_rating,
                    None if metric.beta is None else str(metric.beta),
                    None
                    if metric.earnings_expected_report_date is None
                    else metric.earnings_expected_report_date.isoformat(),
                    None if metric.dividend_ex_date is None else metric.dividend_ex_date.isoformat(),
                    _dumps(metric.raw_json),
                ),
            )
        for time_s, total_close, raw in net_liq:
            cur.execute(
                """
                INSERT INTO net_liq_history (snapshot_id, time, total_close, raw_json)
                VALUES (?,?,?,?)
                """,
                (snapshot_id, time_s, str(total_close), _dumps(raw)),
            )
        for underlying, bp, req, raw in margin_entries:
            cur.execute(
                """
                INSERT INTO margin_entries (
                    snapshot_id, underlying_symbol, buying_power, margin_requirement, raw_json
                ) VALUES (?,?,?,?,?)
                """,
                (snapshot_id, underlying, str(bp), str(req), _dumps(raw)),
            )

        campaigns = reconstruct_campaigns(transactions, roll_gap_days=roll_gap_days)
        self._replace_campaigns(account_number, campaigns)
        self.conn.commit()
        return snapshot_id

    def _replace_campaigns(self, account_number: str, campaigns: list[CampaignRow]) -> None:
        cur = self.conn.cursor()
        cur.execute(
            "DELETE FROM campaign_events WHERE campaign_id IN "
            "(SELECT id FROM campaigns WHERE account_number = ?)",
            (account_number,),
        )
        cur.execute("DELETE FROM campaigns WHERE account_number = ?", (account_number,))
        for camp in campaigns:
            cur.execute(
                """
                INSERT INTO campaigns (
                    id, account_number, underlying_symbol, strategy_plugin, status,
                    opened_at, closed_at, realized_cash, opening_credit, shares_qty,
                    share_avg_price, effective_basis
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    camp.id,
                    camp.account_number,
                    camp.underlying_symbol,
                    camp.strategy_plugin,
                    camp.status,
                    _dt(camp.opened_at),
                    _dt(camp.closed_at),
                    str(camp.realized_cash),
                    str(camp.opening_credit),
                    str(camp.shares_qty),
                    None if camp.share_avg_price is None else str(camp.share_avg_price),
                    None if camp.effective_basis is None else str(camp.effective_basis),
                ),
            )
            for event in camp.events:
                cur.execute(
                    """
                    INSERT INTO campaign_events (
                        campaign_id, event_type, transaction_id, order_id, symbol, action,
                        quantity, price, net_value, executed_at
                    ) VALUES (?,?,?,?,?,?,?,?,?,?)
                    """,
                    (
                        camp.id,
                        event.event_type,
                        event.transaction_id,
                        event.order_id,
                        event.symbol,
                        event.action,
                        None if event.quantity is None else str(event.quantity),
                        None if event.price is None else str(event.price),
                        str(event.net_value),
                        _dt(event.executed_at),
                    ),
                )

    def latest_snapshot_id(self, account_number: str | None = None) -> int | None:
        if account_number:
            row = self.conn.execute(
                "SELECT id FROM snapshots WHERE account_number = ? ORDER BY id DESC LIMIT 1",
                (account_number,),
            ).fetchone()
        else:
            row = self.conn.execute(
                "SELECT id FROM snapshots ORDER BY id DESC LIMIT 1"
            ).fetchone()
        return None if row is None else int(row["id"])

    def load_snapshot(self, snapshot_id: int) -> dict[str, Any]:
        snap = self.conn.execute(
            "SELECT * FROM snapshots WHERE id = ?", (snapshot_id,)
        ).fetchone()
        if snap is None:
            raise KeyError(snapshot_id)
        positions = [
            self._position(row)
            for row in self.conn.execute(
                "SELECT * FROM positions WHERE snapshot_id = ?", (snapshot_id,)
            )
        ]
        bal_row = self.conn.execute(
            "SELECT * FROM balances WHERE snapshot_id = ?", (snapshot_id,)
        ).fetchone()
        status_row = self.conn.execute(
            "SELECT * FROM trading_status WHERE snapshot_id = ?", (snapshot_id,)
        ).fetchone()
        txns = [
            self._txn(row)
            for row in self.conn.execute(
                "SELECT * FROM transactions WHERE account_number = ? ORDER BY executed_at, id",
                (snap["account_number"],),
            )
        ]
        option_meta = {
            row["symbol"]: self._option_meta(row)
            for row in self.conn.execute(
                "SELECT * FROM option_meta WHERE snapshot_id = ?", (snapshot_id,)
            )
        }
        greeks = {
            row["symbol"]: self._greeks(row)
            for row in self.conn.execute(
                "SELECT * FROM greeks WHERE snapshot_id = ?", (snapshot_id,)
            )
        }
        quotes = {
            row["symbol"]: self._quote(row)
            for row in self.conn.execute(
                "SELECT * FROM quotes WHERE snapshot_id = ?", (snapshot_id,)
            )
        }
        metrics = {
            row["symbol"]: self._metrics(row)
            for row in self.conn.execute(
                "SELECT * FROM metrics WHERE snapshot_id = ?", (snapshot_id,)
            )
        }
        campaigns = self.load_campaigns(snap["account_number"])
        net_liq_rows = list(
            self.conn.execute(
                "SELECT time, total_close FROM net_liq_history WHERE snapshot_id = ?",
                (snapshot_id,),
            )
        )
        peak = None
        if net_liq_rows:
            peak = max(dec(r["total_close"]) for r in net_liq_rows)
        margin: dict[str, Decimal] = {}
        for row in self.conn.execute(
            "SELECT underlying_symbol, buying_power FROM margin_entries WHERE snapshot_id = ?",
            (snapshot_id,),
        ):
            if row["underlying_symbol"]:
                margin[row["underlying_symbol"]] = dec(row["buying_power"])
        return {
            "snapshot": dict(snap),
            "positions": positions,
            "balance": None if bal_row is None else self._balance(bal_row),
            "trading_status": None if status_row is None else self._status(status_row),
            "transactions": txns,
            "option_meta": option_meta,
            "greeks": greeks,
            "quotes": quotes,
            "metrics": metrics,
            "campaigns": campaigns,
            "position_campaigns": attach_positions(campaigns, positions),
            "net_liq_peak": peak,
            "margin_bp_by_underlying": margin,
        }

    def load_campaigns(self, account_number: str) -> list[CampaignRow]:
        camps: list[CampaignRow] = []
        for row in self.conn.execute(
            "SELECT * FROM campaigns WHERE account_number = ? ORDER BY opened_at",
            (account_number,),
        ):
            camp = CampaignRow(
                id=row["id"],
                account_number=row["account_number"],
                underlying_symbol=row["underlying_symbol"],
                strategy_plugin=row["strategy_plugin"],
                status=row["status"],
                opened_at=parse_dt(row["opened_at"]) or datetime.now(timezone.utc),
                realized_cash=dec(row["realized_cash"]),
                opening_credit=dec(row["opening_credit"]),
                shares_qty=dec(row["shares_qty"]),
                closed_at=parse_dt(row["closed_at"]),
                share_avg_price=None
                if row["share_avg_price"] is None
                else dec(row["share_avg_price"]),
                effective_basis=None
                if row["effective_basis"] is None
                else dec(row["effective_basis"]),
            )
            camp.events = [
                CampaignEventRow(
                    campaign_id=ev["campaign_id"],
                    event_type=ev["event_type"],
                    net_value=dec(ev["net_value"]),
                    executed_at=parse_dt(ev["executed_at"]) or camp.opened_at,
                    transaction_id=ev["transaction_id"],
                    order_id=ev["order_id"],
                    symbol=ev["symbol"],
                    action=ev["action"],
                    quantity=None if ev["quantity"] is None else dec(ev["quantity"]),
                    price=None if ev["price"] is None else dec(ev["price"]),
                )
                for ev in self.conn.execute(
                    "SELECT * FROM campaign_events WHERE campaign_id = ? ORDER BY executed_at, id",
                    (camp.id,),
                )
            ]
            camps.append(camp)
        return camps

    def get_campaign(self, campaign_id: str) -> CampaignRow | None:
        row = self.conn.execute(
            "SELECT account_number FROM campaigns WHERE id = ?", (campaign_id,)
        ).fetchone()
        if row is None:
            return None
        for camp in self.load_campaigns(row["account_number"]):
            if camp.id == campaign_id:
                return camp
        return None

    def replace_alerts(self, snapshot_id: int, alerts: list[Any]) -> None:
        self.conn.execute("DELETE FROM alerts WHERE snapshot_id = ?", (snapshot_id,))
        for alert in alerts:
            self.conn.execute(
                """
                INSERT INTO alerts (
                    id, snapshot_id, account_number, kind, severity, symbol,
                    underlying_symbol, campaign_id, message, inputs_json, acked, created_at
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    alert.id,
                    snapshot_id,
                    alert.account_number,
                    alert.kind,
                    alert.severity,
                    alert.symbol,
                    alert.underlying_symbol,
                    alert.campaign_id,
                    alert.message,
                    _dumps(alert.inputs),
                    int(alert.acked),
                    _dt(alert.created_at) or datetime.now(timezone.utc).isoformat(),
                ),
            )
        self.conn.commit()

    def list_alerts(self, *, include_acked: bool = True) -> list[AlertRow]:
        sql = "SELECT * FROM alerts ORDER BY created_at DESC, id"
        params: tuple[Any, ...] = ()
        if not include_acked:
            sql = "SELECT * FROM alerts WHERE acked = 0 ORDER BY created_at DESC, id"
        rows = []
        for row in self.conn.execute(sql, params):
            rows.append(
                AlertRow(
                    id=row["id"],
                    snapshot_id=row["snapshot_id"],
                    account_number=row["account_number"],
                    kind=row["kind"],
                    severity=row["severity"],
                    message=row["message"],
                    symbol=row["symbol"],
                    underlying_symbol=row["underlying_symbol"],
                    campaign_id=row["campaign_id"],
                    inputs=json.loads(row["inputs_json"]),
                    acked=bool(row["acked"]),
                    created_at=parse_dt(row["created_at"]),
                )
            )
        return rows

    def ack_alert(self, alert_id: str) -> None:
        self.conn.execute("UPDATE alerts SET acked = 1 WHERE id = ?", (alert_id,))
        self.conn.commit()

    def upsert_watchlist(self, name: str, source: str, symbols: list[str]) -> None:
        now = datetime.now(timezone.utc).isoformat()
        self.conn.execute(
            """
            INSERT INTO watchlists (name, source, updated_at) VALUES (?, ?, ?)
            ON CONFLICT(name) DO UPDATE SET source = excluded.source, updated_at = excluded.updated_at
            """,
            (name, source, now),
        )
        row = self.conn.execute("SELECT id FROM watchlists WHERE name = ?", (name,)).fetchone()
        watchlist_id = int(row["id"])
        self.conn.execute("DELETE FROM watchlist_entries WHERE watchlist_id = ?", (watchlist_id,))
        for symbol in symbols:
            self.conn.execute(
                "INSERT INTO watchlist_entries (watchlist_id, symbol) VALUES (?, ?)",
                (watchlist_id, symbol.upper()),
            )
        self.conn.commit()

    def list_watchlist_symbols(self, name: str = "tastydesk") -> list[str]:
        row = self.conn.execute("SELECT id FROM watchlists WHERE name = ?", (name,)).fetchone()
        if row is None:
            return []
        return [
            r["symbol"]
            for r in self.conn.execute(
                "SELECT symbol FROM watchlist_entries WHERE watchlist_id = ? ORDER BY symbol",
                (int(row["id"]),),
            )
        ]

    def replace_screener(self, rows: list[Any]) -> None:
        self.conn.execute("DELETE FROM screener_rows")
        for item in rows:
            scanned = item.scanned_at or datetime.now(timezone.utc)
            self.conn.execute(
                """
                INSERT INTO screener_rows (
                    scanned_at, underlying_symbol, option_symbol, long_symbol, strategy_plugin,
                    dte, delta, iv_rank, liquidity_rating, earnings_expected_report_date,
                    credit, roc_estimate, roc_source, raw_json
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    scanned.isoformat() if isinstance(scanned, datetime) else str(scanned),
                    item.underlying_symbol,
                    item.option_symbol,
                    item.long_symbol,
                    item.strategy_plugin,
                    item.dte,
                    None if item.delta is None else str(item.delta),
                    None if item.iv_rank is None else str(item.iv_rank),
                    item.liquidity_rating,
                    None
                    if item.earnings_expected_report_date is None
                    else item.earnings_expected_report_date.isoformat(),
                    None if item.credit is None else str(item.credit),
                    None if item.roc_estimate is None else str(item.roc_estimate),
                    item.roc_source,
                    _dumps(item.raw),
                ),
            )
        self.conn.commit()

    def list_screener(self) -> list[ScreenerRow]:
        out: list[ScreenerRow] = []
        for row in self.conn.execute("SELECT * FROM screener_rows ORDER BY underlying_symbol, id"):
            out.append(
                ScreenerRow(
                    underlying_symbol=row["underlying_symbol"],
                    roc_source=row["roc_source"],
                    option_symbol=row["option_symbol"],
                    long_symbol=row["long_symbol"],
                    strategy_plugin=row["strategy_plugin"],
                    dte=row["dte"],
                    delta=None if row["delta"] is None else dec(row["delta"]),
                    iv_rank=None if row["iv_rank"] is None else dec(row["iv_rank"]),
                    liquidity_rating=row["liquidity_rating"],
                    earnings_expected_report_date=None
                    if row["earnings_expected_report_date"] is None
                    else date.fromisoformat(row["earnings_expected_report_date"]),
                    credit=None if row["credit"] is None else dec(row["credit"]),
                    roc_estimate=None if row["roc_estimate"] is None else dec(row["roc_estimate"]),
                    scanned_at=parse_dt(row["scanned_at"]),
                    raw=json.loads(row["raw_json"]),
                )
            )
        return out

    def replace_unconfirmed_tickets(self, account_number: str, tickets: list[Any]) -> None:
        self.conn.execute(
            "DELETE FROM tickets WHERE account_number = ? AND confirmed_at IS NULL",
            (account_number,),
        )
        for ticket in tickets:
            self.upsert_ticket(ticket, commit=False)
        self.conn.commit()

    def upsert_ticket(self, ticket: Any, *, commit: bool = True) -> None:
        payload = ticket.to_json() if hasattr(ticket, "to_json") else ticket
        if not isinstance(payload, dict):
            payload = dict(payload)
        self.conn.execute(
            """
            INSERT INTO tickets (
                ticket_id, account_number, strategy_plugin, intent, campaign_id,
                underlying_symbol, payload_json, hard_block, dry_run_status,
                broker_order_id, confirmed_at, created_at, analyst_stance, analyst_rank
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(ticket_id) DO UPDATE SET
                payload_json = excluded.payload_json,
                hard_block = excluded.hard_block,
                dry_run_status = excluded.dry_run_status,
                broker_order_id = excluded.broker_order_id,
                analyst_stance = excluded.analyst_stance,
                analyst_rank = excluded.analyst_rank
            """,
            (
                payload["ticket_id"],
                payload["account_number"],
                payload["strategy_plugin"],
                payload["intent"],
                payload.get("campaign_id"),
                payload["underlying_symbol"],
                _dumps(payload),
                int(bool(payload.get("risk", {}).get("hard_block"))),
                payload.get("dry_run", {}).get("status", "not_run"),
                payload.get("dry_run", {}).get("broker_order_id"),
                payload.get("confirmed_at"),
                payload["created_at"],
                payload.get("analyst_stance"),
                payload.get("analyst_rank"),
            ),
        )
        if commit:
            self.conn.commit()

    def list_tickets(self, account_number: str | None = None) -> list[dict[str, Any]]:
        sql = "SELECT * FROM tickets ORDER BY created_at DESC"
        params: tuple[Any, ...] = ()
        if account_number:
            sql = "SELECT * FROM tickets WHERE account_number = ? ORDER BY created_at DESC"
            params = (account_number,)
        return [json.loads(row["payload_json"]) for row in self.conn.execute(sql, params)]

    def get_ticket(self, ticket_id: str) -> dict[str, Any] | None:
        row = self.conn.execute(
            "SELECT payload_json FROM tickets WHERE ticket_id = ?", (ticket_id,)
        ).fetchone()
        if row is None:
            return None
        return json.loads(row["payload_json"])

    def confirm_ticket(self, ticket_id: str) -> dict[str, Any] | None:
        payload = self.get_ticket(ticket_id)
        if payload is None:
            return None
        confirmed = datetime.now(timezone.utc).isoformat()
        payload["confirmed_at"] = confirmed
        self.conn.execute(
            "UPDATE tickets SET confirmed_at = ?, payload_json = ? WHERE ticket_id = ?",
            (confirmed, _dumps(payload), ticket_id),
        )
        self.conn.commit()
        return payload

    def write_audit(
        self,
        *,
        actor: str,
        action: str,
        account_number: str | None,
        request: dict[str, Any],
        response: dict[str, Any],
        dry_run: bool = True,
        broker_order_id: int | None = None,
    ) -> str:
        audit_id = str(uuid.uuid4())
        self.conn.execute(
            """
            INSERT INTO audit_log (
                id, ts, actor, action, account_number, request_json, response_json,
                dry_run, broker_order_id
            ) VALUES (?,?,?,?,?,?,?,?,?)
            """,
            (
                audit_id,
                datetime.now(timezone.utc).isoformat(),
                actor,
                action,
                account_number,
                _dumps(request),
                _dumps(response),
                int(dry_run),
                broker_order_id,
            ),
        )
        self.conn.commit()
        return audit_id

    def list_audit(self) -> list[dict[str, Any]]:
        return [
            {
                "id": row["id"],
                "ts": row["ts"],
                "actor": row["actor"],
                "action": row["action"],
                "account_number": row["account_number"],
                "request": json.loads(row["request_json"] or "{}"),
                "response": json.loads(row["response_json"] or "{}"),
                "dry_run": bool(row["dry_run"]),
                "broker_order_id": row["broker_order_id"],
            }
            for row in self.conn.execute("SELECT * FROM audit_log ORDER BY ts DESC")
        ]

    def _position(self, row: Any) -> PositionRow:
        return PositionRow(
            account_number=row["account_number"],
            symbol=row["symbol"],
            instrument_type=row["instrument_type"],
            underlying_symbol=row["underlying_symbol"],
            quantity=dec(row["quantity"]),
            quantity_direction=row["quantity_direction"],
            average_open_price=dec(row["average_open_price"]),
            close_price=dec(row["close_price"]),
            mark=None if row["mark"] is None else dec(row["mark"]),
            mark_price=None if row["mark_price"] is None else dec(row["mark_price"]),
            multiplier=dec(row["multiplier"]),
            cost_effect=row["cost_effect"],
            realized_day_gain=dec(row["realized_day_gain"]),
            realized_today=dec(row["realized_today"]),
            created_at=parse_dt(row["created_at"]) or datetime.now(timezone.utc),
            updated_at=parse_dt(row["updated_at"]) or datetime.now(timezone.utc),
            expires_at=parse_dt(row["expires_at"]),
            raw_json=json.loads(row["raw_json"]),
        )

    def _balance(self, row: Any) -> BalanceRow:
        return BalanceRow(
            account_number=row["account_number"],
            cash_balance=dec(row["cash_balance"]),
            derivative_buying_power=dec(row["derivative_buying_power"]),
            used_derivative_buying_power=dec(row["used_derivative_buying_power"]),
            net_liquidating_value=dec(row["net_liquidating_value"]),
            maintenance_excess=dec(row["maintenance_excess"]),
            raw_json=json.loads(row["raw_json"]),
        )

    def _status(self, row: Any) -> TradingStatusRow:
        return TradingStatusRow(
            account_number=row["account_number"],
            is_frozen=bool(row["is_frozen"]),
            is_closing_only=bool(row["is_closing_only"]),
            is_closed=bool(row["is_closed"]),
            short_calls_enabled=bool(row["short_calls_enabled"]),
            options_level=row["options_level"],
            raw_json=json.loads(row["raw_json"]),
        )

    def _txn(self, row: Any) -> TransactionRow:
        return TransactionRow(
            id=int(row["id"]),
            account_number=row["account_number"],
            executed_at=parse_dt(row["executed_at"]) or datetime.now(timezone.utc),
            transaction_type=row["transaction_type"],
            transaction_sub_type=row["transaction_sub_type"],
            description=row["description"],
            net_value=dec(row["net_value"]),
            symbol=row["symbol"],
            instrument_type=row["instrument_type"],
            underlying_symbol=row["underlying_symbol"],
            action=row["action"],
            quantity=None if row["quantity"] is None else dec(row["quantity"]),
            price=None if row["price"] is None else dec(row["price"]),
            order_id=row["order_id"],
            raw_json=json.loads(row["raw_json"]),
        )

    def _option_meta(self, row: Any) -> OptionMetaRow:
        return OptionMetaRow(
            symbol=row["symbol"],
            strike_price=dec(row["strike_price"]),
            expiration_date=date.fromisoformat(row["expiration_date"]),
            days_to_expiration=int(row["days_to_expiration"]),
            option_type=row["option_type"],
            settlement_type=row["settlement_type"],
            exercise_style=row["exercise_style"],
            streamer_symbol=row["streamer_symbol"],
            shares_per_contract=int(row["shares_per_contract"]),
        )

    def _greeks(self, row: Any) -> GreeksRow:
        return GreeksRow(
            symbol=row["symbol"],
            streamer_symbol=row["streamer_symbol"],
            delta=None if row["delta"] is None else dec(row["delta"]),
            gamma=None if row["gamma"] is None else dec(row["gamma"]),
            theta=None if row["theta"] is None else dec(row["theta"]),
            vega=None if row["vega"] is None else dec(row["vega"]),
            rho=None if row["rho"] is None else dec(row["rho"]),
            volatility=None if row["volatility"] is None else dec(row["volatility"]),
            price=None if row["price"] is None else dec(row["price"]),
        )

    def _quote(self, row: Any) -> QuoteRow:
        return QuoteRow(
            symbol=row["symbol"],
            bid=None if row["bid"] is None else dec(row["bid"]),
            ask=None if row["ask"] is None else dec(row["ask"]),
            mark=None if row["mark"] is None else dec(row["mark"]),
        )

    def _metrics(self, row: Any) -> MetricsRow:
        return MetricsRow(
            symbol=row["symbol"],
            tw_implied_volatility_index_rank=None
            if row["tw_implied_volatility_index_rank"] is None
            else dec(row["tw_implied_volatility_index_rank"]),
            implied_volatility_percentile=row["implied_volatility_percentile"],
            liquidity_rating=row["liquidity_rating"],
            beta=None if row["beta"] is None else dec(row["beta"]),
            earnings_expected_report_date=None
            if row["earnings_expected_report_date"] is None
            else date.fromisoformat(row["earnings_expected_report_date"]),
            dividend_ex_date=None
            if row["dividend_ex_date"] is None
            else date.fromisoformat(row["dividend_ex_date"]),
            raw_json=json.loads(row["raw_json"]),
        )
