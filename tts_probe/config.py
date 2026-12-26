"""Model aliases, voices, prices and paths. Private values come from .env, never from here."""
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
AUDIO = ROOT / "audio"
RESULTS = ROOT / "raw_results"
EQUIVALENTS = ROOT / "data" / "equivalents.json"
TAGS_FILE = ROOT / "data" / "tags.json"

load_dotenv(ROOT / ".env")

MODELS = {"flash": "bulbul:v4-flash"}
if (os.getenv("LATEST_TTS_MODEL") or "").strip():
    MODELS["latest"] = os.environ["LATEST_TTS_MODEL"].strip()

VOICES = {
    "hi-IN": "aparna_hi_customer",
    "en-IN": "aparna_en_companion",
    "bn-IN": "roopa_bn_conversational",
    "gu-IN": "bhavik_gu_conversation",
    "kn-IN": "chaitra_kn_conversation",
    "ml-IN": "anagha_ml_companion",
    "mr-IN": "ishita_mr_conversational",
    "od-IN": "aparna_hi_customer",  # no Odia voice in the public Flash guide; any voice can speak it
    "pa-IN": "anand_pa_conversation",
    "ta-IN": "gokul_ta_narration",
    "te-IN": "kavitha_te_conversation",
}
# The usual Malayalam voice did not work with the latest model, so it borrows another.
MODEL_VOICES = {("latest", "ml-IN"): "aparna_hi_customer"}
# Whisper turbo is only used where it is a credible second opinion.
WHISPER_LANGUAGES = {"hi-IN", "en-IN"}
SAMPLE_RATE = 24000
MAX_CHARS = 500  # including tags
# Sarvam's published Flash examples turn preprocessing on.
EXTRA_SETTINGS = {"flash": {"enable_preprocessing": True}}

# Rupees. The price of the latest model is not known, so it is always shown as an assumption.
FLASH_PER_1K_CHARS = 2.00
SAARAS_PER_MINUTE = 0.49
PRISM_PER_1M_TOKENS = 4.00
TRANSLITERATE_PER_1K_CHARS = 2.00
ASSUMED_LATEST_PER_1K_CHARS = 3.00


def client():
    from sarvamai import SarvamAI

    key = (os.getenv("SARVAM_API_KEY") or "").strip()
    if not key:
        sys.exit("SARVAM_API_KEY is empty. Copy .env.example to .env and add your key.")
    return SarvamAI(api_subscription_key=key, timeout=90)
