#!/usr/bin/env python3
"""Same as synth_input.py, with a local Piper voice instead of Google. Piper hands the text to espeak-ng, whose
Turkish rules expand digits on their own; that is what --source raw measures.

  python asr/synth_piper.py --model tr_TR-dfki-medium.onnx --source raw --out audio/raw/piper-dfki-medium
"""
import argparse
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from manifest import claim  # noqa: E402
from synth_input import PHONE_SR, inputs  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--source", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    import librosa
    import soundfile as sf
    from piper import PiperVoice

    voice = PiperVoice.load(args.model)
    texts = inputs(args.source)
    claim(args.out, {"engine": "piper", "model": os.path.basename(args.model)}, texts)
    with open(os.path.join(args.out, "inputs.json"), "w", encoding="utf-8") as f:
        json.dump(texts, f, ensure_ascii=False, indent=1)
    for key, text in texts.items():
        path = os.path.join(args.out, key + ".wav")
        if os.path.exists(path):
            continue
        chunks = list(voice.synthesize(text))
        wav = np.concatenate([c.audio_float_array for c in chunks])
        sf.write(path, librosa.resample(wav, orig_sr=chunks[0].sample_rate, target_sr=PHONE_SR), PHONE_SR)
    print(args.model, len(texts), "lines ->", args.out)


if __name__ == "__main__":
    main()
