#!/usr/bin/env python3
"""把 generate_agenda.py 產出的當週議程分頁，新增到雲端的議程 Google 試算表。

用法：
  python3 push_to_sheet.py <產出的xlsx> <分頁名> [<分頁名>…] [--sheet-id 試算表id] [--token 憑證json] [--folder-url 本週雲端資料夾連結] [--no-footer] [--dry-run] [--prefix 文字]
  例：python3 push_to_sheet.py outputs/個人/1151126_PM會議議程.xlsx 1151124 1151126

規則：
- 只「新增」分頁，不改既有分頁；試算表裡已有同名分頁就整批中止（不覆寫，回頭問使用者）。
- 新分頁插在固定三個分頁（重點專案／專案總表／專案議程）後面，依參數順序逐一插入，
  所以參數請「週二在前、週四在後」，最後週四會在最左邊（最新的在最左）。
- 只帶 A 欄文字與粗體／字級（比照試算表既有日期分頁）。
- 備註區塊：從試算表最近一張日期分頁，把「備註事項：」到最後一列（含 Zoom 會議室連結）整段接在議程後面、空一列；
  「資料匣115/MM/DD」改成這張分頁的日期，雲端資料夾連結換成 --folder-url；沒給連結時寫「【待補：本週雲端資料夾連結】」。--no-footer 則不帶。
- 試算表 id：--sheet-id 或環境變數 AGENDA_SHEET_ID。
- 授權：Google OAuth 使用者憑證 json（spreadsheets 權限），--token 或環境變數 GOOGLE_TOKEN_JSON。只能寫原生 Google 試算表。
"""
import sys, os, argparse, warnings
warnings.filterwarnings("ignore")
import openpyxl, gspread
from google.oauth2.credentials import Credentials

FIXED_TABS = 3

ap = argparse.ArgumentParser()
ap.add_argument("xlsx"); ap.add_argument("tabs", nargs="+")
ap.add_argument("--dry-run", action="store_true"); ap.add_argument("--prefix", default="")
ap.add_argument("--folder-url", default=""); ap.add_argument("--no-footer", action="store_true")
ap.add_argument("--sheet-id", default=os.environ.get("AGENDA_SHEET_ID", "")); ap.add_argument("--token", default=os.environ.get("GOOGLE_TOKEN_JSON", ""))
a = ap.parse_args()
SHEET_ID, TOKEN = a.sheet_id, a.token
if not SHEET_ID or not TOKEN:
    sys.exit("請用 --sheet-id／--token（或環境變數 AGENDA_SHEET_ID／GOOGLE_TOKEN_JSON）指定議程試算表 id 與 Google OAuth 憑證 json")

wb = openpyxl.load_workbook(a.xlsx)
miss = [t for t in a.tabs if t not in wb.sheetnames]
if miss:
    sys.exit(f"產出檔裡沒有這些分頁：{miss}；現有：{wb.sheetnames[:8]}")

plan = []
for t in a.tabs:
    ws = wb[t]; rows = []
    last = max((c.row for c in ws["A"] if c.value not in (None, "")), default=0)
    for r in range(1, last + 1):
        c = ws.cell(r, 1)
        rows.append(("" if c.value is None else str(c.value), bool(c.font.b), float(c.font.sz or 11)))
    extra = [c.coordinate for row in ws.iter_rows(min_col=2) for c in row if c.value not in (None, "")]
    if extra:
        print(f"⚠ {t}：A 欄以外還有內容（{extra[:5]}…），不會寫入")
    plan.append((a.prefix + t, rows))
    print(f"{a.prefix + t}：{len(rows)} 列；開頭「{rows[0][0] if rows else ''}」")

import re
gc = gspread.authorize(Credentials.from_authorized_user_file(os.path.normpath(TOKEN)))
sh = gc.open_by_key(SHEET_ID)
all_ws = sh.worksheets()
have = [w.title for w in all_ws]

if not a.no_footer:
    src = next((w for w in all_ws[FIXED_TABS:] if re.fullmatch(r"1\d{6}", w.title)), None)   # 最左邊＝最近的日期分頁
    col = src.col_values(1) if src else []
    k = next((i for i, v in enumerate(col) if v.strip().startswith("備註事項")), None)
    if k is None:
        print("⚠ 找不到可沿用的備註區塊（最近的日期分頁沒有「備註事項：」），這次不帶備註")
    else:
        foot = col[k:]
        print(f"備註區塊沿用分頁「{src.title}」第 {k + 1}～{len(col)} 列，共 {len(foot)} 列")
        new_plan = []
        for name, rows in plan:
            t = name[len(a.prefix):]; d = f"{t[:3]}/{t[3:5]}/{t[5:7]}"
            out, url_done = [], False
            for line in foot:
                if "資料匣" in line:
                    line = re.sub(r"資料匣\s*\d{3}/\d{1,2}/\d{1,2}", f"資料匣{d}", line)
                elif "drive.google.com" in line and not url_done:
                    line = a.folder_url or "【待補：本週雲端資料夾連結】"; url_done = True
                out.append((line, False, 11.0))
            new_plan.append((name, rows + [("", False, 11.0)] + out))
        plan = new_plan
        if not a.folder_url:
            print("⚠ 沒給 --folder-url，資料夾連結那列寫成【待補】")

if a.dry_run:
    for name, rows in plan:
        print(f"--- {name} 末 10 列 ---"); [print("  ", r[0]) for r in rows[-10:]]
    sys.exit("（dry-run，未寫入）")
dup = [n for n, _ in plan if n in have]
if dup:
    sys.exit(f"試算表已有同名分頁 {dup}，未寫入任何分頁。請先問使用者要換名稱還是由他處理舊分頁。")

for name, rows in plan:
    w = sh.add_worksheet(title=name, rows=max(len(rows) + 60, 120), cols=6, index=FIXED_TABS)
    w.update(range_name="A1", values=[[v] for v, _, _ in rows], value_input_option="RAW")
    reqs, i = [], 0
    while i < len(rows):                                   # 相同格式的連續列合成一個請求
        j = i
        while j + 1 < len(rows) and rows[j + 1][1:] == rows[i][1:]:
            j += 1
        reqs.append({"repeatCell": {
            "range": {"sheetId": w.id, "startRowIndex": i, "endRowIndex": j + 1, "startColumnIndex": 0, "endColumnIndex": 1},
            "cell": {"userEnteredFormat": {"textFormat": {"bold": rows[i][1], "fontSize": int(rows[i][2])}, "wrapStrategy": "OVERFLOW_CELL"}},
            "fields": "userEnteredFormat(textFormat(bold,fontSize),wrapStrategy)"}})
        i = j + 1
    sh.batch_update({"requests": reqs})
    back = w.col_values(1)
    ok = [v for v, _, _ in rows][:len(back)] == back and len(back) == max((k + 1 for k, r in enumerate(rows) if r[0]), default=0)
    print(f"✓ 已新增分頁「{name}」（{len(rows)} 列，讀回{'一致' if ok else '不一致，請檢查'}）https://docs.google.com/spreadsheets/d/{SHEET_ID}/edit#gid={w.id}")
