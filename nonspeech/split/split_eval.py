#!/usr/bin/env python3
"""Score Google's endpoint against finalize-on-VAD-stop on the split set: words, wait, and turns ended too early.

  python nonspeech/split/split_eval.py --set <dir with _meta.json> --vad <pipecat_vad.json> --results <dir>

<results> holds, per model M: endpoint-M.detail.json (run_stream.py --tail-s 8 --tail noise) and
stop<S>-M.detail.json (run_split.py --stop-secs S). Words: reference and transcript both go through turkce_normalize,
lower case, no punctuation; WER is pooled over the clips. Wait: from the end of speech (Pipecat's last VAD stop at
stop_secs 0.2, minus 0.2) to the last final with text. Turn end, as Pipecat 1.19's default TurnAnalyzerUserTurnStopStrategy
(smart-turn v3.2, wait_for_transcript) would place it: at a VAD stop that smart-turn calls complete, once a final has
arrived, unless the user speaks again first; if the last stop is not called complete, 3 s after it (smart-turn's
silence fallback). See turn() for the rule.
"""
import argparse
import json
import os
import re
import statistics as st

import turkce_normalize as tn

PIPELINE_STOP = "0.2"  # Pipecat's default VAD stop_secs, used for the endpoint path's turns
SILENCE_FALLBACK = 3.0
STT_P99 = 1.57  # GOOGLE_TTFS_P99 in pipecat/services/stt_latency.py


def norm(s):
    s = tn.normalize(s) if s else ""
    s = tn.turkce_kucuk(s).replace("'", " ").replace("’", " ").replace("-", " ")
    return re.sub(r"[^\w\s]", " ", s).split()


def edits(r, h):
    d = list(range(len(h) + 1))
    for i in range(1, len(r) + 1):
        prev, d[0] = d[0], i
        for j in range(1, len(h) + 1):
            cur = min(d[j] + 1, d[j - 1] + 1, prev + (r[i - 1] != h[j - 1]))
            prev, d[j] = d[j], cur
    return d[len(h)]


def finals_of(d):
    """[(t, text)] of finals with text, in time order, for either detail shape."""
    if "streams" in d:  # the last stream starts at the last VAD stop and only hears the quiet line: see idle_text
        return sorted((f[0], f[1]) for s in d["streams"][:-1] for f in s["finals"] if f[1])
    return [(f[0], f[1]) for f in d["finals"] if f[1]]


def idle_text(d):
    """Text from the stream opened at the last VAD stop, which got only the quiet line before it was closed."""
    return " ".join(f[1] for f in d["streams"][-1]["finals"] if f[1]) if "streams" in d else ""


def text_of(d):
    """The transcript in stream order (each stream's finals in order), for word scoring. finals_of() keeps arrival
    order, which is what the aggregator would see; a late final there can put words out of order."""
    if "streams" in d:
        return " ".join(f[1] for s in d["streams"][:-1] for f in s["finals"] if f[1])
    return " ".join(t for _, t in finals_of(d))


def arrival_text(d):
    return " ".join(t for _, t in finals_of(d))


def turn(vad, finals, own=None, stop_secs=0.2):
    """Where Pipecat 1.19's default TurnAnalyzerUserTurnStopStrategy ends the turn; None if it never would.

    VAD start clears the strategy's text; Google's finals all arrive finalized, so at a stop the turn ends once
    smart-turn calls it complete (or the 3 s silence fallback runs out after the last stop) and a final has arrived
    since the latest start, whichever is later, unless the user starts again first. A final from the previous segment
    that arrives late counts: the strategy cannot tell. "early" is a turn ended at a stop before the last one;
    "cut" is a turn ended before the final with the last words arrived.

    own: for the half-close path, {stop: [times of finals from the stream closed at that stop]}. Given, it models a
    service that marks only those finals finalized: a late final from an older stream is text but not finalized, so
    the turn then waits for its own stream's final or the STT p99 deadline (stop - stop_secs + 1.57 s).
    """
    starts, stops, verdicts = vad["starts"], vad["stops"], vad["smart_turn"]
    if not stops:
        return None
    for i, (stop, (_, complete)) in enumerate(zip(stops, verdicts)):
        seg = max(s for s in starts if s <= stop)
        nxt = next((s for s in starts if s > stop), None)
        last = i == len(stops) - 1
        ready = stop if complete else (stop + SILENCE_FALLBACK if last else None)
        if ready is None:
            continue
        got = next((t for t, _ in finals if t > seg), None)
        if got is None:
            continue
        if own is not None:
            mine = min((t for t in own.get(stop, []) if t > seg), default=None)
            deadline = max(got, stop - stop_secs + STT_P99)
            got = min(x for x in (mine, deadline) if x is not None)
        end = max(ready, got)
        if nxt is None or end < nxt:
            return {"end": end, "early": not last, "cut": any(t > end + 1e-6 for t, _ in finals)}
    return None


