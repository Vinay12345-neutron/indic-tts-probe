"""Word scoring: normalise, apply reviewed equivalents and spoken checks, then WER and CER."""
import difflib
import itertools
import json
import re
import unicodedata

from . import config

NUKTA = "\u093c"
# Spelling-only variation. The dots in ड़ and ढ़ mark different sounds, so they are kept.
NUKTA_OPTIONAL = re.compile(f"([कखगजफ]){NUKTA}")


def load_equivalents(path=None):
    groups = json.loads((path or config.EQUIVALENTS).read_text(encoding="utf-8"))
    table = {}
    for group in groups:
        forms = [tuple(basic_tokens(form)) for form in group]
        for form in forms:
            if table.get(form, forms[0]) != forms[0]:
                raise ValueError(f"{' '.join(form)!r} is in two equivalence groups")
            table[form] = forms[0]
    return table


def basic_tokens(text):
    text = unicodedata.normalize("NFD", text).lower()
    text = NUKTA_OPTIONAL.sub(r"\1", text).replace("\u0901", "\u0902")  # ँ -> ं
    text = re.sub(r"[\u200b-\u200d\ufeff]", "", text)
    text = re.sub(r"(?<=\d),(?=\d)", "", text)  # 1,50,000 -> 150000
    text = re.sub(r"(?<=\w)['’](?=\w)", "", text)  # don't -> dont
    # Keep letters, digits, combining marks and currency signs; the rest separates words.
    text = "".join(c if unicodedata.category(c)[0] in "LNM"
                   else f" {c} " if unicodedata.category(c) == "Sc" else " " for c in text)
    text = re.sub(r"([^\W\d_])(\d)|(\d)([^\W\d_])",
                  lambda m: " ".join(g for g in m.groups() if g), text)  # 6pm -> 6 pm
    return unicodedata.normalize("NFC", text).split()


def tokens(text, table):
    """Normalise, then replace every reviewed equivalent with its first form."""
    words, out, i = basic_tokens(text), [], 0
    longest = max(map(len, table), default=1)
    while i < len(words):
        for n in range(min(longest, len(words) - i), 0, -1):
            if tuple(words[i:i + n]) in table:
                out += table[tuple(words[i:i + n])]
                i += n
                break
        else:
            out.append(words[i])
            i += 1
    return out


def distance(a, b):
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        prev, row[0] = row[0], i
        for j, y in enumerate(b, 1):
            prev, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, prev + (x != y))
    return row[-1]


def readings(source, checks):
    """Every version of the source with each checked span as written or as an accepted reading."""
    if not checks:
        yield source
        return
    spans = [c["span"] for c in checks]
    pattern = re.compile("|".join(map(re.escape, sorted(spans, key=len, reverse=True))))
    for combo in itertools.product(*([c["span"], *c["accepted"]] for c in checks)):
        chosen = dict(zip(spans, combo))
        yield pattern.sub(lambda m: f" {chosen[m.group()]} ", source)


def score(source, transcript, checks, table):
    """Compare a tag-free source with a transcript, using the closest accepted reading."""
    heard = tokens(transcript, table)
    best = None
    for text in readings(source, checks):
        want = tokens(text, table)
        errors = distance(want, heard)
        chars = distance("".join(want), "".join(heard))
        if best is None or (chars, errors) < best[0]:
            best = ((chars, errors), want)
    (chars, errors), want = best
    joined = f" {' '.join(heard)} "
    failed = [c["span"] for c in checks if not any(
        f" {' '.join(tokens(r, table))} " in joined for r in [c["span"], *c["accepted"]])]
    return {
        "wer": round(errors / max(1, len(want)), 4),
        "cer": round(chars / max(1, len("".join(want))), 4),
        # Word spacing alone is not a mistake, so a match compares the text without spaces.
        "match": chars == 0,
        "failed_checks": failed if chars else [],
        "expected": " ".join(want),
        "heard": " ".join(heard),
    }


def differences(result):
    """List the words that differ, as (expected, heard) pairs."""
    want, heard = result["expected"].split(), result["heard"].split()
    steps = difflib.SequenceMatcher(None, want, heard, autojunk=False).get_opcodes()
    return [(" ".join(want[a:b]), " ".join(heard[c:d]))
            for kind, a, b, c, d in steps
            if kind != "equal" and "".join(want[a:b]) != "".join(heard[c:d])]


def attribute(saaras_match, whisper_match):
    """Suggest who made the mistake. Everything stays 'suspected' until someone listens."""
    return {
        (True, True): "pass",
        (True, False): "likely Whisper error, or Saaras corrected a real mistake",
        (False, True): "suspected Saaras error",
        (False, False): "suspected TTS error",
    }[bool(saaras_match), bool(whisper_match)]
