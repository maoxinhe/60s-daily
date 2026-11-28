#!/usr/bin/env python3
"""
每日 60s 长图生成器（本地渲染版）
数据源: https://api.camzy.uno/v2/60s
用法:
    python3 render_daily.py                    # 今天，署名 @猫猫酱
    python3 render_daily.py --date 2026-11-27
    python3 render_daily.py --sign "@猫猫酱" --out daily.png
"""

import argparse
import glob
import json
import os
import sys
import time
import urllib.request
from datetime import datetime

from PIL import Image, ImageDraw, ImageFont

FONT_ROOTS = ["/usr/share/fonts", "/usr/local/share/fonts"]

API = "https://api.camzy.uno/v2/60s"

BG = "#FBF8F4"
BORDER = "#EDE6DE"
INK = "#1F1D1B"
SUB = "#8C8680"
ACCENT = "#B0607C"
ACCENT_BG = "#FFF1F5"

W = 1080
M = 64
CW = W - M * 2

WEEK = ["日", "一", "二", "三", "四", "五", "六"]


_FONT_CACHE = {}


def _find_font(weight):
    if weight in _FONT_CACHE:
        return _FONT_CACHE[weight]
    pats = [
        f"**/NotoSansCJK*{weight}*.ttc",
        f"**/NotoSansCJK*{weight}*.otf",
        f"**/NotoSansSC*{weight}*.otf",
        f"**/NotoSansCJK*{weight}*.ttf",
    ]
    fallback = []
    for root in FONT_ROOTS:
        for pat in pats:
            hits = sorted(glob.glob(os.path.join(root, pat), recursive=True))
            if hits:
                _FONT_CACHE[weight] = hits[0]
                return hits[0]
    for root in FONT_ROOTS:
        fallback += glob.glob(os.path.join(root, "**/*NotoSansCJK*.ttc"), recursive=True)
        fallback += glob.glob(os.path.join(root, "**/*NotoSansCJK*.otf"), recursive=True)
    if fallback:
        _FONT_CACHE[weight] = sorted(fallback)[0]
        return _FONT_CACHE[weight]
    raise RuntimeError(
        "找不到中文字体，请安装 fonts-noto-cjk：sudo apt-get install -y fonts-noto-cjk"
    )


def font(weight, size):
    path = _find_font(weight)
    for index in (2, 0):
        try:
            return ImageFont.truetype(path, size, index=index)
        except OSError:
            continue
    raise RuntimeError(f"字体加载失败: {path}")


def fetch(date=None):
    url = API + (f"?date={date}" if date else "")
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
                          "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
            "Accept": "application/json",
        },
    )
    last_err = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                raw = resp.read().decode("utf-8", "replace")
            payload = json.loads(raw)
            if payload.get("code") != 200:
                sys.exit(f"接口返回异常: {payload.get('message')}")
            return payload["data"]
        except Exception as e:  # noqa: BLE001
            last_err = f"{type(e).__name__}: {e}"
            if attempt < 2:
                time.sleep(3)
    sys.exit(f"拉取数据失败: {last_err}（URL: {url}）")


def wrap(text, f, max_w):
    lines, cur = [], ""
    for ch in text:
        if f.getlength(cur + ch) <= max_w:
            cur += ch
        else:
            lines.append(cur)
            cur = ch
    if cur:
        lines.append(cur)
    return lines


def render(data, sign):
    news = data["news"]
    tip = data.get("tip", "")
    date_str = data.get("date", datetime.now().strftime("%Y-%m-%d"))
    d_obj = datetime.strptime(date_str, "%Y-%m-%d")
    weekday = "星期" + WEEK[d_obj.weekday() + 1 if d_obj.weekday() < 6 else 0]
    lunar = data.get("lunar_date", "")

    body = font("Regular", 30)
    body_lh = 47
    label = font("Medium", 24)
    date_f = font("Bold", 46)
    lunar_f = font("Regular", 22)
    tip_f = font("Light", 26)
    foot_f = font("Regular", 19)
    num_f = font("Medium", 21)

    text_x = M + 56
    text_w = CW - 56

    blocks = [(n, wrap(n, body, text_w)) for n in news]

    # 先算高度
    H = 76 + 40 + 18 + 62 + 14 + 34 + 40 + 1 + 46
    for i, (_, lines) in enumerate(blocks):
        H += 34 + 14 + len(lines) * body_lh
        if i < len(blocks) - 1:
            H += 30
    H += 54 + 100 + 52 + 34 + 60

    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)

    y = 76
    d.text((M, y), "D A I L Y   6 0 S", font=label, fill=ACCENT)
    y += 58
    d.text((M, y), f"{d_obj.year} 年 {d_obj.month} 月 {d_obj.day} 日", font=date_f, fill=INK)
    d.text((W - M - date_f.getlength(weekday), y + 4), weekday, font=date_f, fill=INK)
    y += 76
    meta = "   ·   ".join(x for x in [f"农历 {lunar}" if lunar else "", f"共 {len(news)} 条国内外精选新闻"] if x)
    d.text((M, y), meta, font=lunar_f, fill=SUB)
    y += 74
    d.line([(M, y), (W - M, y)], fill=BORDER, width=1)
    y += 46

    for i, (_, lines) in enumerate(blocks):
        by = y + 6
        d.rounded_rectangle([M, by, M + 34, by + 34], radius=9, fill=ACCENT_BG, outline="#F0D6DE", width=1)
        d.text((M + 17, by + 17), f"{i + 1:02d}", font=num_f, fill=ACCENT, anchor="mm")
        ty = y + 2
        for ln in lines:
            d.text((text_x, ty), ln, font=body, fill=INK)
            ty += body_lh
        y += 34 + 14 + (len(lines) - 1) * body_lh
        if i < len(blocks) - 1:
            y += 30

    # 微语
    y += 24
    d.rounded_rectangle([M, y, W - M, y + 100], radius=16, fill="#F7F1EB", outline=BORDER, width=1)
    if tip:
        d.text(((W - tip_f.getlength(tip)) / 2, y + 50), tip, font=tip_f, fill="#6E6A64", anchor="ls")
    y += 152

    # 页脚：左来源，右署名
    source = "数据来源：新闻联播 / 人民日报 / 新华网 / 澎湃新闻"
    d.text((M, y), source, font=foot_f, fill="#A39C94")
    tag = sign
    d.text((W - M - foot_f.getlength(tag), y), tag, font=foot_f, fill="#A39C94")

    # 裁掉多余空白
    g = img.convert("L").point(lambda p: 0 if p > 246 else 255)
    bbox = g.getbbox()
    img = img.crop((0, 0, W, min(H, bbox[3] + 64)))
    return img


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", help="YYYY-MM-DD，默认今天")
    ap.add_argument("--sign", default="@猫猫酱", help="右下角署名")
    ap.add_argument("--out", default="daily-60s-cat.png")
    ap.add_argument("--meta", help="把日期等信息写入 json 文件")
    args = ap.parse_args()

    data = fetch(args.date)
    img = render(data, args.sign)
    img.save(args.out)
    if args.meta:
        import json as _json
        with open(args.meta, "w") as fp:
            _json.dump({"date": data.get("date"), "file": args.out, "width": img.width, "height": img.height}, fp)
    print(f"{args.out} {img.width}x{img.height}")


if __name__ == "__main__":
    main()
