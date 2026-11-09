"""project-file-index 共用：資料夾位置、設定檔、檔名解析（版號／日期／定稿標記）。
只讀檔名與屬性，不讀檔案內容。Windows／macOS 皆可。"""
import os, re, sys, json, datetime
from pathlib import Path

for _s in (sys.stdout, sys.stderr):  # Windows 終端機預設 cp950，★⚠ 等符號會報錯
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

# 個人資料（設定、慣例、索引、盤點報告）都放這裡，不寫進被掃描的資料夾
HOME = Path(os.environ.get("FILE_INDEX_HOME") or (Path.home() / ".file-index"))
CONFIG = HOME / "config.json"
DB = HOME / "index.sqlite"
CONVENTION_MD = HOME / "我的慣例.md"
DOCMAP_MD = HOME / "文件地圖.md"
ARCHIVE_LOG = HOME / "archive_log.csv"

DEFAULT_CONFIG = {
    "roots": [],                                  # 要索引的資料夾（init 時填）
    "layers": ["客戶", "類別"],                   # 第1、2層資料夾代表什麼（問卷 Q1 決定）
    "strip_prefix": r"^\d{1,2}[_.\-\s]?(?=[^\d年度\s_.\-])",  # 資料夾編號前綴，如「6_客戶A」→「客戶A」；「114年」不動
    "aliases": [],                                # 同義詞，如 [["北分","北區分公司"]]
    "exclude_dirs": [],                           # 不索引的資料夾名稱（問卷 Q5）
    "old_dir_names": ["old", "舊版", "舊檔", "歷史版本", "_bak", "備份", "archive", "作廢"],
    "final_markers": ["(OK)", "定稿", "final", "正式版"],
    "latest_rule": ["版號", "檔名日期", "修改時間"],  # 判斷最新版的優先順序（問卷 Q2；可加「定稿標記」）
    "old_policy": "move_to_old",                  # 舊版處理：move_to_old | keep | ask（問卷 Q3）
    "include_code": False,                        # 程式碼／工具類預設不列
    "docmap_files": [],                           # 額外的文件地圖（例如知識庫 vault 裡的文件索引 .md），latest 一併查
    "kb": {"obsidian": None, "offered": False, "vaults": []},  # 知識庫：是否用 Obsidian／是否已提議過／已建 vault 路徑
}

SKIP_NAMES = {".DS_Store", "Thumbs.db", "desktop.ini"}
CODE_EXT = {"php", "js", "tpl", "css", "cshtml", "map", "cs", "scss", "aspx", "ascx", "ts", "tsx", "jsx", "vue",
            "java", "class", "jar", "dll", "pdb", "so", "sh", "bat", "ps1", "ttf", "woff", "woff2", "eot", "otf",
            "svg", "less", "lock", "config", "resx", "csproj", "sln", "py", "pyc", "rb", "go", "inc", "ini",
            "yml", "yaml", "env", "log", "sqlite", "db", "cache"}
CODE_DIR = re.compile(r"(^|/)(原始碼|源碼|原始程式|source_?code|src|vendor|node_modules|\.git|bin|obj|lib|libs|"
                      r"wwwroot|packages|dist|build|htdocs|cache|logs?)(/|$)", re.I)
TOOL_EXT = {"exe", "msi", "dmg", "pkg", "app", "iso"}
ARC_EXT = {"zip", "rar", "7z", "tar", "gz"}
IMG_EXT = {"png", "jpg", "jpeg", "gif", "bmp", "webp", "heic", "tif", "tiff"}


def load_config():
    cfg = dict(DEFAULT_CONFIG)
    if CONFIG.exists():
        cfg.update(json.loads(CONFIG.read_text(encoding="utf-8")))
    return cfg


def save_config(cfg):
    HOME.mkdir(parents=True, exist_ok=True)
    CONFIG.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")


def norm_rel(p, base):
    """相對路徑一律用 / 分隔（Windows 也一樣），方便比對"""
    return os.path.relpath(p, base).replace(os.sep, "/")


def walk(base, exclude=()):
    """產生 (絕對路徑, 相對路徑, stat)；跳過隱藏資料夾、Office 暫存檔 ~$、系統檔"""
    ex = {e.lower() for e in exclude}
    for dp, dns, fns in os.walk(base):
        dns[:] = [d for d in dns if not d.startswith(".") and d.lower() not in ex]
        for fn in fns:
            if fn in SKIP_NAMES or fn.startswith("~$") or fn.startswith("._"):
                continue
            p = os.path.join(dp, fn)
            try:
                st = os.stat(p)
            except OSError:
                continue
            yield p, norm_rel(p, base), st


