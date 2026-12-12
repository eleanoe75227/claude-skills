#!/usr/bin/env python3
"""報修登記表（.xlsx）讀寫與對帳。不綁特定系統，欄位一律用第一列（或 --header-row）的欄名指定。

用法：
  python tracker.py 登記表.xlsx list [--where 狀態=待排查] [--show 日期,報修人,問題內容]
  python tracker.py 登記表.xlsx add --set 日期=2026/01/05 --set 問題內容="借用單送不出去" [--dry]
  python tracker.py 登記表.xlsx update --row 12 [--set 狀態=待更版] [--append 處理紀錄="1/5 已重現"] [--dry]
  python tracker.py 登記表.xlsx summary [--status-col 狀態] [--open 待排查,處理中] [--show 日期,問題內容]
共用參數（放在檔名後、子命令前）：--sheet 分頁名稱、--header-row 欄名所在列（預設 1）、--backup-dir 備份資料夾

寫入規則（對應 SKILL.md「登記表寫入規則」）：
  - 值是空字串的欄位不寫（下拉欄寫空字串會讓下拉看起來消失）
  - --append 只在原內容後面接一行，不覆寫
  - 公式欄拒寫；下拉欄的值不在清單內就拒寫
  - add 新列：照上一列套格式、下拉驗證、公式（公式會自動換列號）
  - 寫前整檔備份、寫後重新開檔讀回比對；檔案被 Excel 開著（有 ~$ 鎖定檔）就不寫
注意：openpyxl 存檔會丟掉圖表、圖片、樞紐分析等物件；登記表若有這些，請改用試算表軟體或連接器寫入。
需要：pip install openpyxl
"""
import argparse, os, re, shutil, sys, time
from copy import copy

try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass
try:
    import openpyxl
    from openpyxl.formula.translate import Translator
    from openpyxl.utils import get_column_letter
except ImportError:
    sys.exit('需要 openpyxl：pip install openpyxl')


def kv(items):
    out = []
    for it in items or []:
        if '=' not in it:
            sys.exit(f'參數格式要是 欄名=值：{it}')
        k, v = it.split('=', 1)
        out.append((k.strip(), v))
    return out


def lock_check(path):
    d, f = os.path.split(os.path.abspath(path))
    lock = os.path.join(d, '~$' + f)
    if os.path.exists(lock):
        sys.exit(f'檔案可能正被 Excel 開著（{lock}），請先存檔關閉再執行')


class Book:
    def __init__(self, a):
        self.path, self.a = a.file, a
        self.wb = openpyxl.load_workbook(a.file)
        self.ws = self.wb[a.sheet] if a.sheet else self.wb.worksheets[0]
        self.hr = a.header_row
        self.cols = {}
        for c in range(1, self.ws.max_column + 1):
            name = self.ws.cell(self.hr, c).value
            if name is not None and str(name).strip():
                self.cols[str(name).strip()] = c

    def col(self, name):
        if name not in self.cols:
            sys.exit(f'找不到欄名「{name}」；現有欄名：{"、".join(self.cols)}')
        return self.cols[name]

    def last_row(self):
        for r in range(self.ws.max_row, self.hr, -1):
            if any(self.ws.cell(r, c).value not in (None, '') for c in self.cols.values()):
                return r
        return self.hr

    def is_formula(self, r, c):
        v = self.ws.cell(r, c).value
        return isinstance(v, str) and v.startswith('=')

    def dv_for(self, r, c):
        ref = f'{get_column_letter(c)}{r}'
        for dv in self.ws.data_validations.dataValidation:
            if ref in dv.sqref:
                return dv
        return None

    def list_values(self, dv):
        """下拉清單的合法值；無法判斷時回 None（只警告不擋）。"""
        if dv is None or dv.type != 'list' or not dv.formula1:
            return None
        f = dv.formula1.strip()
        if f.startswith('"') and f.endswith('"'):
            return [x.strip() for x in f[1:-1].split(',')]
        m = re.match(r"^=?'?([^'!]+)'?!\$?([A-Z]+)\$?(\d+):\$?([A-Z]+)\$?(\d+)$", f)
        if m and m.group(1) in self.wb.sheetnames:
            src = self.wb[m.group(1)]
            cells = src[f'{m.group(2)}{m.group(3)}:{m.group(4)}{m.group(5)}']
            return [str(c.value) for row in cells for c in row if c.value not in (None, '')]
        return None

    def show(self, r, names):
        return ' | '.join(f'{n}={self.ws.cell(r, self.col(n)).value or ""}' for n in names)


def backup(a):
    d = a.backup_dir or os.path.join(os.path.dirname(os.path.abspath(a.file)), '_backup')
    os.makedirs(d, exist_ok=True)
    base, ext = os.path.splitext(os.path.basename(a.file))
    stamp, n = time.strftime("%y%m%d_%H%M%S"), 1
    dst = os.path.join(d, f'{base}_{stamp}{ext}')
    while os.path.exists(dst):
        n += 1
        dst = os.path.join(d, f'{base}_{stamp}_{n}{ext}')
    shutil.copy2(a.file, dst)
    return dst


