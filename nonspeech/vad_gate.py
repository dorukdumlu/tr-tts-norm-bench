"""Put a Silero speech gate in front of the streaming recognizer, the way a phone agent does.

The agent opens a turn only when Silero hears speech, and ends it itself 0.7 s after Silero's last speech frame,
closing the stream so the recognizer has to finalize. Clips the gate never opens are ignored, whatever the
recognizer would have written for them.

This script runs the gate (free, local) and writes, for every clip the gate opens, a copy of the audio cut at
the moment the agent would close the stream. Stream those copies with run_stream.py --tail-s 0 to get the text
the agent would act on.

  python nonspeech/vad_gate.py --audio <dir of 8 kHz wavs> --cut-dir <out dir for cut wavs> --out <gate.json>

Silero is the copy bundled with faster-whisper (16 kHz), fed the 8 kHz clips resampled 2x.
"""

from __future__ import annotations

import argparse
import json
import os

import numpy as np
import soundfile as sf
from faster_whisper.vad import VadOptions, get_speech_timestamps
from scipy.signal import resample_poly

SR = 8000


def quiet_line(n: int, seed: int) -> np.ndarray:
    """About -60 dBFS of white noise, like run_stream.py's --tail noise (not band-limited here; it is 0.1 s at most
    in practice and only pads clips the gate closes past their end)."""
    return np.random.default_rng(seed).normal(0, 10 ** (-60 / 20), n).astype(np.float32)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--audio", required=True)
    ap.add_argument("--cut-dir", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--threshold", type=float, default=0.5)
    ap.add_argument("--min-speech-ms", type=int, default=250)
    ap.add_argument("--hangover-ms", type=int, default=700, help="silence after speech before the agent closes")
    args = ap.parse_args()

    opts = VadOptions(threshold=args.threshold, min_speech_duration_ms=args.min_speech_ms,
                      min_silence_duration_ms=args.hangover_ms, speech_pad_ms=0)
    os.makedirs(args.cut_dir, exist_ok=True)
    gate = {}
    for i, name in enumerate(sorted(f for f in os.listdir(args.audio) if f.endswith(".wav"))):
        x, sr = sf.read(os.path.join(args.audio, name), dtype="float32")
        assert sr == SR, (name, sr)
        segs = get_speech_timestamps(resample_poly(x, 2, 1).astype(np.float32), opts, sampling_rate=16000)
        key = name[:-4]
        if not segs:
            gate[key] = {"open": False}
            continue
        start, end = segs[0]["start"] / 16000, segs[-1]["end"] / 16000
        close = end + args.hangover_ms / 1000
        n = int(round(close * SR))
        y = x[:n] if n <= len(x) else np.concatenate([x, quiet_line(n - len(x), i)])
        sf.write(os.path.join(args.cut_dir, name), y, SR, subtype="PCM_16")
        gate[key] = {"open": True, "speech_start_s": round(start, 3), "speech_end_s": round(end, 3),
                     "close_s": round(close, 3), "clip_s": round(len(x) / SR, 3)}
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump({"threshold": args.threshold, "min_speech_ms": args.min_speech_ms,
                   "hangover_ms": args.hangover_ms, "clips": gate}, f, ensure_ascii=False, indent=1)
    print(f"{sum(v['open'] for v in gate.values())} of {len(gate)} opened -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
