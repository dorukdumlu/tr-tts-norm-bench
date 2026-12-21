"""What the LiveKit Cartesia plugin turns the agent's text into, with and without
use_normalized_timestamps. Runs the real plugin (livekit/agents main) and prints the joined timed
transcript, which is what LiveKit shows as the agent transcript and keeps in the chat context
when use_tts_aligned_transcript is on.

Run in an environment with livekit-agents and livekit-plugins-cartesia installed from livekit/agents main
(a363a4e7e was used), with CARTESIA_API_KEY set:
    python lk_repro.py
"""

from __future__ import annotations

import asyncio
import os

import aiohttp
from livekit.agents import APIConnectOptions
from livekit.agents.types import USERDATA_TIMED_TRANSCRIPT
from livekit.plugins import cartesia

CASES = [
    ("en", "f786b574-daa5-4673-aa0c-cbe3e8534c02", "Dr. Smith will see you at 3:30 PM."),
    ("en", "f786b574-daa5-4673-aa0c-cbe3e8534c02", "Your total is $249.90, due on 12/15."),
    ("en", "f786b574-daa5-4673-aa0c-cbe3e8534c02", "Call 555-0123 and ask for room 4B."),
    ("en", "f786b574-daa5-4673-aa0c-cbe3e8534c02", "The meeting moved to Friday, and nobody minded."),
    ("tr", "fa7bfcdc-603c-4bf1-a600-a371400d2f8c", "Toplantı 14:30'da başlayacak, lütfen geç kalmayın."),
]


async def run(session, lang, voice, text, normalized) -> str:
    tts = cartesia.TTS(model="sonic-3", language=lang, voice=voice, http_session=session,
                       use_normalized_timestamps=normalized)
    stream = tts.stream(conn_options=APIConnectOptions(timeout=30))
    stream.push_text(text)
    stream.end_input()
    words = []
    async for ev in stream:
        for t in ev.frame.userdata.get(USERDATA_TIMED_TRANSCRIPT, []) or []:
            words.append(str(t))
    await stream.aclose()
    await tts.aclose()
    return "".join(words)


async def main() -> None:
    if not os.environ.get("CARTESIA_API_KEY"):
        raise SystemExit("set CARTESIA_API_KEY in this shell first")
    async with aiohttp.ClientSession() as session:
        for lang, voice, text in CASES:
            print(f"\ninput       : {text}")
            for normalized in (False, True):
                out = await run(session, lang, voice, text, normalized)
                tag = "normalized  " if normalized else "default     "
                print(f"{tag}: {out!r}  {'SAME' if out.strip() == text else 'DIFFERENT'}")


if __name__ == "__main__":
    asyncio.run(main())
