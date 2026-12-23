# claude-skills

給同事用的 Claude Code skills，內容已去識別化（不含客戶名稱、契約內容等業務機敏資訊）。<br>
**第一次來：每個 skill 都有說明簡報，先點「說明簡報 線上看」了解這個 skill 適不適合你，再下載 ZIP。**

---

## 工具總覽

<table>
  <thead>
    <tr>
      <th align="left" width="190">Skill</th>
      <th align="left">重點功能</th>
      <th align="center" width="150">看說明／下載</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td valign="top"><a href="./test-plan-builder"><strong>測試計畫產製（RFP 可追溯）</strong></a><br><code>test-plan-builder</code><br>📖 有說明簡報</td>
      <td valign="top"><ul><li><strong>每條案例指得出依據</strong>｜依 RFP、SA 文件、會議紀錄、驗收條款寫，不讓 AI 腦補步驟</li><li><strong>雙向孤兒檢查</strong>｜抓出 SA 多寫、憑 RFP 猜、RFP 沒案例的項目，去留由 PM 判斷</li><li><strong>SA 回饋逐條核對</strong>｜抽出反黃／註解，改完自動檢查有沒有殘留</li></ul></td>
      <td align="center" valign="top"><a href="https://htmlpreview.github.io/?https://github.com/eleanoe75227/claude-skills/blob/main/test-plan-builder/intro.html"><img src="./.assets/btn-deck.svg" width="128" height="26" alt="說明簡報 線上看"></a><br><a href="https://github.com/eleanoe75227/claude-skills/raw/main/downloads/test-plan-builder.zip"><img src="./.assets/btn-zip.svg" width="128" height="26" alt="Skill ZIP 下載"></a><br><a href="./test-plan-builder/SKILL.md"><img src="./.assets/btn-doc.svg" width="128" height="26" alt="SKILL.md 說明"></a></td>
    </tr>
    <tr>
      <td valign="top"><a href="./system-test-screenshot"><strong>系統功能測試截圖</strong></a><br><code>system-test-screenshot</code><br>📖 有說明簡報</td>
      <td valign="top"><ul><li><strong>Playwright 實機測試</strong>｜多角色登入、逐步操作、紅框標註截圖、插回 Word</li><li><strong>四種流程</strong>｜批次截頁／Word 步驟自動截圖／自行設計測試／照測試計畫書執行</li><li><strong>判定紀律</strong>｜通過／未通過／未執行／非缺陷分清楚，對外報告與對內彙整分開</li></ul></td>
      <td align="center" valign="top"><a href="https://htmlpreview.github.io/?https://github.com/eleanoe75227/claude-skills/blob/main/system-test-screenshot/intro.html"><img src="./.assets/btn-deck.svg" width="128" height="26" alt="說明簡報 線上看"></a><br><a href="https://github.com/eleanoe75227/claude-skills/raw/main/downloads/system-test-screenshot.zip"><img src="./.assets/btn-zip.svg" width="128" height="26" alt="Skill ZIP 下載"></a><br><a href="./system-test-screenshot/SKILL.md"><img src="./.assets/btn-doc.svg" width="128" height="26" alt="SKILL.md 說明"></a></td>
    </tr>
    <tr>
      <td valign="top"><a href="./issue-triage"><strong>報修處理</strong></a><br><code>issue-triage</code><br>📖 有說明簡報</td>
      <td valign="top"><ul><li><strong>一案一頁設定</strong>｜主流程共用，每個專案只填來源、登記表、環境、開單與回覆格式</li><li><strong>人只顧關卡</strong>｜AI 登記、分類附依據、重現、擬草稿；寄信、開單、正式環境寫入一定先給人看</li><li><strong>登記表不寫亂</strong>｜附 xlsx 讀寫腳本：下拉值檢查、只追加、寫前備份寫後讀回；另附 IMAP 未讀／標已讀</li><li><strong>建表與撈信</strong>｜一支程式建好問題單＋儀表板（下拉、可否處理公式）；多案撈信把客服信箱來信整理進問題單，寄信給報修人即結案</li></ul></td>
      <td align="center" valign="top"><a href="https://htmlpreview.github.io/?https://github.com/eleanoe75227/claude-skills/blob/main/issue-triage/intro.html"><img src="./.assets/btn-deck.svg" width="128" height="26" alt="說明簡報 線上看"></a><br><a href="https://github.com/eleanoe75227/claude-skills/raw/main/downloads/issue-triage.zip"><img src="./.assets/btn-zip.svg" width="128" height="26" alt="Skill ZIP 下載"></a><br><a href="./issue-triage/SKILL.md"><img src="./.assets/btn-doc.svg" width="128" height="26" alt="SKILL.md 說明"></a></td>
    </tr>
    <tr>
      <td valign="top"><a href="./project-file-index"><strong>專案文件找檔助手</strong></a><br><code>project-file-index</code><br>📖 有說明簡報</td>
      <td valign="top"><ul><li><strong>秒查檔案位置</strong>｜只讀檔名建索引，數萬檔數秒重掃，回完整路徑</li><li><strong>判斷最新版並說理由</strong>｜版號→檔名日期→修改時間，判斷不出再看版本歷史表，最後由你選</li><li><strong>照你的慣例歸檔</strong>｜首次問卷學整理習慣；歸檔只複製、同名不覆蓋、永不刪除</li></ul></td>
      <td align="center" valign="top"><a href="https://htmlpreview.github.io/?https://github.com/eleanoe75227/claude-skills/blob/main/project-file-index/intro.html"><img src="./.assets/btn-deck.svg" width="128" height="26" alt="說明簡報 線上看"></a><br><a href="https://github.com/eleanoe75227/claude-skills/raw/main/downloads/project-file-index.zip"><img src="./.assets/btn-zip.svg" width="128" height="26" alt="Skill ZIP 下載"></a><br><a href="./project-file-index/SKILL.md"><img src="./.assets/btn-doc.svg" width="128" height="26" alt="SKILL.md 說明"></a></td>
    </tr>
    <tr>
      <td valign="top"><a href="./pm-weekly-agenda"><strong>PM 週會議程排程</strong></a><br><code>pm-weekly-agenda</code><br>📖 有說明簡報</td>
      <td valign="top"><ul><li><strong>依紅黃綠燈排議程</strong>｜讀專案燈號表與值日生輪值表，紅燈上半場、黃燈下半場、綠燈不報</li><li><strong>每週一次問齊</strong>｜日期、請假出差、上半場順序、人員異動、值日生代班，開工一次問完</li><li><strong>寫入前先看</strong>｜當週議程以新增分頁寫回，同名分頁就中止；專案總表跟著燈號表同步，先列差異、同意才寫</li></ul></td>
      <td align="center" valign="top"><a href="https://htmlpreview.github.io/?https://github.com/eleanoe75227/claude-skills/blob/main/pm-weekly-agenda/intro.html"><img src="./.assets/btn-deck.svg" width="128" height="26" alt="說明簡報 線上看"></a><br><a href="https://github.com/eleanoe75227/claude-skills/raw/main/downloads/pm-weekly-agenda.zip"><img src="./.assets/btn-zip.svg" width="128" height="26" alt="Skill ZIP 下載"></a><br><a href="./pm-weekly-agenda/SKILL.md"><img src="./.assets/btn-doc.svg" width="128" height="26" alt="SKILL.md 說明"></a></td>
    </tr>
    <tr>
      <td valign="top"><a href="./docx-fill-images"><strong>Word 補圖</strong></a><br><code>docx-fill-images</code><br>📖 有說明簡報</td>
      <td valign="top"><ul><li><strong>截圖依序就位</strong>｜一行指令把截圖換進全部【此處貼圖】，圖寬自動配合欄寬</li><li><strong>版面不跑掉</strong>｜裁 macOS 選單列、縮掉多出的空白頁，頁首頁尾原封不動</li><li><strong>產完自檢</strong>｜檢查佔位都換掉、圖片關聯沒斷、沒有開檔更新功能變數旗標</li></ul></td>
      <td align="center" valign="top"><a href="https://htmlpreview.github.io/?https://github.com/eleanoe75227/claude-skills/blob/main/docx-fill-images/intro.html"><img src="./.assets/btn-deck.svg" width="128" height="26" alt="說明簡報 線上看"></a><br><a href="https://github.com/eleanoe75227/claude-skills/raw/main/downloads/docx-fill-images.zip"><img src="./.assets/btn-zip.svg" width="128" height="26" alt="Skill ZIP 下載"></a><br><a href="./docx-fill-images/SKILL.md"><img src="./.assets/btn-doc.svg" width="128" height="26" alt="SKILL.md 說明"></a></td>
    </tr>
    <tr>
      <td valign="top"><a href="./notebooklm"><strong>NotebookLM 操作（轉載）</strong></a><br><code>notebooklm</code><br>📖 有說明簡報</td>
      <td valign="top"><ul><li><strong>CLI 操作 NotebookLM</strong>｜建筆記本、批次加來源、問答，一句話交代</li><li><strong>網頁版拿不到的格式</strong>｜簡報下載 .pptx、測驗匯出 JSON／Markdown、資料表匯出 CSV</li><li><strong>上游原檔</strong>｜轉載自 teng-lin/notebooklm-py（MIT），未修改；用自己的 Google 帳號登入</li></ul></td>
      <td align="center" valign="top"><a href="https://htmlpreview.github.io/?https://github.com/eleanoe75227/claude-skills/blob/main/notebooklm/intro.html"><img src="./.assets/btn-deck.svg" width="128" height="26" alt="說明簡報 線上看"></a><br><a href="https://github.com/eleanoe75227/claude-skills/raw/main/downloads/notebooklm.zip"><img src="./.assets/btn-zip.svg" width="128" height="26" alt="Skill ZIP 下載"></a><br><a href="./notebooklm/SKILL.md"><img src="./.assets/btn-doc.svg" width="128" height="26" alt="SKILL.md 說明"></a></td>
    </tr>
  </tbody>
