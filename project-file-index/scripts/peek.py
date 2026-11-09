#!/usr/bin/env python3
"""檔名判斷不出最新版時，打開候選檔看「版次／修訂紀錄／日期」線索（只讀，不改檔）。

用法：python peek.py <檔案1> [<檔案2> ...] [--lines 25]
支援 docx／pptx／xlsx（內建 zipfile，不需安裝套件）、pdf（有 pypdf 才讀，沒有就提示改用 Claude 的讀檔工具）、txt／md／csv。
輸出每個檔：文件屬性的建立者／最後修改者／修改時間（Office 檔）、含版次關鍵字的行、開頭幾行。
"""
import sys, os, re, zipfile, argparse, datetime
from fi_common import parse_version, parse_date  # noqa: F401（同時套用 stdout utf-8 設定）

KEY = re.compile(r"(版次|版本|修訂|異動紀錄|變更紀錄|改版|定稿|核定|[vV]\s?\d+\.\d+|第\s?\d+\s?版)")
DATE_LINE = re.compile(r"(日期|中華民國|\d{2,4}\s?年\s?\d{1,2}\s?月)")
TAG = re.compile(r"<[^>]+>")


def office_text(p):
    z = zipfile.ZipFile(p)
    names = z.namelist()
    if p.lower().endswith(".docx"):
        parts = ["word/document.xml"]
    elif p.lower().endswith(".pptx"):
        parts = sorted((n for n in names if re.match(r"ppt/slides/slide\d+\.xml$", n)), key=lambda n: int(re.findall(r"\d+", n)[-1]))
    else:
        parts = ["xl/sharedStrings.xml"] if "xl/sharedStrings.xml" in names else []
    lines = []
    for n in parts:
        x = z.read(n).decode("utf-8", "ignore")
        x = re.sub(r"<w:instrText[^>]*>.*?</w:instrText>", "", x, flags=re.S)  # 去掉目錄等功能變數代碼
        x = re.sub(r"<w:tc>.*?</w:tc>", lambda m: TAG.sub("", re.sub(r"</w:p>", " ", m.group(0))).strip() + " | ", x, flags=re.S)
        x = re.sub(r"</w:p>|</a:p>|</si>|</w:tr>", "\n", x)
        lines += [l.strip() for l in TAG.sub("", x).splitlines() if l.strip()]
    meta = {}
    if "docProps/core.xml" in names:
        c = z.read("docProps/core.xml").decode("utf-8", "ignore")
        for k, tag in (("建立者", "dc:creator"), ("最後修改者", "cp:lastModifiedBy"), ("內部修改時間", "dcterms:modified"), ("標題", "dc:title")):
            m = re.search(rf"<{tag}[^>]*>([^<]*)</{tag}>", c)
            if m and m.group(1).strip():
                meta[k] = m.group(1).strip()
    return lines, meta


def pdf_text(p):
    try:
        from pypdf import PdfReader
    except ImportError:
        return None, {}
    r = PdfReader(p)
    lines = []
    for pg in r.pages[:4]:
        lines += [l.strip() for l in (pg.extract_text() or "").splitlines() if l.strip()]
    meta = {}
    if r.metadata:
        for k, a in (("建立者", "/Author"), ("建立工具", "/Creator"), ("內部修改時間", "/ModDate")):
            if r.metadata.get(a):
                meta[k] = str(r.metadata.get(a))
    return lines, meta


SEEN = []  # (路徑, 大小, 內部修改時間) 給最後比對用


def peek(p, n):
    print(f"══ {p}")
    st = os.stat(p)
    print(f"   檔案修改時間 {datetime.datetime.fromtimestamp(st.st_mtime):%Y-%m-%d %H:%M}｜{st.st_size / 1024:.0f}K")
    low = p.lower()
    try:
        if low.endswith((".docx", ".pptx", ".xlsx")):
            lines, meta = office_text(p)
        elif low.endswith(".pdf"):
            lines, meta = pdf_text(p)
            if lines is None:
                print("   （未安裝 pypdf，請改用 Claude 的讀檔工具直接讀這個 PDF 前幾頁）"); return
        elif low.endswith((".txt", ".md", ".csv")):
            lines, meta = [l.strip() for l in open(p, encoding="utf-8", errors="ignore") if l.strip()], {}
        else:
            print("   （此格式不支援：.doc/.xls/.odt 等舊格式請用 Claude 的讀檔工具，或請使用者打開看）"); return
    except Exception as e:
        print(f"   讀取失敗：{e}"); return
    for k, v in meta.items():
        print(f"   {k}：{v}")
    SEEN.append((p, st.st_size, meta.get("內部修改時間"), st.st_mtime))
    hits = []
    for l in lines:
        if (KEY.search(l) and len(l) < 120) or (DATE_LINE.search(l) and len(l) < 40):
            if l not in hits:
                hits.append(l)
    # 版本歷史表：表頭含「版本／版次」的表格列，印最後 4 列（通常最新在最後）
    rows = [i for i, l in enumerate(lines) if "|" in l and re.search(r"版本|版次|修訂", l)]
    if rows:
        i = rows[0]; tbl = [lines[i]]
        for l in lines[i + 1:i + 60]:
            if "|" not in l:
                break
            tbl.append(l)
        print("   ── 版本歷史表（表頭＋最後 4 列）")
        for l in [tbl[0]] + (tbl[1:][-4:]):
            print("   ", l[:150])
        hits = [h for h in hits if h not in tbl]
    if hits:
        print("   ── 含版次／日期線索的行（前 15）")
        for l in hits[:15]:
            print("   ", l)
    print(f"   ── 開頭 {n} 行")
    for l in lines[:n]:
        print("   ", l[:150])


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("files", nargs="+"); ap.add_argument("--lines", type=int, default=25)
    a = ap.parse_args()
    for f in a.files:
        peek(os.path.expanduser(f), a.lines) if os.path.isfile(os.path.expanduser(f)) else print("找不到：", f)
    # 同大小＋同內部修改時間＝同一份內容的複製品（檔案修改時間不同只是被複製過）
    grp = {}
    for p, size, inner, mt in SEEN:
        if inner:
            grp.setdefault((size, inner), []).append((p, mt))
    for (size, inner), v in grp.items():
        if len(v) > 1:
            print(f"\n⚠ 以下 {len(v)} 個檔大小相同、內部修改時間相同（{inner}）→ 內容應為同一份，檔案修改時間不同只是被複製過：")
            for p, mt in v:
                print(f"   - {p}（檔案修改 {datetime.datetime.fromtimestamp(mt):%Y-%m-%d}）")
