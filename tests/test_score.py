import unittest

from tts_probe import draft, prompts, score

SOURCE = "आपका order 2 दिन में deliver हो जाएगा।"
FAKE_TAGS = {"emotion": ["wink"], "sound": ["BEEP"]}


class Scoring(unittest.TestCase):
    table = score.load_equivalents()

    def check(self, heard, source=SOURCE, checks=()):
        return score.score(source, heard, list(checks), self.table)

    def test_real_correct_transcripts_pass(self):
        # Real output for one correct clip: Saaras v4 verbatim, then Whisper turbo.
        self.assertTrue(self.check("आपका ऑर्डर दो दिन में डिलीवर हो जाएगा।")["match"])
        self.assertTrue(self.check("आपका order दो दिन में डिलिवर हो जाएगा.")["match"])

    def test_wrong_words_fail(self):
        # Whisper small got "order" and "दो" wrong; this reconstructs that kind of error.
        result = self.check("आपका ओडर तो दिन में डिलिवर हो जाएगा")
        self.assertFalse(result["match"])
        self.assertEqual(result["wer"], 0.25)
        self.assertFalse(self.check("आपका order तीन दिन में deliver हो जाएगा।")["match"])
        self.assertFalse(self.check("आपका order 2 दिन में deliver")["match"])
        self.assertFalse(self.check("")["match"])

    def test_spoken_checks(self):
        source = "Code 482910 at 6:30"
        checks = [{"span": "482910", "accepted": ["four eight two nine one zero"]},
                  {"span": "6:30", "accepted": ["six thirty"]}]
        self.assertTrue(self.check("code four eight two nine one zero at six thirty.", source, checks)["match"])
        self.assertTrue(self.check("Code 482910 at 6.30", source, checks)["match"])
        wrong = self.check("code four eight two nine one zero at six thirteen", source, checks)
        self.assertFalse(wrong["match"])
        self.assertEqual(wrong["failed_checks"], ["6:30"])

    def test_normaliser(self):
        self.assertEqual(score.basic_tokens("₹1,50,000, don't!"), ["₹", "150000", "dont"])
        self.assertEqual(score.basic_tokens("फ़ोन हाँ"), score.basic_tokens("फोन हां"))
        self.assertNotEqual(score.basic_tokens("बड़ा"), score.basic_tokens("बडा"))
        self.assertEqual(score.basic_tokens("ज़रूर"), score.basic_tokens("ज\u093cरूर"))

    def test_differences(self):
        result = self.check("आपका ऑर्डर तीन दिन में deliver हो")
        self.assertEqual(score.differences(result), [("2", "तीन"), ("जाएगा", "")])

    def test_attribution(self):
        self.assertEqual(score.attribute(True, True), "pass")
        self.assertEqual(score.attribute(False, False), "suspected TTS error")


class Tags(unittest.TestCase):
    def test_only_supported_tags_are_removed(self):
        self.assertEqual(prompts.strip_tags("<wink>Hi.</wink> [BEEP] Bye", FAKE_TAGS), "Hi. Bye")
        self.assertEqual(prompts.strip_tags("<b>Hi</b>", FAKE_TAGS), "<b>Hi</b>")

    def prompt(self, **changes):
        return {"id": "x_1", "suite": "expressive", "language_code": "en-IN", "mix": "english",
                "tag": "wink", "text": "<wink>Hi", "spoken_checks": [], **changes}

    def test_validation(self):
        prompts.validate(self.prompt(), FAKE_TAGS)
        for bad in ({"text": "Hi"}, {"tag": None}, {"text": "<wink><b>Hi"},
                    {"text": "<wink>" + "a" * 500}, {"language_code": "fr-FR"},
                    {"spoken_checks": [{"span": "42", "accepted": ["forty two"]}]}):
            with self.assertRaises(ValueError, msg=str(bad)):
                prompts.validate(self.prompt(**bad), FAKE_TAGS)

    def test_plan_pairs_tagged_with_untagged(self):
        plan = prompts.clips([self.prompt()], ["flash", "latest"], 2, FAKE_TAGS)
        self.assertEqual([(c["model"], c["version"], c["text"]) for c in plan],
                         [("latest", "tagged", "<wink>Hi")] * 2 + [("latest", "untagged", "Hi")] * 2)
        self.assertEqual(prompts.clips([self.prompt()], ["flash"], 1, FAKE_TAGS), [])


class Drafts(unittest.TestCase):
    def test_parse_keeps_only_usable_sentences(self):
        reply = 'Here: ["Train 5:30 बजे आएगी।", "old", "Train  5:30 बजे आएगी।", "<b>x</b>", 3, ""]'
        self.assertEqual(draft.parse(reply, "old"), ["Train 5:30 बजे आएगी।"])
        self.assertEqual(draft.parse("sorry", "old"), [])
        self.assertEqual(draft.parse("[broken", "old"), [])


if __name__ == "__main__":
    unittest.main()
