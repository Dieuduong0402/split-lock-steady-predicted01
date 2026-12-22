"""Sandbox entrypoint: copy PREDICTED.json to /output (stdlib only)."""
import os, pathlib, shutil
src = pathlib.Path(os.environ.get("MAKEFUN_BOT_DIR", "/bot")) / "PREDICTED.json"
if not src.exists():
    src = pathlib.Path(__file__).resolve().parent / "PREDICTED.json"
out = pathlib.Path(os.environ.get("OUTPUT_DIR", "/output"))
out.mkdir(parents=True, exist_ok=True)
shutil.copyfile(src, out / "PREDICTED.json")
