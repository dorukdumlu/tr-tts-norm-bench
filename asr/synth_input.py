#!/usr/bin/env python3
"""Synthesize what an agent would actually send to the TTS: the written line, or a normalizer's output.

synth_google.py gives the TTS the accepted reading already spelled out, so it measures the ASR. This one gives it
the line as written (--source raw) or a normalizer's output (--source <results jsonl>), so the TTS's own handling
of digits, dates and amounts is what gets measured. --source spoken gives the first accepted reading (the ceiling).

  python asr/synth_input.py --voice tr-TR-Chirp3-HD-Kore --source raw --out audio/raw/google-chirp3-hd-kore
  python asr/synth_input.py --voice tr-TR-Chirp3-HD-Kore --source results/trnorm-js.jsonl --out audio/trnorm-js/...

A results jsonl has one {"id", "output"} (or "out") per line. Credentials: Application Default Credentials.
"""
import argparse
import io
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from manifest import claim  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(os.path.dirname(HERE), "data", "tr_customer_lines.jsonl")
PHONE_SR = 8000


def inputs(source):
    with open(DATA, encoding="utf-8") as f:
        items = [json.loads(line) for line in f if line.strip()]
    if source == "raw":
        return {it["id"]: it["text"] for it in items}
    if source == "spoken":  # the first accepted reading: the ceiling, as in synth_google.py
        return {it["id"]: it["spoken"][0] for it in items}
    with open(source, encoding="utf-8") as f:
        rows = [json.loads(line) for line in f if line.strip()]
    out = {r["id"]: r.get("output", r.get("out")) for r in rows}
    missing = [it["id"] for it in items if it["id"] not in out]
    if missing:
        raise SystemExit(f"{source}: no output for {missing}")
    return {it["id"]: out[it["id"]] for it in items}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--voice", required=True)
    ap.add_argument("--source", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    import librosa
    import soundfile as sf
    from google.cloud import texttospeech as tts

    client = tts.TextToSpeechClient()
    voice = tts.VoiceSelectionParams(language_code="tr-TR", name=args.voice)
    config = tts.AudioConfig(audio_encoding=tts.AudioEncoding.LINEAR16, sample_rate_hertz=24000)
    texts = inputs(args.source)
    claim(args.out, {"engine": "google", "voice": args.voice}, texts)
    with open(os.path.join(args.out, "inputs.json"), "w", encoding="utf-8") as f:
        json.dump(texts, f, ensure_ascii=False, indent=1)
    for key, text in texts.items():
        path = os.path.join(args.out, key + ".wav")
        if os.path.exists(path):
            continue
        resp = client.synthesize_speech(input=tts.SynthesisInput(text=text), voice=voice, audio_config=config)
        wav, sr = sf.read(io.BytesIO(resp.audio_content), dtype="float32")
        sf.write(path, librosa.resample(wav, orig_sr=sr, target_sr=PHONE_SR), PHONE_SR)
    print(args.voice, len(texts), "lines ->", args.out)


if __name__ == "__main__":
    main()
