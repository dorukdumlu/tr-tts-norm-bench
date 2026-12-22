# tr-tts-norm-bench

I was fixing number reading in [FreyaTTS](https://github.com/freyavoiceai/FreyaTTS), a Turkish TTS model. Its
built-in normalizer turned `Toplam borcunuz 2450.75 TL` into "iki yüz kırk beş bin yetmiş beş TL" and a birth
date `14.03.1988` into "on dört milyon otuz bir bin…". For a bank's voice agent that is not a pronunciation
problem: the customer hears the wrong debt.

I wrote 67 lines a bank or insurer would actually say, with the readings an agent would give, to test my fix
([FreyaTTS#7](https://github.com/freyavoiceai/FreyaTTS/pull/7)). Then I wanted to know whether I should have
used an existing library instead. This repo runs the same lines through the open-source Turkish normalizers I
could find.

## Results

A line counts as right when its number, month and unit words match an accepted reading and no digit is left in
the output. Case, punctuation and suffix apostrophes are ignored.

| normalizer | version | right | date | zeros | phone | ids | time | decimal | money | ordinal | symbols | control |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| [trnorm-js](https://github.com/ozguradmin/trnorm-js) | 0.1.3 | **65/67** | 8/8 | 6/6 | 6/6 | 3/5 | 8/8 | 7/7 | 8/8 | 5/5 | 6/6 | 8/8 |
| [turkce-normalize](https://github.com/seslen-tr/turkce-normalize) | 0.1.11 | 61/67 | 8/8 | 6/6 | 6/6 | 1/5 | 8/8 | 5/7 | 8/8 | 5/5 | 6/6 | 8/8 |
| [normalizer-tr](https://github.com/erdemtuna/normalizer-tr) `fallback` | 0.8.2 | 59/67 | 8/8 | 6/6 | 6/6 | 2/5 | 8/8 | 7/7 | 7/8 | 1/5 | 6/6 | 8/8 |
| [turkificate](https://github.com/eaysu/turkificate) | 0.2.0 | 46/67 | 8/8 | 0/6 | 1/6 | 0/5 | 6/8 | 5/7 | 7/8 | 5/5 | 6/6 | 8/8 |
| [normalizer-tr](https://github.com/erdemtuna/normalizer-tr) default | 0.8.2 | 38/67 | 4/8 | 0/6 | 5/6 | 0/5 | 6/8 | 5/7 | 7/8 | 1/5 | 5/6 | 5/8 |
| [trnorm](https://github.com/ysdede/trnorm) | 0.1.0 | 27/67 | 0/8 | 0/6 | 1/6 | 0/5 | 6/8 | 3/7 | 4/8 | 5/5 | 3/6 | 5/8 |
| FreyaTTS built-in | 146d36c | 27/67 | 0/8 | 0/6 | 3/6 | 3/5 | 6/8 | 0/7 | 1/8 | 1/5 | 5/6 | 8/8 |

So yes: trnorm-js would have done almost all of it. Two caveats on the others. normalizer-tr by default leaves
anything ambiguous as written and reports it to the caller, on purpose; the `fallback` row is the library
guessing. trnorm was built to normalize ASR transcripts for WER, not TTS input.

Since this was first published, turkce-normalize (0.1.8 to 0.1.11) and normalizer-tr (0.8.2) fixed several of the
failures below; the table above is re-run on those versions.

Some of what goes wrong (every output is in `results/`):

| written | read as | by |
|---|---|---|
| `Kargo takip numaranız 7340 1129 58.` | yedi bin üç yüz **kırk bin** yüz yirmi dokuz… | all |
| `Toplam borcunuz 2450.75 TL.` | **iki yüz kırk beş bin** yetmiş beş lira | FreyaTTS; turkce-normalize until 0.1.7 |
| `Poliçe numaranız 2024-118734.` | iki bin yirmi dört **ila** yüz on sekiz bin… | trnorm-js |
| `Doğrulama kodunuz 0718.` | sıfır **yedi yüz on sekiz** | turkce-normalize until 0.1.10 |
| `Faiz oranı %3.5` | yüzde **üç.beş** | turkce-normalize |
| `Kartınızın son dört hanesi 0042.` | sıfır sıfır dört iki **nokta** | normalizer-tr `fallback` until 0.8.1 |
| `Kredinizin 3. taksiti` | **üç.** taksiti | normalizer-tr `fallback`, FreyaTTS |
| `Bizi 0850 222 23 35 numarasından` | **sekiz yüz elli**… | turkificate, FreyaTTS |
| `Sizi saat 14.45'te arayacağız.` | saat **on dört.45**'te | turkificate |

## Does the TTS need a normalizer at all?

The table above checks text. An agent sends its text to a TTS, and commercial TTS engines do their own text
normalization, so I checked what they say when given the line as written, and when given a normalizer's output.
Each line was synthesized, band-limited to 8 kHz, and transcribed by balbal-v2 and Whisper large-v3-turbo; a line
counts when either ASR hears its numbers right (same check as below). The "spoken" column is the accepted reading
already spelled out: every voice gets 67/67 there, so a miss in the other columns is what the TTS said, not the ASR.

| TTS | spoken | as written | as written, `apply_text_normalization: "on"` | turkce-normalize 0.1.15 | normalizer-tr 0.11.1 `fallback` | trnorm-js 0.1.3 |
|---|---|---|---|---|---|---|
| Google `Chirp3-HD-Charon` | 67 | 52 (57) | - | 65 | 65 | 65 |
| Google `Chirp3-HD-Kore` | 67 | 51 (56) | - | 65 | 66 | 65 |
| Google `Standard-A` | 67 | 58 | - | 67 | 66 | 65 |
| Google `Wavenet-E` | 67 | 58 | - | 67 | 66 | 65 |
| Piper `tr_TR-dfki-medium` | 67 | 42 | - | 67 | 65 | 65 |
| Cartesia `sonic-3`, voice Kerem | 67 | 47 (49) | - | 67 | - | - |
| ElevenLabs `eleven_flash_v2_5`, voice Daniel | 67 | **23** (25) | **63** | - | - | - |
| ElevenLabs `eleven_flash_v2_5`, voice Matilda | - | 21 (23) | - | - | - | - |
| ElevenLabs `eleven_multilingual_v2`, Daniel | - | 24 (27) | - | - | - | - |
| ElevenLabs `eleven_v3`, Daniel | - | 33 (34) | - | - | - | - |

In brackets: also counting a decimal read without "virgül" ("otuz dört yetmiş beş" for `34,75`), a common way to
say prices that the accepted readings do not list. Two Google misses per voice are the scorer's, not the TTS's:
Google reads the IBAN and `2024-118734` in pairs of digits ("yirmi yirmi dört on bir seksen yedi otuz dört"),
which is right but not among the accepted readings. ElevenLabs with `"on"` reads the IBAN grouped as thousands,
also with the right digits. `language_code="tr"` was sent to `eleven_flash_v2_5` only (`eleven_multilingual_v2`
does not accept it; it was not sent to `eleven_v3`).

- **ElevenLabs with default settings reads 23 of 67 right.** Numbers are skipped or come out as other
  sounds: `0718` is heard as "SYNX", `1.000 TL` as "bir dibin değil", `14.03.1988` as "on dört bin yüz sekiz".
  A second voice (Matilda) gets 21. The same voice reads the spelled-out lines 67/67. The default
  `apply_text_normalization` is `auto`; with `"on"`, `eleven_flash_v2_5` goes from 23 to 63. Of the four lines
  left, three are times read with their zeros spoken ("sıfır dokuz sıfır sıfır") and one is the IBAN above.
- **Google reads a number before a sentence-final period as an ordinal.** In Turkish `3.` is "üçüncü", and Google
  applies that at the end of a sentence too. Minimal pairs on `Standard-A` and `Chirp3-HD-Kore`, both the same
  (`asr/probe_google.py`, `results/tts_input/probe/`):

  | written | read as |
  |---|---|
  | `Kalan borcunuz 1250.` | bin iki yüz **ellinci** |
  | `Kalan borcunuz 1250` | bin iki yüz elli |
  | `Kartınızın son dört hanesi 4821.` | dört bin sekiz yüz yirmi **birinci** |
  | `Taksit sayısı 3.` | **üçüncü** |
  | `Sizi saat 14.45'te arayacağız.` | saat **on dördüncü** kırk beşte |
  | `Sizi saat 14:45'te arayacağız.` | saat on dört kırk beşte |
  | `Hesabınıza ₺250 iade yapıldı.` | iki yüz elli iade yapıldı (no currency) |

  The rate, on 20 sentences ending in an amount, a count or a code, each sent with and without the period to the
  four Google voices (`asr/probe_period.py`, `results/tts_input/period/`): with the period, balbal-v2 and Whisper
  large-v3-turbo each hear 77 of 80 readings as ordinals, and every one of the 80 is heard as an ordinal by at
  least one of them (74 by both). Without it, neither hears any (0 of 80). balbal-v2's 3 others are the same
  sentence (`3480.`), written as "seksen iki" where Whisper has "sekseninci"; Whisper's 3 are readings it wrote in
  digits ("4821."), which do not say what was heard.

  An LLM's reply ends a sentence with a period, often right after an amount. Google also drops `₺` before or after
  a number, and reads `20261114` as "yirmi milyon…".

  I reported this to Google. Support suggested Gemini-TTS, SSML, or a normalization step. I tried each on the same
  20 sentences, transcribed by Whisper large-v3-turbo (`asr/probe_period_alt.py`,
  `results/tts_input/period_alt/`; the inputs and prompts of each run are in `inputs/`). Without the period no run
  gave an ordinal (0 of 380 readings across both ASRs).

  | engine, input | ordinal |
  |---|---|
  | Chirp 3: HD Kore, `streaming_synthesize` (period in the same chunk or a separate one) | 19/20 |
  | gemini-2.5-flash-tts Kore, 3 runs / Charon / gemini-2.5-pro-tts Kore | 60/60 / 20/20 / 18/20 |
  | gemini-2.5-flash-tts Kore with a style prompt asking for cardinals: English, 3 runs / Turkish | 48/60 / 8/20 |
  | SSML `say-as cardinal` on Standard-A, WaveNet-E, Chirp 3: HD Kore | 0/60 |

  With a prompt, Gemini-TTS sometimes speaks the prompt after the sentence (5 of 60 English, 2 of 20 Turkish; the
  files run 12 to 16 s instead of about 3 s), and one Turkish-prompt reading of `Asgari ödeme tutarı 742` went on
  listing other amounts for 15 s. I listened to both of those, and to `Toplam taksit sayısı 12.` on WaveNet-E ("on ikinci"); the transcripts match what is said. The three English-prompt runs disagreed on 8 of 20 sentences. Anything after the
  number avoids the ordinal on WaveNet-E, streaming Chirp 3: HD and Gemini-TTS: a unit (`1250 TL.`), a suffix
  (`1250'dir.`), `!`, `…`, or a space before the period. Counts and codes have no unit to add, and
  `Toplam taksit sayısı 12.` and `Doğrulama kodunuz 5826.` stay ordinals on all three. Whisper writes some readings
  as digits ("1250."), which in Turkish spelling is itself an ordinal; the score counts those as unknown, not as
  right.
- **Cartesia** reads amounts digit by digit (`2450.75 TL` as "iki dört beş sıfır yedi beş"),
  says `15%` as "on beş yüzde", reads `14.45'te` as "bir dört dört beş", and skipped a digit of
  `0850 222 23 35`.
- **Piper** passes the text to espeak-ng, which reads all 6 dates written with dots as "on dört nokta sıfır üç
  nokta…" (the 2 with `/` and `-` are wrong too), drops all 4 ordinals written with a dot (`3. taksiti` as "üç
  taksiti") and reads `09:00` as "dokuz sıfır sıfır".
- **With a normalizer in front, every TTS run that way is at or near the normalizer's text score** (Google and
  Piper with all three, Cartesia with turkce-normalize; ElevenLabs was not run with one). The misses left are the
  normalizers' own (trnorm-js reads `2024-118734` with "ila" and `7340 1129 58` as thousands; normalizer-tr reads
  `2024-118734` as two numbers joined by "tire"), plus one TTS effect: given a long ungrouped run of single
  digits, both Chirp3 voices added a digit at least once (six "sıfır" in `0532 000 00 01` heard as seven).

What to do: put a normalizer in front of any of these, and on ElevenLabs set `apply_text_normalization` to `"on"`
in any case. Which normalizer matters less than having one: the three are within two lines of each other here,
on lines I wrote, and turkce-normalize includes fixes I contributed for failures on these lines.

What `"on"` costs on ElevenLabs Flash v2.5, in time to the first audio byte (`asr/latency_elevenlabs.py`, five lines
with numbers and five without, HTTP on a kept-alive connection and WebSocket with the connection already open):

| API | lines | `auto`, median ms | `"on"`, median ms | median extra, same line and round (95%) | pairs |
|---|---|---|---|---|---|
| HTTP `/stream` | numbers | 202 | 266 | +59 (47 to 76) | 50 |
| HTTP `/stream` | no numbers | 196 | 216 | +18 (10 to 26) | 50 |
| WebSocket `/stream-input` | numbers | 326 | 360 | +42 (5 to 61) | 40 |
| WebSocket `/stream-input` | no numbers | 284 | 305 | +22 (6 to 37) | 40 |

One voice, one machine, one evening (2026-12-22), one request at a time. The intervals are bootstrap, over those
pairs only. The totals depend on the network; the extra should depend on it less. Whether the audio was right was
not checked in this run.

Limits: one voice per provider except Google and ElevenLabs Flash, one run per line, 67 lines. ElevenLabs normalization `"on"` was
run on `eleven_flash_v2_5` only. The garbled ElevenLabs lines are what two ASRs wrote. To check the ASRs, I listened to 15 of the 44 Flash
default misses, drawn with `random.seed(20261221)` (ids and what I heard: `results/tts_input/listen_el_default.json`). None had the right number (0 of 15, 95% interval 0–20%): 3 said
a wrong number (`ctrl-02`, `dec-04`, `money-06`) and 12 were too garbled to make out one (`ctrl-07`, `ctrl-08`,
`date-04`, `date-05`, `id-03`, `money-02`, `phone-02` to `phone-06`, `zero-01`).
December 2026.

```bash
python asr/synth_input.py --voice tr-TR-Standard-A --source raw --out audio/raw/google-standard-a   # or a results/tts_input/*.jsonl
python asr/synth_api.py --engine elevenlabs:eleven_flash_v2_5:onwK4e9ZLuTAKqWW03F9 --source raw [--el-normalization on] --out audio/raw/el-flash-v2-5-daniel
python asr/synth_api.py --engine cartesia:sonic-3:c98c0a56-3371-4263-9aa5-abd5d5090c26 --source raw --out audio/raw/cartesia-sonic-3-kerem
python asr/synth_piper.py --model tr_TR-dfki-medium.onnx --source raw --out audio/raw/piper-dfki-medium
python asr/transcribe.py balbal --audio audio/raw/google-standard-a --out results/tts_input/asr/raw.google-standard-a__balbal-v2.json
python asr/transcribe.py whisper --model large-v3-turbo --audio audio/raw/google-standard-a --out results/tts_input/asr/raw.google-standard-a__whisper-large-v3-turbo.json
python asr/score_tts.py results/tts_input/asr
python asr/probe_period.py --voice tr-TR-Standard-A --out audio/period/google-standard-a
python asr/transcribe.py balbal --audio audio/period/google-standard-a --out results/tts_input/period/google-standard-a__balbal-v2.json
python asr/transcribe.py whisper --model large-v3-turbo --compute-type float32 --audio audio/period/google-standard-a --out results/tts_input/period/google-standard-a__whisper-large-v3-turbo.json
python asr/probe_period.py --score results/tts_input/period/*.json
python asr/latency_elevenlabs.py --api http --rounds 10 --out results/latency/elevenlabs-http.json   # and --api ws --rounds 8
python asr/latency_elevenlabs.py --score results/latency/*.json
python -m pytest tests   # the scoring rules
```

Each synth script writes a `manifest.json` (settings and inputs) next to the WAVs. It continues an interrupted
folder only when they match, and stops otherwise.

## The other direction: does an ASR hear the numbers on a phone line?

The same lines, read aloud and band-limited to 8 kHz (telephone), then transcribed. Each voice reads the first
accepted reading, already spelled out, so text normalization plays no part. A line counts when the number, month
and unit words heard match an accepted reading.

| ASR | 4 Google voices (268 utterances) | FreyaTTS (67) |
|---|---|---|
| [balbal-v2](https://github.com/erayyap/balbal) 0.6.11 | **267** | 46 |
| balbal-v2-manas | **267** | 47 |
| Whisper large-v3-turbo | 264 | 44 |
| Whisper medium | 261 | 43 |

Voices: Google `tr-TR-Standard-A`, `Wavenet-E`, `Chirp3-HD-Kore`, `Chirp3-HD-Charon`. Per voice and category:
[results/asr/SUMMARY.md](results/asr/SUMMARY.md); every transcript is in `results/asr/`.

- **On clean speech, numbers are not the ASR's problem.** Every ASR hears 97% or more. The one line balbal misses
  (`Yıllık aidat 10,00 TL`, read "aidat on lira") is heard as "aidat **ton** lira" by both balbal models and Whisper medium on the
  Standard-A voice: the "t" of "aidat" runs into "on". Whisper turbo writes "10 lira".
- **Whisper's remaining errors are runs of zeros.** `TR12 0006 4000 …` comes back as `TR12 00006 40000 …`, and
  `0532 000 00 01` loses or gains a zero. balbal gets every IBAN and phone number right.
- **With FreyaTTS audio the ASRs fail on the same 12 lines**, all phone numbers and IBANs among them. For
  `Sizi saat 14.45'te` all four hear an extra "beş" ("kırk beş **beşte**") and three hear "saat **saat**"; three of four drop "kırk" from
  "üç virgül kırk dokuz": the audio itself repeats or skips, so those failures are the TTS, not the ASR.

How Whisper was run matters. Suppressing its number tokens (a common trick to make it write words) made
large-v3-turbo decode `!!!!` in float16 and, in float32, prepend junk and repeat sentences. The numbers above
use a prompt written with spelled-out numbers that occur nowhere in the data instead; digits Whisper still writes
are read one by one or as a number, and either may match (`asr/score_asr.py`).

Limits: synthetic speech is clean and clearly paced, real callers are not. No noise, no codec (μ-law), no packet
loss. This says the models can hear Turkish numbers on a phone-band signal, not that they will on a real call.

```bash
python asr/synth_google.py --voice tr-TR-Wavenet-E --out audio/google-wavenet-e   # Google ADC credentials
python asr/transcribe.py balbal --audio audio/google-wavenet-e --out results/asr/google-wavenet-e__balbal-v2.json
python asr/transcribe.py whisper --model medium --audio audio/google-wavenet-e --out results/asr/google-wavenet-e__whisper-medium.json
python asr/score_asr.py results/asr/*.json
```

## When nothing is said: does an ASR write "evet" for a cough?

A voice agent waiting for consent ("Ödeme talimatını onaylıyor musunuz?") acts on what the ASR writes. If a cough
comes back as "hı hı" or "evet", the agent has a yes nobody said. So I sent sounds that are not speech and checked
what came back.

- **412 non-speech clips**, telephone band (8 kHz, 300-3400 Hz, μ-law), all at the same level: 180 from
  [VocalSound](https://github.com/YuanGongND/vocalsound) (cough, throat clearing, sniff, sneeze, laughter, sigh; 30
  each, every clip a different person), 220 from [ESC-50](https://github.com/karolpiczak/ESC-50) (breathing,
  snoring, keyboard, door knock, footsteps, dog, crying baby, vacuum cleaner, rain...; 10 each), 12 of silence.
- **32 controls that must come through**: "evet", "hayır", "tamam", "olur", "evet, onaylıyorum", "bir saniye", in
  four Google voices, some right after a cough.
- A transcript counts as **yes** when, with event tags like `[öksürük]` removed, it holds "evet", "hı hı", "tamam",
  "olur", "peki", "aynen" or similar.

| ASR | writes nothing (right) | "hmm", "aa" | other words | **a yes-word** | controls right |
|---|---|---|---|---|---|
| ElevenLabs Scribe v2 (API) | **98%** | 1% | 1% | **0%** | 32/32 |
| Google Speech-to-Text v2 `long` | **98%** | 1% | 1% | **0%** | 32/32 |
| Google Speech-to-Text v2 `chirp_3` | 80% | 11% | 8% | 2% | 32/32 |
| Google Speech-to-Text v2 `chirp_2` | 0% | 19% | 40% | **41%** | 31/32 |
| [balbal-v2](https://github.com/erayyap/balbal) 0.6.11 | 48% | 6% | 37% | **9%** | 32/32 |
| Whisper large-v3-turbo | 0% | 6% | 93% | 2% | 32/32 |
| Whisper medium | 6% | 2% | 92% | 1% | 30/32 |
| Whisper large-v3-turbo, `vad_filter=True` | 75% | 5% | 17% | 2% | 28/32 |
| Whisper medium, `vad_filter=True` | 77% | 2% | 21% | 0% | 29/32 |
| Google `chirp_2` + Silero VAD (0.5) | 75% | 12% | 8% | 5% | 27/32 |

- **ElevenLabs writes nothing for almost all of it** and tags most of the rest (`[öksürük]`, `[burun çekme]`,
  `[hapşırma]`). It never wrote a yes-word. Google's older `long` model is just as quiet, but for the wrong
  reason: it also drops short real answers (below).
- **Google `chirp_2` writes a yes-word for 168 of 412 clips**, "evet" in 155 of them: for 10 of 10 footsteps, 9
  of 10 keyboard clips, and "evet evet evet" for a quiet noise floor. Another 19% come back as digit strings (`1 1 2 3 5 7 1 6 7`), which in a
  bank flow could fill an account number or a one-time code. Sent as a stream, most of this goes away (see
  "Streamed, the way an agent listens" below: which words come back moves with the framing). Its successor `chirp_3` is far better (2%), so the
  model choice matters more than the vendor.
- **balbal writes a yes for 1 clip in 11**: "evet" in 25 clips, "peki" in 5, "tamam" in 5, mostly for coughs (8 of 30) and
  sneezes (8 of 30). balbal is the most accurate here on numbers in clean speech; this is the case to guard against.
- **Whisper is never quiet.** "Altyazı M.K." and nothing else for 294 of 412 clips (turbo) and 265 (medium), then "Abone ol",
  "İzlediğiniz için teşekkür ederim": subtitle credits from its training data. It rarely writes a yes, but a
  transcript that is never empty breaks anything that waits for silence.
- **A VAD in front is a trade, not a fix.** faster-whisper's own VAD removes most of Whisper's invented text, but it
  also drops 3 or 4 of the 32 real answers: a short "evet" on a phone line, or one right after a cough, falls under
  its default threshold. Gating ElevenLabs with Silero VAD (threshold 0.3) made it slightly worse: 1% yes-words and
  one answer lost.

### How sure, and what helps

- **Repeatable.** 60 clips sent again: `chirp_2` gave the same text 60/60, ElevenLabs 53/60 (59/60 in the same
  bucket). Whisper (beam search at temperature 0) and balbal run locally and deterministically.
- **Not an artefact of loud clips.** The human sounds and controls 20 dB quieter: balbal 14% → 15% yes-words,
  ElevenLabs 0% → 0%, `chirp_3` 3% → 1%, `chirp_2` 26% → 42% (`results/quiet/`).
- **Real answers.** The controls above are synthetic voices, so I recorded 21 short real yes-answers ("evet",
  "hı hı", "hıhım", "tamam", "olur", "he", "peki", "evet, onaylıyorum"; fast, quiet, tired, next to a cough) and 4
  answers that are not a yes ("hayır, istemiyorum", "yok", "emin değilim"...), one speaker, laptop microphone, then
  8 kHz μ-law. One more "hayır" was left out: on listening back it was not clearly said.

| ASR | real yes heard as a yes | missed | a non-yes read as yes |
|---|---|---|---|
| Google `chirp_3` | 20/21 | "he" → "Hı." | 0/4 |
| Google `chirp_2` | 20/21 | "he" → "ha" | 0/4 |
| balbal-v2 | 20/21 | "hıhım" → "Nihal?" | 0/4 |
| ElevenLabs Scribe v2 | 19/21 | "he" → "Ha?", "onaylıyorum" → "Maalesef" | 0/4 |
| Whisper large-v3-turbo | 19/21 | "he" → "A", "peki" → "Thank you." | 0/4 |
| Google `long` | **15/21** | all three "hı hı", a quiet "evet", "he", "evet onaylıyorum" → "en son hallediyorum" | 0/4 |

So `long` is quiet on coughs because it is quiet on short sounds in general, real answers included. ElevenLabs'
"onaylıyorum" → "Maalesef" happened on the phone-band copy only; the 16 kHz original came back right.

**What removes the false yes, and what it costs.** Two signals were tried, measured on the 412 clips and on the 21
real answers:

| ASR | yes-words, no gate | word confidence >= 0.7 | real yes kept | AudioSet speech >= 0.6 | real yes kept |
|---|---|---|---|---|---|
| Google `chirp_2` | 168 | 6 | 18 of 20 | 9 | 20 of 20 |
| balbal-v2 | 37 | 2 | 15 of 20 | 6 | 20 of 20 |
| Whisper large-v3-turbo | 8 | 3 | 12 of 19 | 0 | 19 of 19 |
| Google `chirp_3` | 7 | no word confidence | - | 2 | 20 of 20 |
| ElevenLabs Scribe v2 | 0 | 0 | 19 of 19 | 0 | 19 of 19 |

("real yes kept" counts only the answers the ASR heard as a yes in the first place.)

- **Word confidence** (ElevenLabs `logprob`, Google word confidence, balbal and Whisper word probability) works on
  the synthetic controls but costs real answers: a real, quick "evet" often gets a low score. balbal also returns a
  `no_speech` flag that is true for many of its invented words; using it alone cuts its yes-words from 37 to 13.
- **A sound-event classifier in front** works for every ASR and kept every real answer.
  [AST trained on AudioSet](https://huggingface.co/MIT/ast-finetuned-audioset-10-10-0.4593), scored on 1 s windows,
  taking the highest probability of any speech class: my real answers scored 0.645 or more, the 412 non-speech clips
  a median of 0.10, with 26 of them (mostly laughter, coughs and sighs) above 0.6. It is an 87M-parameter model, so
  it adds a GPU or some CPU time per turn.
- **A full sentence** ("Evet, onaylıyorum") as the only accepted consent gives no false yes for any ASR, at the
  price of asking again after a short "evet".

### Streamed, the way an agent listens

The table above sends each clip whole to `recognize`. A phone agent streams instead, so I sent the same 444 clips
to Google's `StreamingRecognize`: LINEAR16 8 kHz in 100 ms chunks at real time, 3 s of digital silence after the
clip, then the stream is closed; interim results and voice-activity events on. Every result keeps the time it
arrived, which separates what the recognizer finalizes on its own endpoint from what it returns only because the
stream was closed.

| ASR | yes-words, batch | streamed, before close | streamed, including close | any text at close | controls right before close |
|---|---|---|---|---|---|
| Google `chirp_2` | 168 of 412 | **4 of 412** | 7 of 412 | 412 of 412 (310 digit strings) | 32/32 |
| Google `chirp_3` | 7 of 412 | **0 of 412** (1 with an 8 s window, below) | 5 of 412 | 101 of 412 (3 digit strings) | 32/32 |

- **Google's speech detector is the gate.** It started a turn for all 32 controls and for 40 of the 412 clips, the
  same 40 for both models, all human sounds (14 sighs, 13 laughs, 9 sneezes, ...). No footstep, keyboard or door
  knock started one. Neither model returned any interim result, for any clip, with `interim_results` on. The first final for a real answer arrived a
  median 1.45 s (`chirp_2`) and 1.28 s (`chirp_3`) after the audio ended, 2.34 s at most.
- **The risk moves to closing the stream.** At close, `chirp_2` returns text for every clip: "1 2 3 4 5 6 7 8 9 10"
  85 times, "3 9 1 2 7 5 6 1 6 8" 68 times. On 50 of the clips (44 non-speech, 6 controls) I replaced the 3 s of
  digital silence with 8 s of a quiet line (about -60 dBFS, band-limited, μ-law). Before close nothing changed (0
  yes-words for both, 6/6 controls). At close `chirp_2` still wrote text for 44 of 44, but fewer digit strings (32
  → 6) and more invented sentences ("bir dakika", "bir de buraya bir tane daha koyalım"); `chirp_3` 10 of 44.
- **Who closes the stream.** Pipecat's `GoogleSTTService` keeps one stream open and ends it at Google's 4-minute
  limit, so audio pending at that moment is finalized as above. LiveKit's Google plugin reconnects after a final
  result and cancels the old stream rather than closing it. Neither closes the stream at the end of each turn
  (code read in December 2026, not run).

**The 41% depends on how the clip is framed.** I took 44 clips where batch `chirp_2` wrote a yes-word and 6
controls, and sent them again (`results/isolate/`):

| same 44 clips, `chirp_2` | yes-words | text of any kind | controls right |
|---|---|---|---|
| batch, WAV as in the table above (sent again in December) | 44 of 44 | 44 of 44 | 6/6 |
| batch, raw LINEAR16 instead of a WAV file | 33 of 44 | 44 of 44 | 6/6 |
| batch, WAV + 3 s of digital silence | 5 of 44 | 44 of 44 | 6/6 |
| batch, raw LINEAR16 + 3 s of digital silence | 4 of 44 | 44 of 44 | 6/6 |
| streamed, closed right after the clip | 7 of 44 | 44 of 44 | 6/6 |
| streamed, closed after 1 s of silence | 5 of 44 | 44 of 44 | 6/6 |
| streamed, closed after 3 s of silence | 1 of 44 | 44 of 44 | 6/6 |
| streamed, finalized before close (any tail) | 0 of 44 | 0 or 1 of 44 | 6/6 with a 3 s tail, 0/6 with 0 or 1 s |

The December WAV run gave the November text for 50 of 50. On all 412 clips, 3 s of digital silence after each
clip takes batch `chirp_2` from 168 yes-words to 34 (8%), with 311 digit strings and text for 412 of 412
(`results/isolate/full/`). The other models barely move: `chirp_3` gave the same 7 yes-words with and without the
silence (on its 84 clips with text, 40 empty ones and 6 controls), and Whisper large-v3-turbo went from 8 to 4,
still writing text for every clip ("Altyazı M.K." 301 times). balbal was not re-run. What does not move: `chirp_2` writes something for every
non-speech clip whenever it is made to finalize. What moves is which words: 3 s of silence after the clip turns
most of the "evet" into digit strings, in batch as in streaming. The yes-word rate is a property of the framing
as much as of the model; the any-text rate and the endpoint are the stable results. With 0 or 1 s of silence after
a real answer, Google had not yet finalized it before close: its endpoint needs more than a second.

**Real answers, streamed.** I recorded the 26 answers again (same list, same speaker, laptop microphone, same
8 kHz μ-law band; `results/answers2/`, recordings not in the repo) and sent them batch and streamed:

| ASR | batch | stream, before close (3 s) | stream, before close (8 s line) | stream, final | non-yes read as yes |
|---|---|---|---|---|---|
| `chirp_2` | 17/21 | 9/21 | 18/21 | 18/21 | 0/15 |
| `chirp_3` | 19/21 | 10/21 | 17/21 | 17/21 | 0/15 |

Google's endpoint is slow on short real answers. The first final arrived a median 3.54 s (`chirp_2`) and 3.39 s
(`chirp_3`) after the end of speech, 4.70 s at most; within 2 s for 3 and 5 of the 21. The synthetic controls had
finalized sooner. Neither model returned any interim result for a real answer either.

Google has two settings for this (`results/endpointing/`). `endpointing_sensitivity` SUPERSHORT brought the median
down to 3.01 s (`chirp_2`) and 2.84 s (`chirp_3`), SHORT to 3.10 s and 3.05 s; `speech_end_timeout` 0.8 s changed
nothing. SUPERSHORT let little more non-speech through: on the 44 quiet-line clips the text before close was the same
as with the default, and 6/6 controls came through; on the 40 human sounds below it added one yes-word for
`chirp_3`. So waiting for Google's endpoint, the path that kept the
non-speech out, costs about 3 s per short answer even at its shortest setting; an agent that ends the turn sooner
with its own VAD and forces a final takes the close-time text above.

**The 3 s window was too short.** The "before close" column above closed the stream 3 s after each clip, but the
endpoint takes a median 3.4-3.5 s on real speech, and 7 of the 40 clips that started a turn finalized only at close.
I re-ran those 40 human sounds with 8 s of quiet line (`results/endpointing/vad40-*`); the other 372 never started a
turn and returned no text before close.

| 40 sounds that started a turn, 8 s quiet line | yes-words before close | any text before close |
|---|---|---|
| `chirp_2` default / SUPERSHORT | 4 / 4 | 40 / 40 |
| `chirp_3` default / SUPERSHORT | 1 / 2 | 36 / 36 |

So waiting for the endpoint, `chirp_3` writes a yes-word for 1 of 412 non-speech clips (0.04-1.4%), not 0:
"Hı hı." for a throat clearing, plus "He." for a sigh with SUPERSHORT. `chirp_2` stays at 4 of 412, two of them
now "evet" (a sneeze, a throat clearing).

**With the agent's own speech gate.** A phone agent rarely waits for Google's endpoint. It puts a voice detector in
front of the recognizer, opens a turn only when that detector hears speech, and ends the turn itself, closing the
stream so the recognizer has to finalize. `vad_gate.py` does that with Silero (the copy bundled with faster-whisper):
threshold 0.5, at least 250 ms of speech, stream closed 700 ms after the last speech frame. Clips the gate does not
open count as nothing. The cut audio is streamed with `run_stream.py --tail-s 0` (`results/gate/`), scored by
`gate_stream_eval.py`.

| Silero gate, then close | `chirp_2` | `chirp_3` |
|---|---|---|
| non-speech clips the gate opened | 74 of 412 | 74 of 412 |
| yes-words the agent gets | 7 of 412 (0.8-3.5%) | 2 of 412 (0.1-1.8%) |
| any text the agent gets | 74 of 412 | 45 of 412 |
| controls right | 29/32 | 29/32 |
| real yes-answers heard as yes | 17/21 | 17/21 |
| real non-yes answers read as yes | 0/5 | 0/5 |
| wait from Silero's end of speech to the text, median (slowest) | 1.53 s (1.95 s) | 1.32 s (1.52 s) |
| same wait on Google's endpoint, 8 s line (`answers2/stream8-*`) | 3.26 s (4.68 s) | 2.81 s (4.02 s) |

The gate opened for 74 sounds, all human but one (22 laughs, 14 sighs, 12+3 sneezes, 10 throat clearings,
7+2 coughs, 2 snores, a crying baby; and a creaking door). No footstep, keyboard or knock. It missed 3 controls, all from
two Google WaveNet voices ("evet", "hayır", a cough then "evet"), and opened for all 26 real answers. `chirp_3`
wrote "Hı hı." for a throat clearing and "Hıhı." for a sneeze; `chirp_2` wrote "evet" for two sneezes and a cough.
So with `chirp_3`, the gate gives about the same exposure as waiting for the endpoint (2 of 412 against 1) at
half the wait. The 4 missed yes-answers per model are short or quiet ones ("tamam" as "ağabey" or "a", "he" as "a"
or "Hı.", a clipped "evet" as "ev" or "Öf."). One speaker, one laptop microphone, one run; the gate settings were
chosen once, not tuned.

What to do in an agent: for an irreversible step, do not take "hı hı", "peki" or a one-word "evet" as consent; ask
for the full sentence or repeat the question. If short answers must count, check them against a sound-event
classifier rather than the ASR's own confidence. If the ASR is Whisper, check that an empty turn can actually happen.

Limits: VocalSound sounds were recorded on request, so they are cleaner and more isolated than a cough in a real
call; all clips are at the same level; the controls are synthetic voices; one run per clip. A long "hıhıhıhı…" (laughter) counts as other words, not as a yes.

```bash
python nonspeech/make_set.py --datasets <dir with vocalsound/ and esc50/> --out nonspeech/audio
python asr/transcribe.py balbal --audio nonspeech/audio --out nonspeech/results/balbal-v2.json
python asr/transcribe.py whisper --model large-v3-turbo --style none --audio nonspeech/audio --out nonspeech/results/whisper-large-v3-turbo.json
python nonspeech/run_api.py --engine elevenlabs --audio nonspeech/audio --out nonspeech/results/elevenlabs-scribe-v2.json
python nonspeech/run_api.py --engine google:chirp_3@us --audio nonspeech/audio --out nonspeech/results/google-chirp_3.json
python nonspeech/score.py nonspeech/clips.json nonspeech/results/*.json
python nonspeech/rich_run.py --engine elevenlabs --audio nonspeech/audio --out nonspeech/results/confidence/eleven.json
python nonspeech/gate_eval.py nonspeech/clips.json nonspeech/results/confidence/*.json
python nonspeech/ast_gate.py --audio nonspeech/audio --out nonspeech/results/confidence/ast.json
python nonspeech/answers_eval.py   # the real-answer and gate tables; the 25 recordings are not in the repo
python nonspeech/run_stream.py --model chirp_2@us-central1 --audio nonspeech/audio --out nonspeech/results/stream/chirp_2.json
python nonspeech/run_stream.py --model chirp_3@us --audio nonspeech/audio --out nonspeech/results/stream/chirp_3.json
python nonspeech/score_stream.py nonspeech/clips.json chirp_2:nonspeech/results/google-chirp_2.json:nonspeech/results/stream/chirp_2.detail.json chirp_3:nonspeech/results/google-chirp_3.json:nonspeech/results/stream/chirp_3.detail.json
# noise tail: add --tail noise --tail-s 8 --only <ids>; the 50 ids are the keys of nonspeech/results/stream-noise8/chirp_2.detail.json
python nonspeech/answers_stream_eval.py --audio <the 26 recordings, 8 kHz>   # real answers streamed
# full framing run: run_api.py --tail-s 3 on all clips; local ASRs on a copy of the clips with 3 s of silence appended
# framing: run_api.py --engine google:chirp_2@us-central1 [--explicit] [--tail-s 3] --only <ids>, run_stream.py --tail-s 0|1 --only <ids>; ids are the keys of results/isolate/chirp_2-wav.json
```

Google runs: Speech-to-Text v2 `recognize`, `language_codes=["tr-TR"]`, automatic decoding, default features,
recognizer `_`; `chirp_3` in `us`, `chirp_2` in `us-central1`, `long` in `global`; November 2026. Streaming runs: `StreamingRecognize`, same models and regions, December 2026. ElevenLabs:
`scribe_v2`, `language_code=tur`, `tag_audio_events=true`. Every transcript is in `nonspeech/results/`; the clip list with groups and expected words is `nonspeech/clips.json`.
The audio is not in the repo (ESC-50 is non-commercial); `make_set.py` rebuilds the same clips from the two
downloads.

Cartesia sonic-3 Turkish word timestamps and price readings: [cartesia/](cartesia/README.md).

## The lines

`data/tr_customer_lines.jsonl` has the written line and every reading I accept, for example:

```json
{"id": "money-05", "cat": "money", "text": "Toplam borcunuz 2450.75 TL.",
 "spoken": ["Toplam borcunuz iki bin dört yüz elli lira yetmiş beş kuruş.",
            "Toplam borcunuz iki bin dört yüz elli virgül yetmiş beş lira."]}
```

The readings are my judgment, not a standard. The ones a reader may disagree with:

- Codes with a leading zero are read digit by digit or in pairs: `0718` is "sıfır yedi bir sekiz", not "sıfır
  yedi yüz on sekiz".
- Tracking and policy numbers are read digit by digit or in pairs, not as one large number.
- After "virgül", both "üç virgül kırk dokuz" and "üç virgül dört dokuz" are accepted.

If you think a reading is marked wrong unfairly, open an issue; it is a one-line change.

## Run it

```bash
python -m venv .venv
.venv/Scripts/python -m pip install normalizer-tr turkificate turkce-normalize git+https://github.com/ysdede/trnorm.git
cd js && npm install && cd ..
.venv/Scripts/python -X utf8 run.py
```

A normalizer is one function in `bench/adapters.py`: a list of lines in, a list of lines out.

## Limits

67 lines is small: one line moves a score by 1.5 points, and the top of the table is close to the ceiling. The
lines come from banking and insurance only (no addresses, units, abbreviations, plates or foreign names, which
several of these libraries also handle). The first table checks text; what four TTS providers then say is measured in "Does the TTS need a normalizer at all?". My own FreyaTTS
normalizer is not in the table, because it was written against these lines.

## License

Code Apache-2.0 (`bench/freyatts_main.py` is copied from FreyaTTS, also Apache-2.0). Lines in `data/`: CC-BY-4.0. The non-speech
clips are built from VocalSound (CC BY-SA 4.0) and ESC-50 (CC BY-NC 3.0); no audio from either is included.
