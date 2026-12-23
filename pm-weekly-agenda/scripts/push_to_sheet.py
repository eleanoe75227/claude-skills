#!/usr/bin/env python3
"""把 generate_agenda.py 產出的當週議程分頁，新增到雲端的議程 Google 試算表。

用法：
  python3 push_to_sheet.py <產出的xlsx> <分頁名> [<分頁名>…] [--sheet-id 試算表id] [--token 憑證json] [--folder-url 本週雲端資料夾連結] [--no-footer] [--dry-run] [--prefix 文字] [--inplace]
  例（116 年起只有週四，給一張）：python3 push_to_sheet.py <scratchpad>/1160107_PM會議議程.xlsx 1160107 --folder-url …
  例（115 年舊制兩張）：python3 push_to_sheet.py <scratchpad>/1151224_PM會議議程.xlsx 1151222 1151224

規則：
- 預設只「新增」分頁，不改既有分頁；試算表裡已有同名分頁就整批中止（不覆寫）。
- --inplace：同名分頁是「這一週自己先前建的」要改第二輪時用。在同一個分頁就地改寫 A 欄，
  不刪分頁、不換分頁連結（gid 不變）；沒有同名的分頁照常新增。只接受日期分頁（1 開頭 7 碼），固定三個分頁不會動。
  改寫前把該分頁原本的 A 欄存到 --backup-dir（預設目前資料夾的 議程分頁備份/）；備註區塊沿用該分頁自己現有的（含資料夾連結），
  有給 --folder-url 才換連結。先加 --dry-run 可看會改幾列。
- 新分頁插在最左邊的固定分頁（重點專案／專案總表…，張數由程式實際算）後面，依參數順序逐一插入，
  所以一次給兩張時日期早的在前（舊制：週二在前、週四在後），最後日期最新的會在最左邊。
- 只帶 A 欄文字與粗體／字級（比照試算表既有日期分頁）。
- 備註區塊：從試算表最近一張日期分頁，把「備註事項：」到最後一列（含 Zoom 會議室連結）整段接在議程後面、空一列；
  「資料匣NNN/MM/DD」改成這張分頁的日期（年度跟著分頁名走），雲端資料夾連結換成 --folder-url；沒給連結時寫「【待補：本週雲端資料夾連結】」。--no-footer 則不帶。
- 試算表 id：--sheet-id 或環境變數 AGENDA_SHEET_ID。
- 授權：Google OAuth 使用者憑證 json（spreadsheets 權限），--token 或環境變數 GOOGLE_TOKEN_JSON。只能寫原生 Google 試算表。
"""
import sys, os, argparse, warnings
warnings.filterwarnings("ignore")
import openpyxl, gspread
from google.oauth2.credentials import Credentials


ap = argparse.ArgumentParser()
ap.add_argument("xlsx"); ap.add_argument("tabs", nargs="+")
ap.add_argument("--dry-run", action="store_true"); ap.add_argument("--prefix", default="")
ap.add_argument("--folder-url", default=""); ap.add_argument("--no-footer", action="store_true")
ap.add_argument("--inplace", action="store_true"); ap.add_argument("--backup-dir", default="議程分頁備份")
ap.add_argument("--sheet-id", default=os.environ.get("AGENDA_SHEET_ID", "")); ap.add_argument("--token", default=os.environ.get("GOOGLE_TOKEN_JSON", ""))
a = ap.parse_args()
SHEET_ID, TOKEN = a.sheet_id, os.path.expanduser(a.token)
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
# 固定分頁數實際算：最左邊連續「不是日期分頁」的張數
FIXED_TABS = next((i for i, t in enumerate(have) if re.fullmatch(r"1\d{6}", t)), len(have))
by_title = {w.title: w for w in all_ws}
old_col = {}                                               # 就地改寫的分頁：原本的 A 欄
if a.inplace:
    for name, _ in plan:
        if name in have:
            if name in have[:FIXED_TABS] or not re.fullmatch(r"1\d{6}", name[len(a.prefix):]):
                sys.exit(f"--inplace 只改日期分頁，「{name}」不是，未寫入任何分頁。")
            old_col[name] = by_title[name].col_values(1)
            print(f"就地改寫：「{name}」（原 {len(old_col[name])} 列，gid={by_title[name].id}）")

