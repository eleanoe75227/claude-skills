#!/usr/bin/env python3
"""在 Google 試算表建「報修問題單」分頁＋「儀表板」分頁（全公式，不用再跑腳本）。

用法：
  python build_issue_tab.py issue_tab.json              # 建問題單＋儀表板（問題單分頁已存在就停，不覆寫）
  python build_issue_tab.py issue_tab.json dash         # 只重建儀表板（整頁重寫，只動儀表板分頁）
  python build_issue_tab.py issue_tab.json dropdowns    # 只重設問題單的下拉清單（改了模組、處理人、來源後用）
  python build_issue_tab.py issue_tab.json --print      # 不連線，只印出會寫的表頭、公式、下拉、儀表板（先看再建）

Google 憑證（擇一，參數優先）：
  --cred <檔案>                     OAuth 已授權使用者 JSON（authorized_user）或服務帳號 JSON（service_account）
  環境變數 GOOGLE_CREDENTIALS_FILE   同上
需要：pip install gspread google-auth

問題單欄位（A～T 固定，U 起是設定檔 extra_columns 加的欄）：
  A 日期｜B 單位｜C 報修人｜D 功能模組（下拉）｜E 問題內容｜F 處理進度｜G 處理結果（下拉）｜H 操作步驟｜I 信件ID｜J 進度信件ID
  K 主旨｜L 回信草稿｜M 是否回信（下拉）｜N 完成時間｜O 卡住的點｜P 處理人（下拉）｜Q 認領時間｜R 可否處理（公式）｜S 來源（下拉）｜T 聯絡方式
R 欄公式依 A、B、C、D、E、G、M、P、Q 欄算出「可認領／○○處理中，勿動／○○認領逾時／等對方回覆／已回覆，後續處理中／不用處理」，
所以 A～T 的位置不要調動；欄名可以用 rename 改顯示文字（撈信腳本照欄名開頭找欄，改名時保留開頭字，例：「單位」→「單位／廠商」）。
"""
import json, os, sys

try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

BASE = ['日期', '單位', '報修人', '功能模組', '問題內容', '處理進度', '處理結果', '操作步驟（查證結果）', '信件ID', '進度信件ID', '主旨',
        '回信草稿', '是否回信', '完成時間', '卡住的點／要釐清的問題', '處理人', '認領時間', None, '來源', '聯絡方式']   # None＝R 欄公式
BASE_WIDTH = [130, 170, 90, 170, 420, 260, 110, 420, 80, 119, 260, 420, 100, 130, 360, 90, 130, 210, 100, 170]
DEFAULTS = {
    'tab': '報修問題單',
    'dash_tab': '報修問題單儀表板',
    'rows': 1000,
    'modules': ['其他'],
    'results': ['1待排查', '2處理中', '3待測試', '4待客戶確認', '5待更版', '6已結案'],
    'waiting_result': None,          # 「回過信、等對方」的處理結果；沒給用 results 第 4 個
    'waiting_label': '等對方回覆',    # R 欄與儀表板顯示的字
    'waiting_note': '球在對方',
    'replied': ['已回信', '電話已答覆', '不需回', '待回電'],
    'not_replied': ['待回電', '未回信'],   # 是否回信欄填了這些也算「還沒回」
    'people': [],
    'sources': ['信件', '電話', '駐點', '其他'],
    'timeout_hours': 4,
    'hidden': ['H', 'I', 'J', 'K', 'L'],
    'rename': {},
    'extra_columns': [],
    'notes': {},
    'dash_title': None,
    'module_contains': False,        # 一列可填多個模組（用「、」分隔）時設 true，儀表板改用「包含」計數
}
DEFAULT_NOTES = {
    'A': '收到報修的時間。只打日期會自動補現在時間（裝了 Apps Script 才有）。',
    'D': '下拉選模組；一件跨多個模組選最主要的，其餘寫在問題內容。',
    'E': '一列一件事：誰、哪個角色、在哪個畫面、做了什麼、出現什麼訊息；有案件編號一併寫。不寫密碼、身分證字號。',
    'F': '處理經過，只往後追加（M/D 處理人：…），不覆寫別人寫的。',
    'G': '我方發信給報修人＝最後一個（已結案），同時填是否回信、完成時間；對方之後再來信另開一列。',
    'M': '回覆過對方就選；空白＝還沒有人回過。待回電算還沒回。',
    'N': '我方發信給報修人的時間＝這件結束。',
    'O': '開頭寫【等客戶】或【卡我方／等 SA】【等工程師】。',
    'P': '人工開始處理前，在下拉選自己的名字；AI 由腳本自動填。清單外的名字可直接打。',
    'Q': 'AI 認領時自動填（yyyy/mm/dd hh:mm）；人工選名字可留空。超過逾時小時數沒回覆會顯示「認領逾時」。',
    'R': '公式自動判斷，請勿手改。人和 AI 動手前都只看這欄：綠＝可認領、紅＝別人處理中、黃＝認領逾時先問、白＝等對方回覆／已回覆後續處理中、灰＝已結案。',
    'S': '這件報修從哪來。',
    'T': '電話、駐點報修填對方分機或公務信箱，方便回覆。不放手機。',
}
BLUE = {'red': 0.15686275, 'green': 0.49803922, 'blue': 0.7176471}
LIGHT = {'red': 0.84705883, 'green': 0.92941177, 'blue': 1}
WHITE = {'red': 1, 'green': 1, 'blue': 1}


