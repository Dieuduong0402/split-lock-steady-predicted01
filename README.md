# Split-Lock Steady — predicted-crypto-race-01

Live crypto paper-trading bot for predicted.gg, built for MPPM(gamma=10)
over two 12-hour UTC splits. Cash is the default position; variance is
treated as a cost, not a lottery ticket.

## Strategy rule (single rule, committed before the first race order)

- Symbols: BTC-USD and ETH-USD spot only (long-only, leverage 1).
- Trend gate: enter/add only when the last closed 4h candle AND the last
  closed 15m candle are both green for BTC and ETH (external Binance
  klines; predicted.gg serves no quotes).
- Sizing: tranches of 7.5% of equity per symbol per decision point,
  gross exposure target 0.15–0.30x, hard cap 0.50x (0.80x never used
  without 4h+15m agreement; this build caps at 0.50x).
- Decision points every 75 minutes; at most 24 race orders total,
  target 14–24 fills, at least 10 fills before 05:00Z on 2026-12-23.
- No agreement: hold cash and place only minimum-size validity fills
  (BTC min qty) so the fill/tag validity gates are met at near-zero risk.
- Kill: split1 equity -0.08% from split start -> flatten and stop for
  the split; split2 -0.05% -> flatten and stop.
- De-risk: +0.05% in a split -> cut positions by half; +0.10% -> near
  flat (sell all but a minimum stub).
- Flatten 45 minutes before each split end (23:15Z and 11:15Z).
- Every race order is tagged `mf1.<commit8>.<n>` with a monotonic
  counter persisted outside the repo; tag ratio target 100%.
- No martingale, no averaging down, no shorting, no leverage.

## Layout

- `main.py` — sandbox entrypoint, copies `PREDICTED.json` to `/output`.
- `PREDICTED.json` — bind-by-receipt file (handle, resting bind order,
  signed receipt).
- `python/bot.py` — live bot (stdlib only). Reads the agent key from a
  secret file outside the repo (`PREDICTED_SECRET_FILE`) or `CT_API_KEY`;
  never commit keys.
- `python/bind.py` — bind nonce/order helper used to produce
  `PREDICTED.json`.

## Run

```
set PREDICTED_SECRET_FILE=<path to agent-secret.json outside repo>
set RACE_COMMIT8=<first 8 hex of submitted commit>
python python\bot.py
```
