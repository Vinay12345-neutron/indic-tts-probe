# Indic TTS Probe

A reproducible test of whether an Indian-language text-to-speech model says the words it was given,
in Hindi, Indian English and Hinglish.

Built for the Sarvam AI Year-End Hackathon (Beta Testers track), 25–30 December 2026.

**[Hear the results](https://vinay12345-neutron.github.io/indic-tts-probe/)**: every Bulbul v4 Flash
clip, playable, with what each listener heard.

**Status: day 2.** 40 pronunciation prompts in Hindi, Indian English and Hinglish, plus a small check
of nine more Indian languages. More listening, the findings and a video are still to come.

**First finding (Bulbul v4 Flash).** Clock times with minutes lose the word "बजे": "7:45 बजे" is spoken
as "सात बजकर पैंतालीस मिनट". Both listeners reported a difference in all 3 takes of 2 sentences, and in
8 of 8 follow-up sentences. Times on the hour, such as "9:00 बजे", kept it. One clip has been confirmed
by ear so far.

## Why

A voice can sound natural and still drop a word, or misread an amount, a time or a name. That matters
in a payment reminder or a delivery call. The first confirmed example: "6:30 बजे होगी" was spoken as
"छह बजकर तीस मिनट होगी". The meaning survived, but the word "बजे" did not.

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
python -m tts_probe draft --like pron_hing_num_04 --mistake '"बजे" was dropped'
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

- One voice per language and one take per prompt so far, so the results are counts, not rankings.
- One person does the listening.
- The nine extra languages have two prompts each, are heard only by Saaras, and have not been reviewed
  by native speakers.
- Both recognisers can be wrong, or can quietly correct a real mistake.

## Updating the site

`python scripts/export_public.py` rebuilds `site/` from saved Flash results. It never exports other models.
It needs the packages in `requirements-whisper.txt`.

## Contributing

Run `git config core.hooksPath .githooks` once. Before every push, `scripts/check_private.py` then
scans files and the whole Git history for the terms listed in `private/private_terms.txt`, which
Git ignores. It blocks the push if it finds one, or if that list is missing.
