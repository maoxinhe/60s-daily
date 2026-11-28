#!/usr/bin/env python3
"""Minecraft 服务器状态卡渲染器（马卡龙胶囊版）。数据源: mcstatus 直连服务器"""

import argparse
import re
import base64
import glob
import io
import os
import time
import urllib.request
from datetime import datetime

from PIL import Image, ImageDraw, ImageFont, ImageFilter

FONT_ROOTS = ["/usr/share/fonts", "/usr/local/share/fonts"]

PAGE = "#FBF8FB"
CARD = "#FFFFFF"
CARD_BORDER = "#F6CBDA"

INK = "#4C4753"
SUB = "#A29CAC"
PINK_BG = "#FCE7F0"
BLUE_BG = "#E1F1FB"
TAG_TX = "#6E6270"
BLUE_TX = "#3F7EA6"
GREEN = "#43BD6B"
BAR_TRACK = "#EAF5FC"
BAR_FILL = "#AFDCF2"

W, H = 1200, 484
M = 26

_FONT_CACHE = {}
CUSTOM_FONT = None
MIX_LATIN = None
TEXT_SCALE = 1.0
STROKE = 0
FONT_DIR = None
_LOCAL_FONTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts")
if os.path.isdir(_LOCAL_FONTS):
    FONT_DIR = _LOCAL_FONTS
    if os.path.isfile(os.path.join(_LOCAL_FONTS, "naillao.ttf")):
        CUSTOM_FONT = os.path.join(_LOCAL_FONTS, "naillao.ttf")
        MIX_LATIN = os.path.join(_LOCAL_FONTS, "puhui-bold.ttf")
        TEXT_SCALE = 1.28
WEIGHT_FILES = {1: "puhui-regular.ttf", 2: "puhui-medium.ttf", 3: "puhui-bold.ttf", 4: "puhui-black.ttf"}


def _find_font(weight):
    if weight in _FONT_CACHE:
        return _FONT_CACHE[weight]
    for root in FONT_ROOTS:
        for pat in (f"**/NotoSansCJK*{weight}*.ttc", f"**/NotoSansCJK*{weight}*.otf", f"**/NotoSansSC*{weight}*.otf"):
            hits = sorted(glob.glob(os.path.join(root, pat), recursive=True))
            if hits:
                _FONT_CACHE[weight] = hits[0]
                return hits[0]
    for root in FONT_ROOTS:
        hits = sorted(glob.glob(os.path.join(root, "**/*NotoSansCJK*.ttc"), recursive=True))
        if hits:
            _FONT_CACHE[weight] = hits[0]
            return hits[0]
    raise RuntimeError("缺少中文字体：sudo apt-get install -y fonts-noto-cjk")


def font(weight, size):
    size = max(8, int(round(size * TEXT_SCALE)))
    if CUSTOM_FONT:
        path = CUSTOM_FONT
    elif FONT_DIR:
        key = {"regular": 1, "medium": 2, "bold": 3, "black": 4}.get(weight, 1)
        path = os.path.join(FONT_DIR, WEIGHT_FILES[key])
    else:
        path = _find_font(weight)
    for index in (2, 0):
        try:
            return ImageFont.truetype(path, size, index=index)
        except OSError:
            continue
    raise RuntimeError(f"字体加载失败: {path}")


def measure(d, text, f):
    box = d.textbbox((0, 0), text, font=f)
    return box[2] - box[0], box[3] - box[1]


def noto_font(weight, size):
    size = max(8, int(round(size * TEXT_SCALE)))
    if CUSTOM_FONT:
        return ImageFont.truetype(CUSTOM_FONT, size)
    if FONT_DIR:
        key = {"regular": 2, "medium": 2, "bold": 3, "black": 4}.get(weight, 2)
        return ImageFont.truetype(os.path.join(FONT_DIR, WEIGHT_FILES[key]), size)
    path = _find_font(weight)
    for index in (2, 0):
        try:
            return ImageFont.truetype(path, size, index=index)
        except OSError:
            continue
    raise RuntimeError(f"字体加载失败: {path}")


def measure_mixed(text, cjk_font, latin_font):
    """混排文本的实际宽度，与 draw_mixed 的逐字规则一致。"""
    return sum((latin_font if ord(ch) < 128 else cjk_font).getlength(ch) for ch in text)


def draw_mixed(d, x, y_base, text, cjk_font, latin_font, fill):
    """中文走手写体，ASCII 走拉丁字体，按基线对齐。"""
    cur = x
    for ch in text:
        f = latin_font if ord(ch) < 128 else cjk_font
        d.text((cur, y_base), ch, font=f, fill=fill, anchor="ls")
        cur += f.getlength(ch)
    return cur - x


