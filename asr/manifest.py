"""Record what a folder of WAVs was made with, and refuse to add to it with anything else.

The synth scripts skip a line whose WAV exists, so an interrupted run can go on. Without a record, the same --out
with another voice, setting or input would keep the old audio and score it under the new name.
"""
import glob
import json
import os


def claim(out, settings, inputs):
    """Create `out`, or continue it when its manifest.json has the same settings and inputs; otherwise exit."""
    want = {"settings": settings, "inputs": inputs}
    path = os.path.join(out, "manifest.json")
    if glob.glob(os.path.join(out, "*.wav")):
        if not os.path.exists(path):
            raise SystemExit(f"{out} has WAVs but no manifest.json, so their settings are unknown: use a new --out")
        with open(path, encoding="utf-8") as f:
            have = json.load(f)
        if have != want:
            old = have.get("settings", {})
            diff = sorted(k for k in {*old, *settings} if old.get(k) != settings.get(k))
            raise SystemExit(f"{out} was made with other {', '.join(diff) or 'inputs'}: use a new --out")
    os.makedirs(out, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(want, f, ensure_ascii=False, indent=1)