def plan_writes(b, r, sets, appends):
    """回傳 [(欄名, 欄號, 原值, 新值)]；有違反規則就結束。"""
    plan, errs = [], []
    for name, val, mode in [(k, v, 'set') for k, v in sets] + [(k, v, 'append') for k, v in appends]:
        c = b.col(name)
        if val == '':
            print(f'略過「{name}」：值是空的，不寫')
            continue
        if b.is_formula(r, c):
            errs.append(f'「{name}」第 {r} 列是公式欄，不寫')
            continue
        old = b.ws.cell(r, c).value
        new = (f'{old}\n{val}' if old not in (None, '') else val) if mode == 'append' else val
        if mode == 'set':
            allowed = b.list_values(b.dv_for(r, c))
            if allowed is not None and val not in allowed:
                errs.append(f'「{name}」是下拉欄，「{val}」不在清單內：{"／".join(allowed)}')
                continue
            if allowed is None and b.dv_for(r, c) is not None:
                print(f'⚠「{name}」有資料驗證但讀不出清單，請自行確認值合法')
        plan.append((name, c, old, new))
    if errs:
        sys.exit('不寫入：\n  ' + '\n  '.join(errs))
    return plan


def extend_row_format(b, src, dst):
    """新列照上一列：格式、下拉驗證、公式。"""
    for c in range(1, b.ws.max_column + 1):
        s, t = b.ws.cell(src, c), b.ws.cell(dst, c)
        if s.has_style:
            t._style = copy(s._style)
        if b.is_formula(src, c) and t.value in (None, ''):
            t.value = Translator(s.value, origin=s.coordinate).translate_formula(t.coordinate)
        dv = b.dv_for(src, c)
        if dv is not None and b.dv_for(dst, c) is None:
            dv.add(t.coordinate)


def save_and_verify(b, a, r, plan):
    bk = backup(a)
    b.wb.save(a.file)
    chk = openpyxl.load_workbook(a.file)
    ws = chk[b.ws.title]
    bad = [n for n, c, _, new in plan if ws.cell(r, c).value != new]
    print(f'已備份：{bk}')
    print(f'第 {r} 列寫入讀回：' + ('OK' if not bad else f'MISMATCH {bad}'))
    return not bad


def cmd_list(b, a):
    show = a.show.split(',') if a.show else list(b.cols)[:6]
    where = kv(a.where)
    n = 0
    for r in range(b.hr + 1, b.last_row() + 1):
        if all(str(b.ws.cell(r, b.col(k)).value or '') == v for k, v in where):
            print(f'{r}: {b.show(r, show)}')
            n += 1
    print(f'共 {n} 列')


def cmd_add(b, a):
    last = b.last_row()
    r = last + 1
    if any(b.ws.cell(r, c).value not in (None, '') and not b.is_formula(r, c) for c in b.cols.values()):
        sys.exit(f'第 {r} 列不是空的，不寫')
    sets = kv(a.set)
    if not sets:
        sys.exit('add 至少要一個 --set')
    if last > b.hr:
        extend_row_format(b, last, r)
    plan = plan_writes(b, r, sets, [])
    for n, c, old, new in plan:
        print(f'第 {r} 列「{n}」：{new}')
    if a.dry:
        print('（--dry：沒有寫入）')
        return
    for n, c, old, new in plan:
        b.ws.cell(r, c).value = new
    sys.exit(0 if save_and_verify(b, a, r, plan) else 1)


def cmd_update(b, a):
    r = a.row
    if r <= b.hr or r > b.last_row():
        sys.exit(f'第 {r} 列不在資料範圍（{b.hr + 1}～{b.last_row()}）')
    plan = plan_writes(b, r, kv(a.set), kv(a.append))
    if not plan:
        sys.exit('沒有要寫的欄位')
    for n, c, old, new in plan:
        print(f'第 {r} 列「{n}」：{old!r} → {new!r}')
    if a.dry:
        print('（--dry：沒有寫入）')
        return
    for n, c, old, new in plan:
        b.ws.cell(r, c).value = new
    sys.exit(0 if save_and_verify(b, a, r, plan) else 1)


def cmd_summary(b, a):
    sc = b.col(a.status_col)
    opens = [x.strip() for x in a.open.split(',')] if a.open else None
    show = a.show.split(',') if a.show else []
    cnt, open_rows = {}, []
    for r in range(b.hr + 1, b.last_row() + 1):
        s = str(b.ws.cell(r, sc).value or '（空白）')
        cnt[s] = cnt.get(s, 0) + 1
        if opens is not None and s in opens:
            open_rows.append(r)
    print('狀態統計：')
    for s, n in sorted(cnt.items(), key=lambda x: -x[1]):
        print(f'  {s}：{n}')
    if opens is not None:
        print(f'未結案（{"、".join(opens)}）共 {len(open_rows)} 列：')
        for r in open_rows:
            print(f'  {r}: ' + (b.show(r, [a.status_col] + show)))


def main():
    p = argparse.ArgumentParser(description='報修登記表（.xlsx）讀寫與對帳')
    p.add_argument('file')
    p.add_argument('--sheet')
    p.add_argument('--header-row', type=int, default=1)
    p.add_argument('--backup-dir')
    sp = p.add_subparsers(dest='cmd', required=True)
    x = sp.add_parser('list'); x.add_argument('--where', action='append'); x.add_argument('--show')
    x = sp.add_parser('add'); x.add_argument('--set', action='append'); x.add_argument('--dry', action='store_true')
    x = sp.add_parser('update'); x.add_argument('--row', type=int, required=True)
    x.add_argument('--set', action='append'); x.add_argument('--append', action='append'); x.add_argument('--dry', action='store_true')
    x = sp.add_parser('summary'); x.add_argument('--status-col', default='狀態'); x.add_argument('--open'); x.add_argument('--show')
    a = p.parse_args()
    if a.cmd in ('add', 'update') and not a.dry:
        lock_check(a.file)
    b = Book(a)
    {'list': cmd_list, 'add': cmd_add, 'update': cmd_update, 'summary': cmd_summary}[a.cmd](b, a)


if __name__ == '__main__':
    main()
