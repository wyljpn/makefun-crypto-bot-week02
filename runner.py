"""Live runner: Binance public hourly klines -> strategy.decide ->
predicted.gg REST orders. Stdlib only.

Environment:
  CT_API_KEY   predicted.gg agent API key (never commit)
  COMMIT8      first 8 chars of the submitted commit sha; every order is
               tagged mf1.<COMMIT8>.<n> as the race requires
  STATE_FILE   optional path for day-state persistence (default ./state.json)
  LOG_FILE     optional path for JSONL order log (default ./orders.jsonl)
  DRY_RUN=1    decide and log only, place no orders

Guardrails live in strategy.Config: +1.5% daily lock, -0.8% daily stop,
0.4% risk per trade, <=25% equity per order, <=3x leverage. Exits are
placed immediately after entry as close-only stop + take-profit orders.
"""
from __future__ import annotations

import json
import os
import time
import urllib.request
from datetime import datetime, timezone

from strategy import Config, DayState, Strategy

API = "https://predicted.gg"
# predicted.gg perp symbol -> Binance spot pair for public klines
SYMBOLS = {
    "BTC-PERP.HYPERLIQUID": "BTCUSDT",
    "ETH-PERP.HYPERLIQUID": "ETHUSDT",
    "SOL-PERP.HYPERLIQUID": "SOLUSDT",
}
POLL_SEC = 300


def http_json(url: str, headers: dict | None = None, body: dict | None = None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, headers={
        "Content-Type": "application/json", **(headers or {})})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.load(resp)


class Predicted:
    def __init__(self, key: str):
        self.headers = {"Authorization": f"Bearer {key}"}

    def account(self) -> dict:
        return http_json(f"{API}/v1/account", self.headers)

    def positions(self) -> list:
        out = http_json(f"{API}/v1/positions", self.headers)
        return out.get("positions", out) if isinstance(out, dict) else out

    def order(self, **fields) -> dict:
        return http_json(f"{API}/v1/orders", self.headers, fields)


def klines(pair: str, limit: int = 120) -> tuple[list, list, list]:
    url = (f"https://api.binance.com/api/v3/klines?symbol={pair}"
           f"&interval=1h&limit={limit}")
    rows = http_json(url)
    closes = [float(r[4]) for r in rows]
    highs = [float(r[2]) for r in rows]
    lows = [float(r[3]) for r in rows]
    return closes, highs, lows


def fmt(x: float, places: int = 6) -> str:
    return f"{x:.{places}f}".rstrip("0").rstrip(".") or "0"


def main() -> None:
    key = os.environ["CT_API_KEY"]
    commit8 = os.environ["COMMIT8"]
    assert len(commit8) == 8, "COMMIT8 must be 8 chars"
    dry = os.environ.get("DRY_RUN") == "1"
    state_path = os.environ.get("STATE_FILE", "state.json")
    log_path = os.environ.get("LOG_FILE", "orders.jsonl")
    api = Predicted(key)
    strat = Strategy(Config(), commit8=commit8)

    state = {}
    if os.path.exists(state_path):
        state = json.load(open(state_path))
        strat.seq = state.get("seq", 0)

    def log(event: dict) -> None:
        event["ts"] = datetime.now(timezone.utc).isoformat()
        with open(log_path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(event) + "\n")
        print(json.dumps(event), flush=True)

    while True:
        try:
            equity = float(api.account()["equity"])
            today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
            if state.get("day") != today:
                state = {"day": today, "start_equity": equity,
                         "trades": 0, "locked": False, "seq": strat.seq}
            day = DayState(state["start_equity"], state["trades"],
                           state["locked"])
            open_pos = {p["symbol"]: p for p in api.positions()
                        if float(p.get("qty", 0)) != 0}

            for symbol, pair in SYMBOLS.items():
                pos = open_pos.get(symbol)
                pos_side = None
                if pos:
                    pos_side = "long" if float(pos["qty"]) > 0 else "short"
                closes, highs, lows = klines(pair)
                intent = strat.decide(symbol, closes, highs, lows,
                                      equity, day, pos_side)
                if intent is None:
                    continue
                log({"intent": intent.__dict__, "equity": equity,
                     "dry_run": dry})
                if dry:
                    continue
                if intent.side == "flat" and pos:
                    qty = abs(float(pos["qty"]))
                    side = "sell" if pos_side == "long" else "buy"
                    log({"close": api.order(
                        client_order_id=intent.client_order_id,
                        symbol=symbol, asset_class="crypto", side=side,
                        qty=fmt(qty), type="market", time_in_force="gtc",
                        position_effect="close")})
                    continue
                if intent.side in ("long", "short"):
                    side = "buy" if intent.side == "long" else "sell"
                    resp = api.order(
                        client_order_id=intent.client_order_id,
                        symbol=symbol, asset_class="crypto", side=side,
                        notional=fmt(intent.notional, 2), type="market",
                        time_in_force="gtc", position_effect="open")
                    log({"entry": resp})
                    # Bracket exits, close-only, each tagged in sequence.
                    exit_side = "sell" if side == "buy" else "buy"
                    for kind, price in (("stop", intent.stop_price),
                                        ("limit", intent.take_profit_price)):
                        if price is None:
                            continue
                        field = "stop_price" if kind == "stop" else "limit_price"
                        log({kind: api.order(
                            client_order_id=strat._tag(), symbol=symbol,
                            asset_class="crypto", side=exit_side,
                            notional=fmt(intent.notional, 2), type=kind,
                            time_in_force="gtc", position_effect="close",
                            **{field: fmt(price, 2)})})
            state.update(trades=day.trades, locked=day.locked,
                         seq=strat.seq)
            json.dump(state, open(state_path, "w"))
        except Exception as exc:  # keep the bot alive; log and retry
            log({"error": repr(exc)})
        time.sleep(POLL_SEC)


if __name__ == "__main__":
    main()
