"""Measure Cartesia Turkish word timestamps against forced alignment.

Steps (each reads the previous step's files under --out):

  synth   Synthesize every sentence in sentences.tsv over the Cartesia websocket, once with
          default timestamps and once with use_normalized_timestamps. Saves <mode>/<id>.wav
          and <mode>/<id>.json (the word_timestamps Cartesia returned). Needs CARTESIA_API_KEY.
  align   Run torchaudio's MMS_FA forced aligner on each wav, using Cartesia's returned words
          as the transcript. Saves <mode>/<id>.ref.json.
  report  Per-word timing errors, the LiveKit alignment simulation, and a markdown summary.
  clips   Cut the same words twice (Cartesia times and aligner times) so a person can listen
          and say which cut is right.

Run:  PYTHONIOENCODING=utf-8 python measure.py synth --voice <voice-id>
      PYTHONIOENCODING=utf-8 python measure.py align
      PYTHONIOENCODING=utf-8 python measure.py report
      PYTHONIOENCODING=utf-8 python measure.py clips --n 20
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import collections
import csv
import json
import math
import os
import random
import statistics
import uuid
import wave
from pathlib import Path

HERE = Path(__file__).resolve().parent
API = "https://api.cartesia.ai"
API_VERSION = "2025-04-16"  # same as livekit-plugins-cartesia constants.API_VERSION
MODEL = "sonic-3"
SAMPLE_RATE = 24000
MODES = {"default": False, "normalized": True}  # value: use_normalized_timestamps


def load_sentences() -> list[dict]:
    with open(HERE / "sentences.tsv", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def write_wav(path: Path, pcm: bytes, sr: int = SAMPLE_RATE) -> None:
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm)


# ---------------------------------------------------------------- synth


async def synth_one(ws, text: str, voice: str, normalized: bool) -> tuple[bytes, dict]:
    ctx = str(uuid.uuid4())
    pkt = {
        "model_id": MODEL,
        "voice": {"mode": "id", "id": voice},
        "output_format": {"container": "raw", "encoding": "pcm_s16le", "sample_rate": SAMPLE_RATE},
        "language": "tr",
        "context_id": ctx,
        "transcript": text,
        "continue": False,
        "add_timestamps": True,
    }
    if normalized:
        pkt["use_normalized_timestamps"] = True
    await ws.send_str(json.dumps(pkt))
    audio = bytearray()
    ts = {"words": [], "start": [], "end": []}
    while True:
        msg = await ws.receive(timeout=30)
        data = json.loads(msg.data)
        if data.get("context_id") not in (None, ctx):
            continue
        if data.get("type") == "error" or data.get("error"):
            raise RuntimeError(f"Cartesia error: {data}")
        if data.get("data"):
            audio += base64.b64decode(data["data"])
        if wt := data.get("word_timestamps"):
            for k in ts:
                ts[k].extend(wt[k])
        if data.get("done"):
            return bytes(audio), ts


async def pick_turkish_voice(session, headers) -> str:
    async with session.get(f"{API}/voices", headers=headers, params={"language": "tr"}) as r:
        r.raise_for_status()
        body = await r.json()
    voices = body.get("data", body) if isinstance(body, dict) else body
    tr = [v for v in voices if v.get("language") == "tr"]
    if not tr:
        raise SystemExit("no Turkish voice found; pass --voice")
    print(f"using voice {tr[0]['id']} ({tr[0].get('name')})")
    return tr[0]["id"]


async def cmd_synth(args) -> None:
    import aiohttp

    key = os.environ.get("CARTESIA_API_KEY")
    if not key:
        raise SystemExit("set CARTESIA_API_KEY in your shell first")
    headers = {"X-API-Key": key, "Cartesia-Version": API_VERSION}
    out = Path(args.out)
    async with aiohttp.ClientSession() as session:
        voice = args.voice or await pick_turkish_voice(session, headers)
        (out / "voice.txt").parent.mkdir(parents=True, exist_ok=True)
        (out / "voice.txt").write_text(f"{MODEL} {voice} {API_VERSION}\n", encoding="utf-8")
        async with session.ws_connect(f"{API.replace('http', 'ws', 1)}/tts/websocket",
                                      headers=headers) as ws:
            for mode, normalized in MODES.items():
                d = out / mode
                d.mkdir(parents=True, exist_ok=True)
                for s in load_sentences():
                    if (d / f"{s['id']}.json").exists():
                        continue
                    pcm, ts = await synth_one(ws, s["text"], voice, normalized)
                    write_wav(d / f"{s['id']}.wav", pcm)
                    (d / f"{s['id']}.json").write_text(
                        json.dumps({"text": s["text"], **ts}, ensure_ascii=False, indent=1),
                        encoding="utf-8")
                    print(mode, s["id"], len(ts["words"]), "words", f"{len(pcm) / 2 / SAMPLE_RATE:.2f}s")


# ---------------------------------------------------------------- align

TR_MAP = str.maketrans({"ç": "c", "ğ": "g", "ı": "i", "ö": "o", "ş": "s", "ü": "u",
                        "â": "a", "î": "i", "û": "u"})


def romanize(word: str) -> str:
    """Turkish word -> the a-z alphabet MMS_FA knows. Empty if nothing alignable is left."""
    if any(c.isdigit() for c in word):
        return ""  # digits are spoken as several words; the written form cannot be aligned
    w = word.replace("İ", "i").replace("I", "ı").lower().translate(TR_MAP)
    return "".join(c for c in w if "a" <= c <= "z")


def cmd_align(args) -> None:
    import numpy as np
    import torch
    import torchaudio

    bundle = torchaudio.pipelines.MMS_FA
    model = bundle.get_model(with_star=False).eval()
    tokenizer, aligner = bundle.get_tokenizer(), bundle.get_aligner()
    out = Path(args.out)
    for mode in MODES:
        for j in sorted((out / mode).glob("s*.json")):
            if j.name.endswith(".ref.json"):
                continue
            ts = json.loads(j.read_text(encoding="utf-8"))
            with wave.open(str(j.with_suffix(".wav")), "rb") as w:
                sr = w.getframerate()
                pcm = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)
            wav = torch.from_numpy(pcm.astype(np.float32) / 32768.0).unsqueeze(0)
            wav = torchaudio.functional.resample(wav, sr, bundle.sample_rate)
            keep = [(i, romanize(w)) for i, w in enumerate(ts["words"])]
            keep = [(i, r) for i, r in keep if r]
            ref = {"skipped": [w for w in ts["words"] if not romanize(w)], "words": {}}
            if keep:
                with torch.inference_mode():
                    emission, _ = model(wav)
                spans = aligner(emission[0], tokenizer([r for _, r in keep]))
                ratio = wav.size(1) / emission.size(1) / bundle.sample_rate
                for (i, _), sp in zip(keep, spans):
                    ref["words"][i] = [sp[0].start * ratio, sp[-1].end * ratio]
            j.with_suffix(".ref.json").write_text(json.dumps(ref, ensure_ascii=False), encoding="utf-8")
            print(mode, j.stem, f"{len(keep)}/{len(ts['words'])} words aligned")


# ---------------------------------------------------------------- report


def livekit_alignment(text: str, words: list[str]) -> int:
    """Copy of the matching loop in livekit-plugins-cartesia tts.py (_recv_task) for one
    sentence sent as one token. Returns how many returned words matched before the plugin
    gives up (skip_aligning=True)."""
    sent_tokens = collections.deque([text + " ", " "])
    for n, word in enumerate(words):
        if not sent_tokens:
            return n
        sent = sent_tokens.popleft()
        idx = sent.find(word)
        if idx == -1:
            return n
        sent = sent[idx + len(word):]
        if sent.strip():
            sent_tokens.appendleft(sent)
        elif sent and sent_tokens:
            sent_tokens[0] = sent + sent_tokens[0]
    return len(words)


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (math.nan, math.nan)
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return ((c - h) / d, (c + h) / d)


def pct(xs: list[float], q: float) -> float:
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(q * len(xs)))] if xs else math.nan


def cmd_report(args) -> None:
    out = Path(args.out)
    tags = {s["id"]: s["tag"] for s in load_sentences()}
    rows, lk, lines = [], {}, []
    for mode in MODES:
        lk[mode] = []
        for j in sorted((out / mode).glob("s*.json")):
            if j.name.endswith(".ref.json"):
                continue
            ts = json.loads(j.read_text(encoding="utf-8"))
            ref = json.loads(j.with_suffix(".ref.json").read_text(encoding="utf-8"))
            matched = livekit_alignment(ts["text"], ts["words"])
            lk[mode].append((j.stem, matched, len(ts["words"]), ts["words"]))
            for i, (a, b) in ref["words"].items():
                i = int(i)
                rows.append({"mode": mode, "id": j.stem, "i": i, "tag": tags[j.stem], "word": ts["words"][i],
                             "start_err": ts["start"][i] - a, "end_err": ts["end"][i] - b})
    (out / "words.json").write_text(json.dumps(rows, ensure_ascii=False, indent=0), encoding="utf-8")

    lines += ["# Cartesia Turkish word timestamps vs MMS_FA forced alignment", "",
              f"Model and voice: {(out / 'voice.txt').read_text(encoding='utf-8').strip()}", "",
              "## Timing (Cartesia minus aligner, ms)", "",
              "| mode | edge | words | median abs | p90 abs | mean signed | within 50 ms | within 100 ms |",
              "|---|---|---|---|---|---|---|---|"]
    for mode in MODES:
        for edge in ("start_err", "end_err"):
            e = [r[edge] * 1000 for r in rows if r["mode"] == mode]
            if not e:
                continue
            a = [abs(x) for x in e]
            cells = []
            for lim in (50, 100):
                k = sum(x <= lim for x in a)
                lo, hi = wilson(k, len(a))
                cells.append(f"{k} of {len(a)} ({lo:.0%}–{hi:.0%})")
            lines.append(f"| {mode} | {edge[:-4]} | {len(e)} | {statistics.median(a):.0f} | "
                         f"{pct(a, 0.9):.0f} | {statistics.fmean(e):+.0f} | {cells[0]} | {cells[1]} |")
    lines += ["", "## Start error by sentence tag (median abs ms, default mode)", "",
              "| tag | words | median abs | p90 abs |", "|---|---|---|---|"]
    for tag in dict.fromkeys(tags.values()):
        a = [abs(r["start_err"]) * 1000 for r in rows if r["mode"] == "default" and r["tag"] == tag]
        if a:
            lines.append(f"| {tag} | {len(a)} | {statistics.median(a):.0f} | {pct(a, 0.9):.0f} |")
    lines += ["", "## LiveKit plugin alignment (sentences where every returned word was matched)", ""]
    for mode in MODES:
        ok = [x for x in lk[mode] if x[1] == x[2]]
        lines.append(f"- {mode}: {len(ok)} of {len(lk[mode])} sentences")
        for sid, m, n, words in lk[mode]:
            if m != n:
                lines.append(f"  - {sid} breaks at word {m + 1} of {n}: `{words[m]}` "
                             f"(returned: {' | '.join(words)})")
    lines += ["", "## Largest start errors (default mode)", "",
              "| id | word | start err ms | end err ms |", "|---|---|---|---|"]
    worst = sorted((r for r in rows if r["mode"] == "default"), key=lambda r: -abs(r["start_err"]))
    for r in worst[:10]:
        lines.append(f"| {r['id']} | {r['word']} | {r['start_err'] * 1000:+.0f} | {r['end_err'] * 1000:+.0f} |")
    (out / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


# ---------------------------------------------------------------- clips


def cmd_clips(args) -> None:
    """Blind boundary check by ear. For each picked word (never the first or last of its sentence):
      <n>-start-A/B.wav  play from the word's start (by one source) for CONTEXT seconds
      <n>-end-A/B.wav    play the CONTEXT seconds that end at the word's end (by one source)
    The listener says which clip starts (or ends) exactly at the word boundary, with no piece of
    the neighbouring word and nothing of the word itself cut off."""
    context = 0.8
    out = Path(args.out)
    rng = random.Random(args.seed)
    rows = json.loads((out / "words.json").read_text(encoding="utf-8"))
    lens = {}
    for r in rows:
        lens[r["id"]] = len(json.loads((out / "default" / f"{r['id']}.json").read_text(encoding="utf-8"))["words"])
    rows = [r for r in rows if r["mode"] == "default" and 0 < r["i"] < lens[r["id"]] - 1]
    pick = rng.sample(rows, min(args.n, len(rows)))
    cdir = out / "edges"
    cdir.mkdir(exist_ok=True)
    sheet = [["clip", "sentence", "word", "check", "which is exact (A/B/both/neither)"]]
    key = [["clip", "A", "B"]]
    for n, r in enumerate(pick, 1):
        ts = json.loads((out / "default" / f"{r['id']}.json").read_text(encoding="utf-8"))
        ref = json.loads((out / "default" / f"{r['id']}.ref.json").read_text(encoding="utf-8"))
        i = r["i"]
        cuts = {"cartesia": (ts["start"][i], ts["end"][i]), "aligner": tuple(ref["words"][str(i)])}
        with wave.open(str(out / "default" / f"{r['id']}.wav"), "rb") as w:
            sr, pcm = w.getframerate(), w.readframes(w.getnframes())
        for edge in ("start", "end"):
            order = ["cartesia", "aligner"]
            rng.shuffle(order)  # blind: the listener does not know which cut is which
            for label, src in zip("AB", order):
                a, b = cuts[src]
                lo, hi = (a, a + context) if edge == "start" else (max(0.0, b - context), b)
                write_wav(cdir / f"{n:02d}-{edge}-{label}.wav", pcm[int(lo * sr) * 2:int(hi * sr) * 2], sr)
            what = "starts exactly at" if edge == "start" else "ends exactly after"
            sheet.append([f"{n:02d}-{edge}", ts["text"], r["word"], f"clip {what} '{r['word']}'", ""])
            key.append([f"{n:02d}-{edge}", *order])
    for name, data in (("listen.csv", sheet), ("listen_key.csv", key)):
        with open(cdir / name, "w", encoding="utf-8-sig", newline="") as f:
            csv.writer(f).writerows(data)
    print(f"wrote {len(pick)} words x 2 edges to {cdir}; fill listen.csv without opening listen_key.csv")


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--out", default=str(HERE / "out"))
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("synth")
    s.add_argument("--voice", help="Cartesia voice id; default: first Turkish voice")
    sub.add_parser("align")
    sub.add_parser("report")
    c = sub.add_parser("clips")
    c.add_argument("--n", type=int, default=10)
    c.add_argument("--seed", type=int, default=7)
    args = p.parse_args()
    if args.cmd == "synth":
        asyncio.run(cmd_synth(args))
    else:
        {"align": cmd_align, "report": cmd_report, "clips": cmd_clips}[args.cmd](args)


if __name__ == "__main__":
    main()
