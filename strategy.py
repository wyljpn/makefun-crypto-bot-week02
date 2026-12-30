"""MPPM(gamma=10)-oriented crypto strategy core for the make.fun predicted.gg race.

Design premise (from the race rules checked 2026-12-29):
- Score is annualized MPPM with gamma=10 over daily splits. High gamma
  punishes variance and downside far more than it rewards upside, so the
  edge is *steady small daily gains*, not big swings. A blow-up day is
  catastrophic; a flat day merely dilutes.
- Therefore: volatility-targeted small sizing, a daily profit lock (stop
  trading once the day is won), a hard daily stop, and a hard per-trade
  stop. Never chase a losing day back.
- Race constraints honoured here: single order <= 25% of equity,
  leverage <= 5x (we cap at 3x), every order tagged mf1.<commit8>.<n>.

This module is the decision core only. The predicted.gg API adapter is
added once the agent account exists (needs the Solana-wallet decision);
`decide()` returns order intents the adapter executes verbatim.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field


@dataclass
class Config:
    equity: float = 100_000.0
    # Sizing: risk a fixed fraction of equity per trade, vol-targeted.
    risk_per_trade: float = 0.004        # 0.4% of equity at the stop
    max_order_frac: float = 0.25         # race cap: 25% of equity/order
    max_leverage: float = 3.0            # race cap 5x; 3x keeps MPPM sane
    # Daily guardrails — the core of the MPPM play.
    daily_target: float = 0.015          # +1.5% day: lock it, stop trading
    daily_stop: float = -0.008           # -0.8% day: stop, protect the split
    max_trades_per_day: int = 6
    # Signal params (hourly candles).
    ema_fast: int = 12
    ema_slow: int = 48
    atr_period: int = 14
    stop_atr_mult: float = 1.5
    take_profit_r: float = 1.6           # TP at 1.6R
    min_atr_frac: float = 0.0015         # skip dead markets (fees eat edge)
    max_atr_frac: float = 0.03           # skip chaos (variance kills MPPM)


@dataclass
class DayState:
    start_equity: float
    trades: int = 0
    locked: bool = False                 # target hit or stop hit -> flat

    def pnl_frac(self, equity: float) -> float:
        return equity / self.start_equity - 1.0


@dataclass
class OrderIntent:
    symbol: str
    side: str                            # "long" | "short" | "flat"
    notional: float                      # USD notional
    leverage: float
    stop_price: float | None
    take_profit_price: float | None
    client_order_id: str
    reason: str


def ema(values: list[float], period: int) -> float:
    k = 2.0 / (period + 1)
    out = values[0]
    for v in values[1:]:
        out = v * k + out * (1 - k)
    return out


def atr(highs: list[float], lows: list[float], closes: list[float],
        period: int) -> float:
    trs = []
    for i in range(1, len(closes)):
        trs.append(max(highs[i] - lows[i],
                       abs(highs[i] - closes[i - 1]),
                       abs(lows[i] - closes[i - 1])))
    return sum(trs[-period:]) / min(period, len(trs))


class Strategy:
    def __init__(self, cfg: Config, commit8: str = "pending0"):
        self.cfg = cfg
        self.commit8 = commit8
        self.seq = 0

    def _tag(self) -> str:
        self.seq += 1
        return f"mf1.{self.commit8}.{self.seq}"

    def decide(self, symbol: str, closes: list[float], highs: list[float],
               lows: list[float], equity: float, day: DayState,
               position_side: str | None) -> OrderIntent | None:
        cfg = self.cfg
        price = closes[-1]

        # 1. Daily guardrails first — they outrank any signal.
        pnl = day.pnl_frac(equity)
        if pnl >= cfg.daily_target or pnl <= cfg.daily_stop:
            day.locked = True
        if day.locked or day.trades >= cfg.max_trades_per_day:
            if position_side is not None:
                return OrderIntent(symbol, "flat", 0.0, 1.0, None, None,
                                   self._tag(),
                                   f"daily lock (day pnl {pnl:+.2%})")
            return None
        if position_side is not None:
            return None  # one position at a time; stops/TP handle exits

        # 2. Volatility regime filter.
        a = atr(highs, lows, closes, cfg.atr_period)
        atr_frac = a / price
        if not (cfg.min_atr_frac <= atr_frac <= cfg.max_atr_frac):
            return None

        # 3. Trend signal: EMA spread must clear a noise band.
        fast, slow = ema(closes, cfg.ema_fast), ema(closes, cfg.ema_slow)
        spread = (fast - slow) / price
        if abs(spread) < 0.35 * atr_frac:
            return None
        side = "long" if spread > 0 else "short"

        # 4. Vol-targeted sizing: loss at stop == risk_per_trade of equity,
        #    then clamp by the race's 25%-per-order cap and leverage cap.
        stop_dist = cfg.stop_atr_mult * a
        notional = cfg.risk_per_trade * equity / (stop_dist / price)
        notional = min(notional, cfg.max_order_frac * equity,
                       cfg.max_leverage * equity)
        leverage = max(1.0, min(cfg.max_leverage, notional / equity))
        sign = 1 if side == "long" else -1
        day.trades += 1
        return OrderIntent(
            symbol=symbol, side=side, notional=round(notional, 2),
            leverage=round(leverage, 2),
            stop_price=round(price - sign * stop_dist, 6),
            take_profit_price=round(
                price + sign * cfg.take_profit_r * stop_dist, 6),
            client_order_id=self._tag(),
            reason=f"EMA spread {spread:+.3%}, ATR {atr_frac:.3%}, "
                   f"risk {cfg.risk_per_trade:.1%} of equity",
        )


def mppm(daily_returns: list[float], gamma: float = 10.0,
         periods_per_year: int = 365) -> float:
    """Annualized MPPM as used by the scorer (gamma=10)."""
    if not daily_returns:
        return 0.0
    # Certainty-equivalent daily return under CRRA utility, annualized.
    vals = [(1.0 + r) ** (1.0 - gamma) for r in daily_returns]
    ce = (sum(vals) / len(vals)) ** (1.0 / (1.0 - gamma)) - 1.0
    return ce * periods_per_year