def sys_font(weight, size):
    if FONT_DIR:
        key = {"regular": 2, "medium": 2, "bold": 3, "black": 4}.get(weight, 2)
        return ImageFont.truetype(os.path.join(FONT_DIR, WEIGHT_FILES[key]), size)
    path = _find_font(weight)
    for index in (2, 0):
        try:
            return ImageFont.truetype(path, size, index=index)
        except OSError:
            continue
    raise RuntimeError(f"字体加载失败: {path}")


def chip(d, x, y, text, f, fg, bg, padx=18, h=34, r=17):
    tw, _ = measure(d, text, f)
    d.rounded_rectangle([x, y, x + tw + padx * 2, y + h], radius=r, fill=bg)
    d.text((x + padx, y + h / 2), text, font=f, fill=fg, anchor="lm")
    return tw + padx * 2


def spaced(d, x, y, text, f, fill, gap=7):
    cur = x
    for ch in text:
        d.text((cur, y), ch, font=f, fill=fill, stroke_width=STROKE, stroke_fill=fill)
        cur += measure(d, ch, f)[0] + gap
    return cur - x


def circle_img(img, size):
    img = img.convert("RGBA").resize((size, size), Image.LANCZOS)
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).ellipse([0, 0, size - 1, size - 1], fill=255)
    out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    out.paste(img, (0, 0), mask)
    return out


def load_icon(status, size=132):
    if getattr(status, "icon", None):
        try:
            b64 = status.icon.split("base64,")[-1]
            return circle_img(Image.open(io.BytesIO(base64.b64decode(b64))), size)
        except Exception:
            pass
    ph = Image.new("RGB", (size, size), "#F4EBF2")
    d = ImageDraw.Draw(ph)
    d.text((size / 2, size / 2), "MC", font=font("bold", 46), fill="#C793AD", anchor="mm")
    return circle_img(ph, size)


