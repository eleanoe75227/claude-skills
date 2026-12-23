"""
PM 週會議程產生腳本

新舊制依 thu_date 的民國年自動判斷：
- 116 年起（新制）：只有週四開會、專案分紅黃綠燈。config 不給 tue_date／duty_tue／tue_order_override。
- 115 年（舊制）：週二＋週四，重點專案＝上半場。

用法：
    python generate_agenda.py <config.json>

config.json 由 Claude 在互動確認完 SKILL.md 的 Step1~3 之後產生，
本腳本只做機械式的檔案操作，不做語意判斷（比對哪個PM對應哪個重點專案、
排除名單是否異動等仍由 Claude 在動腳本前先跟使用者確認完畢）。

新制 config.json（116 年起）：
{
  "lights_xlsx": "fetch_lights.py 抓下來的燈號表",   // 專案清單、成員、燈號都從這張來；有給就不用 source_xlsx
  "output_xlsx": "輸出",
  "rota_xlsx": "輪值表檔案（另一份試算表下載的xlsx）",  // 選用；給了就自動查主席/值日生/主管與會，
                                       // chair/duty_thu/boss_chairs_thu 有給的以config為準（代班用）
  "thu_date": "2027-01-07",
  "lights": {"機關乙_入口網": "黃"},  // 選用，個別覆寫：專案文字或關鍵字 → 紅／黃／綠，每個關鍵字只能對到
                                       // 一個專案。沒給 lights_xlsx 時，改以總表為專案清單、燈號全看這份
  "item_text": {"關鍵字": "議程上要顯示的專案文字"},  // 選用，例：燈號表專案名稱裡夾了內部備註
  "pm_names": {"王小明/Alex": "PM_A"},  // 選用：燈號表的PM寫法 → 議程要顯示的名字；沒寫的取「/」後面的英文名
  "upper_order": null,                 // 紅燈PM的順序；null=清單順序
  "source_xlsx": "議程來源", "listed_projects": [],  // 只有「沒有燈號、照舊制排」時才用
  "absentees": [{"name": "PM_F", "type": "leave"}]   // day 省略=thu
}

舊制 config.json 結構（115 年）：
{
  "source_xlsx": "來源檔案絕對路徑",
  "output_xlsx": "輸出檔案絕對路徑",
  "tue_date": "2026-09-01",           // 本週週二日期
  "thu_date": "2026-09-03",           // 本週週四日期
  "listed_projects": [                // Claude比對「重點專案」找出的總表原始列文字(含開頭編號)，
                                       // 用來清空重寫總表D欄「列管」標記
    "(2)機關戊_資料整合服務案：成員K、成員I、成員J、成員N、成員L"
  ],
  "upper_order": ["PM_A", "PM_B", "PM_C", "PM_D", "PM_E"],  // 週四上半場PM順序
  "tue_order_override": null,         // 若要調整週二PM順序，給完整名字陣列；否則null=沿用總表順序
  "lower_order_override": null,       // 同上，週四下半場
  "absentees": [                      // 本次會議缺席者，會被移到當天清單最後並加註記
    {"name": "PM_Q", "day": "thu", "type": "business_trip"},
    // type: business_trip | leave
    // 週二出差且要實際移去週四下半場報告時，加 "moved_to": "thu"：
    // 週二清單仍會列出他/她並加註記，週四下半場清單會額外把他/她的週二項目整組搬過去
    {"name": "PM_L", "day": "tue", "type": "business_trip", "moved_to": "thu"}
  ],
  "duty_rotation": null                // 若本次要重排未來值日生才給，否則null
  // duty_rotation範例：
  // {
  //   "weekday": "四",
  //   "start_date": "2026-09-17",
  //   "end_date": "2026-12-31",
  //   "cycle": ["PM_E", "PM_O", "PM_H", "PM_P", "PM_C"]
  // }
}
"""
import sys
import json
import re
import datetime as dt
from copy import copy

import openpyxl
from openpyxl.styles import Font, PatternFill, Border, Side

THIN = Side(style='thin')
BORDER_ALL = Border(top=THIN, bottom=THIN, left=THIN, right=THIN)
FILL_NAME = PatternFill(fill_type='solid', fgColor='FFFF9900')
NO_FILL = PatternFill(fill_type=None)

FONT_TITLE = Font(name='微軟正黑體', size=12, bold=True)
FONT_HEADER = Font(name='微軟正黑體', size=13, bold=True)
FONT_NAME = Font(name='微軟正黑體', size=11, bold=False)
FONT_PROJ = Font(name='微軟正黑體', size=11, bold=False)
FONT_LISTED = Font(name='微軟正黑體', size=12, bold=True, color='FFFF0000')

MIN_PER_ITEM = 10  # 上半場每個列管專案的報告分鐘數

ANNOTATIONS = {
    ('tue', 'business_trip'): '(本週出差，改週四報告)',
    ('thu', 'business_trip'): '(本週出差，改上傳簡報摘要)',
    ('tue', 'leave'): '(本週請假)',
    ('thu', 'leave'): '(本週請假)',
}


NEW_RULE_ROC_YEAR = 116   # 民國這一年起：只開週四、可用燈號
LIGHT_DEFAULT = '黃'      # 沒標燈號的專案當黃燈
LIGHTS_TAB = '專案列表'
# 燈號表的PM寫「本名/英文名」；議程取英文名，同名或例外的用 config 的 pm_names 指定
PM_NAMES = {}   # 由 config 的 pm_names 帶入


