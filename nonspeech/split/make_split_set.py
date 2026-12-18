#!/usr/bin/env python3
"""Render sentences.json as phone-band clips with a hesitation of a set length at each '|'.

  python nonspeech/split/make_split_set.py --out <dir> [--pauses 300,700] [--voices tr-TR-Chirp3-HD-Achernar,...]

Each sentence is synthesized once per voice and pause with Google Cloud TTS, '|' becoming an SSML <break>. The clip gets
0.5 s of quiet line before and after, is cut to the 8 kHz mu-law phone band as make_set.py does, and has a quiet line
(about -60 dBFS, band-limited) under the whole clip, so the pauses are not digital silence. Writes <id>.wav and
_meta.json ({id: {sentence, voice, pause_ms, text}}). Needs application default credentials.
"""
import argparse
import json
import os
import re
import sys
from xml.sax.saxutils import escape

import numpy as np
import soundfile as sf

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from make_set import phone  # noqa: E402
from run_stream import line_noise, SR  # noqa: E402

TTS_SR = 24000


def ssml(text, pause_ms):
    parts = [escape(p.strip()) for p in text.split("|")]
    return "<speak>" + f' <break time="{pause_ms}ms"/> '.join(parts) + "</speak>"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--pauses", default="300,700", help="pause lengths in ms, comma-separated")
    ap.add_argument("--voices", required=True, help="comma-separated tr-TR voice names")
    args = ap.parse_args()
    from google.cloud import texttospeech as tts
    client = tts.TextToSpeechClient()
    cfg = tts.AudioConfig(audio_encoding=tts.AudioEncoding.LINEAR16, sample_rate_hertz=TTS_SR)
    sents = {k: v for k, v in json.load(open(os.path.join(HERE, "sentences.json"), encoding="utf-8")).items()
             if not k.startswith("_")}
    os.makedirs(args.out, exist_ok=True)
    meta_path = os.path.join(args.out, "_meta.json")
    meta = json.load(open(meta_path, encoding="utf-8")) if os.path.exists(meta_path) else {}
    for vname in args.voices.split(","):
        short = re.sub(r"^tr-TR-", "", vname).lower()
        voice = tts.VoiceSelectionParams(language_code="tr-TR", name=vname)
        for pause in map(int, args.pauses.split(",")):
            for sid, text in sents.items():
                cid = f"{sid}-p{pause}-{short}"
                if cid in meta:
                    continue
                r = client.synthesize_speech(input=tts.SynthesisInput(ssml=ssml(text, pause)), voice=voice,
                                             audio_config=cfg)
                y = np.frombuffer(r.audio_content[44:], dtype=np.int16).astype(np.float32) / 32768
                lead = np.zeros(int(0.5 * TTS_SR), np.float32)
                x = phone(np.concatenate([lead, y, lead]), TTS_SR)
                x = np.clip(x + line_noise(len(x), seed=sum(map(ord, cid))), -1, 1).astype(np.float32)
                sf.write(os.path.join(args.out, cid + ".wav"), x, SR, subtype="PCM_16")
                meta[cid] = {"sentence": sid, "voice": vname, "pause_ms": pause, "text": text.replace(" |", "")}
                print(cid, flush=True)
    json.dump(meta, open(meta_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(len(meta), "clips")


if __name__ == "__main__":
    main()
