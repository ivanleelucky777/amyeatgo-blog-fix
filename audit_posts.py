#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
amyeatgo 部落格跑版盤點工具 (READ-ONLY)
------------------------------------------------
掃描 amyeatgo.com 全站「已發布」文章，逐篇診斷痞客邦搬遷造成的跑版，
輸出一張 CSV：每篇是哪種壞法、缺幾個 alt、內文多長(價值)、建議怎麼處理。

特性：
  - 只打「公開」REST API，不需登入、不需密碼、不修改任何文章。
  - 純讀取，跑幾次都安全。

用法：
  python3 audit_posts.py                 # 掃全站
  python3 audit_posts.py --sample 5      # 先只掃最舊 5 篇試水溫
  python3 audit_posts.py --out report.csv

需求：pip install requests
"""

import re
import csv
import time
import argparse
import requests

BASE = "https://amyeatgo.com/wp-json/wp/v2/posts"

# 已觀察到的痞客邦搬遷亂碼字（舊式 emoji 崩成的單一中文字），
# 只在「行首 / > / ** 之後，緊接中文標題」時當作章節標記訊號（避免誤判台「北」、「數」量）。
MOJIBAKE_WATCH = "北戀塞數異閭"


def fetch_all(sample=None):
    """分頁抓全站已發布文章（order=asc，最舊在前）。"""
    posts, page = [], 1
    per = sample if (sample and sample <= 100) else 100
    while True:
        r = requests.get(BASE, params={
            "per_page": per, "page": page, "order": "asc",
            "_fields": "id,slug,date,link,title,content",
        }, timeout=30)
        if r.status_code == 400:          # 超過總頁數，WP 會回 400
            break
        r.raise_for_status()
        batch = r.json()
        if not batch:
            break
        posts.extend(batch)
        if sample and len(posts) >= sample:
            return posts[:sample]
        total_pages = int(r.headers.get("X-WP-TotalPages", page))
        if page >= total_pages:
            break
        page += 1
        time.sleep(0.3)                   # 對伺服器客氣一點
    return posts


def diagnose(content):
    """回傳一篇文章的各種跑版訊號。"""
    c = content or ""
    text_only = re.sub(r"<[^>]+>", "", c)
    s = {}

    # 1. 整篇 HTML 數字實體編碼（最舊批特徵）
    s["entity_refs"] = len(re.findall(r"&#\d+;", c))
    # 2. 「一」被換成注音 ㄧ (U+3127)，實字或實體都算
    s["yi_bopomofo"] = c.count("\u3127") + len(re.findall(r"&#12583;", c))
    # 3. PUA 私有區字元（舊式 emoji 崩掉，正常中文絕不會有）
    s["pua_chars"] = len(re.findall(r"[\uE000-\uF8FF]", c))
    # 4. mojibake 章節標記（行首/>/** 後接亂碼字+中文）
    s["mojibake_markers"] = len(re.findall(
        r"(?:^|>|\*\*)\s*[" + MOJIBAKE_WATCH + r"]\s*[\u4e00-\u9fff]", c))
    # 5. 標題結構
    s["h2"] = len(re.findall(r"<h2", c))
    s["h3"] = len(re.findall(r"<h3", c))
    s["strong"] = len(re.findall(r"<strong", c))
    # 6. 排版垃圾
    s["br"] = len(re.findall(r"<br", c))
    s["empty_p"] = len(re.findall(r"<p>\s*(?:&nbsp;|\u3000|\s)*</p>", c))
    s["nbsp"] = c.count("&nbsp;")
    # 7. 圖片缺 alt
    imgs = re.findall(r"<img[^>]*>", c)
    s["img_total"] = len(imgs)
    s["img_no_alt"] = sum(1 for t in imgs if not re.search(r'alt="[^"]+"', t))
    # 8. IG 殘留（explore hashtag / reel 連結）
    s["ig_residue"] = len(re.findall(r"instagram\.com/(?:explore|reel)", c))
    # 9. 內文字數（價值代理）
    s["text_len"] = len(text_only.strip())
    return s


def bucket(s):
    """粗分型（人工再細修）。"""
    if s["entity_refs"] > 50:
        return "ENTITY_ENCODED"          # 整篇實體編碼（最舊 IG 倒貼批）
    if s["h2"] >= 2 and s["pua_chars"] == 0 and s["mojibake_markers"] == 0 \
            and s["strong"] <= 4:
        return "CLEAN"                    # 結構正確（你自己 DLV-2 產的）
    if s["h3"] >= 8 and s["h2"] == 0:
        return "ALL_H3"                   # 整篇全 H3（仨弄型）
    if s["h2"] == 0 and s["strong"] > 8 and s["text_len"] > 600:
        return "ALL_BOLD_NO_HEADING"      # 全粗體假標題（呀屋/樂天型）
    return "MIXED_REVIEW"                 # 其他，需人工看


def suggest(s, b):
    """建議處理路線。"""
    if b == "CLEAN":
        # 乾淨文唯一通病通常是 alt 空
        return "只補 alt" if s["img_no_alt"] else "免處理"
    if s["text_len"] < 400:
        return "略過/考慮 noindex（太薄，IG 倒貼）"
    if b == "ENTITY_ENCODED":
        return "B 重建（解碼+一→一+重排，內容若夠厚才值得）"
    return "A 救版（重排結構+清 emoji+補 alt）"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sample", type=int, default=None, help="只掃最舊 N 篇")
    ap.add_argument("--out", default="audit_report.csv", help="輸出 CSV 檔名")
    args = ap.parse_args()

    print("抓取文章中…（只讀取，不修改）")
    posts = fetch_all(sample=args.sample)
    print(f"共抓到 {len(posts)} 篇，開始診斷…\n")

    cols = ["id", "date", "bucket", "suggest", "text_len",
            "entity_refs", "yi_bopomofo", "pua_chars", "mojibake_markers",
            "h2", "h3", "strong", "br", "empty_p",
            "img_total", "img_no_alt", "ig_residue", "link"]

    counts = {}
    rows = []
    for p in posts:
        content = (p.get("content") or {}).get("rendered", "")
        s = diagnose(content)
        b = bucket(s)
        counts[b] = counts.get(b, 0) + 1
        row = {
            "id": p.get("id"),
            "date": (p.get("date") or "")[:10],
            "bucket": b,
            "suggest": suggest(s, b),
            "link": p.get("link", ""),
        }
        row.update({k: s[k] for k in s})
        rows.append(row)

    with open(args.out, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)

    print("=== 分型統計 ===")
    for b, n in sorted(counts.items(), key=lambda x: -x[1]):
        print(f"  {b:22s} {n} 篇")
    total_alt = sum(r["img_no_alt"] for r in rows)
    print(f"\n全站缺 alt 的圖片總數：{total_alt}")
    print(f"\n完成 → {args.out}（用 Excel 或 Numbers 打開）")


if __name__ == "__main__":
    main()