def ext_of(name):
    return name.rsplit(".", 1)[-1].lower() if "." in name else ""


def classify(rel):
    ext = ext_of(rel)
    d = os.path.dirname(rel)
    if ext in TOOL_EXT:
        return "工具"
    if ext in CODE_EXT or CODE_DIR.search(d):
        return "程式碼"
    if ext in IMG_EXT:
        return "圖片"
    if ext in ARC_EXT:
        return "壓縮檔"
    return "文件"


OLD_DIR_RE = re.compile(r"^(old|舊版|舊檔|舊資料|歷史版本|bak|_bak|備份|backup|archive|作廢|過期)([\s_\-(（].*)?$"
                        r"|^old|[_\s\-(（](old|舊版)[)）]?$", re.I)


def is_old_dir(name, cfg=None):
    if cfg and name.lower() in {n.lower() for n in cfg["old_dir_names"]}:
        return True
    return bool(OLD_DIR_RE.search(name))


def in_old_dir(rel, cfg):
    return any(is_old_dir(p, cfg) for p in rel.split("/")[:-1])


def has_final(rel, cfg):
    low = rel.lower()
    return any(m.lower() in low for m in cfg["final_markers"])


# ---------- 檔名解析 ----------
VER_RE = re.compile(r"(?<![A-Za-z])[vV]\s?(\d+(?:\.\d+){0,2})(?!\d)|第\s?(\d+)\s?版|版本\s?(\d+(?:\.\d+)?)")
COPY_RE = re.compile(r"(\s?\(\d\)|\s?-\s?複本|\s?副本|\s?copy(\s?\d+)?|_bak)$", re.I)
DATE_PATTERNS = [
    ("西元8碼", re.compile(r"(?<!\d)(20\d{2})[-_.]?(0[1-9]|1[0-2])[-_.]?(0[1-9]|[12]\d|3[01])(?!\d)")),
    ("民國7碼", re.compile(r"(?<!\d)(1[01]\d)[-_.]?(0[1-9]|1[0-2])[-_.]?(0[1-9]|[12]\d|3[01])(?!\d)")),
    ("西元6碼yymmdd", re.compile(r"(?<!\d)([2-3]\d)(0[1-9]|1[0-2])(0[1-9]|[12]\d|3[01])(?!\d)")),
    ("民國年月5碼", re.compile(r"(?<!\d)(1[01]\d)(0[1-9]|1[0-2])(?!\d)")),
]


def parse_version(stem):
    best = None
    for m in VER_RE.finditer(stem):
        s = next(g for g in m.groups() if g)
        t = tuple(int(x) for x in s.split("."))
        best = t if best is None or t > best else best
    return best


def parse_date(stem):
    """回傳 (date, 格式名) 或 (None, None)；同一檔名取最後出現、最晚的日期"""
    found = []
    for fmt, rx in DATE_PATTERNS:
        for m in rx.finditer(stem):
            g = m.groups()
            try:
                if fmt == "西元8碼":
                    d = datetime.date(int(g[0]), int(g[1]), int(g[2]))
                elif fmt == "民國7碼":
                    d = datetime.date(int(g[0]) + 1911, int(g[1]), int(g[2]))
                elif fmt == "西元6碼yymmdd":
                    d = datetime.date(2000 + int(g[0]), int(g[1]), int(g[2]))
                else:
                    d = datetime.date(int(g[0]) + 1911, int(g[1]), 1)
            except ValueError:
                continue
            found.append((d, fmt))
        if found:  # 長格式優先，避免 8 碼日期又被 6 碼規則重抓
            break
    return max(found) if found else (None, None)


def base_key(name):
    """同一份文件不同版本 → 同一個 key：去掉副檔名、版號、日期、定稿／複本標記、空白與分隔符"""
    stem = name.rsplit(".", 1)[0] if "." in name else name
    s = COPY_RE.sub("", stem)
    s = VER_RE.sub("", s)
    for _, rx in DATE_PATTERNS:
        s = rx.sub("", s)
    s = re.sub(r"(定稿|final|正式版|修正版|修訂版|草稿|draft|新版|最新版?|\(OK\))", "", s, flags=re.I)
    s = re.sub(r"[\s_\-.()（）\[\]【】]+", "", s)
    return s.lower()


def layer_of(rel, cfg, i):
    parts = rel.split("/")
    if len(parts) <= i + 1:
        return ""
    return re.sub(cfg["strip_prefix"], "", parts[i]) if cfg["strip_prefix"] else parts[i]
