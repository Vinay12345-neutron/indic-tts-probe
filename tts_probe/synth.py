"""Generate clips over REST. A clip that already exists is never paid for twice."""
import base64
import hashlib
import json
import random
import time
from datetime import datetime, timezone
from importlib.metadata import version

from . import config

RETRY_STATUSES = {429, 503, 504}


def request_settings(clip):
    language = clip["prompt"]["language_code"]
    return {
        "text": clip["text"],
        "language_code": language,
        "speaker": config.MODEL_VOICES.get((clip["model"], language), config.VOICES[language]),
        "speech_sample_rate": config.SAMPLE_RATE,
        "output_audio_codec": "wav",
        **config.EXTRA_SETTINGS.get(clip["model"], {}),
    }


def clip_key(clip):
    """Identify a clip by everything that can change its sound. The model stays an alias."""
    parts = {**request_settings(clip), "model": clip["model"], "transport": "rest",
             "sdk": version("sarvamai"), "take": clip["take"]}
    text = json.dumps(parts, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:20]


def paths(clip):
    key = clip_key(clip)
    return config.AUDIO / f"{key}.wav", config.RESULTS / f"{key}.json"


def write_json(path, data):
    """Replace the file in one step, so an interrupted run cannot leave half a record."""
    path.parent.mkdir(exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2, default=str),
                         encoding="utf-8")
    temporary.replace(path)


def with_retries(call, attempts=8):
    from sarvamai.core.api_error import ApiError

    for attempt in range(1, attempts + 1):
        try:
            return call()
        except ApiError as error:
            if error.status_code not in RETRY_STATUSES or attempt == attempts:
                raise
            headers = {k.lower(): v for k, v in (error.headers or {}).items()}
            try:
                asked = float(headers["retry-after"])
            except (KeyError, ValueError):
                asked = 0
            # Back off further each time, with jitter so parallel calls do not retry together.
            wait = max(asked, 2 ** attempt) + random.random()
            print(f"  status {error.status_code}; retrying in {min(wait, 60):.0f} s", flush=True)
            time.sleep(min(wait, 60))


def generate(client, clip):
    """Return (record, was it generated now)."""
    wav, out = paths(clip)
    if wav.exists() and out.exists():
        return json.loads(out.read_text(encoding="utf-8")), False
    settings = request_settings(clip)
    record = {
        "key": clip_key(clip), "prompt_id": clip["prompt"]["id"], "model": clip["model"],
        "version": clip["version"], "take": clip["take"], **settings, "transport": "rest",
        "sdk": version("sarvamai"), "started_at": datetime.now(timezone.utc).isoformat(),
    }
    seconds = []

    def call():
        start = time.perf_counter()
        response = client.text_to_speech.with_raw_response.convert(
            model=config.MODELS[clip["model"]], **settings,
            request_options={"timeout_in_seconds": 90, "max_retries": 0})
        seconds.append(time.perf_counter() - start)
        return response

    raw = with_retries(call)
    audio = b"".join(base64.b64decode(part) for part in raw.data.audios[:1])
    record |= {
        "generation_s": round(seconds[-1], 3),
        "request_id": raw.data.request_id,
        "warnings": getattr(raw.data, "warnings", None),
        "audio_sha256": hashlib.sha256(audio).hexdigest(),
    }
    wav.parent.mkdir(exist_ok=True)
    wav.write_bytes(audio)
    write_json(out, record)
    return record, True
