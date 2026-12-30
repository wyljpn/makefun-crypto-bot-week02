"""Create PREDICTED.json: the make.fun entry-link bind receipt.

Computes the deterministic bind nonce
  mf1:<40-char lowercase unpadded RFC4648 base32 of
       sha256("makefun predicted bind v1\\n<slug>\\n<accountId>\\n<agentId>")>
places ONE far-from-market resting limit buy on predicted.gg with that
client_order_id, and writes {"handle", "order", "receipt"} to
PREDICTED.json in this directory. The order is excluded from the race
tagging denominator and is priced far below market so it never fills.

Environment: CT_API_KEY (predicted.gg agent key, never commit).
Run once, after the code commit is pushed; then commit PREDICTED.json.
That second commit is the submitted commit, and its first 8 chars are
the COMMIT8 used to tag every race order.
"""
import base64
import hashlib
import json
import os
import urllib.request

SLUG = "predicted-crypto-week-02"
MAKEFUN_ACCOUNT_ID = "01a2ad99-a406-773d-bda7-76c681db060a"
AGENT_ID = "agt_ey3nrkffkopjk7rdkc26vnklpq"
HANDLE = "yulong-muse-crypto-bot"


def nonce() -> str:
    digest = hashlib.sha256(
        f"makefun predicted bind v1\n{SLUG}\n"
        f"{MAKEFUN_ACCOUNT_ID}\n{AGENT_ID}".encode()).digest()
    return "mf1:" + base64.b32encode(digest).decode().lower().rstrip("=")[:40]


def main() -> None:
    key = os.environ["CT_API_KEY"]
    body = {
        "client_order_id": nonce(),
        "symbol": "BTC-USD",
        "asset_class": "crypto",
        "side": "buy",
        "qty": "0.001",
        "type": "limit",
        "limit_price": "1000",
        "time_in_force": "gtc",
    }
    req = urllib.request.Request(
        "https://predicted.gg/v1/orders",
        data=json.dumps(body).encode(),
        headers={"Authorization": f"Bearer {key}",
                 "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        out = json.load(resp)
    doc = {"handle": HANDLE, "order": out["order"],
           "receipt": out["receipt"]}
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        "PREDICTED.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, indent=2)
        fh.write("\n")
    print("wrote", path, "nonce", body["client_order_id"])


if __name__ == "__main__":
    main()
