#!/usr/bin/env python3
"""檔名索引：找檔、判斷最新版、歸檔。只讀檔名與屬性；歸檔只複製／搬移，永不刪除。

  file_index.py init <資料夾> [<資料夾2> ...]      設定要索引的資料夾（寫進 ~/.file-index/config.json）
  file_index.py build                               全量重掃（數萬檔約數秒）；同時偵測搬移／改名／移入舊版資料夾
  file_index.py find <關鍵字...> [--l1 客戶] [--ext docx,pdf] [--all] [--dirs] [--include-old] [--limit 30]
        關鍵字全部要出現在路徑（AND、不分大小寫）；新→舊；預設排除程式碼／工具與舊版資料夾
  file_index.py latest <關鍵字...> [--l1 客戶] [--ext ...]
        把符合的文件依「同一份文件」分組，照 config 的 latest_rule 判斷每組最新版並說明理由；
        先列出 文件地圖.md 裡相關的人工註記（人工註記優先於規則）
  file_index.py archive <來源檔> <目的資料夾> [--name 新檔名] [--retire <被取代的舊版檔>]
        複製（不搬）來源檔到目的資料夾；同名不覆蓋；--retire 依 old_policy 把舊版移進同層 old/
        每筆寫進 ~/.file-index/archive_log.csv
  file_index.py stats | moves [--days 30]
索引超過 1 天，find／latest 會先自動重掃。
"""
import os, sys, sqlite3, time, datetime, argparse, shutil, csv, re
from fi_common import (HOME, DB, DOCMAP_MD, ARCHIVE_LOG, load_config, save_config, walk, ext_of, classify,
                       in_old_dir, has_final, parse_version, parse_date, base_key, layer_of, norm_rel)

cfg = load_config()


def conn():
    HOME.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(DB)
    c.execute("""CREATE TABLE IF NOT EXISTS f(root TEXT, rel TEXT, name TEXT, ext TEXT, l1 TEXT, l2 TEXT, cat TEXT,
                 old INT, size INT, mtime REAL, seen REAL, PRIMARY KEY(root, rel))""")
    c.execute("CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v TEXT)")
    c.execute("CREATE TABLE IF NOT EXISTS moves(root TEXT, old_rel TEXT, new_rel TEXT, kind TEXT, at REAL)")
    return c


def row(root, rel, st):
    return (root, rel, rel.rsplit("/", 1)[-1], ext_of(rel), layer_of(rel, cfg, 0), layer_of(rel, cfg, 1),
            classify(rel), int(in_old_dir(rel, cfg)), st.st_size, st.st_mtime)


def need_roots():
    if not cfg["roots"]:
        sys.exit("尚未設定資料夾：先跑 init <資料夾>（或依 SKILL.md 首次設定流程）")


def build():
    need_roots(); c = conn(); now = time.time()
    for base in cfg["roots"]:
        if not os.path.isdir(base):
            print(f"⚠ 找不到資料夾（略過）：{base}"); continue
        before = {x[0] for x in c.execute("SELECT rel FROM f WHERE root=?", (base,))}
        batch = []; n = 0
        for _, rel, st in walk(base, cfg["exclude_dirs"]):
            batch.append(row(base, rel, st) + (now,)); n += 1
            if len(batch) >= 5000:
                c.executemany("INSERT OR REPLACE INTO f VALUES(?,?,?,?,?,?,?,?,?,?,?)", batch); batch = []
        c.executemany("INSERT OR REPLACE INTO f VALUES(?,?,?,?,?,?,?,?,?,?,?)", batch)
        mv = detect_moves(c, base, now, before)
        gone = c.execute("DELETE FROM f WHERE root=? AND seen<?", (base, now)).rowcount - mv
        print(f"{base}: {n} 檔（偵測到搬移／改名 {mv} 筆、已不存在 {max(gone, 0)} 筆）")
    c.execute("INSERT OR REPLACE INTO meta VALUES('built', ?)", (str(now),))
    c.commit()


