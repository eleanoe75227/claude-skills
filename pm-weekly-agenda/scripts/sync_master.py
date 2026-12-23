#!/usr/bin/env python3
"""讓議程試算表的「專案總表(正常報告版)」跟著燈號表「專案列表」同步。

用法（連結與憑證也可用環境變數 LIGHTS_SHEET_ID／AGENDA_SHEET_ID／GOOGLE_TOKEN_JSON）：
  python3 sync_master.py --lights 燈號表 --master 議程試算表 --token 憑證json [--pm-names 對照.json]   # 預設 dry-run：只比對、列差異，不寫入
  python3 sync_master.py --out 差異.json  # 另存差異與同步後的完整內容
  python3 sync_master.py --go            # 真的寫入（使用者看過差異同意後才用）

欄位對應：總表 A 報告人、專案＝燈號表 B；B 專案類型＝燈號表 C 專案組別；C 專案目標＝燈號表 D 專案類型；D＝燈號。
- 燈號表的專案組別／專案類型是空白、或專案沒寫成員時，沿用總表同一專案原本的值，不清掉。
- PM 名稱用議程慣用寫法、專案名稱裡的內部備註會拿掉（規則同 generate_agenda.py）。
- 版面是單一段「週四報告(正常)」，PM 順序照燈號表。
- --go 只改這一張分頁的 A～D 欄，寫前把原內容備份到 --backup-dir（預設目前資料夾的 專案總表備份/）；其他欄、其他分頁不動。
  2027-01-01 以前拒絕寫入：115 年舊制排議程還要讀總表的「週二／週四」兩段與「列管」標記。
"""
import argparse, datetime as dt, difflib, json, os, re, sys, warnings
warnings.filterwarnings("ignore")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fetch_lights import SHEET_ID as LIGHTS_ID, client, read_rows, sheet_id
from generate_agenda import PM_NAMES, parse_light_rows, strip_num

MASTER_ID = os.environ.get("AGENDA_SHEET_ID", "")
MASTER_TAB = "專案總表(正常報告版)"
FIRST_WRITE = dt.date(2027, 1, 1)
SECTION, HEADER = "週四報告(正常)", ["報告人、專案", "專案類型", "專案目標", "燈號"]
BACKUP = "專案總表備份"


def split_members(raw):
    """「(n)名稱：成員」→ (名稱, 成員)"""
    m = re.match(r"^(.*?)\s*[：:]\s*([^：:]*)$", strip_num(raw).strip())
    return (m.group(1).strip(), m.group(2).strip()) if m else (strip_num(raw).strip(), "")


def parse_master(rows):
    """總表現況 → [{pm, raw, type, goal, d}]，週二、週四兩段都讀"""
    out, pm = [], None
    for row in rows:
        a, b, c, d = (str(v or "").strip() for v in (list(row) + [""] * 4)[:4])
        if not a or re.fullmatch(r"週.報告\(正常\)", a) or a == HEADER[0]:
            continue
        if not b and not c and not a.startswith("("):
            pm = a
        else:
            out.append(dict(pm=pm, raw=a, type=b, goal=c, d=d))
    return out


def norm(name):
    return re.sub(r"[\s_\-－()（）「」、。.]|1\d\d(-1\d\d)?(至1\d\d)?年度?|案$", "", name).lower()


def match(old, new):
    """新舊專案一對一配對：先配名稱完全相同，再依名稱相似度＋同PM＋成員重疊由高到低配"""
    pairs, used_o, used_n, cand = [], set(), set(), []
    for i, o in enumerate(old):
        on, om = split_members(o["raw"])
        for j, n in enumerate(new):
            nn, nm = split_members(n["raw"])
            a, b = norm(on), norm(nn)
            # 「整體相似」與「短的被長的涵蓋多少」取平均，機關全名／簡稱互換時才配得到
            sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
            cover = sum(x.size for x in sm.get_matching_blocks()) / max(min(len(a), len(b)), 1)
            sim = (sm.ratio() + cover) / 2
            so, sn = (set(re.split(r"[、,\s]+", x.lower())) - {""} for x in (om, nm))
            mem = len(so & sn) / len(so | sn) if so and sn else 0
            same = o["pm"] == n["pm"]
            if on == nn or sim >= 0.75 or (same and (sim >= 0.6 or (sim >= 0.45 and mem >= 0.6))):
                cand.append((10 * (on == nn) + sim + 0.3 * same + 0.2 * mem, i, j))
    for _, i, j in sorted(cand, reverse=True):
        if i not in used_o and j not in used_n:
            used_o.add(i); used_n.add(j); pairs.append((i, j))
    pairs.sort(key=lambda p: p[1])
    return ([(old[i], new[j]) for i, j in pairs], [n for j, n in enumerate(new) if j not in used_n],
            [o for i, o in enumerate(old) if i not in used_o])


