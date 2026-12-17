"""Real short answers, recorded again in December 2026, sent batch and streamed (results/answers2/).

  python nonspeech/answers_stream_eval.py [--audio <dir of the 8 kHz recordings>]

For chirp_2 and chirp_3: how many of the 21 yes-answers come back as a yes in batch, in a stream finalized before
it is closed (3 s of digital silence, or 8 s of a quiet line after the answer), and in the final text; how many of
the 5 non-yes answers are read as a yes; and, with --audio, how long after the end of speech the first final
result arrives. End of speech is the last 20 ms frame within 30 dB of the clip's loudest frame. The recordings
are one person's voice and are not in the repo; make_set.phone() turned them into the 8 kHz μ-law band.
"""
import argparse
import json
import os
import sys

import numpy as np
import soundfile as sf

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from score import bucket  # noqa: E402

O = os.path.join(HERE, "results", "answers2")


def load(name):
    return json.load(open(os.path.join(O, name), encoding="utf-8"))


def speech_tail(path):
    """Seconds of near-silence at the end of the recording."""
    y, sr = sf.read(path)
    rms = np.sqrt(np.convolve(y ** 2, np.ones(160) / 160, "same"))
    last = np.where(rms > rms.max() * 10 ** (-30 / 20))[0][-1]
    return (len(y) - last) / sr


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--audio")
    args = ap.parse_args()
    said = load("_answers.json")
    yes = [k for k, v in said.items() if v["yes"]]
    no = [k for k, v in said.items() if not v["yes"]]
    tail = {k: speech_tail(os.path.join(args.audio, k + ".wav")) for k in said} if args.audio else None

    print(f"{len(yes)} yes-answers, {len(no)} non-yes answers\n")
    print("| ASR | batch | stream, before close (3 s) | stream, before close (8 s line) | stream, final | non-yes read as yes |")
    print("|---|---|---|---|---|---|")
    for m in ["chirp_2", "chirp_3"]:
        b, s3, s8 = load(f"batch-{m}.json"), load(f"stream-{m}.detail.json"), load(f"stream8-{m}.detail.json")
        n = lambda get: sum(bucket(get(k)) == "AFFIRM" for k in yes)  # noqa: E731
        fp = sum(bucket(x) == "AFFIRM" for k in no for x in (b[k], s3[k]["final"], s8[k]["final"]))
        print(f"| `{m}` | {n(lambda k: b[k])}/21 | {n(lambda k: s3[k]['final_before_close'])}/21 | "
              f"{n(lambda k: s8[k]['final_before_close'])}/21 | {n(lambda k: s8[k]['final'])}/21 | {fp}/15 |")
    if tail:
        print("\nFirst final result after the end of speech (yes-answers, 8 s tail):\n")
        for m in ["chirp_2", "chirp_3"]:
            s8 = load(f"stream8-{m}.detail.json")
            lat = sorted(min(t for t, x, _ in s8[k]["finals"] if x) - s8[k]["audio_end_s"] + tail[k] for k in yes)
            print(f"- `{m}`: min {lat[0]:.2f} s, median {lat[len(lat) // 2]:.2f} s, max {lat[-1]:.2f} s; "
                  f"within 2 s: {sum(x <= 2 for x in lat)}/21, within 3 s: {sum(x <= 3 for x in lat)}/21")
        ep = os.path.join(HERE, "results", "endpointing")
        if os.path.isdir(ep):
            print("\nEndpointing settings (8 s line after the answer; results/endpointing/):\n")
            print("| ASR | setting | yes before close | first final, median | slowest | within 2 s | end-of-speech event, median |")
            print("|---|---|---|---|---|---|---|")
            for m in ["chirp_2", "chirp_3"]:
                runs = [("default", os.path.join(O, f"stream8-{m}.detail.json"))] + [
                    (s, os.path.join(ep, f"answers-{m}-{s}.detail.json")) for s in ["short", "supershort", "end0.8"]]
                for s, p in runs:
                    d = json.load(open(p, encoding="utf-8"))
                    lat = sorted(min(t for t, x, _ in d[k]["finals"] if x) - d[k]["audio_end_s"] + tail[k] for k in yes)
                    end = sorted(min(e[0] for e in d[k]["events"] if "END" in e[1]) - d[k]["audio_end_s"] + tail[k]
                                 for k in yes if any("END" in e[1] for e in d[k]["events"]))
                    hit = sum(bucket(d[k]["final_before_close"]) == "AFFIRM" for k in yes)
                    name = {"end0.8": "speech_end_timeout 0.8 s"}.get(s, s if s == "default" else s.upper())
                    print(f"| `{m}` | {name} | {hit}/21 | {lat[len(lat) // 2]:.2f} s | {lat[-1]:.2f} s | "
                          f"{sum(x <= 2 for x in lat)}/21 | {end[len(end) // 2]:.2f} s |")


if __name__ == "__main__":
    main()
