import unittest

from tts_probe import latency


class Latency(unittest.TestCase):
    def test_header_is_not_audio(self):
        header = b"RIFF\x00\x00\x00\x00WAVEfmt " + b"\x00" * 20 + b"data\x00\x00\x00\x00"
        self.assertIsNone(latency.sound_start(header[:20]))
        self.assertIsNone(latency.sound_start(header))
        self.assertEqual(latency.sound_start(header + b"\x01\x02"), len(header))

    def test_summary(self):
        runs = [{"model": "flash", "transport": "stream", "at": "2026-12-27T00:00:00",
                 "total_s": n, "first_audio_s": n / 10} for n in (1, 2, 3, 4, 5)]
        row = latency.summarise(runs, [0.03, 0.04, 0.05])["results"][0]
        self.assertEqual(row["total_s"], {"median": 3, "iqr": [2, 4], "range": [1, 5]})
        self.assertEqual(row["first_audio_s"]["median"], 0.3)


if __name__ == "__main__":
    unittest.main()