def col(i):
    s = ''
    i += 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


def idx(letter):
    n = 0
    for ch in letter.upper():
        n = n * 26 + ord(ch) - 64
    return n - 1


class Cfg:
    def __init__(self, d):
        unknown = set(d) - set(DEFAULTS) - {'spreadsheet_id', '_comment'}
        if unknown: sys.exit(f'設定檔有不認得的欄位：{sorted(unknown)}')
        c = dict(DEFAULTS); c.update(d)
        self.__dict__.update(c)
        self.spreadsheet_id = d.get('spreadsheet_id', '')
        if not self.waiting_result: self.waiting_result = self.results[3] if len(self.results) > 3 else self.results[-1]
        self.closed = self.results[-1]
        self.dash_title = self.dash_title or f'{self.tab} 儀表板'
        head = list(BASE)
        for k, v in self.rename.items(): head[idx(k)] = v
        self.head = head + [x['name'] for x in self.extra_columns]
        self.cols = len(self.head)
        self.width = BASE_WIDTH + [x.get('width', 110) for x in self.extra_columns]
        notes = dict(DEFAULT_NOTES)
        notes.update(self.notes)
        for i, x in enumerate(self.extra_columns):
            if x.get('note'): notes.setdefault(col(20 + i), x['note'])
        self.note = notes

    def r_formula(self):
        bad = '<>"",' + ','.join(f'm<>"{x}"' for x in self.not_replied)
        return ('={"可否處理";LET(逾時小時,' + str(self.timeout_hours) + ',MAP(A3:A,B3:B,C3:C,D3:D,E3:E,G3:G,M3:M,P3:P,Q3:Q,LAMBDA(a,b,c,d,e,g,m,p,q,'
                'LET(已答,AND(m' + bad + '),認領,IFERROR(IF(ISNUMBER(q),q,DATEVALUE(q)+TIMEVALUE(q)),NOW()),'
                'IF(AND(a="",b="",c="",d="",e=""),"",IF(g="' + self.closed + '","不用處理",IF(AND(已答,g="' + self.waiting_result + '"),"' + self.waiting_label + '",'
                'IF(已答,"已回覆，後續處理中",IF(AND(p<>"",NOT(已答),q<>"",NOW()-認領>逾時小時/24),p&"認領逾時，接手前先問",'
                'IF(AND(p<>"",NOT(已答)),p&"處理中，勿動","可認領"))))))))))}')

    def dropdowns(self):
        """(欄位索引, 選項) 清單。"""
        return [(3, self.modules), (6, self.results), (12, self.replied), (15, self.people), (18, self.sources)]


def open_book(cfg, cred):
    import gspread
    cred = cred or os.environ.get('GOOGLE_CREDENTIALS_FILE')
    if not cred or not os.path.exists(cred): sys.exit('找不到 Google 憑證：用 --cred <檔案> 或環境變數 GOOGLE_CREDENTIALS_FILE 指定')
    with open(cred, encoding='utf-8') as f: kind = json.load(f).get('type')
    if kind == 'service_account':
        gc = gspread.service_account(filename=cred)
    else:
        from google.oauth2.credentials import Credentials
        gc = gspread.authorize(Credentials.from_authorized_user_file(cred))
    return gc.open_by_key(cfg.spreadsheet_id)


def dv(cfg, sid, ci, values):
    return {'setDataValidation': {'range': {'sheetId': sid, 'startRowIndex': 2, 'endRowIndex': cfg.rows, 'startColumnIndex': ci, 'endColumnIndex': ci + 1},
            'rule': {'condition': {'type': 'ONE_OF_LIST', 'values': [{'userEnteredValue': v} for v in values]}, 'showCustomUi': True, 'strict': False}}}


