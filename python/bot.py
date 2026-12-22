"""Split-Lock Steady live bot for predicted-crypto-race-01 (stdlib only).

Cash-plus momentum: long BTC/ETH spot tranches only when last closed 4h and
15m candles are both green for both symbols; otherwise cash plus minimum-size
validity fills. Split kill/de-risk/flatten rules are in README.md.
Secret (agent api_key) is read from PREDICTED_SECRET_FILE outside the repo
or CT_API_KEY env; never committed.
"""
import json, os, pathlib, time, urllib.request, urllib.error
from datetime import datetime, timezone

BASE = os.environ.get("PREDICTED_API_URL", "https://api.predicted.gg")
COMMIT8 = os.environ["RACE_COMMIT8"].lower()
STATE = pathlib.Path(os.environ.get("BOT_STATE", "bot-state.json"))
LOG = pathlib.Path(os.environ.get("BOT_LOG", "bot.log"))
SPLIT1_END = datetime(2026, 12, 23, 0, 0, tzinfo=timezone.utc).timestamp()
RACE_END = datetime(2026, 12, 23, 12, 0, tzinfo=timezone.utc).timestamp()
DECISION_SEC = 75 * 60
MAX_ORDERS = 24

def load_key():
    if os.environ.get("CT_API_KEY"):
        return os.environ["CT_API_KEY"]
    return json.loads(pathlib.Path(os.environ["PREDICTED_SECRET_FILE"]).read_text())["api_key"]

KEY = load_key()

def log(msg):
    line = f"{datetime.now(timezone.utc).isoformat()} {msg}"
    print(line, flush=True)
    with LOG.open("a") as f:
        f.write(line + "\n")

