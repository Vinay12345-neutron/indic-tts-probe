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


def features(samples, rate, text):
    """Pitch, loudness, speaking rate, voiced share and high-frequency share of one clip."""
    size, step = int(rate * 0.04), int(rate * 0.01)
    if len(samples) < size:
        return None
    frames = np.lib.stride_tricks.sliding_window_view(samples, size)[::step]
    rms = np.sqrt((frames ** 2).mean(axis=1))
    speech = frames[rms > rms.max() * 0.05] * np.hanning(size)
    spectrum = np.abs(np.fft.rfft(speech, 2 * size)) ** 2
    correlation = np.fft.irfft(spectrum)[:, :size]
    window = np.fft.irfft(np.abs(np.fft.rfft(np.hanning(size), 2 * size)) ** 2)[:size]
    low, high = int(rate / 450), int(rate / 70)
    normal = correlation[:, low:high] / correlation[:, :1] / (window[low:high] / window[0])
    voiced = normal.max(axis=1) > 0.6
    # The true period and its multiples score alike, so take the shortest strong one.
    first = (normal >= 0.9 * normal.max(axis=1, keepdims=True)).argmax(axis=1)[voiced]
    lags = np.arange(low, high)
    near = (lags >= low + first[:, None]) & (lags <= 1.15 * (low + first[:, None]))
    pitch = rate / lags[np.where(near, normal[voiced], -np.inf).argmax(axis=1)]
    frequency = np.fft.rfftfreq(2 * size, 1 / rate)
    letters = sum(c.isalnum() for c in text)
    return {
        "pitch_hz": round(float(np.median(pitch)), 1) if voiced.any() else None,
        "loudness_db": round(float(20 * np.log10(np.sqrt((speech ** 2).mean()) + 1e-9)), 1),
        "letters_per_s": round(letters / (len(speech) * step / rate), 1),
        "voiced_share": round(float(voiced.mean()), 3),
        "high_share": round(float(spectrum[:, frequency > 2000].sum() / spectrum.sum()), 3),
    }


def sentences(words):
    """Group timed words into (text, start, end), ending a sentence at . ? ! or the danda."""
    groups, current = [], []
    for word in words:
        current.append(word)
        if word["text"].rstrip("\"'”’").endswith((".", "?", "!", "।")):
            groups.append(current)
            current = []
    if current:
        groups.append(current)
    return [(" ".join(w["text"] for w in g), g[0]["start"], g[-1]["end"]) for g in groups]


def compare(tagged, untagged):
    """How a tagged clip differs from its untagged twin. Supports an ear check; proves nothing."""
    change = {k: round(tagged[k] - untagged[k], 3)
              for k in ("loudness_db", "letters_per_s", "voiced_share", "high_share")}
    if tagged["pitch_hz"] and untagged["pitch_hz"]:
        change["pitch_semitones"] = round(
            float(12 * np.log2(tagged["pitch_hz"] / untagged["pitch_hz"])), 1)
    return change
