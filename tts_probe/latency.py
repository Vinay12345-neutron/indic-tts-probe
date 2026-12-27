"""Time one fixed prompt: python -m tts_probe.latency --dry-run

Models and transports take turns, so a slow spell on the network affects them all.
"""
import argparse
import base64
import json
import socket
import sys
import time
from datetime import datetime, timezone
from statistics import median, quantiles

from . import config
from .synth import with_retries, write_json

TEXT = ("Your order has been packed and will reach you tomorrow morning. "
        "Please keep your phone with you for the call.")
LANGUAGE = "en-IN"
RAW = config.RESULTS / "latency" / "runs.json"
SUMMARY = config.ROOT / "data" / "latency.json"


def settings(model):
    extra = {"enable_cached_responses": False} if model == "flash" else {}
    return {"model": config.MODELS[model], "text": TEXT, "language_code": LANGUAGE,
            "speaker": config.VOICES[LANGUAGE], "speech_sample_rate": config.SAMPLE_RATE,
            "output_audio_codec": "wav", **config.EXTRA_SETTINGS.get(model, {}), **extra}


def sound_start(data):
    """Where the audio begins in a WAV file, or None while only the header has arrived."""
    at = data.find(b"data")
    return at + 8 if at >= 0 and len(data) > at + 8 else None


def time_rest(client, model):
    start = time.perf_counter()
    response = client.text_to_speech.convert(**settings(model), request_options={"max_retries": 0})
    total = time.perf_counter() - start
    return {"total_s": total, "bytes": len(base64.b64decode(response.audios[0]))}


def time_stream(client, model):
    start, first, data = time.perf_counter(), None, b""
    for chunk in client.text_to_speech.convert_stream(
            **settings(model), request_options={"max_retries": 0}):
        data += chunk
        if first is None and sound_start(data):
            first = time.perf_counter() - start
    return {"first_audio_s": first, "total_s": time.perf_counter() - start, "bytes": len(data)}


def round_trip(host="api.sarvam.ai"):
    """Time to open a TCP connection, in seconds. Reported beside the results, not subtracted."""
    address = socket.gethostbyname(host)  # look the name up first, so DNS is not timed
    start = time.perf_counter()
    socket.create_connection((address, 443), timeout=10).close()
    return time.perf_counter() - start


def spread(values):
    low, _, high = quantiles(values, n=4, method="inclusive")
    return {"median": round(median(values), 2), "iqr": [round(low, 2), round(high, 2)],
            "range": [round(min(values), 2), round(max(values), 2)]}


def summarise(runs, trips):
    rows = []
    for model, transport in dict.fromkeys((r["model"], r["transport"]) for r in runs):
        group = [r for r in runs if (r["model"], r["transport"]) == (model, transport)]
        row = {"model": model, "transport": transport, "runs": len(group),
               "total_s": spread([r["total_s"] for r in group])}
        if transport == "stream":
            row["first_audio_s"] = spread([r["first_audio_s"] for r in group])
        rows.append(row)
    return {"date": runs[0]["at"][:10], "text": TEXT, "characters": len(TEXT), "codec": "wav",
            "sample_rate": config.SAMPLE_RATE, "round_trip_ms": round(median(trips) * 1000),
            "results": rows}


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(prog="tts_probe.latency")
    parser.add_argument("--models", nargs="+", default=["flash"], choices=["flash", "latest"])
    parser.add_argument("--transports", nargs="+", default=["rest", "stream"], choices=["rest", "stream"])
    parser.add_argument("--repeats", type=int, default=25)
    parser.add_argument("--dry-run", action="store_true", help="show the cost; call nothing")
    args = parser.parse_args()
    if args.repeats < 2:
        parser.error("--repeats must be at least 2")
    cost = sum({"flash": config.FLASH_PER_1K_CHARS, "latest": config.ASSUMED_LATEST_PER_1K_CHARS}[m]
               for m in args.models) * len(TEXT) / 1000 * args.repeats * len(args.transports)
    print(f"{args.repeats * len(args.models) * len(args.transports)} calls of {len(TEXT)} characters, "
          f"about Rs {cost:.2f} (the latest model's price is assumed)")
    if args.dry_run:
        return
    missing = set(args.models) - config.MODELS.keys()
    if missing:
        sys.exit(f"Not configured in .env: {', '.join(missing)}")
    client, runs, trips = config.client(), [], []
    timers = {"rest": time_rest, "stream": time_stream}
    for n in range(1, args.repeats + 1):
        trips.append(round_trip())
        for transport in args.transports:
            for model in args.models:
                at = datetime.now(timezone.utc).isoformat()
                # A retried call is timed afresh, so waiting for a rate limit is never counted.
                result = with_retries(lambda: timers[transport](client, model))
                runs.append({"model": model, "transport": transport, "at": at, **result})
                RAW.parent.mkdir(parents=True, exist_ok=True)
                write_json(RAW, {"runs": runs, "round_trips_s": trips})
        print(f"round {n} of {args.repeats}", flush=True)
    summary = summarise(runs, trips)
    if args.repeats >= 25:
        write_json(SUMMARY, summary)
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
