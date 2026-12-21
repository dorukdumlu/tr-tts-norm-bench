#!/usr/bin/env python3
"""Score what the TTS said, per input condition: raw line, or a normalizer's output.

  python asr/score_tts.py results/tts_input/asr

Files are named <condition>.<voice>__<asr>.json. A line counts for a voice when either ASR hears its numbers right
(score_asr.heard_right): the ASRs were checked on spelled-out readings first (README), so when both miss, the audio
is the likely cause. Before scoring, a spelled "T L" / "te le" is joined to "TL" (it counts as "lira").

"lenient" also passes a decimal read without "virgül" ("otuz dört yetmiş beş" for 34,75), a common way to say
prices and rates that the accepted readings do not list.
"""
import contextlib
import io
import json
import os
import re
import sys
from collections import OrderedDict, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "bench"))
_argv, sys.argv = sys.argv, sys.argv[:1]
with contextlib.redirect_stdout(io.StringIO()):
    import score_asr  # noqa: E402  (module runs its table on import; silenced)
sys.argv = _argv
from score import key, words  # noqa: E402

items = score_asr.items
TL = re.compile(r"\b(?:T\.? ?L|[Tt]e ?[Ll]e)\b\.?")


def clean(text):
    return TL.sub("TL", text)


def lenient(text, readings):
    if score_asr.heard_right(text, readings):
        return True
    if re.search(r"\d", text):
        return False
    hyp = key(words(text))
    return any(hyp == [w for w in key(words(r)) if w != "virgül"] for r in readings)


def main(folder):
    runs = defaultdict(dict)  # (cond, voice) -> asr -> {id: text}
    for name in sorted(os.listdir(folder)):
        if not name.endswith(".json"):
            continue
        stem, asr = name[:-5].split("__")
        cond, voice = stem.rsplit(".", 1)
        with open(os.path.join(folder, name), encoding="utf-8") as f:
            runs[(cond, voice)][asr] = {k: clean(v) for k, v in json.load(f).items()}

    rows = OrderedDict()
    for (cond, voice), by_asr in sorted(runs.items()):
        strict = {k: any(score_asr.heard_right(t[k], items[k]["spoken"]) for t in by_asr.values()) for k in items}
        lax = {k: any(lenient(t[k], items[k]["spoken"]) for t in by_asr.values()) for k in items}
        rows[(cond, voice)] = (strict, lax, sorted(by_asr))

    print("| input | voice | ASRs | right | right, lenient |")
    print("|---|---|---|---|---|")
    for (cond, voice), (strict, lax, asrs) in rows.items():
        print(f"| {cond} | {voice} | {len(asrs)} | {sum(strict.values())}/67 | {sum(lax.values())}/67 |")

    # the README table: one row per voice, one column per input; "a (b)" = right (lenient) when they differ
    conds = ["spoken", "raw", "raw-norm-on", "turkce-normalize-0.1.15", "normalizer-tr-0.11.1-fallback",
             "trnorm-js-0.1.3"]
    conds = [c for c in conds if any(c == k[0] for k in rows)]
    voices = list(OrderedDict.fromkeys(v for _, v in rows))
    print("\n| TTS | " + " | ".join(conds) + " |")
    print("|---|" + "---|" * len(conds))
    for v in voices:
        cells = []
        for c in conds:
            if (c, v) not in rows:
                cells.append("-")
                continue
            s, lx = sum(rows[(c, v)][0].values()), sum(rows[(c, v)][1].values())
            cells.append(f"{s}" if s == lx else f"{s} ({lx})")
        print(f"| {v} | " + " | ".join(cells) + " |")
    with open(os.path.join(folder, "..", "per_line.json"), "w", encoding="utf-8") as f:
        json.dump({f"{c}.{v}": {k: [s[k], l[k]] for k in items} for (c, v), (s, l, _) in rows.items()}, f,
                  ensure_ascii=False, indent=0)


if __name__ == "__main__":
    main(sys.argv[1])
