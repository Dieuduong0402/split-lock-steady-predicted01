"""Sandbox entrypoint: copy PREDICTED.json to /output (stdlib only).

Revision C2: validate the bind file shape before copying so a truncated or
wrong PREDICTED.json fails loudly in the sandbox instead of scoring as an
unbound entry. The bind file itself is unchanged from the original bind.
"""
import json
import os
import pathlib
import shutil
import sys


def find_bind_file():
    """Locate PREDICTED.json: bot dir first, then beside this entrypoint."""
    candidates = [
        pathlib.Path(os.environ.get("MAKEFUN_BOT_DIR", "/bot")) / "PREDICTED.json",
        pathlib.Path(__file__).resolve().parent / "PREDICTED.json",
    ]
    for candidate in candidates:
        if candidate.exists():
            return candidate
    return candidates[-1]


def validate_bind(path):
    """Bind-by-receipt needs handle + resting order + signed receipt."""
    data = json.loads(path.read_text())
    missing = [key for key in ("handle", "order", "receipt") if not data.get(key)]
    if missing:
        raise SystemExit(f"PREDICTED.json missing {missing}: {path}")
    order = data["order"]
    nonce = order.get("client_order_id", "")
    if not nonce.startswith("mf1:") or len(nonce) < 20:
        raise SystemExit(f"PREDICTED.json bind nonce malformed: {nonce!r}")
    if not order.get("id"):
        raise SystemExit("PREDICTED.json bind order has no id")
    return data


def main():
    src = find_bind_file()
    if not src.exists():
        raise SystemExit(f"PREDICTED.json not found (looked at {src})")
    validate_bind(src)
    out = pathlib.Path(os.environ.get("OUTPUT_DIR", "/output"))
    out.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, out / "PREDICTED.json")
    print(f"copied {src} -> {out / 'PREDICTED.json'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