def strip_num(raw):
    return re.sub(r'^\(\d+\)', '', raw)


def parse_section(ws, start_row, end_row):
    """把總表(正常報告版)的一個區段(週二或週四)解析成 [(name, [item,...]), ...]"""
    result, cur_name, cur_items = [], None, []
    for r in range(start_row, end_row + 1):
        a = ws.cell(row=r, column=1).value
        if a is None:
            continue
        b = ws.cell(row=r, column=2).value
        c = ws.cell(row=r, column=3).value
        d = ws.cell(row=r, column=4).value
        if b is None and c is None and not str(a).startswith('('):
            if cur_name:
                result.append((cur_name, cur_items))
            cur_name, cur_items = a, []
        else:
            cur_items.append({'raw': a, 'type': b, 'goal': c, 'listed': (d == '列管'), 'row': r})
    if cur_name:
        result.append((cur_name, cur_items))
    return result


def find_section_bounds(ws):
    """自動找總表裡『週二報告(正常)』『週四報告(正常)』兩個區段的起訖列"""
    tue_start = thu_start = None
    for r in range(1, ws.max_row + 1):
        a = ws.cell(row=r, column=1).value
        if a == '週二報告(正常)':
            tue_start = r + 2  # 跳過標題列+欄頭列
        elif a == '週四報告(正常)':
            thu_start = r + 2
    tue_end = thu_start - 3 if thu_start else ws.max_row
    thu_end = ws.max_row
    return tue_start, tue_end, thu_start, thu_end


def apply_absentees(order, groups_dict, day, absentees):
    """把缺席者移到清單最後，並回傳 {name: 註記文字或None}"""
    notes = {}
    movers = []
    remain = []
    for name in order:
        hit = next((a for a in absentees if a['name'] == name and a['day'] == day), None)
        if hit:
            notes[name] = hit.get('note') or ANNOTATIONS[(day, hit['type'])]  # note可自訂註記文字
            movers.append(name)
        else:
            notes[name] = None
            remain.append(name)
    return remain + movers, notes


def find_rota_row(rota, target_date):
    for r in range(1, rota.max_row + 1):
        a = rota.cell(row=r, column=1).value
        if isinstance(a, dt.datetime) and a.date() == target_date:
            return r
    return None


def find_rota_tab(wb, roc_year):
    """依民國年找輪值表分頁：名稱含『NNN年』且含『輪值表』（不寫死引號）"""
    hits = [n for n in wb.sheetnames if f'{roc_year}年' in n and '輪值表' in n]
    if len(hits) > 1:
        raise RuntimeError(f"{roc_year}年的輪值表分頁不只一個：{hits}")
    return wb[hits[0]] if hits else None


def upper_host(value):
    """G欄／boss_chairs_thu → 上半場主持人；空白或False=沒有（整場同一位主席）。
    True或「主管與會」=主管；其他文字照實際值（去掉「與會」）"""
    if value is True:
        return '主管'
    text = str(value or '').strip()
    return re.sub(r'與會$', '', text) or None


def duty_name(value):
    """值日生「原名(代打名代)」取代打者"""
    text = str(value or '').strip()
    m = re.search(r'[(（](.+?)代?[)）]$', text)
    return m.group(1) if m else text


def lookup_thursday_only(cfg, rota, thu_date):
    """新制：主席/值日生/上半場主持人都在同一列。停開週(X)直接中止。"""
    row = {}
    if rota is not None:
        r = find_rota_row(rota, thu_date)
        if r is None:
            raise RuntimeError(f"輪值表「{rota.title}」找不到 {thu_date} 這一列")
        v = {k: rota.cell(row=r, column=c).value for k, c in
             (('note', 3), ('duty', 4), ('visual', 5), ('chair', 6), ('boss', 7))}
        print(f"[輪值表] {rota.title} 第{r}列：{v}")
        if any(str(v[k] or '').strip().upper() == 'X' for k in ('duty', 'chair')):
            raise RuntimeError(f"{thu_date} 輪值表標「X」＝該週停開（備註：{v['note'] or '無'}），不排議程，請告訴使用者")
        row = {'chair': v['chair'], 'duty_thu': duty_name(v['duty']), 'boss_chairs_thu': v['boss']}
    row.update({k: cfg[k] for k in ('chair', 'duty_thu', 'boss_chairs_thu') if cfg.get(k) is not None})
    lack = [k for k in ('chair', 'duty_thu') if not str(row.get(k) or '').strip()]
    if 'boss_chairs_thu' not in row:
        lack.append('boss_chairs_thu')
    if lack:
        raise RuntimeError(f"缺 {lack}：請給 rota_xlsx，或在config手動填")
    if any(str(row[k]).strip().upper() == 'X' for k in ('chair', 'duty_thu')):
        raise RuntimeError(f"{thu_date} 主席或值日生為「X」＝該週停開，不排議程，請告訴使用者")
    return str(row['chair']).strip(), row['duty_thu'], upper_host(row['boss_chairs_thu'])


def light_color(value, where):
    color = str(value).strip().replace('燈', '')
    if color not in ('紅', '黃', '綠'):
        raise RuntimeError(f"燈號只能是 紅／黃／綠：{where} → {value}")
    return color