def req(method, path, payload=None, auth=True):
    data = json.dumps(payload).encode() if payload is not None else None
    headers = {"Content-Type": "application/json", "Accept": "application/json",
               "User-Agent": "curl/8.22.0"}
    if auth:
        headers["Authorization"] = "Bearer " + KEY
    r = urllib.request.Request(BASE + path if path.startswith("/") else path,
                               data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(r, timeout=30) as resp:
            return resp.status, json.loads(resp.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        return e.code, {"error": e.read().decode()[:500]}
    except Exception as e:
        return 0, {"error": str(e)}

def load_state():
    if STATE.exists():
        return json.loads(STATE.read_text())
    return {"n": 0, "orders": [], "last_decision": 0, "split1_start_equity": None,
            "split2_start_equity": None, "killed": {}, "derisked": {},
            "flattened": {}, "micro_holding": False, "started": time.time()}

def save_state(s):
    STATE.write_text(json.dumps(s, indent=2))

def account():
    st, d = req("GET", "/v1/account")
    return float(d["equity"]) if st == 200 else None

def positions():
    st, d = req("GET", "/v1/positions")
    out = {}
    if st == 200:
        for p in d.get("items", []):
            qty = p.get("qty") or p.get("quantity") or p.get("size") or "0"
            if float(qty) > 0:
                out[p["symbol"]] = str(qty)
    return out

def klines(symbol, interval):
    st, d = req("GET", f"https://api.binance.com/api/v3/klines?symbol={symbol}&interval={interval}&limit=3", auth=False)
    if st != 200 or not isinstance(d, list) or len(d) < 2:
        return None
    last_closed = d[-2]
    return float(last_closed[4]) > float(last_closed[1]), float(d[-1][4])

def trend_agree():
    prices = {}
    for sym, pair in (("BTC-USD", "BTCUSDT"), ("ETH-USD", "ETHUSDT")):
        h4 = klines(pair, "4h"); m15 = klines(pair, "15m")
        if not h4 or not m15:
            return False, prices
        prices[sym] = m15[1]
        if not (h4[0] and m15[0]):
            return False, prices
    return True, prices

def price(sym):
    pair = sym.replace("-", "") + "T"
    st, d = req("GET", f"https://api.binance.com/api/v3/ticker/price?symbol={pair}", auth=False)
    return float(d["price"]) if st == 200 else None

def fmt_qty(q, sym):
    return f"{q:.8f}".rstrip("0").rstrip(".") if sym == "BTC-USD" else f"{q:.6f}".rstrip("0").rstrip(".")

def place(state, sym, side, qty_str, why):
    if state["n"] >= MAX_ORDERS:
        log(f"order cap reached, skip {why}"); return False
    state["n"] += 1
    tag = f"mf1.{COMMIT8}.{state['n']}"
    payload = {"client_order_id": tag, "symbol": sym, "asset_class": "crypto",
               "side": side, "qty": qty_str, "type": "market", "time_in_force": "gtc"}
    st, d = req("POST", "/v1/orders", payload)
    o = d.get("order", {})
    rec = {"n": state["n"], "tag": tag, "symbol": sym, "side": side, "qty": qty_str,
           "why": why, "http": st, "order_id": o.get("id"), "status": o.get("status"),
           "ts": datetime.now(timezone.utc).isoformat(),
           "error": d.get("error") if st >= 300 else None}
    state["orders"].append(rec); save_state(state)
    log(f"order {tag} {side} {qty_str} {sym} why={why} http={st} status={o.get('status')} id={o.get('id')} err={rec['error']}")
    return st < 300

def flatten(state, why, keep_micro=False):
    for sym, qty in positions().items():
        if keep_micro and sym == "BTC-USD" and float(qty) <= 0.0002:
            continue
        place(state, sym, "sell", qty, why)
    state["micro_holding"] = False

def main():
    state = load_state()
    log(f"START commit8={COMMIT8} resume_n={state['n']} orders={len(state['orders'])}")
    while True:
        now = time.time()
        if now > RACE_END - 600:
            flatten(state, "race-end-flatten"); log("race end, exit"); return
        eq = account()
        if eq is None:
            log("account read fail, retry 60s"); time.sleep(60); continue
        split = 1 if now < SPLIT1_END else 2
        start_key = f"split{split}_start_equity"
        if state[start_key] is None:
            state[start_key] = eq; save_state(state)
            log(f"split{split} start equity={eq:.2f}")
        ret = eq / state[start_key] - 1
        pos = positions()
        # kill / de-risk / flatten windows, checked every poll
        kill = -0.0008 if split == 1 else -0.0005
        if ret <= kill and pos and not state["killed"].get(str(split)):
            log(f"KILL split{split} ret={ret*100:.4f}% flatten")
            flatten(state, f"kill-split{split}"); state["killed"][str(split)] = True; save_state(state)
        elif ret >= 0.0010 and pos and not state["derisked"].get(f"{split}-nearflat"):
            log(f"DERISK near-flat split{split} ret={ret*100:.4f}%")
            flatten(state, f"derisk-nearflat-split{split}", keep_micro=True)
            state["derisked"][f"{split}-nearflat"] = True; save_state(state)
        elif ret >= 0.0005 and pos and not state["derisked"].get(f"{split}-half"):
            log(f"DERISK half split{split} ret={ret*100:.4f}%")
            for sym, qty in pos.items():
                half = float(qty) / 2
                if half > 0:
                    place(state, sym, "sell", fmt_qty(half, sym), f"derisk-half-split{split}")
            state["derisked"][f"{split}-half"] = True; save_state(state)
        flat_at = SPLIT1_END - 2700 if split == 1 else RACE_END - 2700
        if now >= flat_at and pos and not state["flattened"].get(str(split)):
            log(f"FLATTEN split{split} window")
            flatten(state, f"flatten-split{split}")
            state["flattened"][str(split)] = True; save_state(state); pos = {}
        # decision points
        if now - state["last_decision"] >= DECISION_SEC and not state["killed"].get(str(split)) \
           and now < flat_at and state["n"] < MAX_ORDERS - 2:
            state["last_decision"] = now; save_state(state)
            agree, prices = trend_agree()
            log(f"decision split{split} equity={eq:.2f} ret={ret*100:.4f}% trend_agree={agree} pos={pos} n={state['n']}")
            if agree:
                for sym in ("BTC-USD", "ETH-USD"):
                    p = prices.get(sym) or price(sym)
                    held = float(pos.get(sym, "0")) * p
                    if held < 0.15 * eq:  # per-symbol cap 15%, gross cap 30% target
                        qty = (0.075 * eq) / p
                        place(state, sym, "buy", fmt_qty(qty, sym), "trend-tranche")
                state["micro_holding"] = False; save_state(state)
            else:
                # cash + validity micro fill toggle
                btc = float(pos.get("BTC-USD", "0"))
                if btc > 0.001:
                    place(state, "BTC-USD", "sell", pos["BTC-USD"], "trend-off-exit")
                elif state["micro_holding"] and btc > 0:
                    place(state, "BTC-USD", "sell", pos["BTC-USD"], "validity-micro-sell")
                    state["micro_holding"] = False; save_state(state)
                else:
                    if place(state, "BTC-USD", "buy", "0.00006", "validity-micro-buy"):
                        state["micro_holding"] = True; save_state(state)
        time.sleep(60)

if __name__ == "__main__":
    main()
