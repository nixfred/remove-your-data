# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Nick Newsom (@k7cfo) — https://github.com/k7cfo/remove-your-data
"""Reply files saved as UTF-32, UTF-16, UTF-8 with BOM, or cp1252 read like UTF-8. Synthetic only."""
from __future__ import annotations

import tempfile
import unittest
from datetime import date
from pathlib import Path

import test_ryd as support

ryd_reply = support.ryd._reply_module()

TEXT = (
    "Hello Sam Example,\n\nYour listing hasn’t been seen again: it has been removed "
    "from our site. The opt-out is complete.\n\nExample Broker\n"
)
EML = "From: Broker <privacy@example.com>\nSubject: Your request\n\n" + TEXT


class EncodingTests(unittest.TestCase):
    def read(self, name: str, data: bytes) -> tuple[str, str]:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / name
            path.write_bytes(data)
            return ryd_reply.read_message(path)

    def test_every_encoding_gives_the_same_text_and_class(self) -> None:
        variants = {
            "utf-8": TEXT.encode("utf-8"),
            "utf-8-sig": TEXT.encode("utf-8-sig"),
            "utf-16-le-bom": b"\xff\xfe" + TEXT.encode("utf-16-le"),
            "utf-16-be-bom": b"\xfe\xff" + TEXT.encode("utf-16-be"),
            "utf-32-le-bom": b"\xff\xfe\x00\x00" + TEXT.encode("utf-32-le"),
            "utf-32-be-bom": b"\x00\x00\xfe\xff" + TEXT.encode("utf-32-be"),
            "cp1252": TEXT.encode("cp1252"),
        }
        for label, data in variants.items():
            text, domain = self.read("reply.txt", data)
            self.assertEqual(text, TEXT, label)
            self.assertNotIn("\ufffd", text, label)
            self.assertEqual(ryd_reply.classify(text)["reply_class"], "removed", label)
            self.assertEqual(domain, "")

    def test_fixture_in_utf16_is_not_garbage(self) -> None:
        fixture = Path(__file__).parent / "fixtures" / "replies" / "removed.txt"
        want = fixture.read_text(encoding="utf-8")
        text, _ = self.read("removed.txt", b"\xff\xfe" + want.encode("utf-16-le"))
        self.assertEqual(text, want)
        self.assertEqual(ryd_reply.classify(text)["reply_class"], "removed")

    def test_bom_does_not_defeat_the_eml_sniff(self) -> None:
        for label, data in (
            ("utf-8-sig", EML.encode("utf-8-sig")),
            ("utf-16-le-bom", b"\xff\xfe" + EML.encode("utf-16-le")),
            ("utf-32-le-bom", b"\xff\xfe\x00\x00" + EML.encode("utf-32-le")),
        ):
            for fname in ("reply.txt", "reply.eml"):
                with self.subTest(label=label, fname=fname):
                    text, domain = self.read(fname, data)
                    self.assertEqual(domain, "example.com")
                    self.assertTrue(text.startswith("Subject: Your request"))
                    self.assertEqual(ryd_reply.classify(text)["reply_class"], "removed")

    def test_plain_utf8_eml_bytes_still_parse(self) -> None:
        text, domain = self.read("reply.eml", EML.encode("utf-8"))
        self.assertEqual(domain, "example.com")
        self.assertIn("removed", text)

    def test_decode_bytes_falls_back_to_cp1252(self) -> None:
        text, _ = ryd_reply._decode_bytes(b"caf\xe9 \x92")
        self.assertEqual(text, "caf\u00e9 \u2019")

    def test_evidence_saved_is_the_decoded_text(self) -> None:
        text, _ = self.read("reply.txt", b"\xff\xfe" + TEXT.encode("utf-16-le"))
        with tempfile.TemporaryDirectory() as tmp:
            saved = ryd_reply._save_evidence(Path(tmp), text, date(2026, 3, 1))
            self.assertEqual(Path(saved).read_text(encoding="utf-8"), TEXT)

    def test_oversized_utf16_file_still_rejected(self) -> None:
        data = b"\xff\xfe" + ("a" * (ryd_reply.MAX_REPLY_BYTES // 2 + 10)).encode("utf-16-le")
        self.assertGreater(len(data), ryd_reply.MAX_REPLY_BYTES)
        with self.assertRaises(ValueError) as ctx:
            self.read("big.txt", data)
        self.assertIn("2 MB", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
