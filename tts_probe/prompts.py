"""Load and validate prompts, and remove tags."""
import json
import re

from . import config

REQUIRED = {"id", "suite", "language_code", "mix", "tag", "text", "spoken_checks"}


def load_tags(path=None):
    path = path or config.TAGS_FILE
    if not path.exists():
        return {"emotion": [], "sound": []}
    return json.loads(path.read_text(encoding="utf-8"))


def tag_pattern(tags):
    parts = [rf"</?{re.escape(t)}>" for t in tags["emotion"]]
    parts += [rf"\[{re.escape(t)}\]" for t in tags["sound"]]
    return re.compile("|".join(parts), re.IGNORECASE) if parts else None


def strip_tags(text, tags):
    """Remove only the supported tags. Any other markup is left for validate() to reject."""
    pattern = tag_pattern(tags)
    if pattern:
        text = pattern.sub(" ", text)
    return re.sub(r"\s+", " ", text).strip()


def validate(prompt, tags):
    pid = prompt.get("id", "?")
    missing = REQUIRED - prompt.keys()
    if missing:
        raise ValueError(f"{pid}: missing {sorted(missing)}")
    if not re.fullmatch(r"[a-z0-9_]+", pid):
        raise ValueError(f"{pid}: ids use a-z, 0-9 and _ only")
    if prompt["language_code"] not in config.VOICES:
        raise ValueError(f"{pid}: no voice for {prompt['language_code']}")
    if len(prompt["text"]) > config.MAX_CHARS:
        raise ValueError(f"{pid}: over {config.MAX_CHARS} characters including tags")
    plain = strip_tags(prompt["text"], tags)
    if re.search(r"[<>\[\]]", plain):
        raise ValueError(f"{pid}: contains markup that is not a supported tag")
    if bool(prompt["tag"]) != (plain != prompt["text"]):
        raise ValueError(f"{pid}: 'tag' does not agree with the text")
    for check in prompt["spoken_checks"]:
        if plain.count(check["span"]) != 1 or not check["accepted"]:
            raise ValueError(f"{pid}: span {check['span']!r} must occur once, with readings")


def load(paths, tags):
    prompts, seen = [], set()
    for path in paths:
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            prompt = json.loads(line)
            validate(prompt, tags)
            if prompt["id"] in seen:
                raise ValueError(f"duplicate id {prompt['id']}")
            seen.add(prompt["id"])
            prompts.append(prompt)
    return prompts


def clips(prompts, models, takes, tags):
    """Plan the clips. Expressive prompts run on the latest model only, tagged and untagged."""
    plan = []
    for p in prompts:
        targets = ["latest"] if p["suite"] == "expressive" else models
        plain = strip_tags(p["text"], tags)
        for model in targets:
            if model not in models:
                continue
            versions = [("tagged", p["text"])] if p["tag"] else []
            if p.get("untagged", True):
                versions.append(("untagged", plain))
            for version, text in versions:
                for take in range(1, takes + 1):
                    plan.append({"prompt": p, "model": model, "version": version,
                                 "text": text, "plain": plain, "take": take})
    return plan
