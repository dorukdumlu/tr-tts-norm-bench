"""Second batch: how sonic-3 reads Turkish prices and decimals.

Synthesizes every line of money.tsv REPEATS times in default timestamp mode (what the LiveKit
plugin uses) and writes out-money/listen.csv for a person to fill in by ear.

Run:  PYTHONIOENCODING=utf-8 python money.py
"""

from __future__ import annotations

import asyncio
import csv
import json
import os
from pathlib import Path

from measure import API, API_VERSION, HERE, write_wav, synth_one

REPEATS = 2
OUT = HERE / "out-money"


async def main() -> None:
    import aiohttp

    key = os.environ.get("CARTESIA_API_KEY")
    if not key:
        raise SystemExit("set CARTESIA_API_KEY in your shell first")
    voice = (HERE / "out" / "voice.txt").read_text(encoding="utf-8").split()[1]
    headers = {"X-API-Key": key, "Cartesia-Version": API_VERSION}
    with open(HERE / "money.tsv", encoding="utf-8", newline="") as f:
        items = list(csv.DictReader(f, delimiter="\t"))
    OUT.mkdir(exist_ok=True)
    sheet = [["file", "text", "heard (write what you hear)", "correct (y/n)"]]
    async with aiohttp.ClientSession() as session:
        async with session.ws_connect(f"{API.replace('http', 'ws', 1)}/tts/websocket",
                                      headers=headers) as ws:
            for r in range(1, REPEATS + 1):
                for it in items:
                    name = f"{it['id']}_r{r}"
                    if not (OUT / f"{name}.json").exists():
                        pcm, ts = await synth_one(ws, it["text"], voice, normalized=False)
                        write_wav(OUT / f"{name}.wav", pcm)
                        (OUT / f"{name}.json").write_text(
                            json.dumps({"text": it["text"], **ts}, ensure_ascii=False, indent=1),
                            encoding="utf-8")
                        print(name, it["text"])
                    sheet.append([f"{name}.wav", it["text"], "", ""])
    with open(OUT / "listen.csv", "w", encoding="utf-8-sig", newline="") as f:
        csv.writer(f).writerows([sheet[0], *sorted(sheet[1:])])
    print(f"done: {len(sheet) - 1} files in {OUT}")


if __name__ == "__main__":
    asyncio.run(main())