def detect_moves(c, r, now, before):
    """舊路徑消失＋新路徑出現：同檔名同大小＝搬移；大小與修改時間相同＝改名；只認唯一候選"""
    gone = c.execute("SELECT rel, name, size, mtime FROM f WHERE root=? AND seen<?", (r, now)).fetchall()
    if not gone:
        return 0
    new = [x for x in c.execute("SELECT rel, name, size, mtime FROM f WHERE root=? AND seen>=?", (r, now)) if x[0] not in before]
    by_ns, by_sm = {}, {}
    for rel, name, size, mt in new:
        by_ns.setdefault((name, size), []).append(rel)
        by_sm.setdefault((size, round(mt)), []).append(rel)
    n = 0
    for rel, name, size, mt in gone:
        cand, kind = by_ns.get((name, size), []), "搬移"
        if len(cand) != 1:
            cand, kind = by_sm.get((size, round(mt)), []), "改名"
        if len(cand) == 1:
            if in_old_dir(cand[0], cfg) and not in_old_dir(rel, cfg):
                kind = "移入舊版資料夾"
            c.execute("INSERT INTO moves VALUES(?,?,?,?,?)", (r, rel, cand[0], kind, now)); n += 1
    return n


def fresh(c):
    v = c.execute("SELECT v FROM meta WHERE k='built'").fetchone()
    if not v or time.time() - float(v[0]) > 86400:
        print("（索引不存在或超過 1 天，先重掃）"); build()
    return conn()


def query(c, a, docs_only=False):
    where, args = [], []
    for k in a.kw:
        where.append("(root||'/'||rel) LIKE ?"); args.append(f"%{k}%")
    if a.l1:
        names = next((g for g in cfg["aliases"] if a.l1 in g), [a.l1])
        where.append("(" + " OR ".join(["l1 LIKE ?"] * len(names)) + ")"); args += [f"%{n}%" for n in names]
    if a.ext:
        exts = [e.strip().lower().lstrip(".") for e in a.ext.split(",")]
        where.append(f"ext IN ({','.join('?' * len(exts))})"); args += exts
    if docs_only:
        where.append("cat='文件'")
    elif not (getattr(a, "all", False) or cfg["include_code"]):
        where.append("cat NOT IN ('程式碼','工具')")
    w = " AND ".join(where) or "1"
    return c.execute(f"SELECT root, rel, size, mtime, cat, old FROM f WHERE {w} ORDER BY mtime DESC", args).fetchall()


def full(root, rel):
    return os.path.join(root, *rel.split("/"))


def find(a):
    need_roots(); c = fresh(conn())
    rows = query(c, a)
    old_n = sum(1 for r in rows if r[5])
    if not a.include_old:
        rows = [r for r in rows if not r[5]]
    if a.dirs:
        agg = {}
        for root, rel, *_ in rows:
            d = os.path.dirname(rel)
            if all(k.lower() in (root + "/" + d).lower() for k in a.kw):
                agg[(root, d)] = agg.get((root, d), 0) + 1
        for (root, d), n in sorted(agg.items(), key=lambda x: -x[1])[:a.limit]:
            print(f"[{n:>4}] {full(root, d)}")
        print(f"— {len(agg)} 個資料夾"); return
    for root, rel, sz, mt, cat, old in rows[:a.limit]:
        print(f"{datetime.date.fromtimestamp(mt)}  {sz / 1024:>8.0f}K  {cat}{'（舊版區）' if old else ''}  {full(root, rel)}")
    print(f"— 共 {len(rows)} 筆{'（只列前 %d）' % a.limit if len(rows) > a.limit else ''}"
          + (f"；另有 {old_n} 筆在舊版資料夾，加 --include-old 顯示" if old_n and not a.include_old else ""))


RULES = {
    "定稿標記": (lambda rel, mt: int(has_final(rel, cfg)), lambda v: "有定稿標記" if v else "無定稿標記"),
    "版號": (lambda rel, mt: parse_version(rel.rsplit("/", 1)[-1]) or (), lambda v: "V" + ".".join(map(str, v)) if v else "無版號"),
    "檔名日期": (lambda rel, mt: parse_date(rel.rsplit("/", 1)[-1].rsplit(".", 1)[0])[0] or datetime.date.min,
             lambda v: v.isoformat() if v != datetime.date.min else "檔名無日期"),
    "修改時間": (lambda rel, mt: mt, lambda v: datetime.datetime.fromtimestamp(v).strftime("%Y-%m-%d %H:%M")),
}


def rank_key(rel, mt):
    return tuple(RULES[r][0](rel, mt) for r in cfg["latest_rule"] if r in RULES)


def reason(win, other):
    for r in cfg["latest_rule"]:
        if r not in RULES:
            continue
        f, fmt = RULES[r]
        a, b = f(win[1], win[3]), f(other[1], other[3])
        if a != b:
            return f"依「{r}」：{fmt(a)} ＞ {fmt(b)}"
    return "規則無法區分（同版同日期），請人工確認"