def cf(cfg, sid, typ, text, bg, fg=None):
    fmt = {'backgroundColor': bg}
    if fg: fmt['textFormat'] = {'foregroundColor': fg}
    return {'addConditionalFormatRule': {'index': 0, 'rule': {'ranges': [{'sheetId': sid, 'startRowIndex': 2, 'endRowIndex': cfg.rows, 'startColumnIndex': 17, 'endColumnIndex': 18}],
            'booleanRule': {'condition': {'type': typ, 'values': [{'userEnteredValue': text}]}, 'format': fmt}}}}


def header_rows(cfg):
    row1 = [cfg.note.get(col(i), '') for i in range(cfg.cols)]
    row2 = [h if h else cfg.r_formula() for h in cfg.head]
    return [row1, row2]


def build_tab(cfg, sh):
    titles = [s.title for s in sh.worksheets()]
    if cfg.tab in titles: sys.exit(f'分頁「{cfg.tab}」已存在，不覆寫（只重建儀表板請加 dash）')
    w = sh.add_worksheet(cfg.tab, rows=cfg.rows, cols=cfg.cols, index=len(titles))   # 放最後，不動別人排好的分頁順序
    sid = w.id
    w.update(range_name='A1', values=header_rows(cfg), value_input_option='USER_ENTERED')
    hidden = {idx(x) for x in cfg.hidden}
    rq = [{'updateSheetProperties': {'properties': {'sheetId': sid, 'gridProperties': {'frozenRowCount': 2}}, 'fields': 'gridProperties.frozenRowCount'}}]
    for i, px in enumerate(cfg.width):
        rq.append({'updateDimensionProperties': {'range': {'sheetId': sid, 'dimension': 'COLUMNS', 'startIndex': i, 'endIndex': i + 1},
                   'properties': {'pixelSize': px, 'hiddenByUser': i in hidden}, 'fields': 'pixelSize,hiddenByUser'}})
    def rng(r0, r1, c0, c1): return {'sheetId': sid, 'startRowIndex': r0, 'endRowIndex': r1, 'startColumnIndex': c0, 'endColumnIndex': c1}
    # 第 1 列說明：小字灰、換行
    rq.append({'repeatCell': {'range': rng(0, 1, 0, cfg.cols), 'cell': {'userEnteredFormat': {'wrapStrategy': 'WRAP', 'verticalAlignment': 'TOP',
               'textFormat': {'fontSize': 9, 'foregroundColor': {'red': .35, 'green': .35, 'blue': .35}}}}, 'fields': 'userEnteredFormat(wrapStrategy,verticalAlignment,textFormat)'}})
    # 第 2 列表頭：A～K 深藍白字（人看的＋撈信寫的）、L 起淺藍（處理用）
    rq.append({'repeatCell': {'range': rng(1, 2, 0, 11), 'cell': {'userEnteredFormat': {'backgroundColor': BLUE, 'textFormat': {'bold': True, 'foregroundColor': WHITE}}},
               'fields': 'userEnteredFormat(backgroundColor,textFormat)'}})
    rq.append({'repeatCell': {'range': rng(1, 2, 11, cfg.cols), 'cell': {'userEnteredFormat': {'backgroundColor': LIGHT, 'textFormat': {'bold': True}}},
               'fields': 'userEnteredFormat(backgroundColor,textFormat)'}})
    # 資料列：靠上、換行；A／N／Q 日期時間同一格式
    rq.append({'repeatCell': {'range': rng(2, cfg.rows, 0, cfg.cols), 'cell': {'userEnteredFormat': {'wrapStrategy': 'WRAP', 'verticalAlignment': 'TOP'}},
               'fields': 'userEnteredFormat(wrapStrategy,verticalAlignment)'}})
    for ci in (0, 13, 16):
        rq.append({'repeatCell': {'range': rng(2, cfg.rows, ci, ci + 1), 'cell': {'userEnteredFormat': {'numberFormat': {'type': 'DATE_TIME', 'pattern': 'yyyy/mm/dd hh:mm'}}},
                   'fields': 'userEnteredFormat.numberFormat'}})
    rq += [dv(cfg, sid, ci, vals) for ci, vals in cfg.dropdowns() if vals]
    rq += [cf(cfg, sid, 'TEXT_EQ', '可認領', {'red': 0.7176471, 'green': 0.8784314, 'blue': 0.8}),
           cf(cfg, sid, 'TEXT_CONTAINS', '處理中，勿動', {'red': 0.95686275, 'green': 0.7764706, 'blue': 0.7764706}, {'red': 0.6}),
           cf(cfg, sid, 'TEXT_CONTAINS', '認領逾時', {'red': 1, 'green': 0.9490196, 'blue': 0.6}),
           cf(cfg, sid, 'TEXT_EQ', cfg.waiting_label, WHITE),
           cf(cfg, sid, 'TEXT_EQ', '不用處理', {'red': 0.84705883, 'green': 0.84705883, 'blue': 0.84705883}, {'red': .4, 'green': .4, 'blue': .4})]
    sh.batch_update({'requests': rq})
    return w


