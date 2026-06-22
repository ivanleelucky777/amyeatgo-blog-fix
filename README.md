# amyeatgo-blog-fix

amyeatgo.com 部落格「痞客邦搬遷跑版」清理工程的運維腳本。
與 `amy-skill`（規則 SSOT）分開，這裡只放部落格運維工具，不碰那 11 個 skill 檔。

## 背景

部分文章從痞客邦搬到 WordPress 時跑版，後台診斷出三種壞法：

| 批次 | 後台壞法 |
|---|---|
| 最舊（2024，IG 倒貼） | 整篇 HTML 數字實體編碼 + 「一」變注音「ㄧ」(U+3127) + 無標題 + IG 殘留 |
| 中期（2025/12–2026/01） | 舊式 emoji 崩成單字（北戀塞數…）+ 全粗體假標題 or 整篇全 H3 |
| 自產（2026/05–） | ✅ 乾淨（DLV-2 產線，正確 H2/H3 + ez-toc） |

另：全站圖片普遍 `alt` 為空（含乾淨文），為獨立的全站 SEO 補強項。

## 處理原則

- 同時看「壞法」與「價值」分流：薄的 IG 倒貼不值得花力氣，厚的菜單評論才重建。
- 救版兩路線：**A 救版**（重排結構/清 emoji/補 alt，文字不動）；**B 重建**（抽乾淨文字過 DLV-2 重排）。
- 鐵則：重建只能重組現有真實內容，**不可借機腦補加料**（守 v2.12 真實性分流）。
- 所有寫回操作先在單篇試跑、輸出預覽，確認後才批次；先備份再批改，不可逆操作要有退路。

## 腳本

| 檔 | 作用 | 狀態 |
|---|---|---|
| `scripts/audit_posts.py` | 全站盤點分型（**read-only**，不登入不修改） | ✅ |
| `scripts/`（待） | ENTITY_ENCODED 解碼 + 一→一 + 重排（先試跑預覽） | ☐ |
| `scripts/`（待） | 全站圖片補 alt | ☐ |

## 用法

```bash
pip install requests
python3 scripts/audit_posts.py --sample 5 --out reports/sample.csv   # 先試
python3 scripts/audit_posts.py --out reports/full.csv                # 全站
```

## 進度

- [x] 盤點腳本（read-only）
- [ ] 跑 sample 校正分型門檻
- [ ] 跑全站，產出 71 篇分型清單
- [ ] 決定各 bucket 走 A / B / 略過
- [ ] 寫重排腳本（先單篇預覽）