def docmap_hits(kw):
    """文件地圖.md ＋ config docmap_files（如知識庫的文件索引）中，同時含所有關鍵字的行"""
    if not kw:
        return []
    out = []
    for f in [DOCMAP_MD] + [os.path.expanduser(x) for x in cfg.get("docmap_files", [])]:
        if not os.path.isfile(f):
            continue
        for l in open(f, encoding="utf-8", errors="ignore").read().splitlines():
            if all(k.lower() in l.lower() for k in kw):
                out.append(f"[{os.path.basename(f)}] {l.strip()}")
    return out


FMT_DIR = re.compile(r"/(word|pdf|odt|docx|doc|xlsx|pptx|原始檔|電子檔|掃描檔|簽核版)$", re.I)


def latest(a):
    need_roots(); c = fresh(conn())
    hits = docmap_hits(a.kw)
    if hits:
        print("📌 文件地圖的人工註記（優先採用）：")
        for h in hits[:10]:
            print("   ", h)
        print()
    rows = query(c, a, docs_only=True)
    if not rows:
        print("找不到符合的文件（可改關鍵字、或用 find --all 看程式碼／舊版區）"); return
    groups = {}
    for r in rows:
        groups.setdefault(base_key(r[1].rsplit("/", 1)[-1]), []).append(r)
    def score(g):  # 關鍵字落在檔名（而非只在路徑）越多越前面；其次版本數多、再來越新
        nm = g[0][1].rsplit("/", 1)[-1].lower()
        return (-sum(k.lower() in nm for k in a.kw), -len(g), -max(x[3] for x in g))
    order = sorted(groups.values(), key=score)
    print(f"符合 {len(rows)} 個文件，分成 {len(groups)} 組「同一份文件」；判斷規則順序：{' → '.join(cfg['latest_rule'])}\n")
    for g in order[:a.limit]:
        live = [x for x in g if not x[5]] or g
        live.sort(key=lambda x: rank_key(x[1], x[3]), reverse=True)
        win = live[0]
        core = lambda x: rank_key(x[1], x[3])[:-1] if cfg["latest_rule"][-1] == "修改時間" else rank_key(x[1], x[3])
        twins = [x for x in live[1:] if core(x) == core(win) and ext_of(x[1]) != ext_of(win[1])]
        rest = [x for x in live[1:] if x not in twins]
        print(f"★ 最新：{full(win[0], win[1])}")
        for t in twins:
            print(f"   同版其他格式：{full(t[0], t[1])}")
        if rest:
            print(f"   理由：{reason(win, rest[0])}（對比 {rest[0][1].rsplit('/', 1)[-1]}）")
            if not has_final(win[1], cfg):
                fin = next((x for x in rest if has_final(x[1], cfg)), None)
                if fin:
                    print(f"   ⚠ 最新這份沒有定稿標記；最近的定稿版是：{full(fin[0], fin[1])}")
            for x in rest[1:4]:
                print(f"   　較舊：{x[1].rsplit('/', 1)[-1]}  （{os.path.dirname(x[1]) or '根目錄'}）")
            if len(rest) > 4:
                print(f"   　…另 {len(rest) - 4} 個較舊版本")
        oldn = len(g) - len(live) if live is not g else 0
        if oldn:
            print(f"   另有 {oldn} 個在舊版資料夾")
        dirs = {FMT_DIR.sub("", os.path.dirname(x[1])) for x in live}
        if len(dirs) > 1:
            print(f"   ⚠ 這份文件散在 {len(dirs)} 個資料夾，判斷可能跨了不同用途，請確認")
        print()
    if len(order) > a.limit:
        print(f"…另 {len(order) - a.limit} 組，關鍵字再具體一點可縮小範圍")