</table>

## Mods（介面小玩意）

<table>
  <thead>
    <tr>
      <th align="left" width="190">Mod</th>
      <th align="left">重點功能</th>
      <th align="center" width="150">看說明／下載</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td valign="top"><a href="./clawd-pet"><strong>Clawd 像素寵物（紓壓用）</strong></a><br><code>clawd-pet</code><br>📖 有說明簡報</td>
      <td valign="top"><ul><li><strong>看一眼就知道 AI 在幹嘛</strong>｜讀檔、寫檔、跑終端、上網、派分身、出錯、完成各有動作</li><li><strong>等你時陪你</strong>｜講職場梗台詞、抓蝴蝶、伸懶腰、遛狗，5 分鐘沒動靜就睡著</li><li><strong>不打擾工作</strong>｜畫在右側欄，出錯一律略過不卡 Claude；動畫圖來自 Pixel Buddy（MIT）</li></ul></td>
      <td align="center" valign="top"><a href="https://htmlpreview.github.io/?https://github.com/eleanoe75227/claude-skills/blob/main/clawd-pet/intro.html"><img src="./.assets/btn-deck.svg" width="128" height="26" alt="說明簡報 線上看"></a><br><a href="https://github.com/eleanoe75227/claude-skills/raw/main/downloads/clawd-pet.zip"><img src="./.assets/btn-zip.svg" width="128" height="26" alt="Mod ZIP 下載"></a><br><a href="./clawd-pet/README.md">README 安裝說明</a></td>
    </tr>
  </tbody>
