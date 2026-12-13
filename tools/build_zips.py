# -*- coding: utf-8 -*-
"""重產 downloads/<skill或mod>.zip（每次更新 skill／mod 後執行；mod＝有 .claude-plugin/plugin.json 的資料夾）：python3 tools/build_zips.py
ZIP 解開即為 <skill>/ 資料夾，可直接放進 .claude/skills/。排除 .env、__pycache__、.DS_Store、session 與輸出資料夾。"""
import os, zipfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKIP_DIR = {"__pycache__", ".git", "outputs", ".sessions"}
SKIP_FILE = {".DS_Store"}
os.makedirs(os.path.join(ROOT, "downloads"), exist_ok=True)
for d in sorted(os.listdir(ROOT)):
    p = os.path.join(ROOT, d)
    if d.startswith(".") or d in ("downloads", "tools") or not (os.path.isfile(os.path.join(p, "SKILL.md")) or os.path.isfile(os.path.join(p, ".claude-plugin", "plugin.json"))):
        continue
    out = os.path.join(ROOT, "downloads", f"{d}.zip")
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for base, dirs, files in os.walk(p):
            dirs[:] = sorted(x for x in dirs if x not in SKIP_DIR)
            for f in sorted(files):
                if f in SKIP_FILE or f.startswith(".env"):
                    continue
                fp = os.path.join(base, f)
                z.write(fp, os.path.relpath(fp, ROOT))
    print(out, os.path.getsize(out))