def archive(a):
    src = os.path.abspath(os.path.expanduser(a.src)); dest_dir = os.path.abspath(os.path.expanduser(a.dest))
    if not os.path.isfile(src):
        sys.exit(f"找不到來源檔：{src}")
    if not os.path.isdir(dest_dir):
        sys.exit(f"目的資料夾不存在：{dest_dir}（請先確認位置；本工具不自動開新資料夾）")
    dst = os.path.join(dest_dir, a.name or os.path.basename(src))
    if os.path.exists(dst):
        sys.exit(f"目的地已有同名檔，不覆蓋：{dst}\n→ 若要取代舊版：換新檔名（升版號／日期）再用 --retire 指定舊檔")
    shutil.copy2(src, dst)
    log = [(datetime.datetime.now().isoformat(timespec="seconds"), "複製", src, dst)]
    print("已複製：", dst)
    if a.retire:
        old = os.path.abspath(os.path.expanduser(a.retire))
        pol = cfg["old_policy"]
        if not os.path.isfile(old):
            print("⚠ 找不到要退役的舊版檔，略過：", old)
        elif pol == "keep":
            print("（慣例為舊版原地保留，不搬動）", old)
        elif pol == "ask" and not a.yes:
            print("（慣例為每次詢問：確認後加 --yes 重跑 retire）", old)
        else:
            od = os.path.join(os.path.dirname(old), cfg["old_dir_names"][0])
            os.makedirs(od, exist_ok=True)
            to = os.path.join(od, os.path.basename(old))
            if os.path.exists(to):
                stem, ext = os.path.splitext(os.path.basename(old))
                to = os.path.join(od, f"{stem}_{datetime.datetime.now():%y%m%d%H%M}{ext}")
            shutil.move(old, to)
            log.append((datetime.datetime.now().isoformat(timespec="seconds"), "舊版移入", old, to))
            print("舊版已移入：", to)
    new_log = not ARCHIVE_LOG.exists()
    with open(ARCHIVE_LOG, "a", newline="", encoding="utf-8-sig" if new_log else "utf-8") as f:
        w = csv.writer(f)
        if new_log:
            w.writerow(["時間", "動作", "來源", "目的"])
        w.writerows(log)
    # 加進索引（若在索引範圍內）
    c = conn()
    for base in cfg["roots"]:
        if dst.startswith(os.path.abspath(base) + os.sep):
            c.execute("INSERT OR REPLACE INTO f VALUES(?,?,?,?,?,?,?,?,?,?,?)", row(base, norm_rel(dst, base), os.stat(dst)) + (time.time(),))
    c.commit()


def stats():
    c = conn()
    v = c.execute("SELECT v FROM meta WHERE k='built'").fetchone()
    print("上次掃描：", datetime.datetime.fromtimestamp(float(v[0])).strftime("%Y-%m-%d %H:%M") if v else "未建")
    for r in cfg["roots"]:
        print("  ", r)
    print(f"{cfg['layers'][0]:<14}{'文件':>7}{'圖片':>7}{'程式碼':>7}{'舊版區':>7}")
    for l1, d, i, code, old in c.execute("""SELECT l1, SUM(cat='文件'), SUM(cat='圖片'), SUM(cat IN ('程式碼','工具')), SUM(old)
                                           FROM f GROUP BY l1 ORDER BY l1"""):
        print(f"{(l1 or '(根目錄)'):<14}{d:>7}{i:>7}{code:>7}{old:>7}")


def moves(a):
    c = conn(); since = time.time() - a.days * 86400
    rows = c.execute("SELECT old_rel, new_rel, kind, at FROM moves WHERE at>=? ORDER BY at DESC", (since,)).fetchall()
    for o, n, k, at in rows[:50]:
        print(f"{datetime.date.fromtimestamp(at)}  {k}  {o}\n{'':12}→ {n}")
    print(f"— 近 {a.days} 天 {len(rows)} 筆")


def init(a):
    roots = [os.path.realpath(os.path.expanduser(r)) for r in a.roots]
    for r in roots:
        if not os.path.isdir(r):
            sys.exit(f"找不到資料夾：{r}")
    cfg["roots"] = sorted(set(cfg["roots"]) | set(roots))
    save_config(cfg)
    print("已設定索引範圍：", *cfg["roots"], sep="\n  ")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); sp = ap.add_subparsers(dest="cmd", required=True)
    sp.add_parser("init").add_argument("roots", nargs="+")
    sp.add_parser("build"); sp.add_parser("stats")
    for name in ("find", "latest"):
        p = sp.add_parser(name); p.add_argument("kw", nargs="*"); p.add_argument("--l1"); p.add_argument("--ext")
        p.add_argument("--limit", type=int, default=30 if name == "find" else 5)
        if name == "find":
            p.add_argument("--all", action="store_true"); p.add_argument("--dirs", action="store_true")
            p.add_argument("--include-old", action="store_true")
    ar = sp.add_parser("archive"); ar.add_argument("src"); ar.add_argument("dest"); ar.add_argument("--name")
    ar.add_argument("--retire"); ar.add_argument("--yes", action="store_true")
    sp.add_parser("moves").add_argument("--days", type=int, default=30)
    a = ap.parse_args()
    if hasattr(a, "kw"):
        a.kw = [w for k in a.kw for w in k.split()]  # "客戶A 驗收計畫書" 包在同一組引號也拆開
    {"init": lambda: init(a), "build": build, "stats": stats, "find": lambda: find(a), "latest": lambda: latest(a),
     "archive": lambda: archive(a), "moves": lambda: moves(a)}[a.cmd]()
