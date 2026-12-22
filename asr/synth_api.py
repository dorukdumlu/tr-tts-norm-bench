#!/usr/bin/env python3
"""Same as synth_input.py, with ElevenLabs or Cartesia instead of Google.

  python asr/synth_api.py --engine elevenlabs:eleven_flash_v2_5:<voice_id> --source raw --out audio/raw/el-flash
  python asr/synth_api.py --engine cartesia:sonic-3:<voice_id> --source raw --out audio/raw/cartesia-sonic-3

Keys come from the environment or a dotenv file (--keys, default ~/.config/tts-keys.env); nothing is printed.
Both engines are called with their defaults otherwise (ElevenLabs apply_text_normalization "auto"), as an agent
would; --el-normalization on|off overrides it.
"""
import argparse
import json
import os
import sys

import numpy as np
import requests

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from manifest import claim  # noqa: E402
from synth_input import PHONE_SR, inputs  # noqa: E402

SR = 16000


def elevenlabs(text, model, voice, norm):
    body = {"text": text, "model_id": model}
    if model in ("eleven_flash_v2_5", "eleven_turbo_v2_5"):
        body["language_code"] = "tr"
    if norm:
        body["apply_text_normalization"] = norm
    r = requests.post(f"https://api.elevenlabs.io/v1/text-to-speech/{voice}?output_format=pcm_{SR}",
                      headers={"xi-api-key": os.environ["ELEVENLABS_API_KEY"]}, json=body, timeout=120)
    if not r.ok:
        raise SystemExit(f"elevenlabs {r.status_code}: {r.text[:300]}")
    return r.content


def cartesia(text, model, voice, _norm):
    body = {"model_id": model, "transcript": text, "voice": {"mode": "id", "id": voice}, "language": "tr",
            "output_format": {"container": "raw", "encoding": "pcm_s16le", "sample_rate": SR}}
    r = requests.post("https://api.cartesia.ai/tts/bytes", json=body, timeout=120,
                      headers={"X-API-Key": os.environ["CARTESIA_API_KEY"], "Cartesia-Version": "2025-04-16"})
    if not r.ok:
        raise SystemExit(f"cartesia {r.status_code}: {r.text[:300]}")
    return r.content


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--engine", required=True, help="elevenlabs|cartesia:<model>:<voice_id>")
    ap.add_argument("--source", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--keys", default=os.path.expanduser("~/.config/tts-keys.env"))
    ap.add_argument("--el-normalization", choices=["auto", "on", "off"])
    args = ap.parse_args()

    import librosa
    import soundfile as sf
    from dotenv import load_dotenv

    load_dotenv(args.keys)
    engine, model, voice = args.engine.split(":")
    call = {"elevenlabs": elevenlabs, "cartesia": cartesia}[engine]
    texts = inputs(args.source)
    claim(args.out, {"engine": args.engine, "el_normalization": args.el_normalization}, texts)
    with open(os.path.join(args.out, "inputs.json"), "w", encoding="utf-8") as f:
        json.dump(texts, f, ensure_ascii=False, indent=1)
    for key, text in texts.items():
        path = os.path.join(args.out, key + ".wav")
        if os.path.exists(path):
            continue
        pcm = np.frombuffer(call(text, model, voice, args.el_normalization), dtype="<i2").astype("float32") / 32768
        sf.write(path, librosa.resample(pcm, orig_sr=SR, target_sr=PHONE_SR), PHONE_SR)
    print(args.engine, len(texts), "lines ->", args.out)


if __name__ == "__main__":
    main()
