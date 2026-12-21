"""Minimal pairs: does Google read a number before a sentence-final period as an ordinal? 2 voices."""
import io, json, os, sys
import librosa, soundfile as sf
from google.cloud import texttospeech as tts

OUT = sys.argv[1]  # e.g. audio/probe; transcribe each voice folder with asr/transcribe.py
PAIRS = {
    "p01": "Kartınızın son dört hanesi 4821.",
    "p02": "Kartınızın son dört hanesi 4821",
    "p03": "Kartınızın son dört hanesi 4821, doğru mu?",
    "p04": "Çağrı merkezimiz 444 0 333.",
    "p05": "Çağrı merkezimiz 444 0 333",
    "p06": "Tutar 250 lira.",
    "p07": "Tutar 250 lira",
    "p08": "Kalan borcunuz 1250.",
    "p09": "Kalan borcunuz 1250",
    "p10": "Sizi saat 14.45'te arayacağız.",
    "p11": "Sizi saat 14:45'te arayacağız.",
    "p12": "Hesabınıza ₺250 iade yapıldı.",
    "p13": "Hesabınıza 250 TL iade yapıldı.",
    "p14": "Hesabınıza 250 ₺ iade yapıldı.",
    "p15": "Başvuru numaranız 20261114.",
    "p16": "Taksit sayısı 3.",
    "p17": "Bu sizin 3. taksitiniz.",
}
client = tts.TextToSpeechClient()
cfg = tts.AudioConfig(audio_encoding=tts.AudioEncoding.LINEAR16, sample_rate_hertz=24000)
for name in ["tr-TR-Standard-A", "tr-TR-Chirp3-HD-Kore"]:
    d = os.path.join(OUT, name.lower())
    os.makedirs(d, exist_ok=True)
    json.dump(PAIRS, open(os.path.join(d, "inputs.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    for k, t in PAIRS.items():
        p = os.path.join(d, k + ".wav")
        if os.path.exists(p):
            continue
        r = client.synthesize_speech(input=tts.SynthesisInput(text=t),
                                     voice=tts.VoiceSelectionParams(language_code="tr-TR", name=name), audio_config=cfg)
        w, sr = sf.read(io.BytesIO(r.audio_content), dtype="float32")
        sf.write(p, librosa.resample(w, orig_sr=sr, target_sr=8000), 8000)
print("done")
