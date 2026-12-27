# Indic TTS Probe

A reproducible test of whether an Indian-language text-to-speech model says the words it was given,
in Hindi, Indian English and Hinglish.

Built for the Sarvam AI Year-End Hackathon (Beta Testers track), 25–30 December 2026.

**[Hear the results](https://vinay12345-neutron.github.io/indic-tts-probe/)**: playable clips from
**Sarvam's latest TTS model** (limited early access) and **Bulbul v4 Flash**, with what each listener heard.

**Languages tested (11):** Hindi, Indian English, Bengali, Gujarati, Kannada, Malayalam, Marathi, Odia,
Punjabi, Tamil and Telugu, plus Hindi-English mixes (Hinglish).

**Status: day 3.** Both models have spoken 40 pronunciation prompts in Hindi, Indian English and
Hinglish, 10 follow-up sentences, 16 tests of a fix, and a small check of nine more Indian languages. The full blind
listening test, the findings and a video are still to come.

## Findings so far

**Clock times, both models.** Times with minutes are reworded, but the new form is unfinished.
"7:45 बजे" is spoken as "सात बजकर पैंतालीस मिनट", a form that needs "पर" after it in these sentences,
and the voice does not add it. The meaning stays clear, so this is a minor grammar slip, but a
consistent one. Saaras heard the "पर" missing in all 60 clips with minutes (10 sentences, 3 takes,
2 models), and Whisper did not hear it in any of them either. By ear it
is confirmed in 10 of 10 Flash clips, and in the 1 clip from the latest model heard so far. Times on
the hour, such as "9:00 बजे", were read as written.

**The fix.** Type "7:05 पर" instead of "7:05 बजे", or write the time in words with "पर". Both
listeners heard the "पर" in 96 of 96 clips written this way (8 sentences, 2 fixes, 2 models, 3 takes).
Whisper still counts as differing on them, because it spells "बजकर" as "बच कर".

**Speed.** With HTTP streaming, a 109-character English prompt started playing after a median of 0.16 s
on Bulbul v4 Flash and 0.14 s on Sarvam's latest TTS model. Whole clips over REST took 0.80 s and 1.01 s.
That is 25 runs per model and method, from one home connection on 27 December 2026.

**Emotion tags, Sarvam's latest TTS model.** In a blind pilot, the requested emotion or sound was heard
in 5 of 5 tagged clips (happy, sad, whisper, shout and laugh; one take each). One untagged line also
sounded happy, because its words are cheerful, so the full test uses neutral wording.

**The listeners can be wrong too.** Three Flash clips that both listeners flagged sounded correct to a
person, which is why the ear check has the final say.

## Why

A voice can sound natural and still drop a word, or misread an amount, a time or a name. That matters
in a payment reminder or a delivery call. This tool
finds those cases, checks whether they repeat, and lets anyone hear them.

## How it works

1. **Speak.** Bulbul generates each prompt over REST as 24 kHz WAV.
2. **Listen.** Two independent recognisers transcribe it: Saaras v4 (verbatim) and a local
   Whisper turbo.
3. **Score.** The transcripts are normalised and compared with the source. Reviewed spelling pairs
   (order / ऑर्डर) and valid ways of reading a number count as correct. There is no fuzzy matching.
4. **Judge meaning.** Prism gives the probability that the transcript says the same thing.
5. **Check the audio** for clipping, DC offset, long pauses and abrupt endings.
6. **Confirm by ear.** The scores only say who is *suspected* of a mistake (see the table).
7. **Follow up.** For a confirmed mistake, Sarvam 105B drafts new sentences that could trigger it
   again. Someone reviews them and writes the accepted readings before any audio is made.

| | Whisper matches | Whisper differs |
|---|---|---|
| **Saaras matches** | pass | likely Whisper error |
| **Saaras differs** | suspected Saaras error | suspected TTS error |

## Setup

Python 3.13 is what this was built with.

```
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt            # core tool
.venv\Scripts\python -m pip install -r requirements-whisper.txt    # adds Whisper (NVIDIA GPU)
copy .env.example .env                                             # then add your Sarvam API key
```

On Linux or macOS use `.venv/bin/python` and `cp`.

## Use

```
python -m tts_probe run --dry-run       # calls, characters and cost; needs no API key
python -m tts_probe run                 # generate, transcribe and score
python -m tts_probe run --no-whisper    # without a GPU
python -m tts_probe run --prompts data/multilingual.jsonl   # nine more languages
python -m tts_probe run --prompts data/followups.jsonl      # follow-up tests
python -m tts_probe run --prompts data/workarounds.jsonl    # two ways to fix clock times
python -m tts_probe.latency --dry-run   # speed test; remove --dry-run to run it
python -m tts_probe draft --like pron_hing_num_04 --mistake '"पर" is missing after "मिनट"'
python -m tts_probe report              # score saved results again, without API calls
python -m unittest discover -s tests -t .
```

Finished clips and transcripts are saved and never paid for twice. Whisper stops if the GPU
fails; `--allow-cpu` lets it use the CPU, and every result records which device was used.

## Models

- **Bulbul v4 Flash** is public and runs by default, with preprocessing on, as in Sarvam's examples.
- **Sarvam's latest TTS model** is in limited early access. If your account has it, set
  `LATEST_TTS_MODEL` in `.env` and add `--models flash latest`.

All voices are AI-generated.

## Sarvam products used

| Product | Job |
|---|---|
| Bulbul | The voice being tested |
| Saaras v4 | Main listener |
| Sarvam Prism | Probability that the meaning survived |
| Sarvam 105B | Drafts follow-up sentences for a confirmed mistake |

## Limits

- One voice per language and one to three takes per prompt so far, so the results are counts, not rankings.
- One person does the listening.
- The nine extra languages have two prompts each, are heard only by Saaras, and have not been reviewed
  by native speakers.
- Both recognisers can be wrong, or can quietly correct a real mistake.

## Updating the site

`python scripts/export_public.py` rebuilds `site/` from saved results.
The early-access model appears only as "Sarvam's latest TTS model".
It needs the packages in `requirements-whisper.txt`.

## Contributing

Run `git config core.hooksPath .githooks` once. Before every push, `scripts/check_private.py` then
scans files and the whole Git history for the terms listed in `private/private_terms.txt`, which
Git ignores. It blocks the push if it finds one, or if that list is missing.
