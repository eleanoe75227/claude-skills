#!/usr/bin/env python3
"""IMAP 報修信件夾：列出未讀；只把指定 Message-ID 的信標成已讀（不搬、不刪、不改其他旗標）。

用法：
  python mail_unread.py list                                   # 唯讀：序號｜日期｜寄件人｜主旨｜Message-ID
  python mail_unread.py --mark "<Message-ID>" ["<Message-ID>" ...]   # 只把這幾封標已讀

連線設定從環境變數讀；執行目錄有 .env 也會讀（KEY=VALUE 一行一個）：
  IMAP_HOST     信箱主機（必填）
  IMAP_PORT     預設 993（SSL）
  IMAP_USER     帳號（必填）
  IMAP_PASS     密碼（必填，不會印出）
  IMAP_FOLDER   報修信件夾名稱，可用中文（預設 INBOX）
用途：回完信、併回、確定不用處理的原信標已讀，讓「未讀數＝還沒把球拋出去的數量」。
"""
import email, imaplib, os, re, sys
from email.header import decode_header

try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass


def load_env(path='.env'):
    if not os.path.exists(path):
        return
    for line in open(path, encoding='utf-8'):
        line = line.strip()
        if line and not line.startswith('#') and '=' in line:
            k, v = line.split('=', 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def dec(s):
    if not s:
        return ''
    out = []
    for part, cs in decode_header(s):
        out.append(part.decode(cs or 'utf-8', 'replace') if isinstance(part, bytes) else part)
    return ''.join(out)


def utf7_decode(name):
    """IMAP 修改版 UTF-7 → 一般字串（中文信件夾名稱用）。"""
    import base64
    out, i = [], 0
    while i < len(name):
        if name[i] == '&':
            j = name.index('-', i)
            if j == i + 1:
                out.append('&')
            else:
                b = name[i + 1:j].replace(',', '/')
                b += '=' * (-len(b) % 4)
                out.append(base64.b64decode(b).decode('utf-16-be'))
            i = j + 1
        else:
            out.append(name[i]); i += 1
    return ''.join(out)


def find_folder(M, want):
    hits = []
    for raw in M.list()[1]:
        s = raw.decode() if isinstance(raw, bytes) else raw
        m = re.search(r'"([^"]*)"\s*$', s)
        nm = m.group(1) if m else s.split(' ')[-1]
        if nm == want or utf7_decode(nm) == want:
            hits.append(nm)
    if len(hits) != 1:
        sys.exit(f'找不到唯一的信件夾「{want}」（找到 {len(hits)} 個）')
    return hits[0]


def main():
    args = sys.argv[1:]
    mark = '--mark' in args
    want = {x.strip() for x in args[args.index('--mark') + 1:]} if mark else set()
    if not mark and args[:1] != ['list']:
        sys.exit(__doc__)
    if mark and not want:
        sys.exit('--mark 後面要接至少一個 Message-ID')
    load_env()
    host, user, pw = os.environ.get('IMAP_HOST'), os.environ.get('IMAP_USER'), os.environ.get('IMAP_PASS')
    if not (host and user and pw):
        sys.exit('請設定 IMAP_HOST、IMAP_USER、IMAP_PASS（環境變數或 .env）')
    folder = os.environ.get('IMAP_FOLDER', 'INBOX')
    M = imaplib.IMAP4_SSL(host, int(os.environ.get('IMAP_PORT', '993')))
    M.login(user, pw)
    box = find_folder(M, folder)
    M.select('"' + box + '"', readonly=not mark)   # 只有 --mark 才用可寫模式開
    ids = M.search(None, 'UNSEEN')[1][0].split()
    print('未讀', len(ids))
    targets, found = [], set()
    for i in ids:
        h = email.message_from_bytes(M.fetch(i, '(BODY.PEEK[HEADER.FIELDS (FROM SUBJECT DATE MESSAGE-ID)])')[1][0][1])
        mid = (h['Message-ID'] or '').strip()
        frm = re.sub(r'<.*>', '', dec(h['From'])).strip()
        sub = re.sub(r'\s+', ' ', dec(h['Subject']))
        hit = mid in want
        print(i.decode(), '|', (h['Date'] or '')[:22], '|', frm[:20], '|', sub[:60], '|', mid, '| ←要標' if hit else '')
        if hit:
            targets.append(i); found.add(mid)
    if mark:
        miss = want - found
        if miss:
            print('⚠ 這些 Message-ID 不在未讀清單（可能已讀或不在此信件夾）：', ', '.join(sorted(miss)))
        for i in targets:
            print('標已讀', i.decode(), M.store(i, '+FLAGS', '\\Seen')[0])
        print('剩未讀', len(M.search(None, 'UNSEEN')[1][0].split()))
    M.logout()


if __name__ == '__main__':
    main()