def own_finals(d):
    """{stop: [arrival times of text finals from the stream that ended at that stop]} for a half-close run."""
    return {s["audio_to_s"]: [f[0] for f in s["finals"] if f[1]] for s in d["streams"][:-1]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", required=True)
    ap.add_argument("--vad", required=True)
    ap.add_argument("--results", required=True)
    ap.add_argument("--models", default="chirp_3,chirp_2")
    ap.add_argument("--stops", default="0.2,0.4,0.8")
    args = ap.parse_args()
    meta = json.load(open(os.path.join(args.set, "_meta.json"), encoding="utf-8"))
    vad = json.load(open(args.vad, encoding="utf-8"))
    ids = sorted(meta)
    end_of_speech = {k: vad[k][PIPELINE_STOP]["stops"][-1] - float(PIPELINE_STOP) for k in ids
                     if vad[k][PIPELINE_STOP]["stops"]}
    print(f"{len(ids)} clips; Pipecat VAD (stop {PIPELINE_STOP}) found speech in {len(end_of_speech)}")
    for k in ids:
        if k not in end_of_speech:
            print("  no VAD start:", k)
    rows = []
    for m in args.models.split(","):
        paths = [("endpoint", PIPELINE_STOP, f"endpoint-{m}.detail.json")] + \
                [(f"stop {s}", s, f"stop{s}-{m}.detail.json") for s in args.stops.split(",")]
        for name, s, fn in paths:
            p = os.path.join(args.results, fn)
            if not os.path.exists(p):
                continue
            det = json.load(open(p, encoding="utf-8"))
            ks = [k for k in ids if k in det and k in end_of_speech and not det[k].get("error")]
            err = ref = exact = nerr = nref = reordered = 0
            waits, ends, early, cut, never, nstreams, idle = [], [], [], [], 0, [], 0
            t_ends, t_early, t_cut = [], 0, 0
            for k in ks:
                r, h = norm(meta[k]["text"]), norm(text_of(det[k]))
                e = edits(r, h)
                if meta[k]["sentence"].startswith("num"):  # digit grouping differs by path: scored apart
                    nerr, nref = nerr + e, nref + len(r)
                else:
                    err, ref, exact = err + e, ref + len(r), exact + (e == 0)
                reordered += text_of(det[k]) != arrival_text(det[k])
                fin = finals_of(det[k])
                idle += bool(idle_text(det[k]))
                if fin:
                    waits.append(fin[-1][0] - end_of_speech[k])
                tv = turn(vad[k][s], fin)
                if tv is None:
                    never += 1
                elif tv["early"]:
                    early.append(k)
                else:
                    ends.append(tv["end"] - end_of_speech[k])
                    if tv["cut"]:
                        cut.append(k)
                if "streams" in det[k]:
                    tt = turn(vad[k][s], fin, own_finals(det[k]), float(s))
                    if tt and tt["early"]:
                        t_early += 1
                    elif tt:
                        t_ends.append(tt["end"] - end_of_speech[k])
                        t_cut += tt["cut"]
                    nstreams.append(sum(1 for x in det[k]["streams"] if any(f[1] for f in x["finals"])))
            rows.append({
                "model": m, "path": name, "clips": len(ks), "wer": round(err / max(ref, 1), 3), "wer_numbers": round(nerr / nref, 3) if nref else None,
                "reordered": reordered,
                "exact": exact, "wait_med": round(st.median(waits), 2) if waits else None,
                "wait_max": round(max(waits), 2) if waits else None,
                "turn_end_med": round(st.median(ends), 2) if ends else None,
                "ended_early": len(early), "cut_last_words": len(cut), "never_ended": never,
                "streams_with_text_med": st.median(nstreams) if nstreams else None,
                "idle_stream_text": idle,
                "tagged_turn_end_med": round(st.median(t_ends), 2) if t_ends else None, "tagged_early": t_early,
                "tagged_cut": t_cut, "early_ids": early, "cut_ids": cut,
            })
    print("| model | path | clips | WER (no numbers) | exact (no numbers) | WER numbers | out of order | text wait, median (max) | turn end, median | ended early | last words after turn end | no turn end | text from a quiet-line stream |")
    print("|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    for r in rows:
        print(f"| `{r['model']}` | {r['path']} | {r['clips']} | {r['wer']:.3f} | {r['exact']} | {r['wer_numbers']} | "
              f"{r['reordered']} | "
              f"{r['wait_med']} s ({r['wait_max']} s) | {r['turn_end_med']} s | {r['ended_early']} | {r['cut_last_words']} | {r['never_ended']} | {r['idle_stream_text']} |")
    print("\nHalf-close with only the closing stream's finals marked finalized:")
    print("| model | path | turn end, median | ended early | last words after turn end |")
    print("|---|---|---|---|---|")
    for r in rows:
        if r["tagged_turn_end_med"] is not None:
            print(f"| `{r['model']}` | {r['path']} | {r['tagged_turn_end_med']} s | {r['tagged_early']} | {r['tagged_cut']} |")
    json.dump(rows, open(os.path.join(args.results, "summary.json"), "w", encoding="utf-8"), ensure_ascii=False,
              indent=1)


if __name__ == "__main__":
    main()
