#!/usr/bin/env python3
"""How often does Google read a number before a sentence-final period as an ordinal?

20 sentences an agent might say, each ending in a number and a period, and the same 20 without the period.
Writes 8 kHz WAVs per voice; transcribe them with asr/transcribe.py, then score with --score.

  python asr/probe_period.py --voice tr-TR-Standard-A --out audio/period/google-standard-a
  python asr/probe_period.py --score results/tts_input/period/*.json
"""
import argparse
import io
import json
import os
import re
import sys

SENTENCES = [
    "Kalan borcunuz 1250", "Bu ayki ekstre tutarınız 3480", "Kart limitiniz 15000",
    "Asgari ödeme tutarı 742", "İade edilen tutar 99", "Hesabınızdaki bakiye 26310",
    "Gecikme faizi tutarı 58", "Toplam taksit sayısı 12", "Kalan taksit sayısı 7",
    "Poliçe primi 4200", "Hasar dosyanızdaki ödeme 18750", "Puan bakiyeniz 640",
    "Bekleyen işlem sayısı 3", "Müşteri numaranızın son dört hanesi 4821", "Şube kodunuz 312",
    "Doğrulama kodunuz 5826", "Sıradaki müşteri sayısı 4", "Bu ay yapılan ödeme 2100",
    "Faiz tutarı 365", "Kartınızla yapılan harcama 1999",
]
ORDINAL = re.compile(r"(?:ıncı|inci|uncu|üncü|nci|ncı|ncu|ncü)\b", re.I)


def synth(voice, out):
    import librosa
    import soundfile as sf
    from google.cloud import texttospeech as tts

    client = tts.TextToSpeechClient()
    cfg = tts.AudioConfig(audio_encoding=tts.AudioEncoding.LINEAR16, sample_rate_hertz=24000)
    sel = tts.VoiceSelectionParams(language_code="tr-TR", name=voice)
    os.makedirs(out, exist_ok=True)
    texts = {}
    for i, s in enumerate(SENTENCES, 1):
        texts[f"dot-{i:02d}"] = s + "."
        texts[f"nodot-{i:02d}"] = s
    with open(os.path.join(out, "inputs.json"), "w", encoding="utf-8") as f:
        json.dump(texts, f, ensure_ascii=False, indent=1)
    for k, t in texts.items():
        p = os.path.join(out, k + ".wav")
        if not os.path.exists(p):
            r = client.synthesize_speech(input=tts.SynthesisInput(text=t), voice=sel, audio_config=cfg)
            w, sr = sf.read(io.BytesIO(r.audio_content), dtype="float32")
            sf.write(p, librosa.resample(w, orig_sr=sr, target_sr=8000), 8000)


def score(paths):
    for p in paths:
        heard = json.load(open(p, encoding="utf-8"))
        for kind in ("dot", "nodot"):
            keys = [k for k in heard if k.startswith(kind + "-")]
            ords = [k for k in keys if ORDINAL.search(heard[k])]
            print(f"{os.path.basename(p)}  {kind:5}  ordinal {len(ords)}/{len(keys)}  {' '.join(ords)}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--voice")
    ap.add_argument("--out")
    ap.add_argument("--score", nargs="*")
    a = ap.parse_args()
    score(a.score) if a.score else synth(a.voice, a.out)
