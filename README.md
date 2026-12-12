# claude-skills

可分享的 Claude Code skills，內容已去識別化（不含客戶名稱、契約內容等業務機敏資訊），供下載、參考、自行調整使用。

## 目前收錄

- **test-plan-builder**：依RFP需求、SA文件、會議紀錄與驗收條款，建立可雙向追溯的測試計畫。詳見該資料夾內的 SKILL.md。
- **docx-fill-images**：把截圖依序插進 docx 的「【此處貼圖】」佔位，自動配欄寬、裁 macOS 選單列、防尾端空白頁、產完自檢（佔位、圖片關聯、更新功能變數旗標）。只用 zipfile 改 XML，不經 python-docx 存檔。
- **notebooklm**：透過 notebooklm-py CLI 操作 Google NotebookLM（建筆記本、加來源、問答、產生/下載各類產出）。轉載自 [teng-lin/notebooklm-py](https://github.com/teng-lin/notebooklm-py)（MIT 授權，v0.7.3），未修改。使用前需先安裝並登入：`uv tool install "notebooklm-py[browser]"` → `notebooklm login` → `notebooklm auth check --test --json`。登入憑證存在本機 `~/.notebooklm/`，請各自用自己的 Google 帳號登入，勿互相複製。

- **pm-weekly-agenda**：從 Google Sheets 的議程總表＋值日生輪值表，自動排出 PM 週會議程（主管列管專案上半場自動配時段、請假／出差標註、週二取消併週四、離職者專案改掛），並可把當週議程以「新增分頁」寫回議程試算表、建立當週簡報資料夾。第一次使用時 AI 會跟你要四項固定設定（兩份 Google Sheets 連結、簡報共用資料夾、Google OAuth 憑證路徑）並記在 SKILL.md 開頭，之後每次開工只確認有沒有變。需搭配 Google Drive 連接器讀取；產檔用 `scripts/generate_agenda.py`（需 openpyxl），寫回用 `scripts/push_to_sheet.py`（需 gspread、google-auth，只跑產檔可不裝）。
- **system-test-screenshot**：用 Playwright 做系統實機測試＋紅框截圖佐證＋測試報告。依素材分四個流程（批次截頁／Word 測試步驟自動截圖／依需求或 bug 單自行設計測試／照測試計畫書逐項執行），內含多角色登入（session 復用、驗證碼人工輸入）、紅框標註、Excel 背景截圖、報告截圖格盤點，以及「通過／未通過／未執行／非缺陷」判定紀律。第一次使用請依 `roles.py` 開頭說明在該資料夾建立 `.env`（登入網址、欄位 selector、各角色帳密；勿進 git）；需 `pip install playwright pillow python-docx` 與 `playwright install chromium`，Excel 截圖限 macOS。
- **project-file-index**：專案文件找檔助手。替專案資料夾（本機或雲端同步資料夾皆可）建檔名索引，秒查「某份文件放在哪」、判斷「哪個是最新版」並附理由、依自己的慣例歸檔。首次使用先用 `survey.py` 盤點資料夾結構與命名習慣（只讀），Claude 再依盤點結果出問卷，把你的整理邏輯寫成 `~/.file-index/我的慣例.md`，之後都照它運作；檔名判斷不出時用 `peek.py` 讀候選檔的版本歷史表、認出複製品；必要時才提議建知識庫（不一定要用 Obsidian）。永不刪檔、歸檔只複製。只需 Python 3（Windows 安裝時勾選 Add to PATH），PDF 內容讀取可選裝 `pypdf`。

## 使用方式

複製對應資料夾到你的 `.claude/skills/` 底下即可。有附 `intro.html` 的 skill，先用瀏覽器打開看說明簡報（← → 翻頁），確認適不適合你再裝。內容供參考與調整，實際使用時請依自己專案的素材與情境判斷，不保證直接適用。

## 更新紀錄

### project-file-index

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

- **2026-11-20**：新增 Step 6「把當週議程新增分頁寫回試算表」（`scripts/push_to_sheet.py`，同名分頁中止不覆寫、備註與會議室沿用最近分頁）與當週雲端資料夾「先查再建」規則；config 新增 `upper_label_notes`、`absentees.note`、`upper_proxies` 一人代報多案；`lower_order_override` 漏列時報錯；開頭改為「固定設定」四項，未填先跟使用者索取、已填每次確認。
- **2026-11-03**：收錄。

### docx-fill-images

- **2026-10-28**：收錄。

### notebooklm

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
