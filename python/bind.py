"""Bind-by-receipt helper: deterministic mf1:<base32> nonce, one far-below-touch
resting BTC-USD limit order, writes PREDICTED.json at repo root.
Env: PREDICTED_SECRET_FILE (agent-secret.json outside repo), MAKEFUN_ACCOUNT_ID,
optional PREDICTED_API_URL. Never commit the secret file.
"""
import base64, hashlib, json, os, pathlib, urllib.request, urllib.error

BASE = os.environ.get("PREDICTED_API_URL", "https://api.predicted.gg")
secret = json.loads(pathlib.Path(os.environ["PREDICTED_SECRET_FILE"]).read_text())
slug = "predicted-crypto-race-01"
acct = os.environ["MAKEFUN_ACCOUNT_ID"]
pre = f"makefun predicted bind v1\n{slug}\n{acct}\n{secret['agent_id']}".encode()
nonce = "mf1:" + base64.b32encode(hashlib.sha256(pre).digest()).decode().rstrip("=").lower()[:40]
payload = {"client_order_id": nonce, "symbol": "BTC-USD", "asset_class": "crypto",
           "side": "buy", "qty": "0.0001", "type": "limit", "limit_price": "1",
           "time_in_force": "gtc"}
r = urllib.request.Request(BASE + "/v1/orders", data=json.dumps(payload).encode(),
    method="POST", headers={"Content-Type": "application/json", "Accept": "application/json",
    "User-Agent": "curl/8.22.0", "Authorization": "Bearer " + secret["api_key"]})
try:
    with urllib.request.urlopen(r, timeout=30) as resp:
        d = json.loads(resp.read().decode())
except urllib.error.HTTPError as e:
    raise SystemExit(f"bind failed HTTP {e.code}: {e.read().decode()[:400]}")
out = {"handle": secret["handle"], "order": d.get("order", {}), "receipt": d.get("receipt", {})}
pathlib.Path(__file__).resolve().parent.parent.joinpath("PREDICTED.json").write_text(json.dumps(out, indent=2))
print("bind nonce", nonce, "order", out["order"].get("id"), out["order"].get("status"))