</table>

> 📖 **說明簡報**：每個資料夾裡的 `intro.html` 就是說明簡報（給人看的）；`SKILL.md` 是給 AI 讀的操作規則。<br>
> 線上看是透過 htmlpreview 轉成網頁；打不開時，下載 ZIP 解開後用瀏覽器開 `intro.html` 也一樣（← → 翻頁）。

## 安裝三步

1. 點表格裡的 **Skill ZIP** 下載。
2. 解壓縮，把整個資料夾（例如 `test-plan-builder/`）放進你專案的 `.claude/skills/` 底下。
3. 開 Claude Code，直接用一般說法交辦（例如「幫我寫測試計畫」），AI 會自己載入這個 skill，並先告訴你要準備哪些資料。

內容供參考與調整，實際使用時請依自己專案的素材與情境判斷，不保證直接適用。

## 各 skill 補充

- **notebooklm**：使用前需先安裝並登入：`uv tool install "notebooklm-py[browser]"` → `notebooklm login` → `notebooklm auth check --test --json`。登入憑證存在本機 `~/.notebooklm/`，請各自用自己的 Google 帳號登入，勿互相複製。
- **pm-weekly-agenda**：第一次使用時 AI 會跟你要五項固定設定（燈號表、輪值表、議程試算表連結、簡報共用資料夾、Google OAuth 憑證路徑）；產檔需 openpyxl，抓燈號表與寫回需 gspread、google-auth。
- **system-test-screenshot**：第一次使用請依 `roles.py` 開頭說明建立 `.env`（登入網址、欄位 selector、各角色帳密；勿進 git）；需 `pip install playwright pillow python-docx` 與 `playwright install chromium`，Excel 截圖限 macOS。
- **project-file-index**：只需 Python 3（Windows 安裝時勾選 Add to PATH），PDF 內容讀取可選裝 `pypdf`。
- **clawd-pet**（mod，不是 skill）：不放進 `.claude/skills/`；解開後用 `claude --plugin-dir <資料夾>` 試用，長期用把路徑加進環境變數 `CLAUDE_CODE_PLUGIN_DIRS`。終端機要能顯示圖片（Ghostty、kitty、cmux 等），細節見資料夾內 README。

