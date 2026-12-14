# clawd-pet：等 AI 做事時的紓壓小夥伴

Claude Code 側欄裡的一隻像素小橘人：跟著 Claude 換動作（思考、讀檔、寫檔、跑終端、上網、派分身、用工具、出錯、完成），等你輸入時講職場梗台詞、偶爾抓蝴蝶／伸懶腰、牽小狗散步，等太久就跟水豚一起泡溫泉，放著 5 分鐘就戴睡帽睡著。純粹紓壓用，看一眼也知道 Claude 正在做什麼。

> **說明簡報：`intro.html`**（9 頁，有實際動畫）。GitHub 上不會直接顯示，請下載後用瀏覽器開。

## 需求

| 項目 | 說明 |
|---|---|
| Claude Code | 支援 mod（plugin hooks 模組）的版本 |
| 終端機 | 要能顯示圖片：Ghostty、kitty、cmux 等。Windows 終端機、tmux 裡只會顯示一行文字 |
| 側欄位置 | 側欄要停靠在右邊，終端機全螢幕模式 |
| 台詞畫成圖 | 只有 macOS（用系統字型畫）；其他系統台詞改用一般文字顯示 |
| 重產圖（選用） | `tools/` 的腳本要 Python 3＋Pillow；平常使用不需要 |

## 安裝

先試用（只有這次 session 載入）：

```bash
claude --plugin-dir /path/to/clawd-pet
```

長期使用：把資料夾路徑加進環境變數 `CLAUDE_CODE_PLUGIN_DIRS`（例如寫在 `~/.claude/settings.json` 的 `env` 裡），之後每個 session 都會載入；改了檔案，正在跑的 session 會自動重新載入。

## 顯示在哪裡

- 有裝 **pm-dash**（儀表板 mod）而且它的側欄開著：Clawd 接在儀表板底下。
- 沒有 pm-dash：開 session 幾秒後，Clawd 自動開自己的側欄分頁「Clawd」。
- 兩個側欄同時開會變成分頁，一次只顯示一個，點分頁切換。

## 指令

| 指令 | 做什麼 |
|---|---|
| `/clawd` | 一分多鐘演一遍所有動作（有任何活動就中斷） |
| `/clawd 分頁` | 改用自己的側欄分頁（會記住） |
| `/clawd 儀表板` | 放回 pm-dash 側欄下方（會記住；沒裝 pm-dash 時下次開 session 還是會自動用自己的分頁） |
| `/clawd 偵錯` | 看遛狗時每秒更新幾次、每趟幾秒 |

## 它會做什麼

| 時機 | 動作 |
|---|---|
| 送出問題後、工具做完回來 | 思考中 |
| Read／Grep／Glob | 翻代碼 |
| Edit／Write | 寫代碼 |
| Bash | 敲終端 |
| WebFetch／WebSearch／瀏覽器工具 | 上網查資料 |
| Agent（子代理） | 召喚分身 |
| 其他工具、MCP | 用工具 |
| 工具回傳錯誤 | 抓蟲子 |
| 這一輪做完 | 搞定！ |
| 等你輸入 | 每 8 秒一句台詞；每分鐘 15～25 秒間播一段抓蝴蝶或伸懶腰；最後 20 秒遛狗；5 分鐘睡著 |
| 等超過 2 分鐘 | 講台詞的時段改成頂著毛巾跟水豚泡溫泉 ♨（台詞混進溫泉句），遛狗照舊，5 分鐘睡著 |
| 思考超過 8 秒 | 也會偷偷抓蝴蝶或伸懶腰，工具一動就停 |

每個動作至少停 3 秒，太快的工具也看得到。所有錯誤一律吞掉，不會擋住 Claude 做事。

## 自訂台詞

改 `hooks/lines.ts`：一行一句、用單引號包起來，存檔後下一句就換上。泡溫泉時另外混進 `ONSEN_LINES` 的溫泉句。分享給別人前，記得拿掉人名和公司名。

## 檔案

| 路徑 | 內容 |
|---|---|
| `hooks/register.tsx` | 畫側欄、換圖、指令、跟 Claude 事件連動 |
| `hooks/pet.ts` | 狀態機（純函式，什麼時候換什麼動作） |
| `hooks/lines.ts` | 台詞清單 |
| `hooks/pet.test.tsx` | 測試：`claude plugin test <資料夾>` |
| `assets/` | 動畫圖（每張 33ms，3 列高、每欄 32px）與 `frames.json` |
| `scripts/render-text.js` | 把台詞畫成圖（macOS，取自 Pixel Buddy） |
| `tools/` | 重產圖的 Python 腳本：翻轉遛狗圖、遛狗邊緣裁切、抓蝴蝶／伸懶腰動畫、泡溫泉（`build_onsen.py`） |
| `intro.html` | 說明簡報 |

## 致謝與授權

動畫圖、部分台詞（簡體轉台灣繁體）、`scripts/render-text.js` 來自 **[Pixel Buddy](https://github.com/buildinpublichub/YAHAClass-Document/tree/main/pixel-buddy)**（作者 buildinpublichub，MIT 授權），授權全文見 `assets/LICENSE-pixel-buddy`。抓蝴蝶、伸懶腰兩段動畫由 `tools/build_idle_extras.py` 以原作角色像素改繪；泡溫泉的水豚、溫泉是本 mod 原創繪製（`tools/build_onsen.py`），Clawd 取原作角色像素。
