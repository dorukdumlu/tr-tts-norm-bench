#!/usr/bin/env python3
"""Stream each clip to Google Speech-to-Text v2 and half-close the stream at every VAD stop, opening a new one at once.

  python nonspeech/split/run_split.py --model chirp_3@us --audio <dir> --vad <pipecat_vad.json> --stop-secs 0.2 --out <json>

This is what a Pipecat GoogleSTTService would do if it finalized on VADUserStoppedSpeakingFrame: audio flows at real
time in 100 ms chunks (cut at the VAD stop); at each stop in the --vad file the current stream's request generator ends,
so Google returns its finals, and a new stream takes the following audio. Audio that arrives while the new stream is
being opened waits in its queue and goes out as soon as the stream is up, as STTService._reconnect() buffers it. After
the clip, TAIL_S seconds of quiet line go to the last stream, then it is closed.

Writes {id: text of all finals, in stream order} and, in <out>.detail.json, per clip: the stops used, and per stream
its audio span, when it was closed, its finals [t, text, confidence] and interims [t, text], with t in seconds
from the first chunk.
Already done ids are skipped. Needs application default credentials. Nothing secret is printed.
"""
import argparse
import glob
import json
import os
import queue
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import soundfile as sf

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from run_stream import SR, CHUNK_S, line_noise, project_id  # noqa: E402

TAIL_S = 2.0


def make_runner(spec):
    from google.api_core.client_options import ClientOptions
    from google.cloud.speech_v2 import SpeechClient
    from google.cloud.speech_v2.types import cloud_speech as cs

    model, _, loc = spec.partition("@")
    loc = loc or "global"
    client = SpeechClient(client_options=ClientOptions(api_endpoint=f"{loc}-speech.googleapis.com")
                          if loc != "global" else None)
    recognizer = f"projects/{project_id()}/locations/{loc}/recognizers/_"
    cfg = cs.StreamingRecognitionConfig(
        config=cs.RecognitionConfig(
            explicit_decoding_config=cs.ExplicitDecodingConfig(
                encoding=cs.ExplicitDecodingConfig.AudioEncoding.LINEAR16, sample_rate_hertz=SR,
                audio_channel_count=1),
            language_codes=["tr-TR"], model=model),
        streaming_features=cs.StreamingRecognitionFeatures(interim_results=True))

    def run(y, stops, seed=0):
        tail = line_noise(int(TAIL_S * SR), seed)
        x = np.concatenate([y, tail])
        pcm = (np.clip(x, -1, 1) * 32767).astype("<i2").tobytes()
        # chunk edges: every 100 ms, plus each stop, so a stream ends exactly at its VAD stop
        step = int(CHUNK_S * SR)
        n = len(pcm) // 2
        cuts = sorted(set(list(range(0, n, step)) + [int(round(s * SR)) for s in stops if 0 < s * SR < n]) | {n})
        chunks = [(cuts[i], cuts[i + 1]) for i in range(len(cuts) - 1)]
        stop_samples = {int(round(s * SR)) for s in stops}
        t0 = time.monotonic()
        streams = []

        def open_stream(start_sample):
            q = queue.Queue()
            rec = {"audio_from_s": round(start_sample / SR, 3), "opened_at": round(time.monotonic() - t0, 3),
                   "finals": [], "interims": [], "first_response_at": None}

            def requests():
                yield cs.StreamingRecognizeRequest(recognizer=recognizer, streaming_config=cfg)
                while True:
                    c = q.get()
                    if c is None:
                        return
                    yield cs.StreamingRecognizeRequest(audio=c)

            def consume():
                try:
                    for resp in client.streaming_recognize(requests=requests()):
                        t = round(time.monotonic() - t0, 3)
                        if rec["first_response_at"] is None:
                            rec["first_response_at"] = t
                        for r in resp.results:
                            if r.is_final and r.alternatives:
                                rec["finals"].append([t, r.alternatives[0].transcript.strip(),
                                                      round(r.alternatives[0].confidence, 3)])
                            elif r.alternatives and r.alternatives[0].transcript.strip():
                                rec["interims"].append([t, r.alternatives[0].transcript.strip()])
                except Exception as e:  # recorded, the clip is re-run if any stream failed
                    rec["error"] = type(e).__name__ + ": " + str(e)[:200]
                rec["done_at"] = round(time.monotonic() - t0, 3)

            th = threading.Thread(target=consume, daemon=True)
            th.start()
            streams.append((rec, q, th))
            return q

        q = open_stream(0)
        for a, b in chunks:
            wait = t0 + a / SR - time.monotonic()  # real time: the chunk starting at sample a is due at a / SR
            if wait > 0:
                time.sleep(wait)
            q.put(pcm[a * 2:b * 2])
            if b in stop_samples:
                q.put(None)
                streams[-1][0]["closed_at"] = round(time.monotonic() - t0, 3)
                streams[-1][0]["audio_to_s"] = round(b / SR, 3)
                q = open_stream(b)
        q.put(None)
        streams[-1][0]["closed_at"] = round(time.monotonic() - t0, 3)
        streams[-1][0]["audio_to_s"] = round(n / SR, 3)
        for _, _, th in streams:
            th.join(timeout=30)
        recs = [r for r, _, _ in streams]
        return {
            "text": " ".join(f[1] for r in recs for f in r["finals"] if f[1]).strip(),
            "stops": stops, "audio_end_s": round(len(y) / SR, 3), "streams": recs,
            "error": next((r["error"] for r in recs if "error" in r), None),
        }
    return run


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True, help="<model>[@<location>], e.g. chirp_3@us")
    ap.add_argument("--audio", required=True)
    ap.add_argument("--vad", required=True, help="pipecat_vad.py output")
    ap.add_argument("--stop-secs", required=True, help="which stop_secs timeline in --vad to use, e.g. 0.2")
    ap.add_argument("--out", required=True)
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--only", help="comma-separated clip ids, for a trial run")
    args = ap.parse_args()
    vad = json.load(open(args.vad, encoding="utf-8"))
    detail_path = os.path.splitext(args.out)[0] + ".detail.json"
    detail = json.load(open(detail_path, encoding="utf-8")) if os.path.exists(detail_path) else {}
    detail = {k: v for k, v in detail.items() if not v.get("error")}
    ids = {os.path.splitext(os.path.basename(p))[0]: p for p in sorted(glob.glob(os.path.join(args.audio, "*.wav")))}
    want = args.only.split(",") if args.only else list(ids)
    todo = [k for k in want if k in ids and k not in detail]
    run = make_runner(args.model)
    lock = threading.Lock()

    def one(k):
        y, sr = sf.read(ids[k], dtype="float32")
        assert sr == SR, (k, sr)
        d = None
        for attempt in range(3):
            d = run(y, vad[k][args.stop_secs]["stops"], seed=sum(map(ord, k)))
            if not d["error"]:
                break
            time.sleep(2 ** attempt)
        with lock:
            detail[k] = d
            print(k, len(d["streams"]), "streams |", d["text"][:70], "|", d["error"] or "", flush=True)

    with ThreadPoolExecutor(args.workers) as ex:
        list(ex.map(one, todo))
    detail = dict(sorted(detail.items()))
    json.dump(detail, open(detail_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    json.dump({k: v["text"] for k, v in detail.items()}, open(args.out, "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print(len(detail), "clips,", sum(1 for v in detail.values() if v["error"]), "with errors")


if __name__ == "__main__":
    main()
