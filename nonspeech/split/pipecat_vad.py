#!/usr/bin/env python3
"""Run Pipecat's own Silero VAD over each clip, as a Pipecat pipeline would hear it, and keep when it starts and stops.

  python nonspeech/split/pipecat_vad.py --audio <dir> --out <json> [--stop-secs 0.2,0.4,0.8]

Runs in an environment with pipecat-ai installed (the results here used pipecat-ai 1.19.0), not the bench venv.
Audio goes in as 20 ms frames of 8 kHz PCM, the way a phone transport delivers it, through
SileroVADAnalyzer(sample_rate=8000, params=VADParams(stop_secs=...)) with the other parameters at Pipecat's defaults
(confidence 0.7, start_secs 0.2, min_volume 0.6). A start is the frame where the state becomes SPEAKING; a stop is the
frame where it becomes QUIET, which is when Pipecat pushes VADUserStoppedSpeakingFrame. Times are seconds from the
start of the clip, at the end of that frame. TAIL_S seconds of -60 dBFS noise follow the clip, as run_split.py
sends a quiet line after it, so a stop can still come after the last word.

At each stop, Pipecat's default turn model (LocalSmartTurnAnalyzerV3, smart-turn v3.2) also gives its verdict on the
turn so far, as TurnAnalyzerUserTurnStopStrategy asks it: audio from 0.5 s + start_secs before the turn's first start,
up to the stop, never reaching back past the last COMPLETE (which empties its buffer). A COMPLETE verdict starts a
new turn.

Writes {clip: {"<stop_secs>": {"starts": [...], "stops": [...], "smart_turn": [[probability, complete], ...]}}}.
"""
import argparse
import glob
import json
import os

import numpy as np
import soundfile as sf
from pipecat.audio.vad.silero import SileroVADAnalyzer
from pipecat.audio.turn.smart_turn.local_smart_turn_v3 import LocalSmartTurnAnalyzerV3
from pipecat.audio.vad.vad_analyzer import VADParams, VADState

SR = 8000
FRAME = 160  # 20 ms
TAIL_S = 2.0
PRE_S = 0.5 + 0.2  # smart-turn pre_speech_ms + VAD start_secs

TURN = LocalSmartTurnAnalyzerV3()
TURN.set_sample_rate(SR)


def events(y, stop_secs):
    vad = SileroVADAnalyzer(sample_rate=SR, params=VADParams(stop_secs=stop_secs))
    vad.set_sample_rate(SR)
    y = np.concatenate([y, np.random.default_rng(0).normal(0, 0.001, int(TAIL_S * SR)).astype(np.float32)])
    pcm = (np.clip(y, -1, 1) * 32767).astype("<i2").tobytes()
    starts, stops, verdicts, prev, turn_start, cleared = [], [], [], VADState.QUIET, None, 0
    for i in range(0, len(pcm) // 2, FRAME):
        state = vad._run_analyzer(pcm[i * 2:(i + FRAME) * 2])
        t = round(min(i + FRAME, len(pcm) // 2) / SR, 3)
        if state == VADState.SPEAKING and prev in (VADState.QUIET, VADState.STARTING):
            starts.append(t)
            if turn_start is None:
                turn_start = t
        if state == VADState.QUIET and prev in (VADState.SPEAKING, VADState.STOPPING):
            stops.append(t)
            a = max(0, int((turn_start - PRE_S) * SR), cleared)  # COMPLETE empties smart-turn's buffer
            r = TURN._predict_endpoint(y[a:int(t * SR)].astype(np.float32))
            verdicts.append([round(r["probability"], 3), r["prediction"] == 1])
            if r["prediction"] == 1:
                turn_start, cleared = None, int(t * SR)
        prev = state
    return {"starts": starts, "stops": stops, "smart_turn": verdicts}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--audio", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--stop-secs", default="0.2,0.4,0.8")
    args = ap.parse_args()
    out = {}
    for p in sorted(glob.glob(os.path.join(args.audio, "*.wav"))):
        y, sr = sf.read(p, dtype="float32")
        assert sr == SR, (p, sr)
        k = os.path.splitext(os.path.basename(p))[0]
        out[k] = {s: events(y, float(s)) for s in args.stop_secs.split(",")}
    json.dump(out, open(args.out, "w", encoding="utf-8"), indent=1)
    print(len(out), "clips")


if __name__ == "__main__":
    main()