def render(host, port=None, sign="@猫猫酱", out="mcstatus-card.png", title="SERVER"):
    from mcstatus import JavaServer

    addr = f"{host}:{port}" if port and int(port) != 25565 else host
    server = JavaServer.lookup(addr, timeout=10)
    t0 = time.time()
    status = server.status()
    latency = int(getattr(status, "latency", (time.time() - t0) * 1000))

    online = getattr(status.players, "online", 0)
    maxp = getattr(status.players, "max", 0)
    ver = getattr(status.version, "name", "?")
    # 去掉 "Requires MC " 之类的前缀，只留版本号本体
    ver = ver.replace("Requires ", "").replace("requires ", "") if isinstance(ver, str) else "?"
    proto = getattr(status.version, "protocol", "?")
    names = []
    for p in (getattr(status.players, "sample", None) or []):
        raw_id = str(getattr(p, "id", "") or "")
        # 服务器常用全零 UUID 的假玩家挂维护公告，不要当真人名展示
        if raw_id.replace("0", "").replace("-", ""):
            names.append(re.sub(r"§.", "", p.name).strip())

    img = Image.new("RGB", (W, H), PAGE)
    d = ImageDraw.Draw(img)

    # 卡片 + 柔和投影
    shadow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle([M, 24, W - M, H - 14], radius=40, fill=(226, 206, 220, 90))
    shadow = shadow.filter(ImageFilter.GaussianBlur(14))
    img.paste(shadow, (0, 0), shadow)
    d.rounded_rectangle([M, 18, W - M, H - 20], radius=40, fill=CARD, outline=CARD_BORDER, width=3)

    # 圆形图标
    icon = load_icon(status)
    img.paste(icon, (66, 84), icon)

    # 标题
    tsize = 48 if len(title) <= 6 else 40
    spaced(d, 224, 76, title.upper(), font("bold", tsize), INK)

    # 四组信息
    groups = [
        ("地址", addr, INK, PINK_BG, TAG_TX, 224, 300),
        ("版本", ver, BLUE_TX, BLUE_BG, BLUE_TX, 545, 235),
        ("协议", str(proto), INK, PINK_BG, TAG_TX, 815, 150),
        ("延迟", f"{latency} ms", GREEN, PINK_BG, TAG_TX, 990, 160),
    ]
    label_f = sys_font("medium", 19)
    for label, value, color, bg, tagtx, x, maxw in groups:
        chip(d, x, 178, label, label_f, tagtx, bg)
        size = 25
        f = font("bold", size)
        lf = ImageFont.truetype(MIX_LATIN, size) if MIX_LATIN else None
        measure_value = (lambda v, ff, ll: measure_mixed(v, ff, ll)) if MIX_LATIN else (lambda v, ff, ll: measure(d, v, ff)[0])
        if measure_value(value, f, lf) > maxw:
            while size > 15 and measure_value(value, font("bold", size),
                                               ImageFont.truetype(MIX_LATIN, size) if MIX_LATIN else None) > maxw:
                size -= 1
            f = font("bold", size)
            lf = ImageFont.truetype(MIX_LATIN, size) if MIX_LATIN else None
            if measure_value(value, f, lf) > maxw:
                cut = value
                while cut and measure_value(cut + "…", f, lf) > maxw:
                    cut = cut[:-1]
                value = cut + "…"
        if MIX_LATIN:
            base = 232 + f.getmetrics()[0]
            draw_mixed(d, x, base, value, f, lf, color)
        else:
            d.text((x, 232), value, font=f, fill=color, stroke_width=STROKE, stroke_fill=color)

    # 在线列表
    chip(d, 224, 280, "在线列表", label_f, BLUE_TX, BLUE_BG)
    shown = "，".join(names[:8]) if names else "服务器未公开玩家列表"
    list_f = font("regular", 22)
    limit = W - 224 - 60
    text = shown
    if measure(d, text, list_f)[0] > limit:
        while text and measure(d, text + "…", list_f)[0] > limit:
            text = text[:-1]
        text += "…"
    if MIX_LATIN:
        draw_mixed(d, 224, 320 + list_f.getmetrics()[0], text, list_f, ImageFont.truetype(MIX_LATIN, list_f.size), INK if names else SUB)
    else:
        d.text((224, 320), text, font=list_f, fill=INK if names else SUB, stroke_width=STROKE, stroke_fill=INK if names else SUB)

    # 在线人数 + 进度条
    head = "在线人数："
    f30 = font("bold", 30)
    if MIX_LATIN:
        base30 = 358 + f30.getmetrics()[0]
        hw = draw_mixed(d, 66, base30, head, f30, ImageFont.truetype(MIX_LATIN, f30.size), INK)
        draw_mixed(d, 66 + hw, base30, f"{online} / {maxp}", f30, ImageFont.truetype(MIX_LATIN, f30.size), INK)
    else:
        d.text((66, 358), f"{head}{online} / {maxp}", font=f30, fill=INK, stroke_width=STROKE, stroke_fill=INK)
    bar_x, bar_y, bar_w, bar_h = 66, 400, 790, 14
    d.rounded_rectangle([bar_x, bar_y, bar_x + bar_w, bar_y + bar_h], radius=bar_h // 2, fill=BAR_TRACK)
    ratio = max(0.0, min(1.0, online / maxp if maxp else 0))
    if ratio > 0:
        fill_w = max(bar_h, int(bar_w * ratio))
        d.rounded_rectangle([bar_x, bar_y, bar_x + fill_w, bar_y + bar_h], radius=bar_h // 2, fill=BAR_FILL)

    # 右下角
    now = datetime.now().strftime("%Y/%m/%d %H:%M")
    d.text((W - 58, 412), f"查询时间：{now}", font=(font("regular", 18) if not CUSTOM_FONT else sys_font("regular", 18)), fill=SUB, anchor="ra")
    d.text((W - 58, 442), f"Powered by mcstatus · {sign}", font=(font("regular", 16) if not CUSTOM_FONT else sys_font("regular", 16)), fill=SUB, anchor="ra")

    img.save(out, "PNG")
    print(f"{out}  {img.width}x{img.height}  online={online}/{maxp} ver={ver} proto={proto} lat={latency}ms")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", required=True)
    ap.add_argument("--port", type=int, default=None)
    ap.add_argument("--sign", default="@猫猫酱")
    ap.add_argument("--title", default="SERVER")
    ap.add_argument("--out", default="mcstatus-card.png")
    ap.add_argument("--font", default=None, help="指定单个 ttf/otf 字体文件")
    ap.add_argument("--mix-latin", default=None, help="手写体下 ASCII 数字改用该拉丁字体，如 fonts/puhui-bold.ttf")
    ap.add_argument("--stroke", type=int, default=0, help="文字描边加粗像素，手写体 1-2 更厚实")
    ap.add_argument("--scale", type=float, default=None, help="整体字号缩放，手写体建议 1.15")
    ap.add_argument("--font-dir", default=None, help="字体家族目录（需含 puhui-regular/medium/bold/black.ttf）")
    a = ap.parse_args()
    if a.font:
        globals()["CUSTOM_FONT"] = a.font
    if a.font_dir:
        globals()["FONT_DIR"] = a.font_dir
    if a.scale:
        globals()["TEXT_SCALE"] = a.scale
    globals()["STROKE"] = a.stroke
    if a.mix_latin is None and MIX_LATIN:
        pass
    if a.mix_latin:
        globals()["MIX_LATIN"] = a.mix_latin
    render(a.host, a.port, a.sign, a.out, a.title)
