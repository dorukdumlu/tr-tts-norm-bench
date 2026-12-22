#!/usr/bin/env python3
"""The two ways around the sentence-final-period ordinal that Google support suggested (issuetracker 599361209):
Gemini-TTS with plain text, and SSML <say-as interpret-as="cardinal"> on Standard/WaveNet.

Same 20 sentences as probe_period.py, plus four lines from probe_google.py (a time, a currency sign and two real
ordinals, which must stay ordinals). Gemini-TTS is generative, so each of its lines is synthesized --runs times.
Writes 8 kHz WAVs; transcribe each folder with asr/transcribe.py, then score with --score.

  python asr/probe_period_alt.py --engine gemini --runs 3 --out audio/period_alt/gemini-2.5-flash-tts-kore
  python asr/probe_period_alt.py --engine ssml --voice tr-TR-Wavenet-E --out audio/period_alt/ssml-wavenet-e
  python asr/probe_period_alt.py --score results/tts_input/period_alt/*.json
"""
import argparse
import io
import json
import os
import re
import sys
from xml.sax.saxutils import escape

sys.path.insert(0, os.path.dirname(__file__))
from probe_period import ORDINAL, SENTENCES  # noqa: E402

EXTRA = {
    "time-dot": "Sizi saat 14.45'te arayacağız.",
    "lira-sign": "Hesabınıza ₺250 iade yapıldı.",
    "ord-03": "Taksit sayısı 3.",            # ambiguous on purpose: a count, read as "üç" by a person
    "ord-real": "Bu sizin 3. taksitiniz.",   # a real ordinal: "üçüncü" is right
}
NUM = re.compile(r"(\d+)$")


def texts(engine):
    out = {}
    for i, s in enumerate(SENTENCES, 1):
        if engine == "ssml":
            head, n = NUM.split(s)[0], NUM.search(s).group(1)
            out[f"dot-{i:02d}"] = f'<speak>{escape(head)}<say-as interpret-as="cardinal">{n}</say-as>.</speak>'
        else:
            out[f"dot-{i:02d}"] = s + "."
            out[f"nodot-{i:02d}"] = s
    for k, t in EXTRA.items():
        out[k] = f"<speak>{escape(t)}</speak>" if engine == "ssml" else t
    return out


def synth(a):
    import librosa
    import soundfile as sf
    from google.cloud import texttospeech as tts

    client = tts.TextToSpeechClient()
    cfg = tts.AudioConfig(audio_encoding=tts.AudioEncoding.LINEAR16, sample_rate_hertz=24000)
    if a.engine == "gemini":
        sel = tts.VoiceSelectionParams(language_code="tr-TR", name=a.voice or "Kore", model_name=a.model)
    else:
        sel = tts.VoiceSelectionParams(language_code="tr-TR", name=a.voice)
    os.makedirs(a.out, exist_ok=True)
    inputs = texts(a.engine)
    with open(os.path.join(a.out, "inputs.json"), "w", encoding="utf-8") as f:
        json.dump(inputs, f, ensure_ascii=False, indent=1)
    runs = a.runs if a.engine == "gemini" else 1
    for k, t in inputs.items():
        for r in range(runs):
            p = os.path.join(a.out, f"{k}~{r}.wav" if runs > 1 else f"{k}.wav")
            if os.path.exists(p):
                continue
            inp = tts.SynthesisInput(ssml=t) if a.engine == "ssml" else tts.SynthesisInput(text=t)
            resp = client.synthesize_speech(input=inp, voice=sel, audio_config=cfg)
            w, sr = sf.read(io.BytesIO(resp.audio_content), dtype="float32")
            sf.write(p, librosa.resample(w, orig_sr=sr, target_sr=8000), 8000)
    print("done", a.out)


def score(paths):
    for p in paths:
        heard = json.load(open(p, encoding="utf-8"))
        name = os.path.basename(p)
        for kind in ("dot", "nodot"):
            keys = sorted(k for k in heard if k.startswith(kind + "-"))
            if not keys:
                continue
            ords = [k for k in keys if ORDINAL.search(heard[k])]
            print(f"{name}  {kind:5}  ordinal {len(ords)}/{len(keys)}  {' '.join(ords)}")
        # consistency across runs: sentences whose runs disagree on ordinal vs not
        base = {}
        for k in heard:
            if "~" in k:
                base.setdefault(k.split("~")[0], []).append(bool(ORDINAL.search(heard[k])))
        mixed = sorted(b for b, v in base.items() if len(set(v)) > 1)
        if base:
            print(f"{name}  runs disagree on ordinal: {len(mixed)}/{len(base)}  {' '.join(mixed)}")
        for k in sorted(heard):
            if not k.startswith(("dot-", "nodot-")):
                print(f"{name}  {k:12} {heard[k]}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--engine", choices=["gemini", "ssml"])
    ap.add_argument("--voice")
    ap.add_argument("--model", default="gemini-2.5-flash-tts")
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--out")
    ap.add_argument("--score", nargs="*")
    a = ap.parse_args()
    score(a.score) if a.score else synth(a)
