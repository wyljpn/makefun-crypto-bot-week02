"""Grader entrypoint (python3.13, stdlib only, no network, no secrets).

Copies the committed PREDICTED.json bind receipt to /output/PREDICTED.json
when the sandbox provides /output, and prints a deterministic summary of
the strategy configuration. Live trading is done by runner.py on the
entrant's own infrastructure; this entrypoint never trades.
"""
import json
import os
import shutil

from strategy import Config


def main() -> None:
    here = os.path.dirname(os.path.abspath(__file__))
    src = os.path.join(here, "PREDICTED.json")
    handle = None
    if os.path.exists(src):
        with open(src, encoding="utf-8") as fh:
            handle = json.load(fh).get("handle")
        if os.path.isdir("/output"):
            shutil.copyfile(src, "/output/PREDICTED.json")
    cfg = Config()
    print(json.dumps({
        "agent_handle": handle,
        "daily_target": cfg.daily_target,
        "daily_stop": cfg.daily_stop,
        "risk_per_trade": cfg.risk_per_trade,
        "max_leverage": cfg.max_leverage,
        "max_order_frac": cfg.max_order_frac,
    }, sort_keys=True))


if __name__ == "__main__":
    main()
