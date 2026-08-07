#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
analyze_gsc.py — 分析 fetch_gsc.py 產出的 page,query CSV

回答三個問題：
  1. 每篇文章的曝光，是「純商家查詢」還是「主題詞」來的？
  2. 龜巢咖啡（唯一 CTR 正常的頁面）跟其他篇差在哪？
  3. 錨點連結是稀釋主頁，還是額外多拿版位？

用法：
    python3 analyze_gsc.py reports/gsc_page-query_90d_2026-08-07.csv
"""

import csv
import re
import sys
from collections import defaultdict
from urllib.parse import unquote

# ── 查詢分類規則 ──────────────────────────────────────
# 純商家意圖：Google 商家面板會直接回答，使用者通常不點網站（zero-click）
BIZ_SUFFIX = ["的評論", "的圖片", "的菜單", "評論", "圖片", "菜單", "電話",
              "地址", "營業時間", "訂位", "價格", "menu", "google"]
# 主題詞：帶比較/探索意圖，會點進去看內容
TOPIC_WORDS = ["推薦", "吃到飽", "美食", "必吃", "好吃", "排行", "懶人包",
               "攻略", "親子", "聚餐", "宵夜", "平價", "cp值", "口碑",
               "比較", "值得", "有什麼", "哪家", "哪間"]


def classify(q):
    ql = q.lower().strip()
    has_topic = any(w in ql for w in TOPIC_WORDS)
    has_biz = any(ql.endswith(s) or (" " + s) in ql for s in BIZ_SUFFIX)
    if has_topic and not has_biz:
        return "主題詞"
    if has_biz:
        return "商家查詢"
    # 沒有主題詞、也沒有後綴 → 多半是純店名
    return "純店名"


def short(url):
    u = unquote(url).replace("https://amyeatgo.com/", "/")
    return u[:44]


def main():
    if len(sys.argv) < 2:
        sys.exit("用法：python3 analyze_gsc.py <csv路徑>")

    rows = []
    with open(sys.argv[1], encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            rows.append({
                "page": r["page"],
                "query": r["query"],
                "imp": int(r["曝光"]),
                "clk": int(r["點擊"]),
                "pos": float(r["平均排名"]),
                "anchor": "#" in r["page"],
            })

    # ── Q3：錨點 vs 主頁 ─────────────────────────────
    print("=" * 74)
    print("Q3　錨點是稀釋還是加分")
    print("=" * 74)
    base = defaultdict(lambda: {"main_i": 0, "main_c": 0, "anc_i": 0, "anc_c": 0, "anc_n": 0})
    for r in rows:
        b = r["page"].split("#")[0]
        d = base[b]
        if r["anchor"]:
            d["anc_i"] += r["imp"]; d["anc_c"] += r["clk"]; d["anc_n"] += 1
        else:
            d["main_i"] += r["imp"]; d["main_c"] += r["clk"]

    anc_pages = sorted([(v["anc_i"], k, v) for k, v in base.items() if v["anc_i"] > 0],
                       reverse=True)[:8]
    print(f"{'頁面':<46}{'主頁曝光':>9}{'錨點曝光':>9}{'錨點數':>7}{'主頁CTR':>9}")
    print("-" * 74)
    for _, k, v in anc_pages:
        ctr = v["main_c"] / v["main_i"] * 100 if v["main_i"] else 0
        print(f"{short(k):<46}{v['main_i']:>9,}{v['anc_i']:>9,}{v['anc_n']:>7}{ctr:>8.2f}%")
    print("\n判讀：主頁曝光若仍高於同級文章 → 錨點是【額外加分】，不要動 H3。")
    print("      主頁曝光若異常偏低（遠低於錨點總和）→ 才可能是【稀釋】。\n")

    # ── Q1 + Q2：每篇的查詢意圖組成 ──────────────────
    print("=" * 74)
    print("Q1/Q2　各頁曝光的查詢意圖組成（只列主頁，排除錨點）")
    print("=" * 74)
    comp = defaultdict(lambda: defaultdict(lambda: [0, 0]))  # page -> type -> [imp, clk]
    tot = defaultdict(lambda: [0, 0])
    for r in rows:
        if r["anchor"]:
            continue
        t = classify(r["query"])
        comp[r["page"]][t][0] += r["imp"]
        comp[r["page"]][t][1] += r["clk"]
        tot[r["page"]][0] += r["imp"]
        tot[r["page"]][1] += r["clk"]

    top = sorted(tot.items(), key=lambda x: -x[1][0])[:12]
    print(f"{'頁面':<40}{'曝光':>8}{'CTR':>7}{'主題詞':>8}{'商家':>7}{'純店名':>8}")
    print("-" * 78)
    for page, (i, c) in top:
        ctr = c / i * 100 if i else 0
        d = comp[page]
        pct = lambda t: d[t][0] / i * 100 if i else 0
        print(f"{short(page):<40}{i:>8,}{ctr:>6.2f}%"
              f"{pct('主題詞'):>7.0f}%{pct('商家查詢'):>6.0f}%{pct('純店名'):>7.0f}%")

    # ── 全站彙總 ────────────────────────────────────
    print("\n" + "=" * 74)
    print("全站彙總（排除錨點）")
    print("=" * 74)
    agg = defaultdict(lambda: [0, 0])
    for r in rows:
        if r["anchor"]:
            continue
        agg[classify(r["query"])][0] += r["imp"]
        agg[classify(r["query"])][1] += r["clk"]
    ti = sum(v[0] for v in agg.values())
    print(f"{'類型':<12}{'曝光':>10}{'佔比':>8}{'點擊':>8}{'CTR':>8}")
    print("-" * 48)
    for t in ["主題詞", "商家查詢", "純店名"]:
        i, c = agg[t]
        print(f"{t:<12}{i:>10,}{i/ti*100:>7.1f}%{c:>8,}{(c/i*100 if i else 0):>7.2f}%")

    print("\n判讀：")
    print("  主題詞 CTR 明顯高於商家查詢 → 證實 zero-click 假說，")
    print("  低 CTR 不是文章壞，而是曝光來源本身不會被點。")
    print("  → 對策是【打主題詞】，不是改標題。")
    print("  若兩者 CTR 接近 → 假說不成立，問題出在呈現層，改標題有效。\n")

    # ── 主題詞明細：這是真正值錢的部分 ────────────────
    print("=" * 74)
    print("主題詞查詢明細（曝光前 25）── 這些才是可經營的關鍵字")
    print("=" * 74)
    tq = [r for r in rows if not r["anchor"] and classify(r["query"]) == "主題詞"]
    tq.sort(key=lambda r: -r["imp"])
    if not tq:
        print("（沒有任何主題詞流量 —— 這本身就是最重要的結論）")
    else:
        print(f"{'查詢':<34}{'曝光':>7}{'點擊':>6}{'排名':>7}  頁面")
        print("-" * 78)
        for r in tq[:25]:
            print(f"{r['query'][:32]:<34}{r['imp']:>7,}{r['clk']:>6}{r['pos']:>7.1f}  {short(r['page'])[:26]}")


if __name__ == "__main__":
    main()
