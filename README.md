# Indic TTS Probe

A reproducible test of whether an Indian-language text-to-speech model says the words it was given,
in Hindi, Indian English and Hinglish.

Built for the Sarvam AI Year-End Hackathon (Beta Testers track), 25–30 December 2026.

**Status: day 1.** The pipeline works from end to end on the first 5 pronunciation prompts.
The full prompt set, listening results, findings and website are still to come.

## How it works

1. **Speak.** Bulbul generates each prompt over REST as 24 kHz WAV.
2. **Listen.** Two independent recognisers transcribe it: Saaras v4 (verbatim) and a local
   Whisper turbo.
3. **Score.** The transcripts are normalised and compared with the source. Reviewed spelling pairs
   (order / ऑर्डर) and valid ways of reading a number count as correct. There is no fuzzy matching.
4. **Judge meaning.** Prism gives the probability that the transcript says the same thing.
5. **Check the audio** for clipping, DC offset, long pauses and abrupt endings.
6. **Confirm by ear.** The scores only say who is *suspected* of a mistake:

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

## Contributing

Run `git config core.hooksPath .githooks` once. Before every push, `scripts/check_private.py` then
scans files and the whole Git history for the terms listed in `private/private_terms.txt`, which
Git ignores. It blocks the push if it finds one, or if that list is missing.
