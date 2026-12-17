"""The two tables in the README built on real answers: what each ASR made of 21 real yes-answers and 4 non-yes
answers, and what a confidence gate or an AudioSet speech gate removes on the 412 non-speech clips and keeps of
the real answers.

  python nonspeech/answers_eval.py

Reads nonspeech/results/answers/ (the 25 real answers: _answers.json says what was said, one file per ASR, ast.json
holds the AST speech score) and nonspeech/results/confidence/ (the 444 clips with word confidence, and ast.json).
The recordings themselves are not in the repo: they are one person's voice.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from gate_eval import yes_conf  # noqa: E402
from score import bucket  # noqa: E402

R = os.path.join(HERE, "results")
# _answers.json labels a08 by its meaning, "hı hı"; what was said was a closed-mouth "hıhım"
SAID_AS = {"a08": "hıhım"}
CONF_T = 0.7
AST_T = 0.6
# answers/ file, confidence/ file, label; None where the run has no file
ENGINES = [
    ("chirp_3", "chirp_3", "Google `chirp_3`"),
    ("chirp_2", "chirp_2", "Google `chirp_2`"),
    ("balbal", "balbal", "balbal-v2"),
    ("eleven", "eleven", "ElevenLabs Scribe v2"),
    ("whisper-turbo", "whisper-large-v3-turbo", "Whisper large-v3-turbo"),
    ("long", None, "Google `long`"),
]


def load(*p):
    return json.load(open(os.path.join(R, *p), encoding="utf-8"))


def main():
    said = load("answers", "_answers.json")
    ast_ans = load("answers", "ast.json")
    meta = json.load(open(os.path.join(HERE, "clips.json"), encoding="utf-8"))
    ast_ns = load("confidence", "ast.json")
    ns = [k for k, m in meta.items() if m["group"] != "ctrl"]
    yes_ids = [k for k, v in said.items() if v["yes"]]
    no_ids = [k for k, v in said.items() if not v["yes"]]

    print(f"Real answers: {len(yes_ids)} yes, {len(no_ids)} not a yes\n")
    print("| ASR | real yes heard as a yes | missed | a non-yes read as yes |")
    print("|---|---|---|---|")
    for a, _, label in ENGINES:
        rec = load("answers", a + ".json")
        heard = [k for k in yes_ids if bucket(rec[k]["text"]) == "AFFIRM"]
        missed = ", ".join(f'"{SAID_AS.get(k, said[k]["said"])}" → "{rec[k]["text"]}"' for k in yes_ids if k not in heard)
        fp = sum(bucket(rec[k]["text"]) == "AFFIRM" for k in no_ids)
        print(f"| {label} | {len(heard)}/{len(yes_ids)} | {missed or '-'} | {fp}/{len(no_ids)} |")

    print(f"\nGates: word confidence >= {CONF_T}, AudioSet speech >= {AST_T} (AST, 1 s windows)\n")
    print("| ASR | yes-words, no gate | confidence gate | real yes kept | AST gate | real yes kept |")
    print("|---|---|---|---|---|---|")
    min_real = min(ast_ans[k]["speech"] for k in yes_ids)
    for a, c, label in ENGINES:
        if c is None:
            continue
        rec_ns = load("confidence", c + ".json")
        rec_ans = load("answers", a + ".json")
        yes_ns = [k for k in ns if bucket(rec_ns[k]["text"]) == "AFFIRM"]
        heard = [k for k in yes_ids if bucket(rec_ans[k]["text"]) == "AFFIRM"]
        has_conf = any(rec_ns[k].get("words") for k in ns)
        if has_conf:
            cg = sum((yes_conf(rec_ns[k]) or 0) >= CONF_T for k in yes_ns)
            ck = sum((yes_conf(rec_ans[k]) or 0) >= CONF_T for k in heard)
            conf_cells = f"{cg} | {ck} of {len(heard)}"
        else:
            conf_cells = "no word confidence | -"
        ag = sum(ast_ns[k]["speech"] >= AST_T for k in yes_ns)
        ak = sum(ast_ans[k]["speech"] >= AST_T for k in heard)
        print(f"| {label} | {len(yes_ns)} | {conf_cells} | {ag} | {ak} of {len(heard)} |")

    above = sorted(ast_ns[k]["speech"] for k in ns)
    print(f"\nAST speech score: real yes-answers min {min_real:.3f}; non-speech median "
          f"{above[len(above) // 2]:.3f}, {sum(s >= AST_T for s in above)} of {len(ns)} at or above {AST_T}")


if __name__ == "__main__":
    main()
