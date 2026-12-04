# -*- coding: utf-8 -*-
"""精确查询万象多音词组的整词读音。"""

from __future__ import unicode_literals

from io import open
import json
import os


_JSON_PATH = os.path.join(os.path.dirname(os.path.realpath(__file__)), 'polyphonic_phrases.json')
_readings = None


def lookup_phrase_readings(word):
    """按常用到备用的顺序返回整词读音。未收录时返回空元组。"""
    global _readings
    if _readings is None:
        with open(_JSON_PATH, encoding='utf-8') as source:
            _readings = {phrase: tuple(values) for phrase, values in json.load(source).items()}
    return _readings.get(word, ())
