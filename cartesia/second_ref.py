"""Second timing reference from another model family: Whisper large-v3-turbo word timestamps
(cross-attention + DTW) via faster-whisper, against MMS_FA (CTC forced alignment) and Cartesia.

Words are paired by position after matching the romanized word lists (difflib), so a word
Whisper heard differently is left out. Run after `measure.py align`:

    PYTHONIOENCODING=utf-8 python second_ref.py
"""

from __future__ import annotations

import difflib
import json
import statistics
from pathlib import Path

from measure import HERE, pct, romanize

OUT = HERE / "out" / "default"


def main() -> None:
    from faster_whisper import WhisperModel

    try:
        model = WhisperModel("mobiuslabsgmbh/faster-whisper-large-v3-turbo", device="cuda", compute_type="float16")
    except Exception:
        model = WhisperModel("mobiuslabsgmbh/faster-whisper-large-v3-turbo", device="cpu", compute_type="int8")
    pairs = {"cartesia-whisper": {"start": [], "end": []}, "mms-whisper": {"start": [], "end": []},
             "cartesia-mms": {"start": [], "end": []}}
    n_words = n_matched = 0
    for j in sorted(OUT.glob("s??.json")):
        ts = json.loads(j.read_text(encoding="utf-8"))
        ref = json.loads(j.with_suffix(".ref.json").read_text(encoding="utf-8"))
        segs, _ = model.transcribe(str(j.with_suffix(".wav")), language="tr", word_timestamps=True,
                                   beam_size=5, vad_filter=False)
        ww = [w for s in segs for w in s.words]
        a = [romanize(w) for w in ts["words"]]
        b = [romanize(w.word.strip()) for w in ww]
        n_words += sum(1 for i, x in enumerate(a) if x and str(i) in ref["words"])
        for blk in difflib.SequenceMatcher(a=a, b=b, autojunk=False).get_matching_blocks():
            for k in range(blk.size):
                i, wi = blk.a + k, blk.b + k
                if not a[i] or str(i) not in ref["words"]:
                    continue
                n_matched += 1
                c = (ts["start"][i], ts["end"][i])
                m = tuple(ref["words"][str(i)])
                w = (ww[wi].start, ww[wi].end)
                for name, (x, y) in {"cartesia-whisper": (c, w), "mms-whisper": (m, w),
                                     "cartesia-mms": (c, m)}.items():
                    pairs[name]["start"].append((x[0] - y[0]) * 1000)
                    pairs[name]["end"].append((x[1] - y[1]) * 1000)
    lines = [f"Words aligned by MMS: {n_words}; also matched in Whisper's transcript: {n_matched}", "",
             "| pair | edge | median abs ms | p90 abs ms | mean signed ms |", "|---|---|---|---|---|"]
    for name, d in pairs.items():
        for edge, e in d.items():
            ab = [abs(x) for x in e]
            lines.append(f"| {name} | {edge} | {statistics.median(ab):.0f} | {pct(ab, 0.9):.0f} | "
                         f"{statistics.fmean(e):+.0f} |")
    text = "\n".join(lines) + "\n"
    (HERE / "out" / "second_ref.md").write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