def drop_note(text):
    """拿掉專案名稱結尾的內部備註（括號內是問句，例「（這個是否交給客服就好了）」）。回傳 (乾淨文字, 備註或None)"""
    m = re.search(r'\s*[（(]([^（）()]*(?:是否|[?？])[^（）()]*)[)）]\s*$', text)
    return (text[:m.start()], m.group(1)) if m else (text, None)


def parse_light_rows(rows):
    """燈號表「專案列表」A～D欄的資料列（不含標題）→ [(PM, [item,...]), ...]
    專案列：A欄有燈號，或編號開頭，或接在同一組中間；PM列：A欄空白、前一列是空列或標題列。"""
    groups, after_gap = [], True
    for row in rows:
        a, b, c, d = (str(v or '').strip() for v in (list(row) + [None] * 4)[:4])
        if not b:
            if a:
                raise RuntimeError(f"燈號表有燈號但沒有專案名稱：{a}")
            after_gap = True
            continue
        num = re.match(r'^[(（]?(\d+)[)）]\s*', b)   # 容許「6)」漏左括號、或整列沒編號
        if not a and not num and after_gap:
            name = PM_NAMES.get(b) or b.split('/')[-1].strip()
            if name in dict(groups):
                raise RuntimeError(f"燈號表有兩位PM都對成「{name}」，請在 pm_names 補「{b}」的議程寫法")
            groups.append((name, []))
        elif not groups:
            raise RuntimeError(f"燈號表第一筆專案前面沒有PM列：{b}")
        else:
            text, note = drop_note(b[num.end():] if num else b)
            it = {'raw': f"({num.group(1)}){text}" if num else text, 'type': c or None, 'goal': d or None,
                  'listed': False, 'row': None, 'note': note}
            if a:
                it['sheet_light'] = light_color(a, b)
            groups[-1][1].append(it)
        after_gap = False
    return groups


def parse_lights_sheet(path):
    """讀 fetch_lights.py 存下來的 xlsx。只讀A～D欄，不碰後面的金額欄"""
    ws = openpyxl.load_workbook(path, data_only=True)[LIGHTS_TAB]
    groups = parse_light_rows(ws.iter_rows(min_row=2, max_col=4, values_only=True))
    for name, its in groups:
        for it in its:
            if it['note']:
                print(f"[燈號] ⚠ 已拿掉專案名稱裡的內部備註：{name} {it['raw']}〔{it['note']}〕")
    return groups


def find_one(items, key, what):
    hits = [it for it in items if key in it['raw']]
    if len(hits) != 1:
        raise RuntimeError(f"{what} 關鍵字「{key}」對到 {len(hits)} 個專案，要剛好 1 個"
                           f"（可用含編號的完整文字）：{[it['raw'] for it in hits]}")
    return hits[0]


def assign_lights(items, lights):
    """決定每個項目的 it['light']：config 的 lights 優先，其次燈號表，都沒有當 LIGHT_DEFAULT。回傳沒標的項目"""
    for key, value in lights.items():
        color, it = light_color(value, key), find_one(items, key, 'lights')
        if it.get('light', color) != color:
            raise RuntimeError(f"同一專案被標成兩種燈號：{it['raw']}")
        it['light'] = color
    for it in items:
        if 'light' not in it and 'sheet_light' in it:
            it['light'] = it['sheet_light']
    unlit = [it for it in items if 'light' not in it]
    for it in unlit:
        it['light'] = LIGHT_DEFAULT
    return unlit


def clear_fill_border_font(cell):
    cell.value = None
    cell.font = Font()
    cell.fill = NO_FILL
    cell.border = Border()


def style_row(ws, r, is_name=False):
    for col in (1, 2, 3):
        c = ws.cell(row=r, column=col)
        c.border = BORDER_ALL
        if is_name:
            c.fill = FILL_NAME


def write_line(ws, r, text, bold=True):
    c = ws.cell(row=r, column=1, value=text)
    c.font = Font(name='Arial', size=11, bold=bold)
    return r + 1


