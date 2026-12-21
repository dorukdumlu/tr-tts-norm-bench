#!/usr/bin/env python3
"""Strategy-side rules against the endpoint path's early turn ends, on turn_sim.py's model.

  python nonspeech/split/stale_final_rules.py --set <dir with _meta.json> --vad <pipecat_vad.json> --results <dir> [--model chirp_3]

The endpoint path (today's GoogleSTTService) pushes every final finalized=True. When the final for the words before a
pause arrives after VAD reports the user speaking again, today's strategy takes it as the resumed speech's transcript
and can end the turn on it (turn_sim.py's "early" and "cut").

  end-time  a final whose result_end_offset is before the latest VAD start event does not count toward ending the
            turn. Needs an end time on the frame. One stream per clip here, so offsets and VAD times share a base.
  arrival   a final that arrives while VAD reports speech, earlier than stop_secs before that speech's VAD stop, does
            not count. It arrived before the user stopped talking, so it cannot cover the end of that speech. Needs
            nothing new on the frame.
  demote    the finals the arrival rule picks keep their text but lose finalized, so the STT safety-net timer (or a
            later finalized transcript) ends the turn. Run at GOOGLE_TTFS_P99 and at twice that; the model raises the
            timer for every turn, so the second run overstates its latency cost.

The rules keep the final's words for the aggregator; only the stop decision changes. Part 1 prints, for finals that
arrive after a resumed VAD start, their end offset against that start and their arrival against the next VAD stop.
"""
import argparse
import json
import os
import statistics
import sys

sys.path.insert(0, os.path.dirname(__file__))
import turn_sim  # noqa: E402

ORIG_EVENTS = turn_sim.events_for

STOP_SECS = 0.2


def resumed(vad, f):
    """The latest VAD start before the final's arrival, if it is not the turn's first one."""
    before = [s for s in vad["starts"] if s < f[0]]
    return before[-1] if len(before) >= 2 else None


def arrival_hides(vad, f):
    """True if the final arrived while VAD reported speech, earlier than STOP_SECS before that speech's stop."""
    start = max([s for s in vad["starts"] if s < f[0]], default=None)
    if start is None:
        return False
    if any(start < s <= f[0] for s in vad["stops"]):
        return False  # VAD had already stopped
    nxt = [s for s in vad["stops"] if s > f[0]]
    return bool(nxt) and f[0] < nxt[0] - STOP_SECS


def hidden(vad, f, rule):
    if not f[1]:
        return False
    if rule == "end-time":
        start = resumed(vad, f)
        return start is not None and f[3] < start
    return arrival_hides(vad, f)


def with_rule(det, vad, rule):
    return {**det, "finals": [[f[0], "" if hidden(vad, f, rule) else f[1], f[2], f[3]] for f in det["finals"]]}


def demoted_events(vad, det, mode, stop_secs):
    """turn_sim's endpoint events with the arrival rule's finals pushed as finalized=False."""
    out = []
    for e in ORIG_EVENTS(vad, det, mode, stop_secs):
        if e[2] == "final":
            f = next(f for f in det["finals"] if f[0] == e[0] and f[1] == e[3][0])
            if hidden(vad, f, "arrival"):
                e = (e[0], e[1], "final", (e[3][0], False))
        out.append(e)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", required=True)
    ap.add_argument("--vad", required=True)
    ap.add_argument("--results", required=True)
    ap.add_argument("--model", default="chirp_3")
    args = ap.parse_args()
    meta = json.load(open(os.path.join(args.set, "_meta.json"), encoding="utf-8"))
    vad = json.load(open(args.vad, encoding="utf-8"))
    det = json.load(open(os.path.join(args.results, f"endpoint-{args.model}.detail.json"), encoding="utf-8"))
    ids = [k for k in sorted(meta) if vad[k]["0.2"]["stops"] and k in det]

    end_gap, stop_gap = {"before": [], "after": []}, []
    for k in ids:
        v = vad[k]["0.2"]
        for f in det[k]["finals"]:
            start = resumed(v, f)
            if start is None or not f[1]:
                continue
            side = "before" if f[3] < start else "after"
            end_gap[side].append(round(f[3] - start, 2))
            nxt = [s for s in v["stops"] if s > f[0]]
            if side == "before" and nxt and not any(start < s <= f[0] for s in v["stops"]):
                stop_gap.append(round(nxt[0] - f[0], 2))
    b, a = end_gap["before"], end_gap["after"]
    print(f"finals after a resumed VAD start: {len(b)} end before it, {len(a)} after it")
    if b:
        print(f"  end before the start by {min(-g for g in b):.2f} to {max(-g for g in b):.2f} s")
    if a:
        print(f"  end after the start by {min(a):.2f} to {max(a):.2f} s")
    if stop_gap:
        print(f"  of those ending before it, {len(stop_gap)} arrive while VAD reports speech, "
              f"{min(stop_gap):.2f} to {max(stop_gap):.2f} s before the next VAD stop")

    p99 = turn_sim.STT_P99
    runs = [("today", None, p99), ("end-time", "end-time", p99), ("arrival", "arrival", p99),
            ("demote", "demote", p99), (f"demote, timer {2 * p99:.2f} s", "demote", 2 * p99)]
    for label, rule, timer in runs:
        early, cut, never, ends = [], [], [], []
        turn_sim.STT_P99 = timer
        turn_sim.events_for = demoted_events if rule == "demote" else ORIG_EVENTS
        for k in ids:
            v = vad[k]["0.2"]
            d = with_rule(det[k], v, rule) if rule in ("end-time", "arrival") else det[k]
            r = turn_sim.simulate(v, d, "endpoint", STOP_SECS)
            if r is None:
                never.append(k)
                continue
            if r["early"]:
                early.append(k)
                continue
            ends.append(r["end"] - (v["stops"][-1] - STOP_SECS))
            if any(f[0] > r["end"] + 1e-6 for f in det[k]["finals"] if f[1]):
                cut.append(k)
        turn_sim.STT_P99, turn_sim.events_for = p99, ORIG_EVENTS
        med = f"{statistics.median(ends):.2f} s" if ends else "-"
        print(f"{label}: clips {len(ids)}, ended early {len(early)}, last words after turn end {len(cut)},"
              f" no turn end {len(never)}, turn end median {med} after end of speech")
        for name, ks in (("early", early), ("cut", cut), ("never", never)):
            if ks:
                print(f"  {name}: {', '.join(ks)}")


if __name__ == "__main__":
    main()
