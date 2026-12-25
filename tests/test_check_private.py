import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import check_private as cp


class PrivacyCheck(unittest.TestCase):
    patterns = cp.compile_terms(["acme:x9-secret", "<wink>"])

    def test_case_and_separator_variants(self):
        for text in ("acme:x9-secret", "ACME X9 Secret", "acme_x9.secret", "acmex9secret"):
            self.assertEqual(cp.find(self.patterns, text.encode()), [1], text)

    def test_markup_and_clean_text(self):
        self.assertEqual(cp.find(self.patterns, b"a <Wink> b"), [2])
        self.assertEqual(cp.find(self.patterns, b"acme makes x9 things, wink"), [])

    def test_binary_and_utf16(self):
        for enc in ("utf-16-le", "utf-16-be"):
            for prefix in (b"\x00\x01", b"\x00\x01\x02"):
                if enc == "utf-16-be" and len(prefix) % 2:
                    continue
                self.assertEqual(
                    cp.find(self.patterns, prefix + "acme:x9-secret".encode(enc)), [1]
                )
        self.assertEqual(cp.find(self.patterns, b"\xff\x00RIFFacme:x9-secret\x00"), [1])

    def test_missing_or_empty_terms_file_blocks(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "terms.txt"
            with self.assertRaises(SystemExit):
                cp.load_terms(path, Path(d) / ".env")
            path.write_text("# only a comment\n")
            with self.assertRaises(SystemExit):
                cp.load_terms(path, Path(d) / ".env")

    def test_env_values_are_blocked(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "terms.txt").write_text("one\n")
            (Path(d) / ".env").write_text("KEY=abc12345\nEMPTY=\n")
            terms = cp.load_terms(Path(d) / "terms.txt", Path(d) / ".env")
            self.assertEqual(terms, ["one", "abc12345"])


if __name__ == "__main__":
    unittest.main()
