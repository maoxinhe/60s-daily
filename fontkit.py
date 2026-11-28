"""统一字体层：中文手写体（贩梦温柔奶酪体）+ 拉丁数字用阿里巴巴普惠体。"""

import os

from PIL import ImageFont

BASE = os.path.dirname(os.path.abspath(__file__))
FD = os.path.join(BASE, "fonts")

HAND_PATH = os.path.join(FD, "naillao.ttf")
LATIN = {
    "bold": os.path.join(FD, "puhui-bold.ttf"),
    "medium": os.path.join(FD, "puhui-medium.ttf"),
    "regular": os.path.join(FD, "puhui-regular.ttf"),
}

_cache = {}


def _load(path, size):
    key = (path, size)
    if key not in _cache:
        _cache[key] = ImageFont.truetype(path, max(8, int(size)))
    return _cache[key]


def hand(size, scale=1.0):
    """中文手写体。手写字面偏小，研报类正文建议 scale≈1.12。"""
    return _load(HAND_PATH, int(round(size * scale)))


def latin(size, weight="bold"):
    return _load(LATIN.get(weight, LATIN["bold"]), size)


def sysfont(size, weight="medium"):
    """纯文字标签用，等同拉丁字体。"""
    return latin(size, weight)


def mixed(draw, x, y_base, text, cjk_font, latin_font, fill):
    """按基线逐字绘制：中文走手写，ASCII 走拉丁，保证数字可读。"""
    cur = x
    for ch in text:
        f = latin_font if ord(ch) < 128 else cjk_font
        draw.text((cur, y_base), ch, font=f, fill=fill, anchor="ls")
        cur += f.getlength(ch)
    return cur - x


def width(text, cjk_font, latin_font):
    total = 0
    for ch in text:
        f = latin_font if ord(ch) < 128 else cjk_font
        total += f.getlength(ch)
    return total
