"""Ask Sarvam 105B for new sentences that probe a mistake already confirmed by ear.

The drafts are only suggestions. A person reviews each one, writes its accepted readings and moves
it into data/ before it is ever spoken or scored.
"""
import json
import re

from .synth import with_retries


def follow_ups(client, prompt, mistake, count):
    response = with_retries(lambda: client.chat.completions(
        model="sarvam-105b", temperature=0.7, max_tokens=1500, reasoning_effort=None,
        messages=[
            {"role": "system", "content":
                "You write test sentences for text-to-speech. Given a sentence that a voice misread "
                "and the mistake, write new, natural, everyday sentences that could trigger the same "
                "mistake. Keep the same language mix and script. Keep the element that was misread "
                "in the same written form. Every sentence must have a different value for it and a "
                "different situation. Use at most 12 words each. Reply with one JSON array that "
                f"holds exactly {count} strings, and nothing else."},
            {"role": "user", "content":
                f"Sentence: {prompt['text']}\nMistake: {mistake}"}],
        request_options={"timeout_in_seconds": 90, "max_retries": 0}))
    return parse(response.choices[0].message.content or "", prompt["text"])


def parse(reply, original):
    """Read the JSON array, dropping repeats and anything that is not a usable sentence."""
    found = re.search(r"\[.*\]", reply, re.DOTALL)
    try:
        items = json.loads(found.group()) if found else []
    except json.JSONDecodeError:
        items = []
    kept = []
    for item in items:
        text = " ".join(item.split()) if isinstance(item, str) else ""
        if text and text != original and text not in kept and not re.search(r"[<>\[\]]", text):
            kept.append(text)
    return kept
