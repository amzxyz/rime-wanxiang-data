from pathlib import Path
import runpy
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from pypinyin import Style, lazy_pinyin, lookup_phrase_readings, polyphonic_phrases


GENERATOR = runpy.run_path(
    str(Path(__file__).resolve().parents[1] / "generate_polyphonic_phrases.py")
)
build_polyphonic_phrases = GENERATOR["build_polyphonic_phrases"]
write_polyphonic_phrases = GENERATOR["write_polyphonic_phrases"]


class PolyphonicPhrasesTest(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.phrases = self.root / "词组.dict.yaml"
        self.variants = self.root / "duoyin.dict.yaml"
        self.output = self.root / "polyphonic_phrases.json"

    def test_primary_first_and_repeated_readings_collapse(self):
        self.phrases.write_text(
            "重重\tzhòng zhòng\n山河\tshān hé\n重重\tchóng chóng\n",
            encoding="utf-8",
        )
        self.variants.write_text(
            "重重\tzhòng zhòng\t800\n重重\tchóng chóng\t3\n"
            "重重\tzhòng  zhòng\t160\n山河\tshān hé\t500\n",
            encoding="utf-8",
        )

        self.assertEqual(
            build_polyphonic_phrases(self.phrases, self.variants),
            {"重重": ["chóng chóng", "zhòng zhòng"]},
        )

    def test_alternatives_use_weight_then_source_order(self):
        self.phrases.write_text("", encoding="utf-8")
        self.variants.write_text(
            "得了\tdé liǎo\t30\n得了\tdé le\t40\n"
            "得了\tdé liǎo\t50\n得了\tde liǎo\t40\n"
            "独词\tdú cí\n断长\tduàn\t999\n",
            encoding="utf-8",
        )

        self.assertEqual(
            build_polyphonic_phrases(self.phrases, self.variants),
            {"得了": ["dé liǎo", "dé le", "de liǎo"]},
        )

    def test_exact_lookup_does_not_influence_normal_conversion(self):
        ordinary = lazy_pinyin("重重一击", style=Style.TONE)
        self.phrases.write_text("重重\tzhòng zhòng\n", encoding="utf-8")
        self.variants.write_text("重重\tchóng chóng\t480\n", encoding="utf-8")
        count = write_polyphonic_phrases(self.phrases, self.variants, self.output)

        self.assertEqual(count, 1)
        with patch.object(polyphonic_phrases, "_JSON_PATH", self.output):
            with patch.object(polyphonic_phrases, "_readings", None):
                self.assertEqual(lookup_phrase_readings("重重"), ("zhòng zhòng", "chóng chóng"))
                self.assertEqual(lookup_phrase_readings("重重一击"), ())
                self.assertEqual(lazy_pinyin("重重一击", style=Style.TONE), ordinary)


if __name__ == "__main__":
    unittest.main()