## 維護說明

更新任何 skill／mod 後，執行 `python3 tools/build_zips.py` 重產 `downloads/` 的 ZIP 再推送。

## 更新紀錄

### clawd-pet

- **2026-12-13**：收錄 0.4.9（mod）：Pixel Buddy 動畫圖、65 句繁體台詞、等待時抓蝴蝶／伸懶腰／遛狗、沒有 pm-dash 時自動開自己的側欄、說明簡報 `intro.html`（9 頁）。

### issue-triage

- **2026-12-18**：新增 `build_issue_tab.py`（讀 JSON 設定建問題單＋儀表板：說明列、下拉、可否處理公式、條件格式、隱藏 AI 欄；`dash` 重建儀表板、`dropdowns` 重設下拉、`--print` 先看不連線）與 `mail_triage.py`（多案撈信：每案自己的客服信箱、試算表、模組清單、起算日與我方處理人員；`--job`／`--dry`／`--since`／`--days`；整理信件的 AI 命令可換）；新增規則：寄信給報修人＝該列結案、回信以客服信箱寄出、兩個人兩個 AI 共用的交接表、第一次做的設定先在測試環境試、一個案有新舊兩套做法時設定頁怎麼寫；設定頁範本、虛構範例、說明簡報（8 頁）同步更新。
- **2026-12-14**：多人／多台協作規則（撈信以信件 ID 去重、每批前重讀表、動手前先認領、共用帳號先互問）；撈信 `--since` 規則；回信收件＝報修人、副本＝窗口＋客服信箱、個別列加副本、紅字固定提醒句；新增 `reply_body.py`（本文組裝只補沒有 style 的段落，修紅字變黑、寄前核對）與 Apps Script `auto_timestamp.gs`（只打日期自動補時間）；登記表 AI 專用欄隱藏；設定頁範本、虛構範例、說明簡報同步補上。
- **2026-12-12**：收錄：收件到結案的報修流程、專案設定頁範本與虛構範例、登記表讀寫（tracker.py）與信件夾未讀（mail_unread.py）腳本、說明簡報 `intro.html`（7 頁）。

### project-file-index

- **2026-12-12**：新增說明簡報 `intro.html`（7 頁）。
- **2026-11-09**：收錄（以 6.8 萬檔資料夾驗證：盤點約 3 秒、建索引約 2 秒；Windows 實機待同事試跑回饋）。