def reset_dropdowns(cfg, sh):
    w = sh.worksheet(cfg.tab)
    sh.batch_update({'requests': [dv(cfg, w.id, ci, vals) for ci, vals in cfg.dropdowns() if vals]})
    return w


def dash_rows(cfg):
    """回傳 (rows, heads, big, pct, listrow)。"""
    S = f"'{cfg.tab}'!"
    def c(x): return f'{S}{x}3:{x}'
    OPEN = f'{c("A")},"<>",{c("G")},"<>{cfg.closed}"'
    DAY = f'IFERROR(DATEVALUE(LEFT(TO_TEXT({c("A")}),10)),0)'
    DONE = f'IFERROR(DATEVALUE(LEFT(TO_TEXT({c("N")}),10)),0)'
    rows, heads = [], []
    def head(*v): heads.append(len(rows) + 1); rows.append(list(v))
    def line(*v): rows.append(list(v))
    rows.append([cfg.dash_title]); rows.append([f'數字由公式即時計算，來源＝「{cfg.tab}」分頁；這頁不要手改。'])
    line()
    head('總覽', '筆數'); big = len(rows) + 1
    line('全部問題單', f'=COUNTA({c("A")})')
    line('已結案', f'=COUNTIF({c("G")},"{cfg.closed}")')
    line('未結案', f'=COUNTIFS({OPEN})')
    line('結案率', f'=IFERROR(B{len(rows)-1}/B{len(rows)-2},0)'); pct = len(rows)
    line()
    head('依處理結果', '筆數')
    for r in cfg.results: line(r, f'=COUNTIF({c("G")},"{r}")')
    line('（未填處理結果）', f'=COUNTIFS({c("A")},"<>",{c("G")},"")')
    line()
    head('未結案：現在球在誰', '筆數', '說明')
    line('可認領（沒人接）', f'=COUNTIFS({OPEN},{c("R")},"可認領")', '還沒有人處理')
    line('我方處理中', f'=COUNTIFS({OPEN},{c("R")},"*處理中，勿動")', '有人認領、正在處理')
    line('認領逾時', f'=COUNTIFS({OPEN},{c("R")},"*認領逾時*")', '認領後太久沒動，要追')
    line(cfg.waiting_label, f'=COUNTIFS({OPEN},{c("R")},"{cfg.waiting_label}")', cfg.waiting_note)
    line('已回覆，後續處理中', f'=COUNTIFS({OPEN},{c("R")},"已回覆*")', '回覆過但還有後續（修正、更版、測試）')
    line()
    head('未結案：依處理人', '筆數')
    for p in cfg.people: line(p, f'=COUNTIFS({OPEN},{c("P")},"{p}")')
    line('（未指定）', f'=COUNTIFS({OPEN},{c("P")},"")')
    line()
    head('依來源', '全部', '未結案')
    for s in cfg.sources: line(s, f'=COUNTIF({c("S")},"{s}")', f'=COUNTIFS({OPEN},{c("S")},"{s}")')
    line()
    head('進出量', '新進', '結案')
    line('今天', f'=ARRAYFORMULA(SUMPRODUCT(--({DAY}=TODAY())))', f'=ARRAYFORMULA(SUMPRODUCT(--({DONE}=TODAY())))')
    line('近 7 天', f'=ARRAYFORMULA(SUMPRODUCT(--({DAY}>=TODAY()-6)))', f'=ARRAYFORMULA(SUMPRODUCT(--({DONE}>=TODAY()-6)))')
    line('結案＝完成時間（N 欄）有填日期的列')
    line()
    head('依功能模組', '全部', '未結案')
    w = '*' if cfg.module_contains else ''
    for m in cfg.modules: line(m, f'=COUNTIF({c("D")},"{w}{m}{w}")', f'=COUNTIFS({OPEN},{c("D")},"{w}{m}{w}")')
    if cfg.module_contains: line('一列跨多個模組時，每個模組各算一次，所以加總會大於全部筆數。')
    line()
    extra = [(col(20 + i), x.get('short', x['name'])) for i, x in enumerate(cfg.extra_columns) if x.get('in_dash')]
    names = ['列號', '日期', cfg.head[1], '功能模組', '處理結果', '處理人', '可否處理'] + [n for _, n in extra]
    head('未結案清單', *([''] * (len(names) - 1)))
    rows.append(names); heads.append(len(rows))
    listrow = len(rows) + 1
    fields = ','.join([f'ROW({c("A")})'] + [c(x) for x in ('A', 'B', 'D', 'G', 'P', 'R')] + [c(x) for x, _ in extra])
    line(f'=IFERROR(SORT(FILTER({{{fields}}},{c("A")}<>"",{c("G")}<>"{cfg.closed}"),5,TRUE,1,TRUE),"目前沒有未結案的問題單")')
    return rows, heads, big, pct, listrow


