#!/usr/bin/env python3
"""Send each clip through Google Speech-to-Text v2 *streaming*, the way a phone agent does, and keep what it returns.

  python nonspeech/run_stream.py --model chirp_2@us-central1 --audio nonspeech/audio --out nonspeech/results/stream/chirp_2.json
  python nonspeech/run_stream.py --model chirp_3@us --audio nonspeech/audio --out nonspeech/results/stream/chirp_3.json

The batch runs (run_api.py) send a whole clip to `recognize`. An agent instead streams 8 kHz audio as it arrives and acts
on what comes back. So here each clip is sent as LINEAR16 8 kHz in 100 ms chunks at real time, followed by TAIL_S seconds
of digital silence (or, with --tail noise, a quiet line), then the stream is closed. Interim results and voice-activity events are
on. For every clip the detail file records each final and interim result with the time it arrived (seconds from the
first chunk), the voice-activity events, and whether a final came before the stream was closed: an agent that waits for
an endpoint would only see those.

--out gets {id: text of all final results}, the same shape score.py reads. --out with .detail.json gets the rest.
Already done ids are skipped, so a run can be resumed. Needs application default credentials and a project
(GOOGLE_CLOUD_PROJECT, or the gcloud default project). Nothing secret is printed.
"""
import argparse
import glob
import json
import os
import queue
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import soundfile as sf

SR = 8000
CHUNK_S = 0.1
TAIL_S = 3.0  # default; --tail-s changes it


def line_noise(n, seed):
    """A quiet line: about -60 dBFS white noise, band-limited to 300-3400 Hz and mu-law coded, as make_set.py does."""
    from scipy.signal import butter, sosfilt
    sos = butter(4, [300, 3400], btype="band", fs=SR, output="sos")
    x = sosfilt(sos, np.random.default_rng(seed).normal(0, 0.001, n))
    mu = 255
    q = np.round((np.sign(x) * np.log1p(mu * np.abs(x)) / np.log1p(mu) + 1) / 2 * mu)
    y = q / mu * 2 - 1
    return np.sign(y) * ((1 + mu) ** np.abs(y) - 1) / mu


def project_id():
    p = os.environ.get("GOOGLE_CLOUD_PROJECT")
    if p:
        return p
    out = subprocess.run("gcloud config get-value project", shell=True, capture_output=True, text=True)
    return out.stdout.strip()


