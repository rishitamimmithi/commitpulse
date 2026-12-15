"""Optional: commit "mood" from Gemini, in ONE batched call.

This is a decorative label, not a prediction — sentiment tools are known to be
unreliable on short technical text. Disabled unless GEMINI_API_KEY is set and
the request asks for it.
"""

from __future__ import annotations

import json
import logging
from typing import Literal

from pydantic import BaseModel

from . import config

log = logging.getLogger(__name__)

Mood = Literal["triumphant", "focused", "neutral", "frustrated", "exhausted", "panicked"]
MAX_MOOD_COMMITS = 60


class _MoodItem(BaseModel):
    index: int
    mood: Mood


def moods_for(messages: list[str]) -> list[str | None]:
    """Return a mood per message (None where unavailable). Never raises."""
    if not config.GEMINI_API_KEY or not messages:
        return [None] * len(messages)
    subset = messages[-MAX_MOOD_COMMITS:]
    offset = len(messages) - len(subset)
    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=config.GEMINI_API_KEY)
        numbered = "\n".join(f"{i}: {m[:200]}" for i, m in enumerate(subset))
        prompt = (
            "For each numbered git commit message, pick the developer mood it most "
            "plausibly expresses. Most technical messages are 'neutral' or 'focused'; "
            "only choose a strong mood when the wording clearly shows it.\n\n" + numbered
        )
        resp = client.models.generate_content(
            model=config.GEMINI_MODEL,
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=list[_MoodItem],
                temperature=0.0,
            ),
        )
        items = [_MoodItem(**x) for x in json.loads(resp.text)]
    except Exception as e:  # noqa: BLE001 — log and degrade, never break analysis
        log.warning("Gemini mood call failed: %s", e)
        return [None] * len(messages)

    out: list[str | None] = [None] * len(messages)
    for it in items:
        if 0 <= it.index < len(subset):
            out[offset + it.index] = it.mood
    return out
