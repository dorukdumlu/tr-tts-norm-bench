# Finalize on VAD stop, or wait for Google's endpoint?

What happens if a Pipecat `GoogleSTTService` half-closed the Speech-to-Text v2 stream at every
`VADUserStoppedSpeakingFrame` and opened a new one, instead of keeping one stream and waiting for Google's own
endpoint. Run 2026-12-18 and 2026-12-20 against Pipecat 1.19.0 (VAD and smart-turn run offline from the package; no Pipecat pipeline).

Sets (audio not in the repo; `_meta.json` in each results folder has the texts):

- `tts`: the 28 sentences in `sentences.json`, with a hesitation at each `|`, from two Google WaveNet voices
  (tr-TR-Wavenet-A, -B) at 300 and 700 ms pauses: 112 clips. Chirp 3 HD voices ignore SSML breaks, so not used.
- `human`: the same 28 sentences, one speaker (laptop microphone), pausing where it felt natural: 28 clips.
- `answers`: the 26 short real answers of `results/answers2/`, same speaker.

All cut to the 8 kHz mu-law phone band with a -60 dBFS quiet line under them.

Paths: `endpoint` is `run_stream.py --tail-s 8 --tail noise` (one stream, Google's endpoint). `stop S` is
`run_split.py --stop-secs S`: Pipecat's Silero VAD with `stop_secs` S (other parameters default), stream half-closed
at each stop. Both record finals (with Google's `result_end_offset` on the endpoint path) and interims.

Turn ends: `turn_sim.py` replays the recorded VAD stops, smart-turn verdicts, finals and interims through a
line-by-line model of Pipecat's default `TurnAnalyzerUserTurnStopStrategy` (smart-turn v3.2, `wait_for_transcript`),
for three service behaviours: `endpoint` (today's service, every final `finalized=True`), `naive` (half-close, every
final `finalized=True`) and `confirm` (half-close using `STTService.request_finalize()` / `confirm_finalize()`: only
the end of the stream closed at the latest stop sends a `TranscriptionFinalizedFrame`). `split_eval.py` scores words
and text wait; its `turn()` is the earlier closed form of the same rule and gives the same numbers.
`stale_final_rules.py` replays the endpoint path with two strategy rules that keep a final of the words before a
pause from ending the turn: one by its `result_end_offset`, one by its arrival while VAD still reports speech.

```
python nonspeech/split/make_split_set.py --out <tts> --voices tr-TR-Wavenet-A,tr-TR-Wavenet-B --pauses 300,700
python nonspeech/split/pipecat_vad.py --audio <set> --out nonspeech/results/split/vad/<set>.json      # pipecat-ai 1.19.0 env
python nonspeech/run_stream.py --model chirp_3@us --audio <set> --out nonspeech/results/split/<set>/endpoint-chirp_3.json --tail-s 8 --tail noise
python nonspeech/split/run_split.py --model chirp_3@us --audio <set> --vad nonspeech/results/split/vad/<set>.json --stop-secs 0.2 --out nonspeech/results/split/<set>/stop0.2-chirp_3.json
python nonspeech/split/split_eval.py --set <set> --vad nonspeech/results/split/vad/<set>.json --results nonspeech/results/split/<set>
python nonspeech/split/turn_sim.py --set <set> --vad nonspeech/results/split/vad/<set>.json --results nonspeech/results/split/<set>
python nonspeech/split/stale_final_rules.py --set nonspeech/results/split/<set> --vad nonspeech/results/split/vad/<set>.json --results nonspeech/results/split/<set>
```

Results here are the 2026-12-20 run (chirp_3). The endpoint path was run three times on `human` and `tts`: the
same clips ended early or cut in each run. The `answers` turn ends are bimodal: on half of them smart-turn does not
call the last stop complete, so every path waits for its 3 s silence timeout, and the median of 22 moves between runs.

Limits: one human speaker, Turkish only; synthetic pauses in `tts`; audio chunks go out at the start of their 100 ms
(both paths alike); no Pipecat pipeline runs, so the aggregator and the LLM are not modelled; WER on the number
sentences is reported apart, because Google groups digits differently per path.
