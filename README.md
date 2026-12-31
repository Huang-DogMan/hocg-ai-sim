<h1 align="center">hOCG AI Sim（hOCG 對戰模擬）</h1>

<p align="center">
  <strong>和 AI 對打日版 hololive OFFICIAL CARD GAME，看懂每一步選得好不好。</strong><br>
  免費，不用註冊，所有計算都在自己的瀏覽器裡進行。
</p>

<p align="center">
  <a href="https://huang-dogman.github.io/hocg-ai-sim/"><img src="https://img.shields.io/badge/play-in%20browser-informational" alt="在瀏覽器直接玩"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/code-MIT-brightgreen" alt="程式碼授權：MIT"></a>
  <img src="https://img.shields.io/badge/unofficial-fan%20work-orange" alt="非官方粉絲作品">
</p>

<p align="center">
  <a href="#快速開始">快速開始</a> ·
  <a href="#功能">功能</a> ·
  <a href="#收錄範圍">收錄範圍</a> ·
  <a href="#權利聲明">權利聲明</a>
</p>

<p align="center">
  <img src="docs/images/screenshot.png" width="800" alt="對戰畫面，每個選項標出估計勝率">
</p>

> **非官方的粉絲作品，不營利。** 卡圖、卡片名稱和卡片文字的權利屬於 © COVER。

## 快速開始

**打開 [huang-dogman.github.io/hocg-ai-sim](https://huang-dogman.github.io/hocg-ai-sim/) 就能玩**，不用安裝任何東西。

第一次打開要下載約 20 MB，請稍等一下。建議用電腦版的 Chrome 或 Edge，手機目前不適合。

## 功能

|           | 可以做什麼                           |
| --------- | ------------------------------- |
| **指定對戰**  | 選自己和對手的牌組，和 AI 打一場；也可以看 AI 對打   |
| **AI 提示** | 顯示每個選項的估計勝率。可以先自己想再對答案、直接顯示，或關掉 |
| **覆盤**    | 打完分析整場，找出和 AI 的選擇差最多的地方         |
| **模擬賽**   | 全程沒有提示，開打前只知道對手的推し              |

## 收錄範圍

|          |                      |
| -------- | -------------------- |
| **推し**   | 13 位，各有 3 副以上的真實入賞牌組 |
| **卡片**   | 334 種可以用來對戰          |
| **規則**   | 日版總合規則 ver. 1.10.1   |
| **介面語言** | 繁體中文，卡片效果是日文原文       |

## 注意事項

- 勝率是 AI 自己模擬很多場算出來的，只供參考，不是標準答案。
- 規則和卡片效果可能有錯，以[官方網站](https://hololive-official-cardgame.com/)為準。
- 對局紀錄只存在瀏覽器裡。清除網站資料就會不見，可以匯出需要的紀錄檔。

## 權利聲明

卡圖、卡片名稱、卡片文字和相關內容的權利屬於 © COVER，不在下面的 MIT 授權範圍內。權利人如果有疑慮，請寄信到 [bonkbook9000@gmail.com](mailto:bonkbook9000@gmail.com)，會盡快處理或下架。

**日本語**：本サイトは非公式・非営利のファン作品です。カード画像、カード名、カードテキスト、および関連する内容の権利は © COVER に帰属し、下記の MIT ライセンスの対象外です。権利者の方で問題がございましたら、[bonkbook9000@gmail.com](mailto:bonkbook9000@gmail.com) までご連絡ください。速やかに修正または削除いたします。

## 授權

程式碼採用 [MIT 授權](LICENSE)，大部分是在 AI（Claude Code）協助下寫的。用到的其他作品：

- 卡片資料：[hocg-fan-sim-assets](https://github.com/Qrimpuff/hocg-fan-sim-assets)
- 入賞牌組：[hOCG Logs](https://hocg-logs.holotune.jp/)、[DeckLog](https://decklog.bushiroad.com/)
- 在瀏覽器執行 Python：[Pyodide](https://pyodide.org/)、[NumPy](https://numpy.org/)，授權全文在 [`site/licenses.txt`](site/licenses.txt)