def main(config_path):
    with open(config_path, encoding='utf-8') as f:
        cfg = json.load(f)

    PM_NAMES.update(cfg.get('pm_names') or {})
    lights_xlsx = cfg.get('lights_xlsx')
    if lights_xlsx:      # 燈號表就是專案清單，不需要議程來源檔
        wb = openpyxl.Workbook()
        wb.active.title = LIGHTS_TAB
        zb = None
    else:
        wb = openpyxl.load_workbook(cfg['source_xlsx'], data_only=False)
        zb = wb['專案總表(正常報告版)']

    thu_date = dt.date.fromisoformat(cfg['thu_date'])
    roc_year = thu_date.year - 1911
    only_thu = roc_year >= NEW_RULE_ROC_YEAR   # 新制：只有週四
    lights = cfg.get('lights') or {}
    light_mode = bool(lights or lights_xlsx)
    absentees = cfg.get('absentees') or []
    if only_thu:
        extra = [k for k in ('tue_date', 'duty_tue', 'tue_order_override') if cfg.get(k)]
        if extra or any(a.get('day', 'thu') != 'thu' for a in absentees):
            raise RuntimeError(f"{NEW_RULE_ROC_YEAR}年起沒有週二會議，config 不要給 {extra or 'absentees 的 day=tue'}"
                               "（順序用 lower_order_override，absentees 的 day 省略或填 thu）")
        for a in absentees:
            a['day'] = 'thu'
        if light_mode and cfg.get('upper_proxies'):
            raise RuntimeError("燈號制不支援 upper_proxies，代報請用 upper_label_notes")
        tue_date = None
    else:
        if not cfg.get('tue_date'):
            raise RuntimeError("115年（舊制）要給 tue_date；週二取消請另加 tue_cancelled: true")
        if light_mode:
            raise RuntimeError(f"燈號從 {NEW_RULE_ROC_YEAR} 年起才適用")
        tue_date = dt.date.fromisoformat(cfg['tue_date'])

    rota = find_rota_tab(wb, roc_year)
    if only_thu:
        rota_ref = rota
        if cfg.get('rota_xlsx'):
            rota_ref = find_rota_tab(openpyxl.load_workbook(cfg['rota_xlsx'], data_only=True), roc_year)
            if rota_ref is None:
                raise RuntimeError(f"rota_xlsx 裡沒有「{roc_year}年…輪值表」分頁")
        chair, duty_thu, host = lookup_thursday_only(cfg, rota_ref, thu_date)
    elif rota is None and not all(k in cfg for k in ('chair', 'duty_tue', 'duty_thu', 'boss_chairs_thu')):
        raise RuntimeError(
            f"來源檔沒有「{roc_year}年(會議輪值表)」分頁，無法自動查主席/值日生。"
            "請在config補上手動欄位：chair, duty_tue, duty_thu, boss_chairs_thu"
        )

    if '專案議程' in wb.sheetnames:
        agenda = wb['專案議程']
    else:
        agenda = wb.create_sheet('專案議程')
        agenda.column_dimensions['A'].width = 76.5
        agenda.column_dimensions['B'].width = 12.16
        agenda.column_dimensions['C'].width = 11.16

    zb_rows = zb.max_row if zb else 0
    # ---------- Stage A: 總表D欄「列管」標記重寫 ----------
    for r in range(1, zb_rows + 1):
        if zb.cell(row=r, column=4).value == '列管':
            zb.cell(row=r, column=4).value = None
            zb.cell(row=r, column=4).font = Font()
    listed_set = set() if light_mode else set(cfg['listed_projects'])   # 燈號制：紅燈案在解析後才標
    marked_rows = []
    for r in range(1, zb_rows + 1):
        a = zb.cell(row=r, column=1).value
        if a in listed_set:
            c = zb.cell(row=r, column=4, value='列管')
            c.font = Font(name='微軟正黑體', size=12, bold=True, color='FFFF0000')
            marked_rows.append(r)
    missing = listed_set - {zb.cell(row=r, column=1).value for r in marked_rows}
    if missing:
        raise RuntimeError(f"總表找不到以下列管項目原文，請檢查文字是否一致：{missing}")
    if light_mode:
        print(f"[燈號] 依{'燈號表' if lights_xlsx else ' config 的 lights '}排：紅＝上半場、黃＝下半場、綠＝不列")
    else:
        print(f"[StageA] 總表D欄已重寫，{len(marked_rows)}筆列管標記")
        if only_thu:
            print("[燈號] ⚠ 這週沒有燈號，照舊制排（重點專案＝上半場、其餘＝下半場）——回報時要明講")

    # ---------- 解析總表週二/週四區段 ----------
    if lights_xlsx:
        tue, thu = [], parse_lights_sheet(lights_xlsx)
    else:
        tue_start, tue_end, thu_start, thu_end = find_section_bounds(zb)
        if thu_start is None:
            raise RuntimeError("專案總表找不到「週四報告(正常)」標題列，版面可能改了，請先看總表")
        tue = parse_section(zb, tue_start, tue_end) if tue_start or not only_thu else []   # 新制總表可能不再有週二段
        thu = parse_section(zb, thu_start, thu_end)
    if light_mode:
        # 清單上沒有的人（lower_extra）先併進來，才能一起標燈號
        for ex in cfg.get('lower_extra') or []:
            dst = dict(tue + thu).get(ex['name'])
            if dst is None:
                dst = []
                thu.append((ex['name'], dst))
            for t in ex['items']:
                dst.append({'raw': f"({len(dst) + 1}){t}", 'type': None, 'goal': None, 'listed': False, 'row': None})
        gone = set(cfg.get('exclude_pms') or [])
        every = [it for _, its in tue + thu for it in its]
        unlit = assign_lights(every, lights)
        for it, text in [(find_one(every, k, 'item_text'), t) for k, t in (cfg.get('item_text') or {}).items()]:
            it['raw'] = text
        for name, its in tue + thu:
            for it in its:
                it['listed'] = it['light'] == '紅'
                if it['listed'] and it['row']:
                    zb.cell(row=it['row'], column=4, value='列管').font = FONT_LISTED
                if name not in gone and any(it is u for u in unlit):
                    print(f"[燈號] ⚠ 未標燈號，先當{LIGHT_DEFAULT}燈：{name} {it['raw']}")
    # 已離職/不再報告的PM（config `exclude_pms`），總表還沒刪時先在這裡排除
    # 專案改掛別人（config `reassign`，例：離職者專案分給他人）
    # 格式 [{"from": "PM_H", "to": "PM_K", "keyword": "機關庚"}]；項目接在to名下最後、重新編號
    for rs in cfg.get('reassign') or []:
        src_list = tue if any(n == rs['from'] for n, _ in tue) else thu
        src = dict(src_list)[rs['from']]
        hits = [it for it in src if rs['keyword'] in it['raw']]
        if len(hits) != 1:
            raise RuntimeError(f"reassign找不到唯一項目：{rs}")
        it = hits[0]
        src.remove(it)
        dst = dict(tue).get(rs['to']) if any(n == rs['to'] for n, _ in tue) else dict(thu).get(rs['to'])
        if dst is None:
            raise RuntimeError(f"reassign找不到接手PM：{rs['to']}")
        it['raw'] = f"({len(dst) + 1}){strip_num(it['raw'])}"
        dst.append(it)
    excluded = set(cfg.get('exclude_pms') or [])
    tue = [(n, its) for n, its in tue if n not in excluded]
    thu = [(n, its) for n, its in thu if n not in excluded]
    tue_dict, thu_dict = dict(tue), dict(thu)

    # 代理報告：列管項目掛在owner名下、但由別人(如PM_J)上台報告，config格式 {"PM_J": {"owner": "PM_I", "keyword": "機關己"}}
    # 同一代理人可代報多案：值也可給list，例 {"PM_J": [{"owner": "PM_N", "keyword": "機關壬"}, {"owner": "PM_O", "keyword": "機關己"}]}
    proxies = {k: (v if isinstance(v, list) else [v]) for k, v in (cfg.get('upper_proxies') or {}).items()}

    def find_listed_items(name):
        """一位PM這次可能有多個列管項目，全部收集回傳（不只第一個）"""
        if name in proxies:
            return [it for p in proxies[name]
                    for it in thu_dict.get(p['owner'], []) + tue_dict.get(p['owner'], [])
                    if it['listed'] and p['keyword'] in it['raw']]
        proxied_kw = [p['keyword'] for ps in proxies.values() for p in ps if p['owner'] == name]
        return [it for it in thu_dict.get(name, []) + tue_dict.get(name, [])
                if it['listed'] and not any(k in it['raw'] for k in proxied_kw)]

    upper_cfg = cfg.get('upper_order') if light_mode else cfg['upper_order']
    if light_mode:
        red_pms = [n for n, its in tue + thu if any(it['listed'] for it in its)]
        upper_cfg = upper_cfg or red_pms
        if sorted(upper_cfg) != sorted(red_pms):
            raise RuntimeError(f"upper_order 要剛好是有紅燈案的人。upper_order={upper_cfg}；紅燈={red_pms}")
        no_show = [n for n, its in tue + thu if its and all(it['light'] == '綠' for it in its)]
        print(f"[燈號] 紅燈PM：{red_pms or '無'}；全綠不列入：{no_show or '無'}")
    upper_items = []
    for name in upper_cfg:
        its = find_listed_items(name)
        if not its:
            raise RuntimeError(f"找不到 {name} 的列管項目，檢查upper_order或listed_projects設定")
        upper_items.append((name, its))
    listed_raw_texts = {it['raw'] for _, its in upper_items for it in its}
    upper_names = {name for name, _ in upper_items}

    # 有列管專案的人整個被拉到週四上半場：週二不再列出他/她（不論原本是否週二PM），
    # 週四下半場也不再重複列出他/她的其他非列管專案（上半場報過就不用再報）。
    # 燈號制不同：下半場列所有黃燈案，上半場報過紅燈案的人也要列。
    lower_groups = []
    if light_mode:
        for name, items in tue + thu:     # 用總表時順序同 tue_cancelled：原週二PM在前
            yellow = [it for it in items if it['light'] == '黃']
            if yellow:
                lower_groups.append((name, yellow))
    for name, items in ([] if light_mode else thu):
        if name in upper_names:
            continue
        remain = [it for it in items if it['raw'] not in listed_raw_texts]
        if remain:
            lower_groups.append((name, remain))

    # ---------- 缺席者處理（排序＋註記）----------
    tue_order = cfg.get('tue_order_override') or [n for n, _ in tue if n not in upper_names]
    tue_order, tue_notes = apply_absentees(tue_order, tue_dict, 'tue', absentees)

    # 週二出差且標記 moved_to=thu 的人，把他/她週二的完整項目整組搬進週四下半場清單
    lower_existing_names = {n for n, _ in lower_groups}
    for a in absentees:
        if a.get('day') == 'tue' and a.get('moved_to') == 'thu':
            name = a['name']
            if name in tue_dict and name not in lower_existing_names:
                lower_groups.append((name, tue_dict[name]))
                lower_existing_names.add(name)

    # 週二會議取消（config `tue_cancelled: true`）：週二PM全部併進週四下半場、排在週四PM前面，不產週二分頁
    # 116年起沒有週二，等同每週都取消
    tue_cancelled = only_thu or bool(cfg.get('tue_cancelled'))
    if tue_cancelled and not light_mode:
        moved = [(n, tue_dict[n]) for n in tue_order if n not in lower_existing_names]
        lower_groups = moved + lower_groups
        lower_existing_names.update(n for n, _ in moved)
        tue_order, tue_notes = [], {}

    # 總表沒有、但要列在下半場的人（config `lower_extra`），格式 [{"name": "PM_A", "items": ["機關辛_財產系統建置案：PM_J、成員A", ...]}]
    for ex in ([] if light_mode else cfg.get('lower_extra') or []):
        if ex['name'] not in lower_existing_names:
            lower_groups.append((ex['name'], [{'raw': f"({i}){t}", 'type': None, 'goal': None, 'listed': False}
                                              for i, t in enumerate(ex['items'], 1)]))
            lower_existing_names.add(ex['name'])

    lower_order_default = [n for n, _ in lower_groups]
    lower_order = cfg.get('lower_order_override') or lower_order_default
    dropped = [n for n in lower_order_default if n not in lower_order]
    if dropped:
        raise RuntimeError(f"lower_order_override 漏列下半場PM（整組會消失）：{dropped}；本週不報整個人請改用exclude_pms")
    unknown = [n for n in lower_order if n not in lower_order_default]
    if unknown:
        raise RuntimeError(f"lower_order_override 有下半場沒有項目的人：{unknown}")
    lower_order, thu_notes = apply_absentees(lower_order, dict(lower_groups), 'thu', absentees)
    lower_dict = dict(lower_groups)

    # 上半場缺席者同樣排到最後、加註記、不佔時段
    upper_order, upper_notes = apply_absentees([n for n, _ in upper_items], dict(upper_items), 'thu', absentees)
    upper_dict = dict(upper_items)
    # 上半場轉貼分頁的專案文字可用config覆寫（總表用語跟主管會議列管名稱常不同），格式 {"PM_B": ["機關乙_...：成員B、成員C", ...]}
    upper_text = cfg.get('upper_text_override') or {}
    # 上半場名字旁加註但照常佔時段（例：本人不在、由別人代報），格式 {"PM_N": "(由PM_J代為報告)"}
    upper_label = cfg.get('upper_label_notes') or {}
    # 下半場同樣可加註（燈號制下同一人可能上下半場都出現）
    lower_label = cfg.get('lower_label_notes') or {}

    def name_label(name, notes):
        note = notes.get(name)
        return f"{name}{note}" if note else name

    # ==================================================================
    # Stage B: 重寫「專案議程」分頁（含底色/框線）
    # ==================================================================
    for row in agenda.iter_rows(min_row=1, max_row=agenda.max_row, max_col=20):
        for cell in row:
            clear_fill_border_font(cell)

    r = 1
    if not only_thu:
        agenda.cell(row=r, column=1, value='週二報告').font = FONT_TITLE
        r += 1
        agenda.cell(row=r, column=1, value='報告人、專案').font = FONT_HEADER
        agenda.cell(row=r, column=2, value='專案類型').font = FONT_HEADER
        agenda.cell(row=r, column=3, value='專案目標').font = FONT_HEADER
        style_row(agenda, r)
        r += 1
        for name in tue_order:
            agenda.cell(row=r, column=1, value=name_label(name, tue_notes)).font = FONT_NAME
            style_row(agenda, r, is_name=True)
            r += 1
            for it in tue_dict[name]:
                agenda.cell(row=r, column=1, value=it['raw']).font = FONT_PROJ
                agenda.cell(row=r, column=2, value=it['type']).font = FONT_PROJ
                agenda.cell(row=r, column=3, value=it['goal']).font = FONT_PROJ
                style_row(agenda, r)
                if it['listed']:
                    agenda.cell(row=r, column=4, value='列管').font = FONT_LISTED
                r += 1
            style_row(agenda, r)
            r += 1

    r += 0 if only_thu else 1
    agenda.cell(row=r, column=1, value='週四報告(上半場主管)').font = FONT_TITLE
    r += 2
    for name, its in upper_items:
        agenda.cell(row=r, column=1, value=name + upper_label.get(name, '')).font = FONT_NAME
        style_row(agenda, r, is_name=True)
        r += 1
        for it in its:
            agenda.cell(row=r, column=1, value=strip_num(it['raw'])).font = FONT_PROJ
            agenda.cell(row=r, column=2, value=it['type']).font = FONT_PROJ
            agenda.cell(row=r, column=3, value=it['goal']).font = FONT_PROJ
            style_row(agenda, r)
            agenda.cell(row=r, column=4, value='列管').font = FONT_LISTED
            r += 1
        style_row(agenda, r)
        r += 1

    r += 1
    agenda.cell(row=r, column=1, value='週四報告(下半場正常)').font = FONT_TITLE
    r += 2
    for name in lower_order:
        agenda.cell(row=r, column=1, value=name_label(name, thu_notes)).font = FONT_NAME
        style_row(agenda, r, is_name=True)
        r += 1
        for idx, it in enumerate(lower_dict[name], 1):
            text = f"({idx}){strip_num(it['raw'])}"
            agenda.cell(row=r, column=1, value=text).font = FONT_PROJ
            agenda.cell(row=r, column=2, value=it['type']).font = FONT_PROJ
            agenda.cell(row=r, column=3, value=it['goal']).font = FONT_PROJ
            style_row(agenda, r)
            r += 1
        style_row(agenda, r)
        r += 1
    print(f"[StageB] 專案議程重寫完成，共 {r} 列")

    # ==================================================================
    # Stage C: 主席／值日生（優先自動查輪值表，沒有這個分頁才用config手動值）
    # ==================================================================
    if only_thu:
        print(f"[StageC] 主席={chair}　值日生={duty_thu}　上半場主持={host or chair}")
    elif rota is not None:
        r_tue, r_thu = find_rota_row(rota, tue_date), find_rota_row(rota, thu_date)
        if r_tue is None or r_thu is None:
            raise RuntimeError("輪值表找不到對應日期，檢查tue_date/thu_date是否已建列")
        chair = rota.cell(row=r_tue, column=6).value
        duty_tue = rota.cell(row=r_tue, column=4).value
        duty_thu = rota.cell(row=r_thu, column=4).value
        host = upper_host(rota.cell(row=r_thu, column=7).value)
        print(f"[StageC] (輪值表自動查得) 主席={chair}　值日生(週二)={duty_tue}　值日生(週四)={duty_thu}　上半場主持={host or chair}")
    else:
        chair = cfg['chair']
        duty_tue = cfg['duty_tue']
        duty_thu = cfg['duty_thu']
        host = upper_host(cfg['boss_chairs_thu'])
        print(f"[StageC] (config手動值，無輪值表分頁) 主席={chair}　值日生(週二)={duty_tue}　值日生(週四)={duty_thu}　上半場主持={host or chair}")

    # ==================================================================
    # Stage D: 建立週二／週四轉貼分頁（不含備註/連結，使用者自行補）
    # ==================================================================
    def roc_date(d):
        return f"{d.year - 1911}-{d.month:02d}-{d.day:02d}"

    def build_thu_sheet(title_name):
        ws = wb.create_sheet(title_name)
        r = 1
        c = ws.cell(row=r, column=1, value=f'【{roc_date(thu_date)}會議議程】')
        c.font = Font(name='Microsoft JhengHei', size=12, bold=False)
        r += 1
        present = [n for n in upper_order if not upper_notes.get(n)]
        # 新制可能整週沒有紅燈或沒有黃燈，該半場就省略（舊制一律兩段都寫）
        show_upper, show_lower = bool(present) or not only_thu, bool(lower_order) or not only_thu
        chair_line = f'主席：上半場-{host}、下半場-{chair}' if host else f'主席：{chair}'
        r = write_line(ws, r, chair_line)
        r = write_line(ws, r, f'值日生：{duty_thu}')
        absent_today = [n for n in upper_order if upper_notes.get(n)] + \
                       [n for n in lower_order if thu_notes.get(n)]
        if absent_today:
            r = write_line(ws, r, '請假：' + '、'.join(dict.fromkeys(absent_today)))
        r = write_line(ws, r, '-' * 60, bold=True)

        # 每個列管專案10分鐘（兩項的PM排20分鐘），缺席者不佔時段
        def n_items(name):
            return len(upper_text.get(name) or upper_dict[name])
        end_min = 13 * 60 + 30 + sum(n_items(n) for n in present) * MIN_PER_ITEM
        if show_upper:
            r = write_line(ws, r, f"13 : 30 - {end_min // 60:02d} : {end_min % 60:02d} 列管專案報告")
        else:
            print("[StageD] ⚠ 這週上半場沒有人報告，省略上半場時段")
        start2 = end_min + 10 if show_upper else end_min
        end2 = start2 + 60
        if not show_lower:
            print("[StageD] ⚠ 這週沒有黃燈案，省略下半場")
        else:
            r = write_line(ws, r, f"{start2 // 60:02d} : {start2 % 60:02d} - {end2 // 60:02d} : {end2 % 60:02d} PM會議")
        r += 1

        t = 13 * 60 + 30
        for name in upper_order:
            if upper_notes.get(name):
                r = write_line(ws, r, name_label(name, upper_notes))
            else:
                t_end = t + n_items(name) * MIN_PER_ITEM
                r = write_line(ws, r, f"{name}{upper_label.get(name, '')} {t // 60}:{t % 60:02d}-{t_end // 60}:{t_end % 60:02d}")
                t = t_end
            texts = upper_text.get(name) or [strip_num(it['raw']) for it in upper_dict[name]]
            for idx, text in enumerate(texts, 1):
                r = write_line(ws, r, f"({idx}){text}", bold=False)
            r += 1
        if (upper_order and lower_order) or not only_thu:
            r = write_line(ws, r, '中場休息')
            r += 1
        for name in lower_order:
            r = write_line(ws, r, name_label(name, thu_notes) + lower_label.get(name, ''))
            for idx, it in enumerate(lower_dict[name], 1):
                r = write_line(ws, r, f"({idx}){strip_num(it['raw'])}", bold=False)
            r += 1
        return ws, r

    def build_tue_sheet(title_name):
        ws = wb.create_sheet(title_name)
        r = 1
        c = ws.cell(row=r, column=1, value=f'【{roc_date(tue_date)}會議議程】')
        c.font = Font(name='Microsoft JhengHei', size=12, bold=False)
        r += 1
        r = write_line(ws, r, f'主席：{chair}')
        r = write_line(ws, r, f'值日生：{duty_tue}')
        absent_today = [name_label(n, tue_notes) for n in tue_order if tue_notes.get(n)]
        if absent_today:
            r = write_line(ws, r, '請假：' + '、'.join(a.split('(')[0] for a in absent_today))
        r = write_line(ws, r, '-' * 60, bold=True)
        r += 1
        for name in tue_order:
            r = write_line(ws, r, name_label(name, tue_notes))
            for idx, it in enumerate(tue_dict[name], 1):
                r = write_line(ws, r, f"({idx}){strip_num(it['raw'])}", bold=False)
            r += 1
        return ws, r

    thu_title = f"{thu_date.year - 1911:03d}{thu_date.month:02d}{thu_date.day:02d}"
    tue_title = f"{tue_date.year - 1911:03d}{tue_date.month:02d}{tue_date.day:02d}" if tue_date else None
    for t in (thu_title, tue_title):
        if t in wb.sheetnames:
            del wb[t]
    ws_thu, n1 = build_thu_sheet(thu_title)
    if only_thu:
        print(f"[StageD] {thu_title} 共{n1}列（只有週四；不含備註/連結區塊）")
    elif tue_cancelled:
        print(f"[StageD] {thu_title} 共{n1}列；週二取消，不產{tue_title}分頁（不含備註/連結區塊）")
    else:
        ws_tue, n2 = build_tue_sheet(tue_title)
        print(f"[StageD] {thu_title} 共{n1}列、{tue_title} 共{n2}列（皆不含備註/連結區塊）")

    # ==================================================================
    # Stage D2: 刪除超過一個月的歷史轉貼分頁，只保留最近期間的分頁
    # （分頁累積太多時新分頁不好找，每次跑完順手清）
    # ==================================================================
    PROTECTED_SHEETS = {
        '重點專案', '專案總表(正常報告版)', '專案議程',
        'PM筆電或其他設備使用登記',
    }
    date_pat = re.compile(r'^\D*(\d{7})')
    cutoff = thu_date - dt.timedelta(days=30)
    removed = []
    for name in list(wb.sheetnames):
        if name in PROTECTED_SHEETS or '輪值表' in name or name in (thu_title, tue_title):
            continue
        m = date_pat.match(name)
        if not m:
            continue
        digits = m.group(1)
        try:
            sheet_date = dt.date(int(digits[0:3]) + 1911, int(digits[3:5]), int(digits[5:7]))
        except ValueError:
            continue
        if sheet_date < cutoff:
            del wb[name]
            removed.append(name)
    if removed:
        print(f"[StageD2] 已刪除 {len(removed)} 個超過一個月({cutoff.isoformat()}前)的舊分頁")
    else:
        print("[StageD2] 沒有超過一個月的舊分頁需要刪除")

    # ---------- Stage D3: 分頁排序，最新一週緊接在固定分頁後面，最左邊最新、最右邊最舊 ----------
    def move_after(name, anchor_name):
        cur = wb.sheetnames.index(name)
        target = wb.sheetnames.index(anchor_name) + 1
        wb.move_sheet(name, offset=target - cur)

    if not tue_cancelled:
        move_after(tue_title, '專案議程')
    move_after(thu_title, '專案議程')
    print(f"[StageD3] 分頁順序已調整：{thu_title}{'' if tue_cancelled else '、' + tue_title} 移到最前面（最新日期在最左）")

    # ==================================================================
    # Stage E（選用）: 重排未來值日生輪值
    # ==================================================================
    dr = cfg.get('duty_rotation')
    if dr and rota is None:
        raise RuntimeError("要重排值日生輪值(duty_rotation)必須在來源檔附當年度的輪值表分頁，才有地方寫入更新結果")
    if dr:
        cycle = dr['cycle']
        start = dt.datetime.fromisoformat(dr['start_date'])
        end = dt.datetime.fromisoformat(dr['end_date'])
        target_rows = []
        for r_ in range(1, rota.max_row + 1):
            a = rota.cell(row=r_, column=1).value
            b = rota.cell(row=r_, column=2).value
            stopped = str(rota.cell(row=r_, column=4).value or '').strip().upper() == 'X'   # 停開週不排人
            if isinstance(a, dt.datetime) and start <= a <= end and b == dr['weekday'] and not stopped:
                target_rows.append(r_)
        assignments = {r_: cycle[i % len(cycle)] for i, r_ in enumerate(target_rows)}
        # 同週撞名檢查（跟前一列，通常是同週另一天）
        for r_ in target_rows:
            prev = rota.cell(row=r_ - 1, column=1).value
            if not isinstance(prev, dt.datetime) or (rota.cell(row=r_, column=1).value - prev).days >= 7:
                continue   # 前一列不是同週另一天（116年起每列差一週）
            other_name = rota.cell(row=r_ - 1, column=4).value
            if assignments[r_] == other_name:
                idx = target_rows.index(r_)
                if idx + 1 < len(target_rows):
                    nxt = target_rows[idx + 1]
                    assignments[r_], assignments[nxt] = assignments[nxt], assignments[r_]
                    print(f"  [撞名修正] {rota.cell(row=r_, column=1).value:%Y-%m-%d} 與 {other_name} 撞名，"
                          f"與 {rota.cell(row=nxt, column=1).value:%Y-%m-%d} 互換")
        style_ref = rota.cell(row=target_rows[0] - 1, column=4).font if target_rows else Font()
        for r_ in target_rows:
            cell = rota.cell(row=r_, column=4, value=assignments[r_])
            cell.font = copy(style_ref)
        print(f"[StageE] 輪值表 {dr['weekday']} 已更新 {len(target_rows)} 筆（{dr['start_date']}~{dr['end_date']}）")

    wb.save(cfg['output_xlsx'])
    print(f"\n✓ 已輸出：{cfg['output_xlsx']}")


if __name__ == '__main__':
    main(sys.argv[1])