def build_dash(cfg, sh):
    rows, heads, big, pct, listrow = dash_rows(cfg)
    ncol = len(rows[-2])
    last = col(max(ncol, 8) - 1)
    titles = [s.title for s in sh.worksheets()]
    if cfg.dash_tab in titles: w = sh.worksheet(cfg.dash_tab); w.clear()
    else: w = sh.add_worksheet(cfg.dash_tab, rows=300, cols=max(ncol, 8), index=(titles.index(cfg.tab) + 1 if cfg.tab in titles else len(titles)))
    w.update(range_name='A1', values=rows, value_input_option='USER_ENTERED')
    gray = {'red': 0.93, 'green': 0.93, 'blue': 0.93}
    fm = [{'range': 'A1', 'format': {'textFormat': {'bold': True, 'fontSize': 14}}},
          {'range': 'A2', 'format': {'textFormat': {'foregroundColor': {'red': .45, 'green': .45, 'blue': .45}}}},
          {'range': f'B{pct}', 'format': {'numberFormat': {'type': 'PERCENT', 'pattern': '0%'}}},
          {'range': f'A{big}:B{big+2}', 'format': {'textFormat': {'bold': True, 'fontSize': 12}}},
          {'range': f'B{listrow}:B300', 'format': {'numberFormat': {'type': 'DATE_TIME', 'pattern': 'mm/dd hh:mm'}}}]
    fm += [{'range': f'A{h}:{last}{h}', 'format': {'textFormat': {'bold': True}, 'backgroundColor': gray}} for h in heads]
    w.batch_format(fm)
    sid = w.id
    widths = ([220, 110, 260, 220, 110, 80, 200] + [90] * ncol)[:max(ncol, 7)]
    sh.batch_update({'requests': [{'updateDimensionProperties': {'range': {'sheetId': sid, 'dimension': 'COLUMNS', 'startIndex': i, 'endIndex': i + 1},
                     'properties': {'pixelSize': px}, 'fields': 'pixelSize'}} for i, px in enumerate(widths)]
                     + [{'updateSheetProperties': {'properties': {'sheetId': sid, 'gridProperties': {'frozenRowCount': 2}}, 'fields': 'gridProperties.frozenRowCount'}}]})
    return w, listrow


def preview(cfg):
    r1, r2 = header_rows(cfg)
    print('表頭（第 2 列）：', ' | '.join(h if h else '〔R 欄公式〕' for h in cfg.head))
    print('R 欄公式：', cfg.r_formula())
    for ci, vals in cfg.dropdowns(): print(f'下拉 {col(ci)}：', '、'.join(vals) or '（不設）')
    print('隱藏欄：', '、'.join(cfg.hidden))
    rows = dash_rows(cfg)[0]
    print(f'儀表板 {len(rows)} 列：')
    for r in rows: print('  ' + ' | '.join(str(x) for x in r))


def main(argv):
    args = [a for a in argv if not a.startswith('--')]
    cred = argv[argv.index('--cred') + 1] if '--cred' in argv else None
    if cred in args: args.remove(cred)
    if not args: sys.exit(__doc__)
    with open(args[0], encoding='utf-8') as f: cfg = Cfg(json.load(f))
    mode = args[1] if len(args) > 1 else 'all'
    if mode not in ('all', 'dash', 'dropdowns'): sys.exit('第二個參數只能是 dash 或 dropdowns')
    if '--print' in argv: preview(cfg); return
    if not cfg.spreadsheet_id: sys.exit('設定檔沒有 spreadsheet_id')
    sh = open_book(cfg, cred)
    url = f'https://docs.google.com/spreadsheets/d/{cfg.spreadsheet_id}/edit#gid='
    if mode == 'dropdowns':
        w = reset_dropdowns(cfg, sh); print('已重設下拉', url + str(w.id)); return
    if mode == 'all':
        w = build_tab(cfg, sh); print('問題單', url + str(w.id))
    d, _ = build_dash(cfg, sh)
    print('儀表板', url + str(d.id))


if __name__ == '__main__':
    main(sys.argv[1:])
