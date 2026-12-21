# Cartesia sonic-3: Turkish word timestamps and prices

Measured 2026-12-08 with sonic-3, voice `fa7bfcdc-603c-4bf1-a600-a371400d2f8c`, `Cartesia-Version: 2025-04-16`.
Write-up: https://dorukdumlu.com/blog/cartesia-turkish-prices/

## Word timestamps

`sentences.tsv` has 40 Turkish sentences chosen to be hard (long suffixed words, apostrophes on names, dotted
and dotless i, numbers, abbreviations, questions). `measure.py` synthesizes each over the Cartesia websocket in
default and `use_normalized_timestamps` mode, aligns the audio with torchaudio's MMS_FA forced aligner using
Cartesia's returned words as the transcript, and reports the difference. `second_ref.py` adds Whisper
large-v3-turbo word timestamps (faster-whisper) as a second reference from another model family.

| pair, 174 words | start: median | start: p90 | end: median | end: p90 |
|---|---|---|---|---|
| Cartesia vs MMS | 24 ms | 65 ms | 36 ms | 97 ms |
| Cartesia vs Whisper | 50 ms | 221 ms | 53 ms | 142 ms |
| MMS vs Whisper | 75 ms | 232 ms | 25 ms | 87 ms |

At word starts Cartesia is closer to each reference than they are to each other (most of their 75 ms gap is
Whisper starting 80 to 110 ms early). At word ends it is 10 to 30 ms outside their 25 ms gap. Full tables:
`out/report.md`, `out/second_ref.md`; per word: `out/words.json`.

`measure.py report` also runs the LiveKit plugin's word matching (`sent.find(word)`, copied from
livekit-plugins-cartesia 1.9.1). Default mode: 40 of 40 sentences matched to the end. Normalized mode: 31 of
40; all 9 breaks are at a number or an abbreviation. `lk_repro.py` runs the real plugin and shows the effect
on the agent transcript (a lost space before the first unmatched word); livekit/agents#9088 is the fix.

## Prices

`money.py` synthesizes the 12 lines in `money.tsv` twice each in default mode. `money_listen.csv` is what I
heard. Two-decimal prices written with a comma were read the way a Turkish speaker reads a price in 1 of 12
syntheses; "249 lira 90 kuruş", the amount in words, 3,5 kilo and %3,5 in 10 of 10.

## Run

```bash
pip install torch torchaudio numpy aiohttp faster-whisper
export CARTESIA_API_KEY=...
python measure.py synth --voice fa7bfcdc-603c-4bf1-a600-a371400d2f8c
python measure.py align
python measure.py report
python second_ref.py
python money.py
```

The audio is not in the repository; `synth` and `money.py` write it next to the JSON files.
