# 資料來源

- 卡片與 Q&A（`all_cards.json` 1,536 種、`all_qna.json` 817 則）：https://github.com/Qrimpuff/hocg-fan-sim-assets ，`gh-pages` 分支 commit `2f69cf36bf20d91a7d72cd508b9e681fa5f897ae`（2026-12-18 取得），MIT 授權。由 `tools/fetch_all.py` 產生，移除插圖資訊和英文翻譯（有一部分來自別的粉絲，沒有寫授權）。引擎直接讀 `all_cards.json`。
- 不逐張和官方卡頁核對，直接相信卡片資料。同一卡號各版的措辭可能不同（例如 hBP01-088），一律以最新版為準。
- 青、紫エール的卡號是 `hY04-001`、`hY05-001`；hSD12-014 的バトンタッチ欄是空的。
- 和來源不同的一處：hBP03-023 ぺこら 的エクストラ，來源的日文是空的，這裡照初版官方卡頁寫「このホロメンがダウンした時、自分のライフ-2」（`tools/fetch_all.py` 的 `JP_FIXES`）。再版的官方卡頁沒印這行，但其他 67 種 Buzz 卡都有，判斷是漏印。

## 牌組

- 測試用的固定牌組在 `tests/fixture_decks.json`。`justice`、`advent` 是兩副預組（https://hololive-official-cardgame.com/products/post/advent-justice/ ）。
- 同一個檔的 `moona`、`watame`、`azki`、`kronii`：日版官方「ワールドグランプリ26-27 東京」（2026-11-23）活動報告 https://hololive-official-cardgame.com/news_detail/report_wgp26-27_tokyo/ 的冠軍牌組（DeckLog 1XWLKJ、MJ9YQ、13QKA8、1D27GU）。
- 同一個檔的 `kaela`、`mio`、`kobo`、`subaru`、`mela`、`raden`：從 DeckLog 抓的，代碼寫在各牌組的 `decklog`。
- 選單、模擬賽和訓練用的真實入賞牌組在 `decks/training/`，代號是 DeckLog 代碼：
  - `lists.json`：牌組內容，來自 DeckLog（https://decklog.bushiroad.com/ ）。
  - `results.json`、`shares.json`：名次和入賞佔比，整理自 hOCG Logs（https://hocg-logs.holotune.jp/ ），抓取日期寫在檔案裡。
  - `art.json`：每張卡用哪個版本的圖，來自 DeckLog。`base_art.json`：每種卡的基本圖，由 `tools/fetch_card_images.py` 記下。

## 卡圖

- 從卡牌官網（https://hololive-official-cardgame.com/ ）下載，縮小後放在 `site/`。權利屬於 © COVER，不在 MIT 授權範圍內。
