# Finalize on VAD stop, or wait for Google's endpoint?

What happens if a Pipecat `GoogleSTTService` half-closed the Speech-to-Text v2 stream at every
`VADUserStoppedSpeakingFrame` and opened a new one, instead of keeping one stream and waiting for Google's own
endpoint. Run 2026-12-18 against Pipecat 1.19.0 (VAD and smart-turn run offline from the package; no Pipecat pipeline).

Sets (audio not in the repo; `_meta.json` in each results folder has the texts):

- `tts`: the 28 sentences in `sentences.json`, with a hesitation at each `|`, from two Google WaveNet voices
  (tr-TR-Wavenet-A, -B) at 300 and 700 ms pauses: 112 clips. Chirp 3 HD voices ignore SSML breaks, so not used.
- `human`: the same 28 sentences, one speaker (laptop microphone), pausing where it felt natural: 28 clips.
- `answers`: the 26 short real answers of `results/answers2/`, same speaker.

All cut to the 8 kHz mu-law phone band with a -60 dBFS quiet line under them.

Paths: `endpoint` is `run_stream.py --tail-s 8 --tail noise` (one stream, Google's endpoint). `stop S` is
`run_split.py --stop-secs S`: Pipecat's Silero VAD with `stop_secs` S (other parameters default), stream half-closed
at each stop. Turn ends are simulated with Pipecat's default `TurnAnalyzerUserTurnStopStrategy` (smart-turn v3.2,
`wait_for_transcript`), as `split_eval.py` describes; a second table assumes only the stream closed at a stop has its
finals marked `finalized`.

```
python nonspeech/split/make_split_set.py --out <tts> --voices tr-TR-Wavenet-A,tr-TR-Wavenet-B --pauses 300,700
python nonspeech/split/pipecat_vad.py --audio <set> --out nonspeech/results/split/vad/<set>.json      # pipecat-ai 1.19.0 env
python nonspeech/run_stream.py --model chirp_3@us --audio <set> --out nonspeech/results/split/<set>/endpoint-chirp_3.json --tail-s 8 --tail noise
python nonspeech/split/run_split.py --model chirp_3@us --audio <set> --vad nonspeech/results/split/vad/<set>.json --stop-secs 0.2 --out nonspeech/results/split/<set>/stop0.2-chirp_3.json
python nonspeech/split/split_eval.py --set <set> --vad nonspeech/results/split/vad/<set>.json --results nonspeech/results/split/<set>
```

Limits: one run per clip; one human speaker; synthetic pauses in `tts`; audio chunks go out at the start of their
100 ms (both paths alike); interim results are not recorded in `run_split.py`, so their effect on Pipecat's
`finalized` flag is not modelled; WER on the number sentences is reported apart, because Google groups digits
differently per path.
