"""Command line: python -m tts_probe run --dry-run"""
import argparse
import json
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from statistics import median

from . import audio, config, draft, label, listen, prompts, score, synth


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
    todo = [c for c in plan if "whisper" not in saved(c)
            and c["prompt"]["language_code"] in config.WHISPER_LANGUAGES]
    if todo and not args.no_whisper:
        whisper = listen.Whisper(allow_cpu=args.allow_cpu)
        for clip in todo:
            wav, out = synth.paths(clip)
            record = saved(clip)
            record["whisper"] = whisper.transcribe(wav, record["language_code"])
            synth.write_json(out, record)
        print(f"Whisper finished on {whisper.device}.", flush=True)


def judge(clip, record, table):
    """Score a clip's saved transcripts. Returns (results by listener, verdict)."""
    results = {who: score.score(clip["plain"], record[who]["transcript"],
                                clip["prompt"]["spoken_checks"], table)
               for who in ("saaras", "whisper") if who in record}
    if len(results) == 2:
        return results, score.attribute(results["saaras"]["match"], results["whisper"]["match"])
    if clip["prompt"]["language_code"] in config.WHISPER_LANGUAGES:
        return results, "Whisper has not run"
    return results, ("pass (one listener)" if results["saaras"]["match"]
                     else "differs (one listener)")


def draft_follow_ups(args, prompt_list):
    prompt = next((p for p in prompt_list if p["id"] == args.like), None)
    if not prompt or not args.mistake:
        sys.exit("draft needs --like PROMPT_ID and --mistake 'what went wrong'")
    drafts = draft.follow_ups(config.client(), prompt, args.mistake, args.count)
    print(f"{len(drafts)} drafts from Sarvam 105B. Review them before adding any to data/:")
    for text in drafts:
        print(f"  {text}")


def report(plan):
    """Score saved transcripts. Scores are recomputed each time, so rule changes reach every clip."""
    table, totals = score.load_equivalents(), Counter()
    for clip in plan:
        record = saved(clip)
        name = f"{clip['prompt']['id']} | {clip['model']} | {clip['version']} | take {clip['take']}"
        if "saaras" not in record:
            print(f"\n{name}\n  not run yet")
            continue
        results, verdict = judge(clip, record, table)
        totals[clip["model"], verdict] += 1
        sound = audio.measure(*audio.read(synth.paths(clip)[0]), clip["plain"])
        print(f"\n{name}\n  {verdict}\n  source:  {clip['plain']}")
        for who, r in results.items():
            print(f"  {who + ':':8} {record[who]['transcript']}  [WER {r['wer']:.2f}, CER {r['cer']:.2f}]")
        print(f"  Prism {record['prism']['same_meaning']:.3f} | {sound['duration_s']} s | "
              f"generated in {record['generation_s']} s | audio flags: "
              f"{', '.join(sound['flags']) or 'none'} | warnings: {record['warnings'] or 'none'}")
    print("\nSummary")
    for (model, verdict), n in sorted(totals.items()):
        print(f"  {model}: {n} x {verdict}")


def compare(plan):
    """Median change from the untagged clip, for each tag."""
    twins = {(c["prompt"]["id"], c["take"]): c for c in plan if c["version"] == "untagged"}
    changes = {}
    for clip in plan:
        twin = twins.get((clip["prompt"]["id"], clip["take"]))
        if clip["version"] == "tagged" and twin:
            pair = [audio.features(*audio.read(synth.paths(c)[0]), c["plain"]) for c in (clip, twin)]
            if all(pair):
                changes.setdefault(clip["prompt"]["tag"], []).append(audio.compare(*pair))
    for tag, rows in changes.items():
        keys = sorted({k for row in rows for k in row})
        middle = {k: median(row[k] for row in rows if k in row) for k in keys}
        print(f"{tag} ({len(rows)} pairs): " + ", ".join(f"{k} {v:+.2f}" for k, v in middle.items()))


def fade(plan):
    """How sentences 2 and 3 differ from the tagged first one, with and without a closing tag."""
    clips = [c for c in plan if c["prompt"].get("group") in ("fade", "close") and "saaras" in saved(c)]
    todo = [c for c in clips if "words" not in saved(c)]
    client = config.client() if todo else None
    for clip in todo:
        wav, out = synth.paths(clip)
        words = listen.word_times(client, wav, clip["prompt"]["language_code"])
        synth.write_json(out, saved(clip) | {"words": words})
    changes = {}
    for clip in clips:
        samples, rate = audio.read(synth.paths(clip)[0])
        words, source = saved(clip)["words"], clip["plain"].split()
        if len(words) == len(source):  # Saaras can leave out full stops, so use the prompt's own
            words = [w | {"text": text} for w, text in zip(words, source)]
        parts = [audio.features(samples[int(start * rate):int(end * rate)], rate, text)
                 for text, start, end in audio.sentences(words)]
        name = f"{clip['prompt']['id']} take {clip['take']}"
        if len(parts) != len(audio.sentences([{"text": w, "start": 0, "end": 0} for w in source])):
            print(f"skipped {name}: the transcript splits into {len(parts)} sentences")
            continue
        for number, part in enumerate(parts[1:], 2):
            changes.setdefault((clip["prompt"]["tag"], clip["prompt"]["group"], number), []).append(
                audio.compare(part, parts[0]))
    for (tag, group, number), rows in sorted(changes.items()):
        keys = sorted({k for row in rows for k in row})
        middle = {k: median(row[k] for row in rows if k in row) for k in keys}
        print(f"{tag} {group}, sentence {number} minus 1 ({len(rows)} clips): "
              + ", ".join(f"{k} {v:+.2f}" for k, v in middle.items()))


WORD_QUESTIONS = {"Every word correct?": ["yes", "no", "unsure"], "What was wrong (optional)": None}


def listening_page(args, plan, tags):
    """Expressive clips hide the text too. Pronunciation clips show it, to check the words."""
    clips = [c for c in plan if c["prompt"]["suite"] == args.suite]
    if args.group:
        clips = [c for c in clips if c["prompt"].get("group") in args.group]
    if args.suite == "expressive":  # one untagged take per line is enough to hide the tags
        clips = [c for c in clips if c["version"] == "tagged" or c["take"] == 1]
    name = "sentence_questions" if args.group and "core" not in args.group else "questions"
    questions = tags.get(name) if args.suite == "expressive" else WORD_QUESTIONS
    if not clips or not questions:
        sys.exit(f"No {args.suite} clips, or no questions for them in the tags file.")
    items = [(synth.clip_key(c), synth.paths(c)[0],
              None if args.suite == "expressive" else c["plain"]) for c in clips]
    print("Open:", label.build(items, questions, config.ROOT / "private" / "listening", args.batch))


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(prog="tts_probe")
    parser.add_argument("command", choices=["run", "draft", "report", "compare", "fade", "label"])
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
    parser.add_argument("--group", nargs="+", help="only these prompt groups on the page")
    parser.add_argument("--like", help="draft: id of a prompt with a confirmed mistake")
    parser.add_argument("--mistake", help="draft: what went wrong, in plain words")
    parser.add_argument("--count", type=int, default=10, help="draft: how many sentences")
    parser.add_argument("--batch", default="pilot", help="name of the listening page")
    args = parser.parse_args()

    tags = prompts.load_tags()
    loaded = prompts.load(args.prompts, tags)
    if args.command == "draft":
        draft_follow_ups(args, loaded)
        return
    plan = prompts.clips(loaded, args.models, args.takes, tags)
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
    elif args.command == "compare":
        compare(plan)
    elif args.command == "fade":
        fade(plan)
    else:
        report(plan)
