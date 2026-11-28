# 60s-daily

每天北京时间 07:00 自动渲染「每天 60s 读懂世界」长图，推到 Cloudflare R2，供启动器 / 群机器人 / 文档站直接引用。

数据来自自建 API：`https://api.camzy.uno/v2/60s`

## 产物

- `https://img.camzy.uno/daily/2026-11-28.png` 按日期归档
- `https://img.camzy.uno/latest.png` 永远指向最新一张

## 结构

```
render_daily.py             Pillow 渲染脚本，署名 --sign 可改
requirements.txt
.github/workflows/daily.yml  定时任务，schedule + 手动触发
```

## 为什么用公开仓库

GitHub 对 public 仓库的 standard runner 不计分钟数，这个任务每天只跑 1–2 分钟，等于完全不占额度。私有仓库则会消耗 Actions 配额。

## 手动触发

Actions → daily-image → Run workflow，可填 `date` 补历史。

## 本地跑

```bash
pip install -r requirements.txt
sudo apt-get install -y fonts-noto-cjk   # 或用系统已有的中文字体
python render_daily.py --sign "@猫猫酱"
```

## 需要的 Secrets

| Name | 说明 |
| --- | --- |
| `CF_API_TOKEN` | 具备 Workers R2 Storage 编辑权限的 Cloudflare API Token |
| `CF_ACCOUNT_ID` | Cloudflare 账号 ID |

## 相关

- 长图服务：Worker `daily-img`，读 R2 桶 `camzy-daily`，域名 `img.camzy.uno`
- 数据接口：Worker `api-60s`，域名 `api.camzy.uno`