def footer_of(col):
    k = next((i for i, v in enumerate(col) if v.strip().startswith("備註事項")), None)
    return None if k is None else col[k:]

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
            own = footer_of(old_col[name]) if name in old_col else None   # 就地改寫：沿用該分頁自己的備註
            for line in (own or foot):
                if "資料匣" in line:
                    line = re.sub(r"資料匣\s*\d{3}/\d{1,2}/\d{1,2}", f"資料匣{d}", line)
                elif "drive.google.com" in line and not url_done:
                    line = a.folder_url or (line if own else "【待補：本週雲端資料夾連結】"); url_done = True
                out.append((line, False, 11.0))
            new_plan.append((name, rows + [("", False, 11.0)] + out))
        plan = new_plan
        if not a.folder_url and any(n not in old_col for n, _ in plan):
            print("⚠ 沒給 --folder-url，新增分頁的資料夾連結那列寫成【待補】")

if a.dry_run:
    for name, rows in plan:
        print(f"--- {name} 末 10 列 ---"); [print("  ", r[0]) for r in rows[-10:]]
        if name in old_col:
            new = [r[0] for r in rows]; old = old_col[name]; n = max(len(new), len(old))
            diff = [i + 1 for i in range(n) if (new[i] if i < len(new) else "") != (old[i] if i < len(old) else "")]
            print(f"  就地改寫會變動 {len(diff)} 列（列號：{diff[:30]}{'…' if len(diff) > 30 else ''}）")
    sys.exit("（dry-run，未寫入）")
dup = [n for n, _ in plan if n in have]
if dup and not a.inplace:
    sys.exit(f"試算表已有同名分頁 {dup}，未寫入任何分頁。是這一週自己建的要改第二輪→加 --inplace 就地改寫（不可刪分頁重推）；不是自己建的→問使用者。")
if old_col:                                                # 覆寫前備份原本的 A 欄
    import datetime
    bdir = a.backup_dir
    os.makedirs(bdir, exist_ok=True)
    for name, col in old_col.items():
        bp = os.path.join(bdir, f"{name}_{datetime.datetime.now():%y%m%d_%H%M%S}.txt")
        open(bp, "w", encoding="utf-8").write("\n".join(col)); print(f"已備份「{name}」原內容：{bp}")

for name, rows in plan:
    inplace = name in old_col
    if inplace:
        w = by_title[name]; pad = max(len(old_col[name]) - len(rows), 0)       # 舊內容比較長的部分清成空白
        if w.row_count < len(rows):
            w.add_rows(len(rows) - w.row_count + 20)
    else:
        w = sh.add_worksheet(title=name, rows=max(len(rows) + 60, 120), cols=6, index=FIXED_TABS); pad = 0
    w.update(range_name="A1", values=[[v] for v, _, _ in rows] + [[""]] * pad, value_input_option="RAW")
    reqs, i = [], 0
    if pad:
        reqs.append({"repeatCell": {
            "range": {"sheetId": w.id, "startRowIndex": len(rows), "endRowIndex": len(rows) + pad, "startColumnIndex": 0, "endColumnIndex": 1},
            "cell": {"userEnteredFormat": {"textFormat": {"bold": False, "fontSize": 11}}},
            "fields": "userEnteredFormat(textFormat(bold,fontSize))"}})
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
    print(f"✓ 已{'就地改寫' if inplace else '新增'}分頁「{name}」（{len(rows)} 列，讀回{'一致' if ok else '不一致，請檢查'}）https://docs.google.com/spreadsheets/d/{SHEET_ID}/edit#gid={w.id}")