def plan(light_rows, master_rows):
    groups = [(pm, its) for pm, its in parse_light_rows(light_rows[1:]) if its]   # 沒有專案的組不列
    new = [dict(pm=pm, raw=it["raw"], type=it["type"] or "", goal=it["goal"] or "", note=it["note"],
                d=f"{it['sheet_light']}燈" if "sheet_light" in it else "") for pm, its in groups for it in its]
    old = parse_master(master_rows)
    pairs, added, removed = match(old, new)
    diff = {k: [] for k in ("新增", "刪除", "改名", "改成員", "換PM", "沿用總表成員", "類型或目標變動", "沿用總表原值", "燈號變動", "拿掉內部備註")}
    for o, n in pairs:
        (on, om), (nn, nm) = split_members(o["raw"]), split_members(n["raw"])
        if on != nn:
            diff["改名"].append(f"{n['pm']}｜{on} → {nn}")
        if om and not nm:
            n["raw"] += f"：{om}"
            diff["沿用總表成員"].append(f"{n['pm']}｜{nn}｜{om}")
        elif om != nm:
            diff["改成員"].append(f"{n['pm']}｜{nn}｜{om or '（無）'} → {nm or '（無）'}")
        if o["pm"] != n["pm"]:
            diff["換PM"].append(f"{nn}｜{o['pm']} → {n['pm']}")
        kept = [label for k, label in (("type", "類型"), ("goal", "目標")) if not n[k] and o[k]]
        if kept:
            diff["沿用總表原值"].append(f"{n['pm']}｜{nn}｜{'、'.join(kept)}")
        for k in ("type", "goal"):
            n[k] = n[k] or o[k]
        if (o["type"], o["goal"]) != (n["type"], n["goal"]):
            diff["類型或目標變動"].append(f"{n['pm']}｜{nn}｜{o['type'] or '空白'}／{o['goal'] or '空白'} → {n['type'] or '空白'}／{n['goal'] or '空白'}")
        if o["d"] != n["d"]:
            diff["燈號變動"].append(f"{n['pm']}｜{nn}｜{o['d'] or '空白'} → {n['d'] or '未標'}")
    diff["新增"] = [f"{n['pm']}｜{n['raw']}｜{n['d'] or '未標'}" for n in added]
    diff["刪除"] = [f"{o['pm']}｜{o['raw']}" for o in removed]
    diff["拿掉內部備註"] = [f"{n['pm']}｜{n['raw']}〔{n['note']}〕" for n in new if n["note"]]
    table, i = [[SECTION, "", "", ""], HEADER[:]], 0
    for pm, its in groups:
        table.append([pm, "", "", ""])
        for _ in its:
            n = new[i]; i += 1
            table.append([n["raw"], n["type"], n["goal"], n["d"]])
        table.append(["", "", "", ""])
    return table[:-1], diff, len(old), len(new), len(pairs)


def format_requests(gid, table, clear_to):
    """A～D 欄格式比照總表現有樣式：段標題藍粗、欄標題粗體、PM列橘底、A～C細框線"""
    n, line = len(table), {"style": "SOLID"}

    def cell(r1, r2, c1, c2, fmt, fields):
        return {"repeatCell": {"range": {"sheetId": gid, "startRowIndex": r1, "endRowIndex": r2,
                                         "startColumnIndex": c1, "endColumnIndex": c2},
                               "cell": {"userEnteredFormat": fmt}, "fields": f"userEnteredFormat({fields})"}}
    rgb = lambda r, g, b: {"red": r, "green": g, "blue": b}
    reqs = [cell(0, max(n, clear_to), 0, 4, {"textFormat": {"bold": False, "fontSize": 11, "foregroundColor": rgb(0, 0, 0)}},
                 "backgroundColor,borders,textFormat(bold,fontSize,foregroundColor)"),
            cell(1, n, 0, 3, {"borders": {k: line for k in ("top", "bottom", "left", "right")}}, "borders"),
            cell(0, 1, 0, 1, {"textFormat": {"bold": True, "foregroundColor": rgb(0, 0, 1)}}, "textFormat(bold,foregroundColor)"),
            cell(1, 2, 0, 4, {"textFormat": {"bold": True}}, "textFormat.bold")]
    for r in range(2, n):
        if table[r][0] and table[r - 1][0] in ("", HEADER[0]):      # PM列＝標題列或空列的下一列
            reqs.append(cell(r, r + 1, 0, 3, {"backgroundColor": rgb(1, 0.6, 0)}, "backgroundColor"))
        elif table[r][3] == "紅燈":
            reqs.append(cell(r, r + 1, 3, 4, {"textFormat": {"bold": True, "foregroundColor": rgb(1, 0, 0)}}, "textFormat(bold,foregroundColor)"))
    return reqs


