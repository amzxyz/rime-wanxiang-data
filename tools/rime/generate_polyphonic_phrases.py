#!/usr/bin/env python3
"""从万象词组表和兼容词库生成整词多音查询表。"""

import argparse
from collections import defaultdict
import json
from pathlib import Path
import stat
from tempfile import NamedTemporaryFile
from unicodedata import normalize


ROOT = Path(__file__).resolve().parents[2]


def _phrase_rows(path):
    with path.open(encoding="utf-8-sig") as source:
        for line in source:
            fields = line.rstrip("\r\n").split("\t")
            if len(fields) < 2:
                continue
            word = fields[0].strip()
            if len(word) < 2 or word.startswith("#"):
                continue
            syllables = fields[1].split()
            if len(syllables) != len(word):
                continue
            weight_text = fields[2].strip() if len(fields) > 2 else ""
            weight = int(weight_text) if weight_text.isdecimal() else 0
            yield word, normalize("NFC", " ".join(syllables)), weight


def build_polyphonic_phrases(phrases, alternatives):
    preferred = {word: reading for word, reading, _ in _phrase_rows(phrases)}
    by_word = defaultdict(dict)
    for word, reading, weight in _phrase_rows(alternatives):
        weights = by_word[word]
        weights[reading] = max(weight, weights.get(reading, 0))

    result = {}
    for word, weights in by_word.items():
        readings = sorted(weights, key=weights.__getitem__, reverse=True)
        primary = preferred.get(word)
        if primary is not None:
            readings = [primary] + [reading for reading in readings if reading != primary]
        if len(readings) > 1:
            result[word] = readings
    return result


def write_polyphonic_phrases(phrases, alternatives, output):
    readings = build_polyphonic_phrases(phrases, alternatives)
    content = json.dumps(readings, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    if output.is_file() and output.read_text(encoding="utf-8") == content:
        return len(readings)

    output.parent.mkdir(parents=True, exist_ok=True)
    mode = stat.S_IMODE(output.stat().st_mode) if output.exists() else 0o644
    temp = None
    try:
        with NamedTemporaryFile(
            mode="w", encoding="utf-8", newline="\n", dir=output.parent, delete=False
        ) as sink:
            temp = Path(sink.name)
            sink.write(content)
        temp.chmod(mode)
        temp.replace(output)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)
    return len(readings)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phrases", type=Path, default=ROOT / "pinyin_data" / "词组.dict.yaml")
    source = ROOT.parent / "原始词库" / "duoyin.dict.yaml"
    if not source.is_file():
        source = ROOT / "dicts" / "duoyin.dict.yaml"
    parser.add_argument("--alternatives", type=Path, default=source)
    parser.add_argument("--output", type=Path, default=ROOT / "pypinyin" / "polyphonic_phrases.json")
    args = parser.parse_args()
    count = write_polyphonic_phrases(args.phrases, args.alternatives, args.output)
    print(f"✓ 多音词组索引 {count} 条 → {args.output}")


if __name__ == "__main__":
    main()