def streamer(spec, tail_s=TAIL_S, tail_kind="zero", sensitivity=None, end_timeout=None):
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
        streaming_features=cs.StreamingRecognitionFeatures(interim_results=True, enable_voice_activity_events=True))
    if sensitivity:  # STANDARD, SHORT or SUPERSHORT
        cfg.streaming_features.endpointing_sensitivity = getattr(
            cs.StreamingRecognitionFeatures.EndpointingSensitivity, "ENDPOINTING_SENSITIVITY_" + sensitivity.upper())
    if end_timeout is not None:
        from google.protobuf.duration_pb2 import Duration
        cfg.streaming_features.voice_activity_timeout = cs.StreamingRecognitionFeatures.VoiceActivityTimeout(
            speech_end_timeout=Duration(seconds=int(end_timeout), nanos=int(end_timeout % 1 * 1e9)))

    def run(y, seed=0):
        pcm = (np.clip(y, -1, 1) * 32767).astype("<i2").tobytes()
        n = int(tail_s * SR)
        t = line_noise(n, seed) if tail_kind == "noise" else np.zeros(n)
        tail = (np.clip(t, -1, 1) * 32767).astype("<i2").tobytes()
        step = int(CHUNK_S * SR) * 2
        chunks = [pcm[i:i + step] for i in range(0, len(pcm), step)] + \
                 [tail[i:i + step] for i in range(0, len(tail), step)]
        audio_end = len(pcm) / 2 / SR
        t0 = [None]

        def requests():
            yield cs.StreamingRecognizeRequest(recognizer=recognizer, streaming_config=cfg)
            t0[0] = time.monotonic()
            for n, c in enumerate(chunks):
                # real time: chunk n is due at n * CHUNK_S after the first
                wait = t0[0] + n * CHUNK_S - time.monotonic()
                if wait > 0:
                    time.sleep(wait)
                yield cs.StreamingRecognizeRequest(audio=c)

        finals, interims, events = [], [], []
        for resp in client.streaming_recognize(requests=requests()):
            t = round(time.monotonic() - t0[0], 2) if t0[0] else 0.0
            if resp.speech_event_type:
                events.append([t, cs.StreamingRecognizeResponse.SpeechEventType(resp.speech_event_type).name])
            for r in resp.results:
                if not r.alternatives:
                    continue
                text = r.alternatives[0].transcript.strip()
                if r.is_final:
                    finals.append([t, text, round(r.alternatives[0].confidence, 3),
                                   round(r.result_end_offset.total_seconds(), 3)])
                elif text:
                    interims.append([t, text, round(r.stability, 3)])
        closed_at = len(chunks) * CHUNK_S
        return {
            "final": " ".join(f[1] for f in finals if f[1]).strip(),
            "final_before_close": " ".join(f[1] for f in finals if f[1] and f[0] < closed_at).strip(),
            "longest_interim": max((i[1] for i in interims), key=len, default=""),
            "audio_end_s": round(audio_end, 2), "closed_at_s": round(closed_at, 2),
            "finals": finals, "interims": interims, "events": events,
        }
    return run


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True, help="<model>[@<location>], e.g. chirp_3@us")
    ap.add_argument("--audio", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--only", help="comma-separated clip ids, for a trial run")
    ap.add_argument("--tail-s", type=float, default=TAIL_S, help="seconds sent after the clip before closing")
    ap.add_argument("--tail", choices=["zero", "noise"], default="zero",
                    help="what follows the clip: digital silence, or a quiet line (about -60 dBFS)")
    ap.add_argument("--sensitivity", choices=["standard", "short", "supershort"], help="endpointing_sensitivity")
    ap.add_argument("--end-timeout", type=float, help="voice_activity_timeout.speech_end_timeout, seconds")
    args = ap.parse_args()
    detail_path = os.path.splitext(args.out)[0] + ".detail.json"
    detail = json.load(open(detail_path, encoding="utf-8")) if os.path.exists(detail_path) else {}
    paths = sorted(glob.glob(os.path.join(args.audio, "*.wav")))
    ids = {os.path.splitext(os.path.basename(p))[0]: p for p in paths}
    want = args.only.split(",") if args.only else list(ids)
    todo = [k for k in want if k in ids and k not in detail]
    run = streamer(args.model, args.tail_s, args.tail, args.sensitivity, args.end_timeout)
    lock, done = threading.Lock(), [0]

    def one(k):
        y, sr = sf.read(ids[k], dtype="float32")
        assert sr == SR, (k, sr)
        for attempt in range(4):
            try:
                d = run(y, seed=sum(map(ord, k)))
                break
            except Exception as e:  # quota or a dropped stream: back off and retry
                if attempt == 3:
                    d = {"error": type(e).__name__ + ": " + str(e)[:200]}
                time.sleep(2 ** attempt)
        with lock:
            detail[k] = d
            done[0] += 1
            if done[0] % 25 == 0:
                print(f"  {done[0]}/{len(todo)}", flush=True)
                save()

    def save():
        os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
        json.dump(dict(sorted(detail.items())), open(detail_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        texts = {k: ("__ERROR__ " + d["error"]) if "error" in d else d["final"] for k, d in detail.items()}
        json.dump(dict(sorted(texts.items())), open(args.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    with ThreadPoolExecutor(args.workers) as ex:
        list(ex.map(one, todo))
    save()
    errs = sum(1 for d in detail.values() if "error" in d)
    print(f"{args.model} streaming: {len(detail)} clips, {errs} errors -> {args.out}")


if __name__ == "__main__":
    main()