def write(sh, tab, table, old_rows, backup_dir=BACKUP):
    os.makedirs(backup_dir, exist_ok=True)
    bp = os.path.join(backup_dir, f"專案總表_{dt.datetime.now():%y%m%d_%H%M%S}.json")
    with open(bp, "w", encoding="utf-8") as f:
        json.dump(old_rows, f, ensure_ascii=False, indent=0)
    print(f"已備份原 A～D 欄：{bp}")
    size = max(len(table), len(old_rows))
    if tab.row_count < size:
        tab.add_rows(size - tab.row_count)
    values = table + [["", "", "", ""]] * (size - len(table))        # 原本比較長的部分清成空白
    tab.update(range_name=f"A1:D{size}", values=values, value_input_option="RAW")
    sh.batch_update({"requests": format_requests(tab.id, table, size)})
    back = [(list(r) + [""] * 4)[:4] for r in tab.get(f"A1:D{size}")]
    back += [["", "", "", ""]] * (size - len(back))
    print("✓ 已寫入，讀回" + ("一致" if back == values else "不一致，請檢查"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--go", action="store_true", help="真的寫入；不給就是 dry-run")
    ap.add_argument("--dry-run", action="store_true", help="預設行為，可不寫")
    ap.add_argument("--out", help="把差異與同步後內容存成 json")
    ap.add_argument("--lights", default=LIGHTS_ID, help="燈號表連結或id")
    ap.add_argument("--master", default=MASTER_ID, help="議程試算表連結或id")
    ap.add_argument("--token", default="")
    ap.add_argument("--pm-names", help="json 檔：燈號表的PM寫法 → 議程顯示名字")
    ap.add_argument("--backup-dir", default=BACKUP)
    a = ap.parse_args()
    if a.go and a.dry_run:
        sys.exit("--go 和 --dry-run 只能擇一")
    if a.go and dt.date.today() < FIRST_WRITE:
        sys.exit(f"{FIRST_WRITE} 以前不寫入：舊制排議程還要讀總表原本的兩段版面。未寫入。")
    if not a.master:
        sys.exit("請用 --master 或環境變數 AGENDA_SHEET_ID 指定議程試算表")
    if a.pm_names:
        with open(a.pm_names, encoding="utf-8") as f:
            PM_NAMES.update(json.load(f))
    light_rows = read_rows(a.lights, a.token)
    sh = client(a.token).open_by_key(sheet_id(a.master))
    tab = next(w for w in sh.worksheets() if w.title == MASTER_TAB)
    everything = tab.get()
    old_rows = [(list(r) + [""] * 4)[:4] for r in everything]
    table, diff, n_old, n_new, n_pair = plan(light_rows, old_rows)
    print(f"總表現有 {n_old} 案、{len(old_rows)} 列 → 同步後 {n_new} 案、{len(table)} 列；配對到 {n_pair} 案")
    for k, v in diff.items():
        print(f"\n【{k}】{len(v)} 筆")
        if k == "沿用總表原值":     # 每次都會有，只報筆數
            print("  （燈號表該欄空白，保留總表原值；明細看 --out）")
            continue
        for x in v:
            print("  -", x)
    side = [f"第{i}列：{[v for v in r[4:] if str(v).strip()]}" for i, r in enumerate(everything, 1) if any(str(v).strip() for v in r[4:])]
    if side:
        print("\n⚠ E 欄以後有內容，這支腳本不會動，同步後可能對不上原本那一列：", *side, sep="\n  - ")
    if a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            json.dump(dict(diff=diff, table=table, old=old_rows, counts=[n_old, n_new, n_pair]), f, ensure_ascii=False, indent=1)
    if old_rows == table:
        print("\n總表已是最新，不用同步。")
    elif a.go:
        write(sh, tab, table, old_rows, a.backup_dir)
    else:
        print("\n（dry-run，未寫入）")


if __name__ == "__main__":
    main()
