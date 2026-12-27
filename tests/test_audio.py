import unittest

import numpy as np

from tts_probe import audio

RATE = 24000
T = np.arange(RATE) / RATE


class Audio(unittest.TestCase):
    def tone(self, hz, level=0.3):
        return level * sum(np.sin(2 * np.pi * hz * k * T) / k for k in (1, 2, 3))

    def test_pitch_and_voicing(self):
        self.assertAlmostEqual(audio.features(self.tone(200), RATE, "abc")["pitch_hz"], 200, delta=3)
        noise = np.random.default_rng(1).normal(0, 0.1, RATE)
        self.assertLess(audio.features(noise, RATE, "abc")["voiced_share"], 0.1)

    def test_compare(self):
        a, b = (audio.features(self.tone(hz, lv), RATE, "abc") for hz, lv in ((400, 0.2), (200, 0.1)))
        change = audio.compare(a, b)
        self.assertAlmostEqual(change["pitch_semitones"], 12, delta=0.5)
        self.assertAlmostEqual(change["loudness_db"], 6, delta=0.3)

    def test_sentences(self):
        words = [{"text": w, "start": i, "end": i + 0.5} for i, w in enumerate("काम हुआ। It is done.".split())]
        self.assertEqual(audio.sentences(words), [("काम हुआ।", 0, 1.5), ("It is done.", 2, 4.5)])
        self.assertEqual(audio.sentences([]), [])

    def test_defects(self):
        self.assertEqual(audio.measure(np.zeros(RATE), RATE, "a")["flags"], ["no sound"])
        gap = np.concatenate([self.tone(200), np.zeros(RATE), self.tone(200), np.zeros(2400)])
        self.assertEqual(audio.measure(gap, RATE, "a")["flags"], ["pause over 0.8 s"])
        self.assertIn("clipping", audio.measure(np.ones(RATE), RATE, "a")["flags"])


if __name__ == "__main__":
    unittest.main()
