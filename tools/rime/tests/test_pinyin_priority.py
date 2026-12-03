#!/usr/bin/env python3

from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "tools/rime/rime固定或用户词典刷新为带声调编码.py"
brush = runpy.run_path(str(SCRIPT))

from pypinyin.seg import mmseg


class PreferredPhrasesTest(unittest.TestCase):
    def test_long_phrase_wins_regardless_of_table_order(self):
        for order in (["朝花", "朝花夕拾"], ["朝花夕拾", "朝花"]):
            with self.subTest(order=order):
                preferred = brush["_PreferredPhrases"]()
                preferred.update(order)

                self.assertEqual(preferred.split("朝花夕拾"), ["朝花夕拾"])
                self.assertEqual(preferred.split("朝花夕逝"), ["朝花", "夕逝"])

    def test_longer_match_can_start_inside_a_shorter_match(self):
        preferred = brush["_PreferredPhrases"]()
        preferred.update(["第一", "一条街", "明月"])

        self.assertEqual(preferred.split("第一条街明月"), ["第", "一条街", "明月"])

    def test_equal_lengths_follow_table_order(self):
        for order, expected in (
            (["第一", "一条"], ["第一", "条"]),
            (["一条", "第一"], ["第", "一条"]),
        ):
            with self.subTest(order=order):
                preferred = brush["_PreferredPhrases"]()
                preferred.update(order)

                self.assertEqual(preferred.split("第一条"), expected)

    def test_repeated_entry_updates_reading_and_keeps_its_first_position(self):
        single, phrases = {}, {}
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "词组.dict.yaml"
            source.write_text("第一\tdì yī\n一条\tyì tiáo\n第一\tdì yí\n", encoding="utf-8")
            brush["_load_custom_pinyin_file"](source, single, phrases)

        preferred = brush["_PreferredPhrases"]()
        preferred.update(phrases)
        preferred.update(["第一"])
        self.assertEqual(phrases["第一"], [["dì"], ["yí"]])
        self.assertEqual(preferred.split("第一条"), ["第一", "条"])

    def test_unmatched_text_uses_builtin_segmentation(self):
        preferred = brush["_PreferredPhrases"]()
        preferred.update(["朝花", "朝花夕拾"])

        self.assertEqual(preferred.split("重庆银行"), "重庆银行")


class StrictSegmentationTest(unittest.TestCase):
    def test_dead_end_and_incomplete_tail_reuse_the_last_complete_word(self):
        phrases = {"朝花": [], "朝花夕拾": []}
        prefixes = mmseg.PrefixSet()
        prefixes.train(phrases)
        with patch.object(mmseg, "PHRASES_DICT", phrases):
            segmenter = mmseg.Seg(prefixes, no_non_phrases=True)

            self.assertEqual(list(segmenter.cut("朝花夕月")), ["朝花", "夕", "月"])
            self.assertEqual(list(segmenter.cut("朝花夕")), ["朝花", "夕"])
            self.assertEqual(list(segmenter.cut("朝花夕拾")), ["朝花夕拾"])

    def test_resumes_matching_after_one_character_when_no_word_matches(self):
        phrases = {"前后裔": [], "后人": [], "后门口": [], "门口": []}
        prefixes = mmseg.PrefixSet()
        prefixes.train(phrases)
        with patch.object(mmseg, "PHRASES_DICT", phrases):
            segmenter = mmseg.Seg(prefixes, no_non_phrases=True)

            self.assertEqual(list(segmenter.cut("前后人")), ["前", "后人"])
            self.assertEqual(list(segmenter.cut("后门")), ["后", "门"])


if __name__ == "__main__":
    unittest.main()
