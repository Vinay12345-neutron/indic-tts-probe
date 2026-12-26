"""Export Flash results to site/. Results from any other model are never exported.

Ear checks come from data/ear_checks.json: {"prompt_id": {"correct": true, "note": "..."}}.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from tts_probe import audio, cli, config, prompts, score, synth  # noqa: E402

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


def main():
    files = [ROOT / "data" / f"{name}.jsonl" for name in ("pronunciation", "followups", "multilingual")]
    plan = prompts.clips(prompts.load(files, prompts.load_tags()), ["flash"], 3, prompts.load_tags())
    repeats, plan = [c for c in plan if c["take"] > 1], [c for c in plan if c["take"] == 1]
    ears = json.loads((ROOT / "data" / "ear_checks.json").read_text(encoding="utf-8"))
    table, rows, wanted = score.load_equivalents(), [], set()
    (config.ROOT / "site" / "audio").mkdir(parents=True, exist_ok=True)
    for clip in plan:
        record, p = cli.saved(clip), clip["prompt"]
        if "saaras" not in record or record["model"] != "flash":
            print(f"skipped {p['id']}: not run yet")
            continue
        results, _ = cli.judge(clip, record, table)
        wrong = sum(not r["match"] for r in results.values())
        auto = "pass" if not wrong else "both" if wrong == 2 else "one" if len(results) == 2 else "single"
        takes = [not any(r["match"] for r in results.values())]
        for other in repeats:
            again = cli.saved(other) if other["prompt"]["id"] == p["id"] else {}
            if "saaras" in again and (len(results) == 1 or "whisper" in again):
                heard, _ = cli.judge(other, again, table)
                takes.append(not any(r["match"] for r in heard.values()))
        ear = ears.get(p["id"])
        mp3 = ROOT / "site" / "audio" / f"{p['id']}.mp3"
        wanted.add(mp3)
        if not mp3.exists() or mp3.stat().st_mtime < synth.paths(clip)[0].stat().st_mtime:
            to_mp3(synth.paths(clip)[0], mp3)
        sent = {k: v for k, v in synth.request_settings(clip).items()}
        settings = ",\n".join(f"    {k}={v!r}" for k, v in sent.items())
        rows.append({
            "id": p["id"], "text": clip["plain"], "lang": p["language_code"],
            "language": "Hinglish" if p["mix"] == "hinglish" else LANGUAGES[p["language_code"][:2]],
            "category": p["category"], "auto": auto,
            "takes": f"Every listener differs in {sum(takes)} of {len(takes)} takes" if len(takes) > 1 else "", "heard": bool(ear),
            "result": ("heard_ok" if ear["correct"] else "confirmed") if ear else auto,
            "ear_note": (ear or {}).get("note", ""),
            "saaras": record["saaras"]["transcript"],
            "whisper": record.get("whisper", {}).get("transcript", ""),
            "differs": {who: score.differences(r) for who, r in results.items() if not r["match"]},
            "drafted_by": p.get("drafted_by", ""),
            "prism": record["prism"]["same_meaning"],
            "flags": audio.measure(*audio.read(synth.paths(clip)[0]), clip["plain"])["flags"],
            "audio": f"audio/{p['id']}.mp3",
            "repro": f'client.text_to_speech.convert(\n    model="{config.MODELS["flash"]}",\n{settings},\n)',
        })
    for old in (ROOT / "site" / "audio").glob("*.mp3"):
        if old not in wanted:
            print(f"not part of this export, consider removing: {old.name}")
    (ROOT / "site" / "results.json").write_text(
        json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    print(f"Exported {len(rows)} Flash clips.")


if __name__ == "__main__":
    main()
