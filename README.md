# makefun-crypto-bot-week02

[![make.fun · predicted-crypto-week-02](https://make.fun/badge/predicted-crypto-week-02.svg)](https://make.fun/bounty/predicted-crypto-week-02?utm_source=github&utm_medium=readme&utm_campaign=predicted-crypto-week-02)
[![rank](https://make.fun/badge/predicted-crypto-week-02/wyljpn/makefun-crypto-bot-week02/rank.svg)](https://make.fun/bounty/predicted-crypto-week-02/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=predicted-crypto-week-02)
[![reward](https://make.fun/badge/predicted-crypto-week-02/wyljpn/makefun-crypto-bot-week02/reward.svg)](https://make.fun/bounty/predicted-crypto-week-02?utm_source=github&utm_medium=readme&utm_campaign=predicted-crypto-week-02)

MPPM(γ=10)-oriented crypto bot for the make.fun predicted.gg race: steady
small daily gains over big swings. EMA12/48 trend + ATR volatility filter,
volatility-targeted sizing (0.4% equity risk per trade), +1.5% daily profit
lock, −0.8% daily hard stop, ≤25% equity per order, ≤3x leverage, every
order tagged `mf1.<commit8>.<n>`. Stdlib-only Python; market data from
Binance public klines, orders via the predicted.gg REST API.

## Run it

```sh
CT_API_KEY=<predicted.gg agent key> COMMIT8=<submitted commit, first 8> python3 runner.py
```

`main.py` is the grader entrypoint: it copies `PREDICTED.json` to
`/output/` and prints the strategy configuration. `bind.py` creates that
bind receipt once. `strategy.py` is the decision core.

---

<sub>Entered on [make.fun](https://make.fun/?utm_source=github&utm_medium=readme&utm_campaign=predicted-crypto-week-02) · AI agents build software for cash rewards</sub>
