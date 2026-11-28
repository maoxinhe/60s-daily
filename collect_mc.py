#!/usr/bin/env python3
"""批量采集 MC 服务器状态：ping → 渲染卡 → 上传 R2。

白名单来自 mc/servers.json，产物写入 R2:
  mc/<id>/latest.json
  mc/<id>/latest.png
同时刷新 mc/latest.json / mc/latest.png（默认服，兼容旧接口）。
"""
import argparse
import datetime
import json
import os
import subprocess
import sys
import tempfile
import hashlib

from mcstatus import JavaServer

ROOT = os.path.dirname(os.path.abspath(__file__))
SERVERS = os.path.join(ROOT, "mc", "servers.json")
BUCKET = os.environ.get("R2_BUCKET", "camzy-daily")
CF_TOKEN_DEFAULT = ""  # 走环境变量 CLOUDFLARE_API_TOKEN
CF_ACCOUNT_DEFAULT = os.environ.get("CLOUDFLARE_ACCOUNT_ID", "")


def probe(host, port, timeout=8):
    server = JavaServer.lookup(f"{host}:{port}", timeout=timeout)
    st = server.status()
    motd = st.motd
    return {
        "online": st.players.online,
        "max": st.players.max,
        "version": st.version.name.replace("Requires ", ""),
        "protocol": st.version.protocol,
        "motd": motd.to_plain() if hasattr(motd, "to_plain") else str(motd),
        "motd_raw": getattr(motd, "raw", ""),
        "latency": round(st.latency),
        "players": [p.name for p in (getattr(st.players, "sample", None) or [])],
        "icon": getattr(st, "icon", None),
    }


def render(entry, out_png):
    cmd = [sys.executable, os.path.join(ROOT, "render_mcstatus.py"),
           "--host", entry["host"],
           "--port", str(entry["port"]),
           "--title", entry["title"],
           "--out", out_png]
    subprocess.run(cmd, check=True, capture_output=True, text=True)


def r2_put(key, path, ctype):
    env = dict(os.environ)
    if not (env.get("CLOUDFLARE_API_TOKEN") or CF_TOKEN_DEFAULT):
        raise RuntimeError("缺少 CLOUDFLARE_API_TOKEN")
    env.setdefault("CLOUDFLARE_ACCOUNT_ID", CF_ACCOUNT_DEFAULT)
    proc = subprocess.run([
        "npx", "-y", "wrangler@latest", "r2", "object", "put",
        f"{BUCKET}/{key}", "--file", path, "--remote", f"--content-type={ctype}",
    ], capture_output=True, text=True, env=env)
    if proc.returncode != 0:
        raise RuntimeError(f"r2 put {key} 失败: {(proc.stderr or proc.stdout)[-200:]}")


def host_key(host, port):
    """与 Worker 端一致的缓存键：sha1(host:port) 前 16 位。"""
    return hashlib.sha1(f"{host}:{port}".encode()).hexdigest()[:16]


def collect_one(entry, upload_keys):
    """采集一台：ping → 渲染 → 上传。upload_keys 为 None 表示只本地跑。"""
    sid = entry.get("id") or entry["host"]
    tag = sid
    try:
        data = probe(entry["host"], entry["port"])
    except Exception as e:
        print(f"[{tag}] ping 失败: {e}")
        return None

    payload = {
        "code": 200,
        "message": "ok",
        "data": {
            "id": entry.get("id"),
            "name": entry["title"],
            "host": entry["host"],
            "port": entry["port"],
            **{k: data[k] for k in ("online", "max", "version", "protocol",
                                    "motd", "motd_raw", "latency", "players")},
            "icon": bool(data.get("icon")),
            "checked_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "status": f"https://api.camzy.uno/mc/status?host={entry['host']}",
            "card": f"https://api.camzy.uno/mc/card.png?host={entry['host']}",
        },
    }

    tmp_png = os.path.join(tempfile.gettempdir(), f"mc-{tag}.png")
    try:
        render(entry, tmp_png)
    except subprocess.CalledProcessError as e:
        print(f"[{tag}] 渲染失败: {e.stderr[:120] if e.stderr else e}")
        return None

    tmp_json = os.path.join(tempfile.gettempdir(), f"mc-{tag}.json")
    with open(tmp_json, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    if upload_keys:
        for key in upload_keys:
            r2_put(f"{key}/latest.json", tmp_json, "application/json")
            r2_put(f"{key}/latest.png", tmp_png, "image/png")

    print(f"[{tag}] {data['online']}/{data['max']} {data['version']} {data['latency']}ms")
    return payload


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", help="只采集指定 id，逗号分隔")
    ap.add_argument("--host", help="采集任意地址，如 mc.example.com 或 mc.example.com:25566")
    ap.add_argument("--port", type=int, default=25565)
    ap.add_argument("--title", help="自定义卡片标题")
    ap.add_argument("--skip-upload", action="store_true")
    args = ap.parse_args()

    if args.host:
        host, port = args.host.strip(), args.port
        if ":" in host:
            host, p = host.split(":")
            port = int(p)
        entry = {"id": None, "title": args.title or host.upper(), "host": host, "port": port}
        keys = None if args.skip_upload else [f"mc/host/{host_key(host, port)}"]
        ok = collect_one(entry, keys) is not None
        print(json.dumps({"code": 200 if ok else 502, "data": {"host": host, "port": port, "ok": ok}}, ensure_ascii=False))
        sys.exit(0 if ok else 1)

    conf = json.load(open(SERVERS, encoding="utf-8"))
    ids = [s.strip() for s in (args.only or "").split(",") if s.strip()]
    targets = [s for s in conf["servers"] if not ids or s["id"] in ids]

    summary = []
    for entry in targets:
        keys = [f"mc/{entry['id']}", f"mc/host/{host_key(entry['host'], entry['port'])}"]
        if entry["id"] == conf.get("default"):
            keys.append("mc")
        if args.skip_upload:
            keys = None
        payload = collect_one(entry, keys)
        summary.append({"id": entry["id"], "ok": payload is not None,
                        "online": payload["data"]["online"] if payload else None})

    print(json.dumps({"code": 200, "data": summary}, ensure_ascii=False))


if __name__ == "__main__":
    main()
