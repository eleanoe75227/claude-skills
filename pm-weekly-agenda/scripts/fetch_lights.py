#!/usr/bin/env python3
"""把燈號表「專案列表」分頁的 A～D 欄（燈號／報告人、專案／專案組別／專案類型）抓成本機 xlsx，給 generate_agenda.py 的 lights_xlsx 用。

用法：python3 fetch_lights.py <輸出xlsx> [--sheet 試算表連結或id] [--token 憑證json]
連結與憑證也可用環境變數 LIGHTS_SHEET_ID／GOOGLE_TOKEN_JSON。只讀不寫；決標金額、期別金額等 E 欄以後的欄位一律不抓。
"""
import argparse, os, re, sys, warnings
warnings.filterwarnings("ignore")
import gspread, openpyxl
from google.oauth2.credentials import Credentials

SHEET_ID = os.environ.get("LIGHTS_SHEET_ID", "")
TAB = "專案列表"
TOKEN = os.environ.get("GOOGLE_TOKEN_JSON", "")


def sheet_id(link):
    m = re.search(r"/d/([\w-]+)", link)
    return m.group(1) if m else link


def client(token=""):
    path = token or TOKEN
    if not path:
        sys.exit("請用 --token 或環境變數 GOOGLE_TOKEN_JSON 指定 Google OAuth 憑證 json")
    return gspread.authorize(Credentials.from_authorized_user_file(os.path.expanduser(path)))


def read_rows(sheet=SHEET_ID, token=""):
    """回傳 A～D 欄全部列（第 1 列是標題）"""
    if not sheet:
        sys.exit("請用參數或環境變數 LIGHTS_SHEET_ID 指定燈號表")
    sh = client(token).open_by_key(sheet_id(sheet))
    tab = next((w for w in sh.worksheets() if w.title == TAB), None)
    if tab is None:
        sys.exit(f"「{sh.title}」沒有「{TAB}」分頁，版面可能改了，請先看試算表")
    rows = tab.get("A1:D")
    if [str(v).strip() for v in rows[0][:2]] != ["燈號", "報告人、專案"]:
        sys.exit(f"「{TAB}」標題列不是預期的「燈號／報告人、專案」：{rows[0][:2]}")
    print(f"✓ 讀取 {sh.title}／{TAB}：{len(rows)} 列（只含 A～D 欄）")
    return rows


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("out"); ap.add_argument("--sheet", default=SHEET_ID); ap.add_argument("--token", default="")
    a = ap.parse_args()
    wb = openpyxl.Workbook(); ws = wb.active; ws.title = TAB
    for r in read_rows(a.sheet, a.token):
        ws.append([v or None for v in r] or [None])
    wb.save(a.out)
    print(f"→ {a.out}")
