#!/usr/bin/env python3
"""What does apply_text_normalization cost in time to first audio on eleven_flash_v2_5?

Ten lines, five with numbers and five without, sent with "auto" (the default) and "on" over the two streaming APIs a voice
agent uses: HTTP /stream on one kept-alive connection, and the WebSocket /stream-input (one connection per line,
opened before the clock starts). Order is shuffled within each round, so drift hits both settings alike.
First audio is the first audio bytes received.

  python asr/latency_elevenlabs.py --api http --rounds 10 --out results/latency/elevenlabs-http.json
  python asr/latency_elevenlabs.py --api ws --rounds 8 --out results/latency/elevenlabs-ws.json
  python asr/latency_elevenlabs.py --score results/latency/*.json

The key comes from the environment or a dotenv file (--keys), as in synth_api.py; nothing is printed.
"""
import argparse
import asyncio
import json
import os
import random
import statistics
import time

LINES = {
    "num-amount": "Toplam borcunuz 2450.75 TL.",
    "num-phone": "Bizi 0850 222 23 35 numarasından arayabilirsiniz.",
    "num-code": "Doğrulama kodunuz 0718.",
    "num-date": "Son ödeme tarihiniz 14.03.2027.",
    "num-time": "Sizi yarın saat 14:45'te arayacağız.",
    "txt-1": "Merhaba, size nasıl yardımcı olabilirim?",
    "txt-2": "Talebinizi aldım, hemen kontrol ediyorum.",
    "txt-3": "Bu işlem için kimliğinizi doğrulamam gerekiyor.",
    "txt-4": "Sizi bir müşteri temsilcisine bağlıyorum.",
    "txt-5": "Başka bir konuda yardımcı olabilir miyim?",
}
MODEL, SR = "eleven_flash_v2_5", 16000
HOST = "api.elevenlabs.io"


def plan(rounds, norms, seed=20261222):
    rng = random.Random(seed)
    for r in range(rounds):
        jobs = [(k, n) for k in LINES for n in norms]
        rng.shuffle(jobs)
        for k, n in jobs:
            yield r, k, n


def run_http(voice, rounds, norms):
    import requests

    s = requests.Session()
    s.headers["xi-api-key"] = os.environ["ELEVENLABS_API_KEY"]
    url = f"https://{HOST}/v1/text-to-speech/{voice}/stream?output_format=pcm_{SR}"
    rows = []
    for i, (r, k, n) in enumerate([(-1, "txt-1", "auto")] + list(plan(rounds, norms))):  # first: opens the connection
        body = {"text": LINES[k], "model_id": MODEL, "language_code": "tr", "apply_text_normalization": n}
        t = time.perf_counter()
        with s.post(url, json=body, stream=True, timeout=60) as resp:
            if not resp.ok:
                raise SystemExit(f"elevenlabs {resp.status_code}: {resp.text[:200]}")
            it = resp.iter_content(1024)
            next(it)
            first = time.perf_counter() - t
            for _ in it:
                pass
        if i:
            rows.append({"round": r, "line": k, "norm": n, "first": round(first, 4),
                         "total": round(time.perf_counter() - t, 4)})
    return rows


async def run_ws(voice, rounds, norms):
    import websockets

    rows = []
    for r, k, n in plan(rounds, norms):
        url = (f"wss://{HOST}/v1/text-to-speech/{voice}/stream-input?model_id={MODEL}&language_code=tr"
               f"&output_format=pcm_{SR}&auto_mode=true&apply_text_normalization={n}")
        async with websockets.connect(url, additional_headers={"xi-api-key": os.environ["ELEVENLABS_API_KEY"]},
                                      max_size=None) as ws:
            await ws.send(json.dumps({"text": " "}))
            await asyncio.sleep(0.15)  # the server has read the settings before the text arrives
            t = time.perf_counter()
            await ws.send(json.dumps({"text": LINES[k] + " ", "flush": True}))
            await ws.send(json.dumps({"text": ""}))
            first = None
            async for m in ws:
                d = json.loads(m)
                if d.get("audio") and first is None:
                    first = time.perf_counter() - t
                if d.get("isFinal"):
                    break
                if d.get("error"):
                    raise SystemExit(f"elevenlabs: {str(d)[:200]}")
            if first is None:
                raise SystemExit(f"no audio for {k} {n}")
            rows.append({"round": r, "line": k, "norm": n, "first": round(first, 4),
                         "total": round(time.perf_counter() - t, 4)})
    return rows


def boot(diffs, rng, n=5000):
    """95% bootstrap interval of the median, in ms."""
    m = sorted(statistics.median(rng.choices(diffs, k=len(diffs))) for _ in range(n))
    return f"{m[int(.025 * n)] * 1000:+.0f} to {m[int(.975 * n)] * 1000:+.0f}"


def score(paths):
    rng = random.Random(1)
    print("| API | lines | setting | n | median ms | p90 ms | median extra over auto, paired (95%) |")
    print("|---|---|---|---|---|---|---|")
    for p in paths:
        with open(p, encoding="utf-8") as f:
            d = json.load(f)
        for group in ("num", "txt"):
            by = {}
            for x in d["rows"]:
                if x["line"].startswith(group):
                    by.setdefault(x["norm"], {})[(x["round"], x["line"])] = x["first"]
            for n, v in by.items():
                xs = sorted(v.values())
                diff = [v[k] - by["auto"][k] for k in v]
                extra = "-" if n == "auto" else f"{statistics.median(diff) * 1000:+.0f} ({boot(diff, rng)})"
                print(f"| {d['api']} | {'numbers' if group == 'num' else 'no numbers'} | {n} | {len(xs)} "
                      f"| {statistics.median(xs) * 1000:.0f} | {xs[int(.9 * (len(xs) - 1))] * 1000:.0f} | {extra} |")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--api", choices=["http", "ws"])
    ap.add_argument("--voice", default="onwK4e9ZLuTAKqWW03F9")
    ap.add_argument("--rounds", type=int, default=10)
    ap.add_argument("--norms", default="auto,on")
    ap.add_argument("--keys", default=os.path.expanduser("~/.config/tts-keys.env"))
    ap.add_argument("--out")
    ap.add_argument("--score", nargs="*")
    a = ap.parse_args()
    if a.score:
        score(a.score)
    else:
        from dotenv import load_dotenv

        load_dotenv(a.keys)
        norms = a.norms.split(",")
        rows = run_http(a.voice, a.rounds, norms) if a.api == "http" else asyncio.run(run_ws(a.voice, a.rounds, norms))
        os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
        with open(a.out, "w", encoding="utf-8", newline="\n") as f:
            json.dump({"api": a.api, "model": MODEL, "voice": a.voice, "lines": LINES, "rows": rows}, f,
                      ensure_ascii=False, indent=0)
        print(len(rows), "requests ->", a.out)
