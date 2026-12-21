#!/usr/bin/env python3
"""Replay recorded VAD, smart-turn and Google results through Pipecat 1.19's turn-stop logic, event by event.

  python nonspeech/split/turn_sim.py --set <dir with _meta.json> --vad <pipecat_vad.json> --results <dir> [--model chirp_3]

A line-by-line model of TurnAnalyzerUserTurnStopStrategy (pipecat/turns/user_stop/turn_analyzer_user_turn_stop_strategy.py
at a354cca) with wait_for_transcript=True, fed with what the STT service would push. It replaces split_eval.turn()'s
closed form, and adds what that left out: interim results (each one clears the finalized flag) and a
TranscriptionFinalizedFrame. Three service behaviours:

  endpoint  today's GoogleSTTService: one stream, every final pushed finalized=True (#5021), interims pushed.
  naive     half-close at each VAD stop, every final of every stream pushed finalized=True.
  confirm   half-close at each VAD stop using STTService's own finalize hooks: request_finalize() at the stop; finals
            pushed finalized=False; when the response stream of the stream closed at the latest stop ends,
            confirm_finalize() and _push_transcription_finalized() send a TranscriptionFinalizedFrame. VAD start clears
            the request (as STTService does), and a stream that is not the latest one closed confirms nothing.

Strategy state, per the source: VAD start clears text, the complete verdict, finalized, and the timer. VAD stop sets
the smart-turn verdict and starts a timer to (stop - stop_secs + ttfs_p99). A transcript sets the text; finalized
ends the turn if the verdict is complete; a non-finalized one ends it if the timer already ran out. An interim clears
finalized. The turn ends when the verdict is complete, text is present, and finalized is set or the timer is done.
If the last stop is not called complete, smart-turn's 3 s silence timeout calls it complete 3 s after that stop.

Per clip: turn end (seconds after the end of speech), "early" if the user spoke again after it, "cut" if a final with
text arrived after it. The quiet-line stream opened at the last stop is included (it is what a service would push).
"""
import argparse
import heapq
import json
import os
import statistics as st

SILENCE_FALLBACK = 3.0
STT_P99 = 1.57  # GOOGLE_TTFS_P99


def events_for(vad, det, mode, stop_secs):
    """[(t, order, kind, payload)] for one clip. order breaks ties: VAD first, then STT frames."""
    ev = [(t, 0, "start", None) for t in vad["starts"]]
    ev += [(t, 1, "stop", c) for t, (_, c) in zip(vad["stops"], vad["smart_turn"])]
    if mode == "endpoint":
        ev += [(f[0], 2, "final", (f[1], True)) for f in det["finals"] if f[1]]
        ev += [(i[0], 2, "interim", None) for i in det.get("interims", []) if i[1]]
        return ev
    for j, s in enumerate(det["streams"]):
        ev += [(f[0], 2, "final", (f[1], mode == "naive")) for f in s["finals"] if f[1]]
        ev += [(i[0], 2, "interim", None) for i in s.get("interims", []) if i[1]]
        if mode == "confirm" and j < len(det["streams"]) - 1:
            ev.append((s["done_at"], 3, "stream_end", s["audio_to_s"]))
    return ev


def simulate(vad, det, mode, stop_secs):
    stops = vad["stops"]
    if not stops:
        return None
    q = events_for(vad, det, mode, stop_secs)
    last_stop = stops[-1]
    complete_at_last = vad["smart_turn"][-1][1]
    if not complete_at_last:
        q.append((last_stop + SILENCE_FALLBACK, 1, "fallback", None))
    heapq.heapify(q)
    text, complete, finalized, timer, timer_gen = "", False, False, None, 0
    requested_for = None  # service side, confirm mode: the stop whose stream may confirm
    end = None

    def ready():
        return complete and text and (finalized or timer is None)

    while q:
        t, _, kind, p = heapq.heappop(q)
        if kind == "start":
            text, complete, finalized, timer = "", False, False, None
            requested_for = None
            continue
        if kind == "stop":
            complete = p
            requested_for = t
            timer_gen += 1
            timer = timer_gen
            heapq.heappush(q, (max(t, t - stop_secs + STT_P99), 1, "timer", timer_gen))
        elif kind == "fallback":
            if any(s > last_stop for s in vad["starts"]):
                continue
            complete = True
        elif kind == "timer":
            if p != timer:
                continue
            timer = None
        elif kind == "final":
            text = p[0]
            if p[1]:
                finalized = True
        elif kind == "interim":
            finalized = False
        elif kind == "stream_end":
            if requested_for is None or abs(p - requested_for) > 1e-6:
                continue
            requested_for = None
            finalized = True
        if ready():
            end = t
            break
    if end is None:
        return None
    finals = det["finals"] if mode == "endpoint" else [f for s in det["streams"] for f in s["finals"]]
    text_finals = [f[0] for f in finals if f[1]]
    return {"end": end, "early": any(s > end for s in vad["starts"]),
            "cut": any(x > end + 1e-6 for x in text_finals)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", required=True)
    ap.add_argument("--vad", required=True)
    ap.add_argument("--results", required=True)
    ap.add_argument("--model", default="chirp_3")
    ap.add_argument("--stops", default="0.2,0.4,0.8")
    args = ap.parse_args()
    meta = json.load(open(os.path.join(args.set, "_meta.json"), encoding="utf-8"))
    vad = json.load(open(args.vad, encoding="utf-8"))
    ids = [k for k in sorted(meta) if vad[k]["0.2"]["stops"]]
    eos = {k: vad[k]["0.2"]["stops"][-1] - 0.2 for k in ids}
    runs = [("endpoint", "0.2", f"endpoint-{args.model}.detail.json", "endpoint")]
    for s in args.stops.split(","):
        runs += [(f"naive {s}", s, f"stop{s}-{args.model}.detail.json", "naive"),
                 (f"confirm {s}", s, f"stop{s}-{args.model}.detail.json", "confirm")]
    rows = []
    print(f"{len(ids)} clips with a VAD start")
    print("| path | clips | interims seen | turn end, median (s) | ended early | last words after turn end | no turn end |")
    print("|---|---|---|---|---|---|---|")
    for name, s, fn, mode in runs:
        p = os.path.join(args.results, fn)
        if not os.path.exists(p):
            continue
        det = json.load(open(p, encoding="utf-8"))
        ks = [k for k in ids if k in det and not det[k].get("error")]
        ends, early, cut, never, nint = [], [], [], 0, 0
        for k in ks:
            d = det[k]
            nint += len(d.get("interims", [])) if mode == "endpoint" else \
                sum(len(x.get("interims", [])) for x in d["streams"])
            r = simulate(vad[k][s], d, mode, float(s))
            if r is None:
                never += 1
            elif r["early"]:
                early.append(k)
            else:
                ends.append(r["end"] - eos[k])
                if r["cut"]:
                    cut.append(k)
        row = {"path": name, "clips": len(ks), "interims": nint,
               "turn_end_med": round(st.median(ends), 2) if ends else None,
               "early": len(early), "cut": len(cut), "never": never, "early_ids": early, "cut_ids": cut}
        rows.append(row)
        print(f"| {name} | {len(ks)} | {nint} | {row['turn_end_med']} | {len(early)} | {len(cut)} | {never} |")
    json.dump(rows, open(os.path.join(args.results, f"turn_sim-{args.model}.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
