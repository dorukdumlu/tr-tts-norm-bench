"""Score the Silero-gated runs in results/gate/ (see vad_gate.py).

What the agent acts on is the text returned for a clip the gate opened, up to and including the moment the agent
closes the stream. Clips the gate did not open count as nothing, whatever the recognizer would have written.

  python nonspeech/gate_stream_eval.py
"""

from __future__ import annotations

import json
import os
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from score import bucket, ctrl_ok  # noqa: E402

G = os.path.join(HERE, "results", "gate")


def load(path):
    return json.load(open(path, encoding="utf-8"))


def first_final(d):
    ts = [t for t, x, *_ in d["finals"] if x]
    return min(ts) if ts else None


def main() -> int:
    meta = load(os.path.join(HERE, "clips.json"))
    gate = load(os.path.join(G, "clips.json"))
    gc = gate["clips"]
    ns = [k for k, m in meta.items() if m["group"] != "ctrl"]
    ctrl = [k for k, m in meta.items() if m["group"] == "ctrl"]
    open_ns = [k for k in ns if gc[k]["open"]]
    open_ctrl = [k for k in ctrl if gc[k]["open"]]
    print(f"Silero gate: threshold {gate['threshold']}, min speech {gate['min_speech_ms']} ms, "
          f"stream closed {gate['hangover_ms']} ms after the last speech frame\n")
    print(f"opened for {len(open_ns)} of {len(ns)} non-speech clips and {len(open_ctrl)} of {len(ctrl)} controls\n")

    print("| ASR | yes-words the agent gets | any text the agent gets | digit strings | controls right |")
    print("|---|---|---|---|---|")
    for m in ["chirp_2", "chirp_3"]:
        p = os.path.join(G, f"clips-{m}.detail.json")
        if not os.path.exists(p):
            continue
        d = load(p)
        assert not [k for k in d if "error" in d[k]], m
        b = [bucket(d[k]["final"]) for k in open_ns]
        ok = sum(ctrl_ok(d[k]["final"], meta[k]["expect"]) for k in open_ctrl)
        print(f"| `{m}` | {b.count('AFFIRM')} of {len(ns)} | {len(b) - b.count('EMPTY')} of {len(ns)} | "
              f"{b.count('DIGITS')} | {ok}/{len(ctrl)} |")
        yes = [(k, d[k]["final"]) for k in open_ns if bucket(d[k]["final"]) == "AFFIRM"]
        listed = "; ".join(f"{meta[k].get('cls')} -> {t!r}" for k, t in yes)
        print(f"\n{m} yes-words: {listed}\n")

    said = load(os.path.join(HERE, "results", "answers2", "_answers.json"))
    ga = load(os.path.join(G, "answers.json"))["clips"]
    yes = [k for k, v in said.items() if v["yes"]]
    no = [k for k, v in said.items() if not v["yes"]]
    print(f"\nReal answers: the gate opened for {sum(ga[k]['open'] for k in said)} of {len(said)}\n")
    print("| ASR | yes-answers heard as yes | non-yes read as yes | wait from end of speech to text, median | slowest |")
    print("|---|---|---|---|---|")
    for m in ["chirp_2", "chirp_3"]:
        p = os.path.join(G, f"answers-{m}.detail.json")
        if not os.path.exists(p):
            continue
        d = load(p)
        heard = [k for k in yes if ga[k]["open"] and bucket(d[k]["final"]) == "AFFIRM"]
        fp = sum(ga[k]["open"] and bucket(d[k]["final"]) == "AFFIRM" for k in no)
        # The agent closes hangover_ms after Silero's speech end; the text comes some time after the close.
        waits = sorted(ga[k]["close_s"] - ga[k]["speech_end_s"] + first_final(d[k]) - d[k]["audio_end_s"]
                       for k in heard if first_final(d[k]) is not None)
        print(f"| `{m}` | {len(heard)}/{len(yes)} | {fp}/{len(no)} | {statistics.median(waits):.2f} s | {waits[-1]:.2f} s |")
        missed = [(k, said[k]["said"], d[k]["final"]) for k in yes if k not in heard]
        print(f"\n{m} missed: {missed}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
