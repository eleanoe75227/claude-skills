# -*- coding: utf-8 -*-
"""需求↔SA出處↔測試案例 雙向孤兒檢查（範圍是否外擴／是否憑RFP文字猜）。

用法：
  python3 trace_orphans.py <對照表.csv|.xlsx|.json> [--rfp <RFP需求清單.csv|.xlsx|.json>] [--out <報告.md>]

對照表欄位（表頭名稱需含以下關鍵字，順序不拘；一列一個「案例×需求」對應，多對多就多列）：
  案例編號   ← 必填
  需求編號   ← 可空白（空白＝沒對到RFP）；一格多個可用「、」「,」「;」「換行」分隔
  SA出處     ← 可空白（空白＝沒對到SA文件段落）

--rfp：完整RFP需求編號清單（第一欄為編號，或 json 陣列中每列第一個元素以 RFP 開頭者）。
       有給才能檢查「RFP條文沒有任何案例」。

輸出下列類別，只列出、不自動刪改，由PM判斷：
  A. 有SA出處、無RFP編號的案例 → 可能是SA文件多寫（範圍外擴）
  B. 有RFP編號、無SA出處的案例 → 步驟可能是依RFP文字猜的
  C. RFP條文沒有任何案例對應 → 需求表要寫明原因（說明性條文等），或漏寫
  N. 需求編號與SA出處皆空白（無依據）
  M. 只對到會議紀錄等非RFP來源、沒有RFP條文編號的案例（確認該會議項目是否屬RFP範疇）
另列 D. 以RFP開頭、但不在RFP清單裡的編號（打錯或自編編號）；
     E. 非RFP來源的引用（會議紀錄、SA附件等），含「未定案／memo／非RFP」字樣者標⚠（依規則不該寫案例）。
讀 .xlsx 需要 openpyxl（pip install openpyxl）；csv／json 只用標準函式庫。Windows／macOS／Linux 皆可執行。
"""
import sys, csv, json, re, argparse, os

try:  # Windows 主控台預設非 UTF-8，避免印中文或 ⚠ 時出錯
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass
from collections import defaultdict

SPLIT = re.compile(r"[、,，;；\n]+")


def load_table(path):
    ext = os.path.splitext(path)[1].lower()
    if ext in (".xlsx", ".xlsm"):
        import openpyxl
        ws = openpyxl.load_workbook(path, read_only=True, data_only=True).active
        rows = [["" if c is None else str(c) for c in r] for r in ws.iter_rows(values_only=True)]
    elif ext == ".json":
        rows = [[str(x) for x in r] if isinstance(r, list) else [str(r)] for r in json.load(open(path, encoding="utf-8"))]
    else:
        with open(path, encoding="utf-8-sig", newline="") as f:
            rows = list(csv.reader(f))
    return [r for r in rows if any(x.strip() for x in r)]


def col(header, key):
    for i, h in enumerate(header):
        if key in h.replace(" ", ""):
            return i
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("table")
    ap.add_argument("--rfp")
    ap.add_argument("--out")
    a = ap.parse_args()

    rows = load_table(a.table)
    h = rows[0]
    ci, ri, si = col(h, "案例"), col(h, "需求"), col(h, "SA")
    if ci is None:
        sys.exit("對照表找不到含「案例」的欄位")
    case_rfp, case_sa = defaultdict(set), defaultdict(set)
    for r in rows[1:]:
        r = r + [""] * (len(h) - len(r))
        c = r[ci].strip()
        if not c:
            continue
        case_rfp[c]  # 建立鍵
        case_sa[c]
        if ri is not None:
            case_rfp[c].update(x.strip() for x in SPLIT.split(r[ri]) if x.strip())
        if si is not None and r[si].strip():
            case_sa[c].add(r[si].strip())

    cases = list(dict.fromkeys(case_rfp))
    isr = lambda x: bool(re.match(r"RFP", x, re.I))
    A = [c for c in cases if case_sa[c] and not case_rfp[c]]
    M = [c for c in cases if case_rfp[c] and not any(isr(x) for x in case_rfp[c])]
    B = [c for c in cases if case_rfp[c] and not case_sa[c]]
    N = [c for c in cases if not case_sa[c] and not case_rfp[c]]
    used = set().union(*case_rfp.values()) if case_rfp else set()

    C, D, rfp_ids = [], [], None
    if a.rfp:
        rr = load_table(a.rfp)
        rfp_ids = list(dict.fromkeys(r[0].strip() for r in rr if r and re.match(r"RFP-[A-Z]+-\d+$", r[0].strip(), re.I)))
        if not rfp_ids:  # 沒有RFP前綴就當第一欄（略過表頭）
            rfp_ids = list(dict.fromkeys(r[0].strip() for r in rr[1:] if r and r[0].strip()))
        C = [x for x in rfp_ids if x not in used]
        D = sorted(x for x in used if isr(x) and x not in set(rfp_ids))
    E = sorted(x for x in used if not isr(x))
    warn = lambda x: "⚠ " if re.search(r"未定案|memo|非RFP|後續精進", x, re.I) else ""

    out = [f"# 需求追溯雙向檢查：{os.path.basename(a.table)}", "",
           f"案例 {len(cases)} 個；RFP清單 {len(rfp_ids) if rfp_ids else '未提供'} 條", "",
           "| 類別 | 意義 | 數量 |", "|---|---|---|",
           f"| A | 有SA出處、無RFP編號（可能範圍外擴） | {len(A)} |",
           f"| B | 有RFP編號、無SA出處（可能憑RFP猜） | {len(B)} |",
           f"| N | 兩者皆無（無依據） | {len(N)} |",
           f"| M | 只對到會議紀錄等非RFP來源 | {len(M)} |",
           f"| E | 引用的非RFP來源（⚠未定案等 {sum(1 for x in E if warn(x))}） | {len(E)} |",
           f"| C | RFP條文無任何案例 | {len(C) if rfp_ids else '—'} |",
           f"| D | 編號不在RFP清單 | {len(D) if rfp_ids else '—'} |", ""]

    def sect(t, items, fmt):
        out.append(f"## {t}（{len(items)}）")
        out.extend(fmt(x) for x in items) if items else out.append("（無）")
        out.append("")

    sect("A 有SA出處、無RFP編號", A, lambda c: f"- {c}｜SA：{'；'.join(sorted(case_sa[c]))}")
    sect("B 有RFP編號、無SA出處", B, lambda c: f"- {c}｜RFP：{'、'.join(sorted(case_rfp[c]))}")
    sect("N 兩者皆無", N, lambda c: f"- {c}")
    sect("M 只對到非RFP來源", M, lambda c: f"- {c}｜{'、'.join(sorted(case_rfp[c]))}")
    sect("E 非RFP來源引用", E, lambda x: f"- {warn(x)}{x}")
    if rfp_ids:
        sect("C RFP條文無任何案例", C, lambda x: f"- {x}")
        sect("D 編號不在RFP清單", D, lambda x: f"- {x}")
    text = "\n".join(out)
    if a.out:
        open(a.out, "w", encoding="utf-8").write(text)
        print(f"已寫出 {a.out}")
    print(text if not a.out else "\n".join(out[:15]))


if __name__ == "__main__":
    main()
