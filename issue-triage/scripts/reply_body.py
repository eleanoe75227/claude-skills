# -*- coding: utf-8 -*-
"""回信本文組裝與寄前核對（不綁任何信箱系統，Windows／macOS 都能跑，只用標準函式庫）。

你自己的寄信腳本（網頁信箱自動化、SMTP、Graph API 都可以）用這支：
  1. build()  把草稿文字轉成 HTML（每行一個 <div>），最後接上固定提醒句（紅色粗體）。
  2. 插進信件編輯器時，統一字型**只補在沒有 style 的段落**（apply_default_style() 或 INSERT_JS），
     不要整段覆蓋 style，否則提醒句的紅字會變黑（真實踩過的 bug）。
  3. check()  寄出前核對：收件只有報修人一位、副本與清單相符、密件副本空白、本文以草稿開頭、提醒句在。核對不過就不寄。

提醒句與預設副本從環境變數讀（也可用參數帶）：
  REPLY_FOOTER   固定提醒句，例：※ 提醒：日後如需回覆本信或報修，請一律寄至客服信箱 support@example.com。
  REPLY_CC       預設副本，分號分隔，例：窗口@example.com;support@example.com

命令列（假資料試跑用）：
  python reply_body.py build --draft 草稿.txt [--footer "..."]          # 印出 HTML
  python reply_body.py check --json 寄前狀態.json                        # 印出問題清單，沒問題回 0
    寄前狀態.json：{"to":"a@x", "cc":"b@x;c@x", "bcc":"", "body_text":"...", "reporter":"a@x",
                   "draft":"...", "extra_cc":"d@x"（選填，這一列額外加的副本）}
"""
import argparse, html, json, os, re, sys

DEFAULT_STYLE = 'font-family: sans-serif; font-size: 16px; color: #000000;'
FOOTER_STYLE = 'font-family: sans-serif; font-size: 16px; color: #ff0000; font-weight: bold;'

# 給網頁信箱自動化（例：Playwright 的 page.evaluate(INSERT_JS, html)）用的插入片段：
# 把 build() 的每個 <div> 插到編輯區最前面；只有沒有 style 的段落才補預設字型。
INSERT_JS = """(h) => {
  const box = document.body, tmp = document.createElement('div'); tmp.innerHTML = h;
  const first = box.firstChild;
  [...tmp.children].forEach(d => {
    if (!d.getAttribute('style')) d.setAttribute('style', '%s');   // 只補沒有的，不覆蓋紅字
    box.insertBefore(d, first);
  });
}""" % DEFAULT_STYLE

norm = lambda s: re.sub(r'\s+', '', s or '')
split_addr = lambda s: [a.strip() for a in re.split(r'[;,]', s or '') if a.strip()]


def footer_html(text):
    if not text:
        return ''
    return '<div><br></div><div style="%s">%s</div>' % (FOOTER_STYLE, html.escape(text))


def build(draft, footer_text=None):
    """草稿文字 → HTML。段落不帶 style（交給 apply_default_style／INSERT_JS 補），提醒句帶紅字 style。"""
    footer_text = os.environ.get('REPLY_FOOTER', '') if footer_text is None else footer_text
    body = ''.join('<div>%s</div>' % (html.escape(x) if x else '<br>') for x in draft.strip('\n').split('\n'))
    return body + footer_html(footer_text)


def apply_default_style(h, style=DEFAULT_STYLE):
    """在 Python 端補預設字型：只補沒有 style 屬性的 <div>，已有 style 的（提醒句）保留。"""
    return re.sub(r'<div(?![^>]*\bstyle=)(\s[^>]*)?>', lambda m: '<div style="%s"%s>' % (style, m.group(1) or ''), h)


def recipients(reporter, extra_cc='', base_cc=None):
    """收件＝報修人本人；副本＝預設副本（窗口＋客服信箱）＋這一列額外加的（不重複）。"""
    base = split_addr(os.environ.get('REPLY_CC', '')) if base_cc is None else list(base_cc)
    cc = []
    for a in base + split_addr(extra_cc):
        if a.lower() not in [x.lower() for x in cc] and a.lower() != reporter.lower():
            cc.append(a)
    return [reporter], cc


def check(to, cc, bcc, body_text, reporter, draft, footer_text=None, base_cc=None, extra_cc=''):
    """寄前核對；回傳問題清單（空清單＝可以寄）。to／cc／bcc 是編輯器裡實際的欄位值（分號分隔字串）。"""
    footer_text = os.environ.get('REPLY_FOOTER', '') if footer_text is None else footer_text
    _, want_cc = recipients(reporter, extra_cc, base_cc)
    p = []
    t = [a.lower() for a in split_addr(to)]
    if t != [reporter.lower()]:
        p.append('收件人應只有報修人 %s，實際 %s' % (reporter, to))
    c = sorted(a.lower() for a in split_addr(cc))
    if c != sorted(a.lower() for a in want_cc):
        p.append('副本應為 %s，實際 %s' % (';'.join(want_cc), cc))
    if split_addr(bcc):
        p.append('密件副本應空白，實際 %s' % bcc)
    b, d = norm(body_text), norm(draft)
    if not d or not b.startswith(d[:20]):
        p.append('本文開頭不是草稿')
    if d and b.count(d[:20]) != 1:
        p.append('草稿開頭出現不只一次（可能插了兩次）')
    if footer_text and norm(footer_text) not in b:
        p.append('本文沒有固定提醒句')
    return p


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    sub = ap.add_subparsers(dest='cmd', required=True)
    b = sub.add_parser('build'); b.add_argument('--draft', required=True); b.add_argument('--footer')
    b.add_argument('--styled', action='store_true', help='一併補預設字型（只補沒有 style 的段落）')
    c = sub.add_parser('check'); c.add_argument('--json', required=True); c.add_argument('--footer')
    a = ap.parse_args()
    if a.cmd == 'build':
        h = build(open(a.draft, encoding='utf-8').read(), a.footer)
        print(apply_default_style(h) if a.styled else h)
        return 0
    j = json.load(open(a.json, encoding='utf-8'))
    probs = check(j.get('to', ''), j.get('cc', ''), j.get('bcc', ''), j.get('body_text', ''), j['reporter'], j['draft'],
                  a.footer, None, j.get('extra_cc', ''))
    print('核對通過，可以寄' if not probs else '核對不過，不要寄：\n- ' + '\n- '.join(probs))
    return 0 if not probs else 1


if __name__ == '__main__':
    sys.exit(main())
