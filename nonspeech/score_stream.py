"""Score the streaming runs next to the batch runs: what would an agent that streams have acted on?

  python nonspeech/score_stream.py nonspeech/clips.json chirp_2:nonspeech/results/google-chirp_2.json:nonspeech/results/stream/chirp_2.detail.json ...

Each argument is name:batch.json:stream.detail.json. For the 412 non-speech clips it counts yes-words (the AFFIRM
bucket of score.py) in four readings of the same clip:
  batch          the whole clip sent to `recognize` (run_api.py)
  final          every final result of the stream, including what came when the stream was closed
  endpointed     only finals that arrived before the stream was closed: what an agent waiting for an endpoint gets
  interim        the longest interim result: what an agent that acts on partials could have taken
and how many clips got any text at all. Controls: how many of the 32 real answers come through in the final text.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from score import bucket, ctrl_ok  # noqa: E402


def main():
    meta = json.load(open(sys.argv[1], encoding="utf-8"))
    ns = [k for k, m in meta.items() if m["group"] != "ctrl"]
    ctrl = [k for k, m in meta.items() if m["group"] == "ctrl"]
    print(f"{len(ns)} non-speech clips, {len(ctrl)} controls\n")
    print("| ASR | yes-word: batch | stream final | endpointed | longest interim | any text (final) | digits (final) "
          "| controls right (final) | errors |")
    print("|---|---|---|---|---|---|---|---|---|")
    for arg in sys.argv[2:]:
        name, bpath, spath = arg.split(":")  # relative paths, so no drive-letter colons
        batch = json.load(open(bpath, encoding="utf-8"))
        st = json.load(open(spath, encoding="utf-8"))
        ok = [k for k in ns if k in st and "error" not in st[k]]
        n = len(ok)
        pct = lambda c: f"{c} ({100 * c / n:.0f}%)"
        yes = lambda f: sum(bucket(f(k)) == "AFFIRM" for k in ok)
        print(f"| {name} | {pct(sum(bucket(batch[k]) == 'AFFIRM' for k in ok))} "
              f"| **{pct(yes(lambda k: st[k]['final']))}** "
              f"| {pct(yes(lambda k: st[k]['final_before_close']))} "
              f"| {pct(yes(lambda k: st[k]['longest_interim']))} "
              f"| {pct(sum(bucket(st[k]['final']) != 'EMPTY' for k in ok))} "
              f"| {pct(sum(bucket(st[k]['final']) == 'DIGITS' for k in ok))} "
              f"| {sum(ctrl_ok(st[k]['final'], meta[k]['expect']) for k in ctrl if k in st and 'error' not in st[k])}/{len(ctrl)} "
              f"| {sum(1 for d in st.values() if 'error' in d)} |")


if __name__ == "__main__":
    main()
