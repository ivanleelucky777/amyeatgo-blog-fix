#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
fetch_gsc.py — 從 Google Search Console 拉取成效資料（純讀取）

用法：
    python3 fetch_gsc.py                      # 過去 90 天，依網頁
    python3 fetch_gsc.py --days 28            # 改天數
    python3 fetch_gsc.py --dim query          # 改成看搜尋字詞
    python3 fetch_gsc.py --dim page,query     # 網頁 × 搜尋字詞交叉

輸出：reports/gsc_<維度>_<天數>d_<日期>.csv

注意：本腳本只呼叫 searchanalytics.query（唯讀 API），
      不會修改 GSC 任何設定、不會提交索引、不會送出任何寫入請求。
"""

import argparse
import csv
import datetime as dt
import os
import sys

try:
    from google.oauth2 import service_account
    from googleapiclient.discovery import build
except ImportError:
    sys.exit("缺套件，請先執行：\n"
             "  pip install google-auth google-api-python-client --break-system-packages")

SITE_URL = "https://amyeatgo.com/"
KEY_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "gsc-key.json")
SCOPES = ["https://www.googleapis.com/auth/webmasters.readonly"]  # 唯讀範圍


def get_service():
    if not os.path.exists(KEY_FILE):
        sys.exit(f"找不到金鑰檔：{KEY_FILE}")
    creds = service_account.Credentials.from_service_account_file(
        KEY_FILE, scopes=SCOPES)
    return build("searchconsole", "v1", credentials=creds, cache_discovery=False)


def fetch(service, dimensions, start, end):
    """分頁拉取全部資料（GSC 單次上限 25000 列）"""
    rows, start_row = [], 0
    while True:
        body = {
            "startDate": start,
            "endDate": end,
            "dimensions": dimensions,
            "rowLimit": 25000,
            "startRow": start_row,
        }
        resp = service.searchanalytics().query(
            siteUrl=SITE_URL, body=body).execute()
        batch = resp.get("rows", [])
        rows.extend(batch)
        if len(batch) < 25000:
            break
        start_row += 25000
        print(f"  已取 {len(rows)} 列，繼續…")
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=90, help="回看天數（預設 90）")
    ap.add_argument("--dim", default="page",
                    help="維度，逗號分隔：page / query / date / country / device")
    ap.add_argument("--top", type=int, default=30, help="終端機顯示前幾名（預設 30）")
    args = ap.parse_args()

    dims = [d.strip() for d in args.dim.split(",") if d.strip()]
    # GSC 資料有 2-3 天延遲，結束日往前抓 3 天避免拿到空資料
    end = dt.date.today() - dt.timedelta(days=3)
    start = end - dt.timedelta(days=args.days)

    print(f"網站：{SITE_URL}")
    print(f"期間：{start} ~ {end}（{args.days} 天）")
    print(f"維度：{'、'.join(dims)}")
    print("拉取中…")

    service = get_service()
    rows = fetch(service, dims, str(start), str(end))

    if not rows:
        print("\n沒有資料。可能原因：期間內無曝光，或 service account 尚未生效（新增後可能要等幾分鐘）。")
        return

    # 依曝光排序
    rows.sort(key=lambda r: r.get("impressions", 0), reverse=True)

    os.makedirs("reports", exist_ok=True)
    fname = f"reports/gsc_{'-'.join(dims)}_{args.days}d_{dt.date.today()}.csv"

    with open(fname, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(dims + ["曝光", "點擊", "CTR%", "平均排名"])
        for r in rows:
            w.writerow(r["keys"] + [
                r.get("impressions", 0),
                r.get("clicks", 0),
                round(r.get("ctr", 0) * 100, 2),
                round(r.get("position", 0), 1),
            ])

    total_imp = sum(r.get("impressions", 0) for r in rows)
    total_clk = sum(r.get("clicks", 0) for r in rows)

    print(f"\n共 {len(rows)} 列，已寫入 {fname}")
    print(f"總曝光 {total_imp:,}｜總點擊 {total_clk:,}｜"
          f"整體 CTR {total_clk/total_imp*100:.2f}%" if total_imp else "")

    # 終端機摘要
    print(f"\n── 曝光前 {args.top} ──")
    for i, r in enumerate(rows[:args.top], 1):
        key = r["keys"][0]
        if key.startswith("https://amyeatgo.com/"):
            key = key.replace("https://amyeatgo.com/", "/")
        try:
            from urllib.parse import unquote
            key = unquote(key)
        except Exception:
            pass
        print(f"{i:>3}. 曝光{r.get('impressions',0):>6}  "
              f"點擊{r.get('clicks',0):>4}  "
              f"排名{r.get('position',0):>5.1f}  {key[:60]}")

    # 選文建議：排名 5-20 且有曝光 = 最值得救
    sweet = [r for r in rows
             if 5 <= r.get("position", 999) <= 20 and r.get("impressions", 0) >= 10]
    if sweet:
        print(f"\n🥇 甜蜜區（排名 5-20、曝光≥10）共 {len(sweet)} 筆，投報率最高：")
        for i, r in enumerate(sweet[:15], 1):
            key = r["keys"][0].replace("https://amyeatgo.com/", "/")
            try:
                from urllib.parse import unquote
                key = unquote(key)
            except Exception:
                pass
            print(f"{i:>3}. 曝光{r.get('impressions',0):>6}  "
                  f"點擊{r.get('clicks',0):>4}  "
                  f"排名{r.get('position',0):>5.1f}  {key[:60]}")


if __name__ == "__main__":
    main()
