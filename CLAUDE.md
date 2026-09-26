> 全域鐵則見 ~/.claude/CLAUDE.md。本檔只寫本專案特有事實。

## 是什麼
amyeatgo.com 部落格跑版盤點/清理工具。掃描 WordPress 全站已發布文章，診斷痞客邦搬遷造成的三種壞法（HTML 數字實體編碼 / 舊式 emoji 崩字 / 全 H3 假標題），輸出 CSV 分型清單。

## 啟動/重啟
按需手動執行，無常駐，勿嘗試重啟。
```bash
pip install requests
python3 audit_posts.py --sample 5 --out reports/sample.csv  # 先試水溫
python3 audit_posts.py --out reports/full.csv               # 全站掃描
```
注意：腳本實際在專案根目錄 `audit_posts.py`，不在 `scripts/` 子目錄（README 路徑有誤，實測以此為準）。

## 關鍵檔 / 指令
- `audit_posts.py`：主腳本，read-only，只打公開 REST API，不需登入、不修改任何文章
- `reports/`：CSV 輸出目錄
- 若存在 `.env` 或 `config.py`：機密設定，勿讀取內容

## 雷區
- README 寫 `scripts/audit_posts.py`，實測腳本在根目錄 `audit_posts.py`，路徑不符
- 重建文章只能重組現有真實內容，不可腦補加料（違反 v2.12 真實性分流）
- 所有「寫回」操作須先單篇試跑預覽，確認後才批次；先備份再批改，不可逆操作要有退路
- 薄的 IG 倒貼文章不值修，優先修有厚度的菜單評論（詳 README 分流邏輯）

## VanHex 正本
系統分布正本在 Google Drive：`我的雲端硬碟/VanHex/VanHex_系統分布.md`（本機無 Drive 連接器、系統現況先讀本機鏡像 /root/work-reminder/docs/VanHex_系統分布.md（以 Drive 為最終正本、鏡像可能落後）；不確定就問使用者，勿自寫系統清單）。凡結構性變動（新服務/改 port/改啟動方式/狀態改變）須當次提醒使用者更新 Drive 正本。
