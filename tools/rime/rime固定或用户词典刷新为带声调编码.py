#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
批量修正词库拼音（普通词表 + Rime userdb）
支持区分用户词典和固定词典执行不通的逻辑（格式固定）
支持保留辅助码刷新拼音
支持的固定词典格式：
单列汉字>单列汉字\t拼音
单列汉字\t数字>单列汉字\t拼音\t数字
单列汉字\t旧编码\t数字>单列汉字\t拼音\t数字

新增：特殊文件集合 + 词首强制读音规则
"""

import os, re
import sys
from pathlib import Path



# 优先使用仓库根目录的 pypinyin；失败时回退到当前 Python 环境
_THIS_FILE = Path(__file__).resolve()
_REPO_ROOT = _THIS_FILE.parents[2]  # 脚本位于 tools/rime/ 下
_PYPINYIN_DIR = _REPO_ROOT / "pypinyin"


def _import_pypinyin():
    from pypinyin import (
        pinyin,
        Style,
        load_phrases_dict,
        load_single_dict,
    )
    return pinyin, Style, load_phrases_dict, load_single_dict


def _is_repo_root_path(entry: str) -> bool:
    """判断 sys.path 条目是否指向仓库根目录。"""
    try:
        return Path(entry or os.getcwd()).resolve() == _REPO_ROOT
    except (OSError, RuntimeError):
        return False


def _load_pypinyin():
    local_error = None

    # 第一优先级：仓库根目录的 pypinyin/
    if (_PYPINYIN_DIR / "__init__.py").is_file():
        # 确保仓库副本优先于系统安装版本。
        sys.path[:] = [
            entry for entry in sys.path
            if not _is_repo_root_path(entry)
        ]
        sys.path.insert(0, str(_REPO_ROOT))

        try:
            result = _import_pypinyin()
            print(f"✓ 使用仓库内 pypinyin: {_PYPINYIN_DIR}")
            return result
        except ImportError as exc:
            local_error = exc

            # 清理失败导入留下的半初始化模块。
            for module_name in list(sys.modules):
                if (
                    module_name == "pypinyin"
                    or module_name.startswith("pypinyin.")
                ):
                    del sys.modules[module_name]

            # 避免回退时再次导入同一个仓库副本。
            sys.path[:] = [
                entry for entry in sys.path
                if not _is_repo_root_path(entry)
            ]
            print(f"[WARN] 仓库内 pypinyin 加载失败，尝试系统环境: {exc}")

    # 第二优先级：当前 Python、venv 或系统环境安装的 pypinyin。
    try:
        result = _import_pypinyin()
        print("✓ 使用当前 Python 环境中的 pypinyin")
        return result
    except ImportError as exc:
        if local_error is not None:
            raise ModuleNotFoundError(
                "仓库内 pypinyin 加载失败，当前 Python 环境也无法导入 pypinyin"
            ) from exc

        raise ModuleNotFoundError(
            f"未找到可用的 pypinyin。仓库路径: {_PYPINYIN_DIR}；"
            "当前 Python 环境也未能导入该模块。"
        ) from exc


pinyin, Style, load_phrases_dict, load_single_dict = _load_pypinyin()



# 你的词典用什么分隔辅助码？

AUX_SEP_REGEX = r'[;\\[]'           # 定义“拼音后缀”分隔符；默认匹配 `;` 与 `[`

# pypinyin 输出模式：
# True  -> 输出带声调拼音（例如：nǐ）
# False -> 输出无声调拼音（例如：ni）
OUTPUT_WITH_TONE = True

PINYIN_STYLE = Style.TONE if OUTPUT_WITH_TONE else Style.NORMAL

# 特殊文件与词首强制读音规则

SPECIAL_FILE_NAMES = {
    "renming.dict.yaml",
    "mingren.dict.yaml",
    "yiren.dict.yaml",
}
SPECIAL_RULES = {
    "曾": "zēng",
    "单": "shàn",
    "仇": "qiú",
    "曲": "qū",
    "任": "rén",
    "查": "zhā",
    "解": "xiè",
    #"盖": "gě",
    "区": "ōu",
    "朴": "piáo",
    "华": "huà",
    "乐": "yuè",
    "燕": "yān",
    "员": "yùn",
    "都": "dū",
    "过": "guō",
    "哈": "hǎ",
    "纪": "jǐ",
    "句": "gōu",
    "那": "nā",
    "召": "shào",
    "折": "shé",
    "宿": "sù",
    "洗": "xiǎn",
    "相": "xiāng",
    "占": "zhān",
    "种": "chóng",
    "澹": "tán",
    "隗": "wěi",
    "瞿": "qú",
    "阚": "kàn",
    "牟": "móu",
    "撒": "sǎ",
    "薄": "bó",
    "盛": "shèng",
    "车": "chē",
    "贾": "jiǎ",
    "干": "gān",
    "蒙": "méng",
    "宁": "níng",
    "訾": "zī",
    "缪": "miào",
}

# 自定义拼音加载

CUSTOM_PHRASE_FILE = "词组.dict.yaml"


class _PreferredPhrases:
    """手工词重叠时，长词先占位，等长按词表中首次出现的顺序占位。"""

    def __init__(self):
        self._order = {}
        self._lengths_by_initial = {}

    def update(self, phrases):
        for word in phrases:
            if word not in self._order:
                self._order[word] = len(self._order)
                self._lengths_by_initial.setdefault(word[0], set()).add(len(word))

    def split(self, text):
        if len(text) < 2 or not self._order:
            return text

        matches = []
        text_length = len(text)
        for start, initial in enumerate(text):
            for length in self._lengths_by_initial.get(initial, ()):
                end = start + length
                if end <= text_length:
                    order = self._order.get(text[start:end])
                    if order is not None:
                        matches.append((-length, order, start))
        if not matches:
            return text

        occupied = bytearray(text_length)
        selected = []
        for negative_length, _, start in sorted(matches):
            length = -negative_length
            end = start + length
            if any(occupied[start:end]):
                continue
            occupied[start:end] = b'\x01' * length
            selected.append((start, end))

        pieces = []
        cursor = 0
        for start, end in sorted(selected):
            if cursor < start:
                pieces.append(text[cursor:start])
            pieces.append(text[start:end])
            cursor = end
        if cursor < text_length:
            pieces.append(text[cursor:])
        return pieces


_preferred_phrases = _PreferredPhrases()


def _load_custom_pinyin_file(path: str, s_map: dict, p_map: dict) -> tuple[int, int]:
    """读取单个自定义拼音文件；后加载的数据覆盖先加载的数据。"""
    single_count = 0
    phrase_count = 0

    with open(path, encoding="utf-8") as f:
        for line_number, raw in enumerate(f, 1):
            line = raw.rstrip("\n")
            if not line or line.startswith("#"):
                continue

            cols = line.split("\t")
            if len(cols) < 2:
                continue

            word = cols[0].strip()
            py_text = cols[1].strip()
            if not word or not py_text:
                continue

            plist = py_text.split()
            if not plist:
                continue

            if len(word) == 1:
                s_map[ord(word)] = ",".join(plist)
                single_count += 1
            elif len(plist) != len(word):
                print(f"[WARN] {path}:{line_number} 拼音音节数与词长不一致，已跳过")
            else:
                # 保留词条首次出现的顺序，同词读音由最后一条更新。
                p_map[word] = [[p] for p in plist]
                phrase_count += 1

    return single_count, phrase_count


def load_custom_pinyin_from_directory(directory: str):
    """
    加载自定义拼音。

    优先级：
      1. 目录内普通 .txt / .yaml 文件（按文件名排序，保证结果稳定）
      2. 词组.dict.yaml 最后加载，作为词组拼音最终覆盖层

    手工词重叠时长词优先，等长按首次出现的顺序。同词读音取最后一条。
    手工词锁定的区段交给 pypinyin 单独转换，未覆盖的区段照常分词。
    """
    s_map, p_map = {}, {}

    if not os.path.isdir(directory):
        print(f"[WARN] 自定义拼音目录不存在: {directory}")
        return

    files = sorted(
        fn for fn in os.listdir(directory)
        if fn.endswith((".txt", ".yaml"))
    )

    # 最终覆盖文件不参与普通层加载。
    normal_files = [fn for fn in files if fn != CUSTOM_PHRASE_FILE]

    normal_single = 0
    normal_phrase = 0

    for fn in normal_files:
        path = os.path.join(directory, fn)
        sc, pc = _load_custom_pinyin_file(path, s_map, p_map)
        normal_single += sc
        normal_phrase += pc

    override_path = os.path.join(directory, CUSTOM_PHRASE_FILE)
    override_single = 0
    override_phrase = 0

    if os.path.isfile(override_path):
        override_single, override_phrase = _load_custom_pinyin_file(
            override_path, s_map, p_map
        )

    if p_map:
        load_phrases_dict(p_map)
        _preferred_phrases.update(p_map)
        print(
            f"✓ 词组拼音加载 {len(p_map)} 条"
            f"（普通层 {normal_phrase}，"
            f"{CUSTOM_PHRASE_FILE} 最终覆盖 {override_phrase}）"
        )

    if s_map:
        load_single_dict(s_map)
        print(
            f"✓ 单字拼音加载 {len(s_map)} 条"
            f"（普通层 {normal_single}，最终覆盖层 {override_single}）"
        )



# 表头和类型识别

yaml_heads = ('---', 'name:', 'version:', 'sort:', '...')

def is_userdb_head(line: str) -> bool:
    return '#@/db_type\tuserdb' in line or '# Rime user dictionary' in line

def tone_mark(seg: str) -> str:
    """seg = 'bin;sc' → 'bīn;sc'（仅根拼音加调）"""
    root   = re.split(AUX_SEP_REGEX, seg)[0]
    suffix = seg[len(root):]
    py = pinyin(root, style=PINYIN_STYLE, heteronym=False, errors='ignore')
    return (py[0][0] if py else root) + suffix


def is_han_char(ch: str) -> bool:
    """判断字符是否为汉字；非汉字不参与最终拼音生成。"""
    cp = ord(ch)
    return (
        ch == '〇'
        or 0x3400 <= cp <= 0x4DBF
        or 0x4E00 <= cp <= 0x9FFF
        or 0xF900 <= cp <= 0xFAFF
        or 0x20000 <= cp <= 0x2EBEF
        or 0x30000 <= cp <= 0x323AF
    )


# =========================
# 混合词拼音处理
# =========================

DIGIT_PINYIN = {
    "0": "líng",
    "1": "yī",
    "2": "èr",
    "3": "sān",
    "4": "sì",
    "5": "wǔ",
    "6": "liù",
    "7": "qī",
    "8": "bā",
    "9": "jiǔ",
}

GREEK_PINYIN = {
    "α": "alpha",
    "β": "beta",
    "γ": "gamma",
    "θ": "theta",
}


def number_to_pinyin(num):
    if len(num) == 1:
        return [DIGIT_PINYIN[num]]

    if num == "10":
        return ["shí"]

    if len(num) == 2 and num[1] == "0":
        return [DIGIT_PINYIN[num[0]], "shí"]

    return [DIGIT_PINYIN[x] for x in num]


def mixed_word_pinyin(word):
    result = []
    han_buffer = []
    han_pos = []

    def flush_han():
        nonlocal han_buffer, han_pos
        if han_buffer:
            pys = [
                x[0]
                for x in pinyin(
                    _preferred_phrases.split("".join(han_buffer)),
                    style=PINYIN_STYLE,
                    heteronym=False
                )
            ]
            for py, pos in zip(pys, han_pos):
                result.append((py, pos))

            han_buffer = []
            han_pos = []

    i = 0

    while i < len(word):
        ch = word[i]

        if is_han_char(ch):
            han_buffer.append(ch)
            han_pos.append(i)
            i += 1
            continue

        flush_han()

        if ch.isascii() and ch.isalpha():
            j = i
            while (
                j < len(word)
                and word[j].isascii()
                and word[j].isalpha()
            ):
                j += 1

            result.append(
                (word[i:j].lower(), i)
            )
            i = j
            continue

        if ch.isdigit():
            j = i
            while j < len(word) and word[j].isdigit():
                j += 1

            pys = number_to_pinyin(word[i:j])
            for py in pys:
                result.append((py, i))

            i = j
            continue

        if ch in GREEK_PINYIN:
            result.append(
                (GREEK_PINYIN[ch], i)
            )
            i += 1
            continue

        i += 1

    flush_han()

    return result


def han_pinyin(word: str):
    pairs = mixed_word_pinyin(word)

    positions = [x[1] for x in pairs]
    char_py = [x[0] for x in pairs]

    return positions, char_py



# 按行处理

def normal_line(cols: list[str]) -> str:
    """普通词表行拼音修正；保留后缀 (;xx / [xx])"""
    word = cols[0]
    han_positions, char_py = han_pinyin(word)

    if len(cols) == 1:                      # 仅汉字
        cols.append(' '.join(char_py))
        return '\t'.join(cols)

    if len(cols) == 2 and cols[1].isdigit():   # 词 + 词频
        cols = [word, ' '.join(char_py), cols[1]]
        return '\t'.join(cols)

    # 有原拼音列，需要保留后缀
    segs = cols[1].split()
    new_segs = []

    for i, py in enumerate(char_py):
        # 旧编码若与原词字符数一致，则按汉字在原词中的位置取辅助码，
        # 从而跳过 β / 英文 / 数字 / 符号对应的编码段。
        seg_idx = han_positions[i] if len(segs) == len(word) else i

        if seg_idx < len(segs):
            root = re.split(AUX_SEP_REGEX, segs[seg_idx])[0]
            suffix = segs[seg_idx][len(root):]
        else:
            suffix = ''
        new_segs.append(py + suffix)
    cols[1] = ' '.join(new_segs)
    return '\t'.join(cols)


def userdb_line(cols: list[str]) -> str:
    segs = cols[0].split()
    word = cols[1]
    han_positions, char_py = han_pinyin(word)

    new_segs = []

    for i, base_py in enumerate(char_py):
        seg_idx = han_positions[i] if len(segs) == len(word) else i
        seg = segs[seg_idx] if seg_idx < len(segs) else ''

        root = re.split(AUX_SEP_REGEX, seg)[0] if seg else ''
        suffix = seg[len(root):] if seg else ''
        new_segs.append(base_py + suffix)

    cols[0] = ' '.join(new_segs)
    return '\t'.join(cols)


def apply_special_rules(line: str, is_userdb: bool) -> str:

    if not SPECIAL_RULES:
        return line
    cols = line.split('\t')

    if is_userdb:
        if len(cols) < 2:
            return line
        word_idx, py_idx = 1, 0
    else:
        if len(cols) < 2:
            return line
        # 普通格式：汉字在 cols[0]，拼音在 cols[1]（由 normal_line 保证存在）
        word_idx, py_idx = 0, 1

    word = cols[word_idx]
    if not word or word[0] not in SPECIAL_RULES:
        return line

    py_segs = cols[py_idx].split()
    if not py_segs:
        return line

    new_py = SPECIAL_RULES[word[0]]
    old_seg = py_segs[0]
    root = re.split(AUX_SEP_REGEX, old_seg)[0]
    suffix = old_seg[len(root):]
    py_segs[0] = new_py + suffix
    cols[py_idx] = ' '.join(py_segs)
    return '\t'.join(cols)



# 单文件处理

skip_set = {
    "duoyin.dict.yaml", "cuoyin.dict.yaml",
    "zi.dict.yaml"
}

def process_single_file(src: str, dst: str):
    basename = os.path.basename(src)
    # 仅当在跳过集合且不在特殊文件集合中才跳过
    if basename in skip_set and basename not in SPECIAL_FILE_NAMES:
        with open(src, encoding='utf-8') as s, open(dst, 'w', encoding='utf-8') as d:
            d.writelines(s)
        return

    userdb = False
    with open(src, encoding='utf-8') as s, open(dst, 'w', encoding='utf-8') as d:
        for raw in s:
            line = raw.rstrip('\n')

            if line.startswith(yaml_heads) or line.startswith('#'):
                d.write(line + '\n')
                if is_userdb_head(line):
                    userdb = True
                continue
            if not line.strip():
                d.write('\n'); continue

            cols = line.split('\t')
            newline = userdb_line(cols) if userdb and len(cols) >= 3 else normal_line(cols)

            # userdb 行首列末尾补空格（保持格式一致）
            if userdb:
                seg, *rest = newline.split('\t', 1)
                if not seg.endswith(' '):
                    seg += ' '
                    newline = '\t'.join([seg] + rest)

            # 特殊规则修正
            if basename in SPECIAL_FILE_NAMES:
                newline = apply_special_rules(newline, userdb)

            d.write(newline + '\n')



# 目录 / 单文件处理

def _show_progress(current: int, total: int, filename: str = "") -> None:
    """交互终端显示单行进度；日志/CI 环境不输出空白控制行。"""
    if not sys.stdout.isatty():
        return

    width = 28
    ratio = current / total if total else 1.0
    filled = min(width, int(width * ratio))
    bar = "=" * filled + ">" + " " * max(0, width - filled - 1)
    message = f"处理文件 [{bar}] {current}/{total}"
    if filename:
        message += f"  {filename}"
    # ANSI 清除当前行，不再写入固定数量的空格。
    sys.stdout.write("\r\033[2K" + message)
    sys.stdout.flush()


def _clear_progress() -> None:
    if sys.stdout.isatty():
        sys.stdout.write("\r\033[2K")
        sys.stdout.flush()


def process_files(path_in: str, path_out: str):
    # ————————————————— 单文件 —————————————————
    if os.path.isfile(path_in):
        if os.path.isdir(path_out) or path_out.endswith(('/', '\\')):
            os.makedirs(path_out, exist_ok=True)
            dst = os.path.join(path_out, os.path.basename(path_in))
        else:
            os.makedirs(os.path.dirname(path_out) or '.', exist_ok=True)
            dst = path_out

        process_single_file(path_in, dst)
        print(f"✓ 完成 {os.path.basename(path_in)} → {dst}")
        return

    # ————————————————— 目录递归 —————————————————
    tasks = []
    for root, _dirs, files in os.walk(path_in):
        for fn in files:
            if not fn.endswith(('.txt', '.yaml')):
                continue
            rel  = os.path.relpath(root, path_in)
            ddir = os.path.join(path_out, rel)
            os.makedirs(ddir, exist_ok=True)
            tasks.append((os.path.join(root, fn),
                          os.path.join(ddir, fn)))

    total = len(tasks)
    for index, (src, dst) in enumerate(tasks, 1):
        _show_progress(index - 1, total, os.path.basename(src))
        process_single_file(src, dst)
        _clear_progress()
        print(f"✓ 完成 {os.path.basename(src)} → {os.path.relpath(dst, path_out)}")
        _show_progress(index, total)

    _clear_progress()
    print(f"处理完成：共 {total} 个文件")



# 固定路径调用

if __name__ == "__main__":
    input_dir  = "/home/amz/Documents/输入法方案/原始词库"
    output_dir = "/home/amz/Documents/输入法方案/rime-wanxiang-data/dicts"
    custom_dir = str(_REPO_ROOT / "pinyin_data")

    load_custom_pinyin_from_directory(custom_dir)
    process_files(input_dir, output_dir)

    phrase_file = Path(custom_dir) / CUSTOM_PHRASE_FILE
    alternatives_file = Path(input_dir) / "duoyin.dict.yaml"
    if phrase_file.is_file() and alternatives_file.is_file():
        from generate_polyphonic_phrases import write_polyphonic_phrases

        query_file = _PYPINYIN_DIR / "polyphonic_phrases.json"
        count = write_polyphonic_phrases(phrase_file, alternatives_file, query_file)
        print(f"✓ 多音词组索引 {count} 条 → {query_file.name}")
    print("✓ 全部文件处理完成")
