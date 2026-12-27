"""Export results to site/. The early-access model appears only under its public description.

Ear checks come from data/ear_checks.json: word checks by model and prompt, and what was heard in
each tagged and untagged emotion clip.
"""
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from tts_probe import audio, cli, config, prompts, score, synth  # noqa: E402

MODEL_NAMES = {"flash": "Bulbul v4 Flash", "latest": "Sarvam's latest TTS model"}
LANGUAGES = {"hi": "Hindi", "en": "Indian English", "bn": "Bengali", "gu": "Gujarati", "kn": "Kannada",
             "ml": "Malayalam", "mr": "Marathi", "od": "Odia", "pa": "Punjabi", "ta": "Tamil",
             "te": "Telugu"}


def to_mp3(wav, mp3):
    """Re-encode from raw samples, so no metadata from the original file is carried over."""
    import av

    with av.open(str(wav)) as source, av.open(str(mp3), "w", format="mp3") as target:
        stream = target.add_stream("libmp3lame", rate=config.SAMPLE_RATE, layout="mono")
        stream.bit_rate = 64000
        for frame in source.decode(audio=0):
            frame.pts = None
            target.mux(stream.encode(frame))
        target.mux(stream.encode(None))


def publish_audio(clip, wanted):
    name = f"{clip['prompt']['id']}_{clip['model']}_{clip['version']}.mp3"
    wav, mp3 = synth.paths(clip)[0], ROOT / "site" / "audio" / name
    wanted.add(mp3)
    if not mp3.exists() or mp3.stat().st_mtime < wav.stat().st_mtime:
        to_mp3(wav, mp3)
    return f"audio/{name}"


def repro(clip):
    model = (repr(config.MODELS["flash"]) if clip["model"] == "flash"
             else 'os.environ["LATEST_TTS_MODEL"]')  # the private ID is never written out
    settings = "".join(f"    {k}={v!r},\n" for k, v in synth.request_settings(clip).items())
    return f"client.text_to_speech.convert(\n    model={model},\n{settings})"


def word_rows(ears, wanted):
    files = [ROOT / "data" / f"{n}.jsonl" for n in ("pronunciation", "followups", "workarounds", "multilingual")]
    tags, table, rows = prompts.load_tags(), score.load_equivalents(), []
    everything = prompts.clips(prompts.load(files, tags), list(MODEL_NAMES), 3, tags)
    for clip in (c for c in everything if c["take"] == 1):
        record, p = cli.saved(clip), clip["prompt"]
        if "saaras" not in record:
            print(f"skipped {p['id']} {clip['model']}: not run yet")
            continue
        results, _ = cli.judge(clip, record, table)
        wrong = sum(not r["match"] for r in results.values())
        auto = "pass" if not wrong else "both" if wrong == 2 else "one" if len(results) == 2 else "single"
        takes = [not any(r["match"] for r in results.values())]
        for other in everything:
            if other["take"] > 1 and (other["prompt"]["id"], other["model"]) == (p["id"], clip["model"]):
                again = cli.saved(other)
                if "saaras" in again and (len(results) == 1 or "whisper" in again):
                    heard, _ = cli.judge(other, again, table)
                    takes.append(not any(r["match"] for r in heard.values()))
        ear = ears[clip["model"]].get(p["id"])
        rows.append({
            "model": MODEL_NAMES[clip["model"]], "text": clip["plain"], "lang": p["language_code"],
            "language": "Hinglish" if p["mix"] == "hinglish" else LANGUAGES[p["language_code"][:2]],
            "category": p["category"], "auto": auto, "heard": bool(ear),
            "result": ("heard_ok" if ear["correct"] else "confirmed") if ear else auto,
            "ear_note": (ear or {}).get("note", ""),
            "takes": f"Every listener differs in {sum(takes)} of {len(takes)} takes" if len(takes) > 1 else "",
            "saaras": record["saaras"]["transcript"],
            "whisper": record.get("whisper", {}).get("transcript", ""),
            "differs": {who: score.differences(r) for who, r in results.items() if not r["match"]},
            "drafted_by": p.get("drafted_by", ""), "prism": record["prism"]["same_meaning"],
            "flags": audio.measure(*audio.read(synth.paths(clip)[0]), clip["plain"])["flags"],
            "audio": publish_audio(clip, wanted), "repro": repro(clip),
        })
    return rows


def fix_counts():
    """Across every take of the fixed sentences: correct for Saaras, and "पर" heard by both."""
    tags, table = prompts.load_tags(), score.load_equivalents()
    plan = prompts.clips(prompts.load([ROOT / "data" / "workarounds.jsonl"], tags), list(MODEL_NAMES), 3, tags)
    records = [(c, cli.saved(c)) for c in plan]
    done = [(c, r) for c, r in records if "saaras" in r and "whisper" in r]
    return {"clips": len(done),
            "saaras_correct": sum(cli.judge(c, r, table)[0]["saaras"]["match"] for c, r in done),
            "both_heard_par": sum(all(re.search(r"मिनि?ट पर(?=\s|$)", r[who]["transcript"])
                                      for who in ("saaras", "whisper")) for _, r in done)}


def emotion_rows(ears, wanted):
    """Only clips that have been judged blind are exported, so the listening test is not spoiled."""
    tags, rows = prompts.load_tags(), {}
    plan = prompts.clips(prompts.load([ROOT / "data" / "expressive_pilot.jsonl"], tags), ["latest"], 1, tags)
    for clip in plan:
        p, heard = clip["prompt"], ears["emotion"].get(clip["prompt"]["id"], {})
        if clip["version"] not in heard:
            continue
        row = rows.setdefault(p["id"], {
            "model": MODEL_NAMES["latest"], "tag": p["tag"], "text": p["text"], "lang": p["language_code"]})
        row[clip["version"]] = {"audio": publish_audio(clip, wanted), "heard": heard[clip["version"]]}
    return list(rows.values())


def stamp_versions():
    """Give the page's files a version from their contents, so browsers never mix old and new."""
    site = ROOT / "site"
    names = ("app.js", "style.css", "results.json")
    digest = hashlib.sha256(b"".join((site / n).read_bytes() for n in names)).hexdigest()[:10]
    page = (site / "index.html").read_text(encoding="utf-8")
    page = re.sub(r'"(app\.js|style\.css)(\?v=\w+)?"', rf'"\1?v={digest}"', page)
    (site / "index.html").write_text(page, encoding="utf-8", newline="\n")


def main():
    ears = json.loads((ROOT / "data" / "ear_checks.json").read_text(encoding="utf-8"))
    (ROOT / "site" / "audio").mkdir(parents=True, exist_ok=True)
    wanted = set()
    data = {"clips": word_rows(ears, wanted), "emotions": emotion_rows(ears, wanted),
            "fix": fix_counts()}
    speed = ROOT / "data" / "latency.json"
    if speed.exists():
        data["latency"] = json.loads(speed.read_text(encoding="utf-8"))
        for row in data["latency"]["results"]:
            row["model"] = MODEL_NAMES[row["model"]]
    for old in (ROOT / "site" / "audio").glob("*.mp3"):
        if old not in wanted:
            old.unlink()  # generated by an earlier export
    (ROOT / "site" / "results.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    stamp_versions()
    print(f"Exported {len(data['clips'])} word clips and {len(data['emotions'])} emotion pairs.")


if __name__ == "__main__":
    main()
