#!/usr/bin/env python3
"""首次盤點：掃指定資料夾的「結構與命名習慣」，產出盤點報告 .md，給 Claude 推測使用者的整理邏輯、出問卷。

只讀檔名、資料夾、大小、修改時間；不讀內容、不搬不刪任何檔案。
用法：python survey.py <資料夾> [<資料夾2> ...] [--depth 3] [--out 報告路徑]
報告預設存到 ~/.file-index/盤點報告_<yymmdd>.md
"""
import os, sys, re, argparse, datetime, collections
from fi_common import (HOME, load_config, walk, ext_of, classify, parse_version, parse_date, base_key,
                       VER_RE, COPY_RE, is_old_dir)

YEAR_LIKE = re.compile(r"^(1[01]\d|20\d{2})\s?(年|年度)?($|[_\-\s])|^(1[01]\d|20\d{2})\s?(年|年度)")
STRIP = lambda x, cfg: re.sub(cfg["strip_prefix"], "", x)
D = lambda ts: datetime.date.fromtimestamp(ts).isoformat()


def short(p, n=90):
    return p if len(p) <= n else "…" + p[-(n - 1):]


def survey(base, depth, cfg):
    base = os.path.realpath(os.path.expanduser(base))
    files = list(walk(base))
    lock_files = sum(1 for _, _, fns in os.walk(base) for f in fns if f.startswith("~$"))
    dir_stat = collections.defaultdict(lambda: [0, 0.0])  # 資料夾（含子孫）→[檔數, 最新mtime]
    all_dirs = set()
    for dp, dns, _ in os.walk(base):
        dns[:] = [d for d in dns if not d.startswith(".")]
        all_dirs.add(os.path.relpath(dp, base).replace(os.sep, "/"))
    for _, rel, st in files:
        parts = rel.split("/")[:-1]
        for i in range(0, len(parts) + 1):
            k = "/".join(parts[:i]) or "."
            dir_stat[k][0] += 1
            dir_stat[k][1] = max(dir_stat[k][1], st.st_mtime)
    out = []
    W = out.append
    W(f"# 盤點：{base}\n")
    W(f"- 檔案 {len(files)} 個、資料夾 {len(all_dirs) - 1} 個；最近修改 {D(dir_stat['.'][1]) if files else '—'}")
    empty = [d for d in all_dirs if d != "." and dir_stat.get(d, [0])[0] == 0]
    W(f"- 空資料夾 {len(empty)} 個；Office 暫存檔(~$) {lock_files} 個\n")

    # 1. 資料夾樹
    W(f"## 1. 資料夾樹（前 {depth} 層；[檔數｜最近修改]，含子資料夾）\n```")
    kids = collections.defaultdict(list)
    for d in all_dirs:
        if d == ".":
            continue
        parent = os.path.dirname(d) or "."
        kids[parent].append(d)

    def tree(d, lvl):
        ch = sorted(kids.get(d, []))
        for i, c in enumerate(ch[:15]):
            n, mt = dir_stat.get(c, [0, 0])
            W(f"{'  ' * lvl}{os.path.basename(c)}/  [{n}｜{D(mt) if mt else '空'}]")
            if lvl + 1 < depth:
                tree(c, lvl + 1)
        if len(ch) > 15:
            W(f"{'  ' * lvl}…另 {len(ch) - 15} 個資料夾")
    tree(".", 0)
    W("```\n")

    # 2. 分層推測
    lv1 = sorted(kids.get(".", []))
    W("## 2. 分層推測\n")
    num = sum(1 for d in lv1 if STRIP(d, cfg) != d)
    yr = [d for d in lv1 if YEAR_LIKE.match(d)]
    W(f"- 第1層 {len(lv1)} 個資料夾；有編號前綴 {num} 個；像年度的 {len(yr)} 個{('（' + '、'.join(yr[:5]) + '）') if yr else ''}")
    rootfiles = [rel for _, rel, _ in files if "/" not in rel]
    if rootfiles:
        W(f"- 根目錄直接放了 {len(rootfiles)} 個檔案（例：{'、'.join(rootfiles[:3])}）")
    lv2names = collections.Counter()
    for d in lv1:
        for c in kids.get(d, []):
            lv2names[STRIP(os.path.basename(c), cfg)] += 1
    rec = [(n, c) for n, c in lv2names.most_common(15) if c >= 2]
    W(f"- 第2層在多個第1層底下重複出現的名稱（越多越像「固定分類」）：" + ("、".join(f"{n}×{c}" for n, c in rec) if rec else "無"))
    # 第2層在各第1層底下多半是什麼：年度？期別？文件類型？
    lv2all = [os.path.basename(c) for d in lv1 for c in kids.get(d, [])]
    yr2 = sum(1 for x in lv2all if YEAR_LIKE.match(STRIP(x, cfg)))
    W(f"- 第2層共 {len(lv2all)} 個，其中像年度 {yr2} 個；含「案／計畫／專案」字樣 {sum(1 for x in lv2all if re.search('案|計畫|專案', x))} 個\n")

    # 3. 命名習慣
    docs = [(p, rel, st) for p, rel, st in files if classify(rel) == "文件"]
    W(f"## 3. 命名習慣（只看文件類 {len(docs)} 個）\n")
    vstyle = collections.Counter(); vex = collections.defaultdict(list)
    for _, rel, _ in docs:
        name = rel.rsplit("/", 1)[-1]
        for m in VER_RE.finditer(name):
            raw = m.group(0)
            k = ("V大寫" if raw.startswith("V") else "v小寫" if raw.startswith("v") else "第N版/版本N")
            k += "＋小數點" if "." in raw else ""
            vstyle[k] += 1
            if len(vex[k]) < 3:
                vex[k].append(name)
    nover = sum(1 for _, rel, _ in docs if not parse_version(rel.rsplit("/", 1)[-1]))
    W("**版號寫法**")
    for k, c in vstyle.most_common():
        W(f"- {k}：{c} 個（例：{'；'.join(vex[k])}）")
    W(f"- 沒有版號：{nover} 個\n")
    dfmt = collections.Counter(); dex = collections.defaultdict(list)
    for _, rel, _ in docs:
        name = rel.rsplit("/", 1)[-1]
        d, f = parse_date(name.rsplit(".", 1)[0])
        if f:
            dfmt[f] += 1
            if len(dex[f]) < 3:
                dex[f].append(name)
    W("**檔名日期寫法**")
    for k, c in dfmt.most_common():
        W(f"- {k}：{c} 個（例：{'；'.join(dex[k])}）")
    W(f"- 檔名沒有日期：{len(docs) - sum(dfmt.values())} 個\n")
    marks = collections.Counter(); mex = collections.defaultdict(list)
    for _, rel, _ in docs:
        for m in ["(OK)", "定稿", "final", "正式版", "修正版", "草稿", "draft", "最新", "新版", "簽核", "核定", "用印"]:
            if m.lower() in rel.lower():
                marks[m] += 1
                if len(mex[m]) < 2:
                    mex[m].append(short(rel, 70))
    cp = [rel for _, rel, _ in docs if COPY_RE.search(rel.rsplit("/", 1)[-1].rsplit(".", 1)[0])]
    W("**狀態標記（檔名或資料夾名）**")
    for k, c in marks.most_common():
        W(f"- 「{k}」：{c} 個（例：{'；'.join(mex[k])}）")
    W(f"- 複本痕跡（(1)、複本、copy）：{len(cp)} 個" + (f"（例：{'；'.join(short(x, 60) for x in cp[:3])}）" if cp else ""))
    W("")

    # 4. 舊版處理痕跡
    W("## 4. 舊版處理痕跡\n")
    oldd = collections.Counter(); oex = []
    for d in all_dirs:
        b = os.path.basename(d)
        if is_old_dir(b, cfg):
            oldd[b] += 1
            if len(oex) < 5:
                oex.append(f"{d}  [{dir_stat.get(d, [0])[0]} 檔]")
    if oldd:
        W("- 像「舊版」的資料夾：" + "、".join(f"{k}×{v}" for k, v in oldd.most_common(10)))
        for x in oex:
            W(f"  - {x}")
    else:
        W("- 沒有看到 old／舊版／備份類資料夾（舊版可能跟新版放在一起）")
    zips = [rel for _, rel, _ in files if ext_of(rel) in ("zip", "rar", "7z")]
    W(f"- 壓縮檔 {len(zips)} 個（可能是打包封存或收到的附件）\n")

    # 5. 疑似多版本
    W("## 5. 疑似同一份文件的多個版本\n")
    grp = collections.defaultdict(list)
    for p, rel, st in docs:
        k = base_key(rel.rsplit("/", 1)[-1])
        if len(k) >= 4:
            grp[(os.path.dirname(rel), k)].append((rel, st))
    same = {k: v for k, v in grp.items() if len(v) >= 2}
    cross = collections.defaultdict(set)
    for (d, k), v in grp.items():
        cross[k].add(d)
    crossn = sum(1 for k, ds in cross.items() if len(ds) >= 2)
    W(f"- 同資料夾內多版本並存：{len(same)} 組；同名文件散在不同資料夾：{crossn} 組")
    W("- 舉例（同資料夾，依修改時間新→舊；標 ★ 為檔名規則判斷的最新）：")
    for (d, k), v in sorted(same.items(), key=lambda x: -len(x[1]))[:8]:
        v = sorted(v, key=lambda x: -x[1].st_mtime)
        best = max(v, key=lambda x: (parse_version(x[0]) or (), parse_date(x[0].rsplit('/', 1)[-1])[0] or datetime.date.min, x[1].st_mtime))
        W(f"  - `{short(d, 70) or '(根目錄)'}/`")
        for rel, st in v[:5]:
            W(f"    - {'★' if rel == best[0] else '　'} {rel.rsplit('/', 1)[-1]}  （修改 {D(st.st_mtime)}）")
        if len(v) > 5:
            W(f"    - …另 {len(v) - 5} 個")
    # 修改時間跟檔名判斷不一致的比例（決定 latest_rule 的重要證據）
    mism = 0
    for v in same.values():
        by_mt = max(v, key=lambda x: x[1].st_mtime)[0]
        by_nm = max(v, key=lambda x: (parse_version(x[0]) or (), parse_date(x[0].rsplit('/', 1)[-1])[0] or datetime.date.min))[0]
        mism += by_mt != by_nm
    if same:
        W(f"- 「修改時間最新」跟「檔名版號/日期最新」不同的：{mism}/{len(same)} 組（越多代表不能只看修改時間）\n")

    # 6. 其他
    W("## 6. 其他\n")
    cat = collections.Counter(classify(rel) for _, rel, _ in files)
    W("- 類別：" + "、".join(f"{k} {v}" for k, v in cat.most_common()))
    ex = collections.Counter(ext_of(rel) or "(無)" for _, rel, _ in files)
    W("- 副檔名前 15：" + "、".join(f"{k} {v}" for k, v in ex.most_common(15)))
    dup = collections.Counter((rel.rsplit("/", 1)[-1], st.st_size) for _, rel, st in docs)
    W(f"- 文件類同檔名同大小、放在不同位置（疑似重複複製）：{sum(1 for v in dup.values() if v > 1)} 組")
    big = collections.Counter()
    for _, rel, _ in files:
        if classify(rel) in ("程式碼", "工具"):
            big[rel.split("/")[0]] += 1
    if big:
        W("- 程式碼／工具類集中在：" + "、".join(f"{k} {v}" for k, v in big.most_common(5)) + "（建議問是否排除索引）")
    W("")
    return "\n".join(out)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("roots", nargs="+"); ap.add_argument("--depth", type=int, default=3); ap.add_argument("--out")
    a = ap.parse_args()
    cfg = load_config()
    parts = [f"<!-- 盤點時間 {datetime.datetime.now():%Y-%m-%d %H:%M}；只讀檔名與屬性 -->\n"]
    for r in a.roots:
        if not os.path.isdir(os.path.expanduser(r)):
            sys.exit(f"找不到資料夾：{r}")
        parts.append(survey(r, a.depth, cfg))
    HOME.mkdir(parents=True, exist_ok=True)
    out = a.out or str(HOME / f"盤點報告_{datetime.date.today():%y%m%d}.md")
    open(out, "w", encoding="utf-8").write("\n".join(parts))
    print("盤點報告：", out)
