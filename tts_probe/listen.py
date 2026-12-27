"""Two independent listeners: Saaras v4 (API) and Whisper turbo (local)."""
import os
import sys

from . import config
from .synth import with_retries

_dll_handles = []


def saaras(client, wav, language_code):
    def call():
        with wav.open("rb") as f:
            return client.speech_to_text.transcribe(
                file=(wav.name, f, "audio/wav"), model="saaras:v4", mode="verbatim",
                language_code=language_code,
                request_options={"timeout_in_seconds": 90, "max_retries": 0})

    response = with_retries(call)
    return {"transcript": response.transcript, "request_id": response.request_id}


def word_times(client, wav, language_code):
    """When each word was spoken, used to split a clip into its sentences."""
    def call():
        with wav.open("rb") as f:
            return client.speech_to_text.transcribe(
                file=(wav.name, f, "audio/wav"), model="saaras:v4", mode="verbatim",
                language_code=language_code, timestamp_granularity="word",
                request_options={"timeout_in_seconds": 90, "max_retries": 0})

    return [{"text": w.text, "start": w.start, "end": w.end} for w in with_retries(call).words or []]


def prism(client, source, transcript):
    response = with_retries(lambda: client.decisions.create(
        model="sarvam-prism",
        state={"source": source, "transcript": transcript},
        questions={"same_meaning": {
            "type": "noul",
            "instructions": "Does the transcript say the same thing as the source? Ignore "
                            "spelling, script, punctuation and digits versus number words.",
        }},
        request_options={"timeout_in_seconds": 90, "max_retries": 0}))
    return {"same_meaning": round(response.answers["same_meaning"].noul, 4),
            "input_tokens": response.usage.input_tokens}


class Whisper:
    """Whisper turbo on the GPU. The CPU is used only when asked for, and is always recorded."""

    def __init__(self, allow_cpu=False):
        if sys.platform == "win32":  # make the pip-installed CUDA libraries findable
            for folder in (config.ROOT / ".venv/Lib/site-packages/nvidia").glob("*/bin"):
                _dll_handles.append(os.add_dll_directory(str(folder)))
                os.environ["PATH"] = f"{folder}{os.pathsep}{os.environ['PATH']}"
        from faster_whisper import WhisperModel

        self.device, self.compute = "cuda", "int8_float16"
        try:
            self.model = WhisperModel("turbo", device=self.device, compute_type=self.compute)
        except (RuntimeError, ValueError) as error:
            if not allow_cpu:
                raise
            print(f"WARNING: GPU failed ({error}); Whisper is running on the CPU.", flush=True)
            self.device, self.compute = "cpu", "int8"
            self.model = WhisperModel("turbo", device=self.device, compute_type=self.compute)

    def transcribe(self, wav, language_code):
        segments, _ = self.model.transcribe(
            str(wav), language=language_code.split("-")[0], condition_on_previous_text=False)
        text = "".join(s.text for s in segments).strip()
        return {"transcript": text, "device": self.device, "compute_type": self.compute}
