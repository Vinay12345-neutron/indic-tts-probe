"""Command line: python -m tts_probe run --dry-run"""
import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import audio, config, label, listen, prompts, score, synth


def estimate(plan, latest_rate):
    """Print the calls, characters and cost of the clips that do not exist yet."""
    new = [c for c in plan if not all(p.exists() for p in synth.paths(c))]
    unheard = [c for c in plan if "saaras" not in saved(c)]
    total = 0
    print(f"{len(plan)} clips planned, {len(plan) - len(new)} already saved.")
    for model in sorted({c["model"] for c in plan}):
        chars = sum(len(c["text"]) for c in new if c["model"] == model)
        rate = config.FLASH_PER_1K_CHARS if model == "flash" else latest_rate
        note = "" if model == "flash" else " (assumed rate; the real price is unknown)"
        total += chars / 1000 * rate
        print(f"  {model}: {sum(c['model'] == model for c in new)} calls, {chars} characters, "
              f"Rs {chars / 1000 * rate:.2f}{note}")
    saaras = len(unheard) * 5 / 60 * config.SAARAS_PER_MINUTE
    prism = len(unheard) * 200 / 1e6 * config.PRISM_PER_1M_TOKENS
    print(f"  Saaras: {len(unheard)} calls, about Rs {saaras:.2f} at 5 s per clip")
    print(f"  Prism: {len(unheard)} calls, about Rs {prism:.2f}")
    print(f"  Estimated total: Rs {total + saaras + prism:.2f} before GST")


def saved(clip):
    path = synth.paths(clip)[1]
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def hear(client, clip):
    wav, out = synth.paths(clip)
    record = saved(clip)
    if "saaras" not in record:
        record["saaras"] = listen.saaras(client, wav, record["language_code"])
        synth.write_json(out, record)
    if "prism" not in record:
        record["prism"] = listen.prism(client, clip["plain"], record["saaras"]["transcript"])
        synth.write_json(out, record)


def run(args, plan):
    client = config.client()
    # Each clip has its own files, so clips can safely run side by side.
    with ThreadPoolExecutor(args.workers) as pool:
        made = pool.map(lambda c: synth.generate(client, c)[1], plan)
        for n, (clip, new) in enumerate(zip(plan, made), 1):
            print(f"[{n}/{len(plan)}] {clip['prompt']['id']} {clip['model']} {clip['version']} "
                  f"take {clip['take']}: {'generated' if new else 'reused'}", flush=True)
        list(pool.map(lambda c: hear(client, c), plan))
    print("Saaras and Prism finished.", flush=True)
    todo = [c for c in plan if "whisper" not in saved(c)]
    if todo and not args.no_whisper:
        whisper = listen.Whisper(allow_cpu=args.allow_cpu)
        for clip in todo:
            wav, out = synth.paths(clip)
            record = saved(clip)
            record["whisper"] = whisper.transcribe(wav, record["language_code"])
            synth.write_json(out, record)
        print(f"Whisper finished on {whisper.device}.", flush=True)


def report(plan):
    """Score saved transcripts. Scores are recomputed each time, so rule changes reach every clip."""
    table = score.load_equivalents()
    for clip in plan:
        record = saved(clip)
        name = f"{clip['prompt']['id']} | {clip['model']} | {clip['version']} | take {clip['take']}"
        if "saaras" not in record:
            print(f"\n{name}\n  not run yet")
            continue
        results = {who: score.score(clip["plain"], record[who]["transcript"],
                                    clip["prompt"]["spoken_checks"], table)
                   for who in ("saaras", "whisper") if who in record}
        verdict = "Whisper has not run"
        if len(results) == 2:
            verdict = score.attribute(results["saaras"]["match"], results["whisper"]["match"])
        sound = audio.measure(*audio.read(synth.paths(clip)[0]), clip["plain"])
        print(f"\n{name}\n  {verdict}\n  source:  {clip['plain']}")
        for who, r in results.items():
            print(f"  {who + ':':8} {record[who]['transcript']}  [WER {r['wer']:.2f}, CER {r['cer']:.2f}]")
        print(f"  Prism {record['prism']['same_meaning']:.3f} | {sound['duration_s']} s | "
              f"generated in {record['generation_s']} s | audio flags: "
              f"{', '.join(sound['flags']) or 'none'} | warnings: {record['warnings'] or 'none'}")


WORD_QUESTIONS = {"Every word correct?": ["yes", "no", "unsure"], "What was wrong (optional)": None}


def listening_page(args, plan, tags):
    """Expressive clips hide the text too. Pronunciation clips show it, to check the words."""
    clips = [c for c in plan if c["prompt"]["suite"] == args.suite]
    questions = tags.get("questions") if args.suite == "expressive" else WORD_QUESTIONS
    if not clips or not questions:
        sys.exit(f"No {args.suite} clips, or no questions for them in the tags file.")
    items = [(synth.clip_key(c), synth.paths(c)[0],
              None if args.suite == "expressive" else c["plain"]) for c in clips]
    print("Open:", label.build(items, questions, config.ROOT / "private" / "listening", args.batch))


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(prog="tts_probe")
    parser.add_argument("command", choices=["run", "report", "label"])
    parser.add_argument("--prompts", nargs="+", type=Path,
                        default=[config.ROOT / "data" / "pronunciation.jsonl"])
    parser.add_argument("--models", nargs="+", default=["flash"], choices=["flash", "latest"])
    parser.add_argument("--takes", type=int, default=1)
    parser.add_argument("--workers", type=int, default=4, help="API calls at once")
    parser.add_argument("--dry-run", action="store_true", help="show the cost; call nothing")
    parser.add_argument("--no-whisper", action="store_true")
    parser.add_argument("--allow-cpu", action="store_true", help="let Whisper use the CPU")
    parser.add_argument("--latest-rate", type=float, default=config.ASSUMED_LATEST_PER_1K_CHARS,
                        help="assumed rupees per 1,000 characters for the latest model")
    parser.add_argument("--suite", default="expressive", choices=["expressive", "pronunciation"],
                        help="which clips go on the listening page")
    parser.add_argument("--batch", default="pilot", help="name of the listening page")
    args = parser.parse_args()

    tags = prompts.load_tags()
    plan = prompts.clips(prompts.load(args.prompts, tags), args.models, args.takes, tags)
    if args.command == "run":
        estimate(plan, args.latest_rate)
        if args.dry_run:
            return
        missing = sorted({c["model"] for c in plan} - config.MODELS.keys())
        if missing:
            sys.exit(f"Not configured in .env: {', '.join(missing)}")
        run(args, plan)
    if args.command == "label":
        listening_page(args, plan, tags)
    else:
        report(plan)
