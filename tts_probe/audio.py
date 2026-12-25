"""Basic audio defect checks. Flags are prompts to listen, not proof of a fault."""
import wave

import numpy as np

FRAME_S = 0.02
SILENCE_DB = -45  # relative to the loudest frame


def read(path):
    with wave.open(str(path)) as w:
        if w.getsampwidth() != 2:
            raise ValueError(f"{path.name}: expected 16-bit audio")
        data = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(np.float64)
        return data.reshape(-1, w.getnchannels()).mean(axis=1) / 32768, w.getframerate()


def measure(samples, rate, text):
    size = int(rate * FRAME_S)
    frames = samples[: len(samples) // size * size].reshape(-1, size)
    if not len(frames) or not np.any(samples):
        return {"duration_s": round(len(samples) / rate, 3), "flags": ["no sound"]}
    rms = np.sqrt((frames ** 2).mean(axis=1))
    loud = np.flatnonzero(rms > rms.max() * 10 ** (SILENCE_DB / 20))
    pause = (int(np.diff(loud).max(initial=1)) - 1) * FRAME_S
    result = {
        "duration_s": round(len(samples) / rate, 3),
        "peak": round(float(np.abs(samples).max()), 4),
        "clipped_samples": int((np.abs(samples) >= 0.999).sum()),
        "dc_offset": round(float(samples.mean()), 5),
        "longest_pause_s": round(pause, 2),
        "end_level": round(float(rms[-1] / rms.max()), 3),
        "s_per_char": round(len(samples) / rate / max(1, len(text)), 4),
    }
    checks = {
        "clipping": result["clipped_samples"] > 0,
        "DC offset": abs(result["dc_offset"]) > 0.01,
        "pause over 0.8 s": pause > 0.8,
        "loud cut-off at the end": result["end_level"] > 0.25,
    }
    return result | {"flags": [name for name, bad in checks.items() if bad]}