### system-test-screenshot

- **2026-12-12**
  - SKILL.md 改成標準結構：開工資料表、解決什麼問題、11 條常見誤區、檔案清單。
  - 流程C：越權測試結果只寫對內彙整、不進對外報告；不自行推測案例對應哪條 RFP。
  - 流程D：RFP 需求編號只沿用測試計畫書；報告格式沒有需求編號欄就不自行加欄，改在對內彙整放對照表。
  - 新增通用做法：會寄通知的流程用測試帳號、真實人名先遮、閒置登出改常駐登入；REFERENCE 補 selector 技巧與踩雷。
  - `report_status.py` 新增 `--id` 自訂項目編號格式。
  - 新增說明簡報 `intro.html`（8 頁）。
- **2026-11-05**：收錄。

### pm-weekly-agenda

- **2026-12-23**：改成 116 年新制：每週四開一次會，專案分紅黃綠燈（紅＝上半場、黃＝下半場、綠＝不報）；新增 `fetch_lights.py`（只讀燈號表 A～D 欄）與 `sync_master.py`（專案總表跟著燈號表同步，預設只列差異；燈號表沒寫的成員、類型、目標保留總表原值）；輪值表依年度自動選分頁、停開週會停下來；`push_to_sheet.py` 新增 `--inplace` 就地改寫、固定分頁數自動算。115 年底前的舊制設定照舊可用。說明簡報同步更新。
- **2026-12-12**：新增說明簡報 `intro.html`（7 頁）。
- **2026-11-20**：新增 Step 6「把當週議程新增分頁寫回試算表」（`scripts/push_to_sheet.py`，同名分頁中止不覆寫、備註與會議室沿用最近分頁）與當週雲端資料夾「先查再建」規則；config 新增 `upper_label_notes`、`absentees.note`、`upper_proxies` 一人代報多案；`lower_order_override` 漏列時報錯；開頭改為「固定設定」四項，未填先跟使用者索取、已填每次確認。
- **2026-11-03**：收錄。

### docx-fill-images

- **2026-12-12**：新增說明簡報 `intro.html`（7 頁）。
- **2026-10-28**：收錄。

### notebooklm

- **2026-12-12**：新增說明簡報 `intro.html`（7 頁）。
- **2026-10-10**：收錄（上游 notebooklm-py v0.7.3 原檔）。

### test-plan-builder

- **2026-12-12**
  - 新增「雙向孤兒檢查」與 `scripts/trace_orphans.py`：需求↔SA出處↔案例兩頭都查（SA 多寫、憑 RFP 猜、只對到會議紀錄、引用未定案、RFP 無案例、自編編號等 7 類），只列不改，去留由 PM 判斷。
  - 新增「交付機關版的寫法」：預期結果寫功能性敘述、不引用內部來源、不寫自曝語句、RFP 原文逐字保留、他人原檔交付前先清註解與內部標記。
  - SKILL.md 改成標準結構：開工資料表＋三個決策、流程總覽、常見誤區、檔案清單。
  - 腳本補 Windows 主控台 UTF-8 處理與相依套件說明。
  - 新增說明簡報 `intro.html`（7 頁）。
- **2026-09-28**
  - 開工前新增三個詢問決策：交付形式（一份主文件／主文件＋附件）、案例撰寫方式（預設全部寫完／先交3～5個樣本給SA確認寫法）、審閱分工。
  - 依SA實際審閱回饋新增10條寫作規則（通用原則7條＋可依客戶慣例調整的預設寫法3條），前後對照範例見 `references/case_writing_rules.md`。
  - 「定測試範圍」擴大到整合、壓力、資料移轉測試；不在RFP範圍的項目不列入。
  - 新增SA審閱回饋的抽取與自動核對流程（`references/sa_feedback_verification.md`、`scripts/review_marks.py`）。
  - 新增「Word與建置程式同步」規則、待確認標記分兩種（給SA確認／PM自行處理）。
- **2026-09-21**：初版。
