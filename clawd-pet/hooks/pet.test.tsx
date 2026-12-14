import type { On } from 'claude-code'
import { expect, mock, test } from 'claude-code/testing'
import type { Engine } from 'claude-code/testing'

import { LINES, ONSEN_LINES } from './lines'
import { DEMO, DEMO_MS, ONSEN_FROM_MS, linesFor, EXTRA_MS, THINK_EXTRA_FIRST_MS, THINK_EXTRA_GAP_MS, THINK_EXTRA_GAP_SPREAD_MS, talking, FRAME_MS, TYPE_MS, extraFor, isIdleLike, lineAt, startDemo, MIN_MS, SLEEP_MS, UNSTARTED, WALK_EVERY_MS, WALK_MS, frameOf, modeForTool, normalize, request, settle, startPet, typedLine, view } from './pet'
import type { Mode } from './pet'
import { DEFAULT_META, SCENE, fallbackToTab, caption, linesNow, textLine, WALK_PAUSE_FRAMES, WALK_STRIDE, walkFrame, walkGeom, walkLegs, fitSaySize, sayHash, availRows, canDrawImage, frameAt } from './register'

// clawd-pet 自己的 Pane（tab 模式；與 pm-dash 側邊欄底部是同一個繪製函式）
const PANE = {
  plugin: 'clawd-pet',
  component: 'Pane',
  requestId: 'clawd-pet',
  props: {
    title: 'PM',
    isFocused: false,
    bodyColumns: 40,
    placement: 'dock',
    scroll: { offset: 0, bodyRows: 40 },
    view: {},
  },
} as const

const DONE = { answer: 'ok', durationMs: 1, isAborted: false, turnId: 't1', reason: 'answer' } as const

/** 掛上 pm-dash 側邊欄，讀 Clawd 圖片的 alt（寫著目前動作） */
/** 底下站一個假的 pm-dash 側邊欄內容（真的 session 裡 next(e) 拿到的是 pm-dash 畫的樹） */
function fakeDash(on: On) {
  on('ui.render', ($, e) => {
    const { Text } = $.ui.resolve(e)
    return <Text>pm-dash 額度區</Text>
  })
  // 終端機換圖：測試裡當作成功
  on('ui.blit', () => ({ value: {} }))
}

async function shown($: Engine) {
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  const img = await ui.find({ type: 'Image', key: 'clawd' })
  await ui.unmount()
  return String(img?.props.alt ?? '')
}

test('工具名稱對應到動作', () => {
  const cases: [string, Mode][] = [
    ['Read', 'read'], ['Grep', 'read'], ['Glob', 'read'],
    ['Edit', 'write'], ['Write', 'write'], ['NotebookEdit', 'write'],
    ['Bash', 'term'],
    ['TodoWrite', 'tool'], ['mcp__claude_ai_Gmail__search_threads', 'tool'], ['Skill', 'tool'],
    ['WebFetch', 'web'], ['WebSearch', 'web'], ['mcp__claude-in-chrome__navigate', 'web'],
    ['mcp__Claude_Browser__click', 'web'], ['mcp__playwright__browser_snapshot', 'web'],
    ['Agent', 'agent'], ['Task', 'agent'],
  ]
  for (const [tool, mode] of cases) expect(modeForTool(tool)).toBe(mode)
})

test('每個動作至少停留 3 秒：太快來的動作排隊，滿 3 秒才換', () => {
  let p = request(startPet(0), 'think', 0)
  expect(p.mode).toBe('think') // 閒置時立刻換
  p = request(p, 'read', 500)
  expect(p.mode).toBe('think')
  expect(p.queue).toEqual(['read'])
  p = request(p, 'term', 1000) // 工具動作只留最新一個
  expect(p.queue).toEqual(['term'])
  p = request(p, 'think', 1100, true) // 工具做完回思考：不蓋掉排隊中的工具
  expect(p.queue).toEqual(['term'])
  expect(settle(p, MIN_MS - 1).mode).toBe('think')
  p = settle(p, MIN_MS)
  expect(p.mode).toBe('term')
  expect(p.since).toBe(MIN_MS)
  // 已停滿 3 秒的動作，新要求立刻換
  expect(request(p, 'web', MIN_MS * 2).mode).toBe('web')
})

test('回合完成時排隊中的工具動作不會被「完成」吃掉', () => {
  let p = request(startPet(0), 'think', 0)
  p = request(p, 'read', 100)
  p = request(p, 'done', 200)
  expect(p.queue).toEqual(['read', 'done'])
  p = settle(p, 3000)
  expect(p.mode).toBe('read')
  p = settle(p, 6000)
  expect(p.mode).toBe('done')
  p = settle(p, 9000)
  expect(p.mode).toBe('idle')
})

test('剛開 session（初始值）是醒著待命，不會一開就睡著', () => {
  expect(view(settle(UNSTARTED, 1_700_000_000_000)).mode).toBe('idle')
  expect(view(UNSTARTED).mode).toBe('idle')
})

test('舊版存下的狀態（沒有 queue）重新載入不會壞', () => {
  const old = { mode: 'read', since: 5, pending: 'run', now: 9 } as never
  expect(normalize(old)).toEqual(startPet(9))
  // 第 1 輪的動作名稱 run 已改名 term
  expect(normalize({ mode: 'run', since: 5, queue: [], now: 9 } as never)).toEqual(startPet(9))
  expect(settle(old, 10).mode).toBe('idle')
})

test('閒置：先待命，每分鐘最後 20 秒遛狗，滿 5 分鐘睡著', () => {
  const at = (t: number) => view({ ...startPet(0), now: t }).mode
  expect(at(0)).toBe('idle')
  expect(at(WALK_EVERY_MS - WALK_MS - 1)).toBe('idle')
  expect(at(WALK_EVERY_MS - WALK_MS)).toBe('walk')
  expect(at(WALK_EVERY_MS - 1)).toBe('walk')
  expect(at(WALK_EVERY_MS)).toBe('idle')
  expect(at(SLEEP_MS - 1)).toBe('walk')
  expect(at(SLEEP_MS)).toBe('sleep')
  expect(at(SLEEP_MS * 3)).toBe('sleep')
  // 遛狗從第 0 格開始走
  expect(view({ ...startPet(0), now: WALK_EVERY_MS - WALK_MS }).frame).toBe(0)
})

test('睡著時有任何活動立刻醒（不用等 3 秒）', () => {
  const sleeping = { ...startPet(0), now: SLEEP_MS + 1000 }
  expect(view(sleeping).mode).toBe('sleep')
  const woke = request(sleeping, 'think', SLEEP_MS + 1000)
  expect(woke.mode).toBe('think')
  expect(view(woke).mode).toBe('think')
})

test('完成動作播滿 3 秒自動回閒置', () => {
  let p = request(startPet(0), 'done', 0)
  expect(settle(p, 2999).mode).toBe('done')
  p = settle(p, 3000)
  expect(p.mode).toBe('idle')
})

test('12 種動作＋2 段待命小動畫都對到場景，場景都在 frames.json 裡', () => {
  const want: Record<Mode, string> = {
    idle: 'idle', think: 'thinking', read: 'search', write: 'coding', term: 'terminal', web: 'browse',
    agent: 'agents', tool: 'tools', bug: 'bug', done: 'success', sleep: 'sleep', walk: 'walk',
    catch: 'butterfly', stretch: 'stretch', onsen: 'onsen',
  }
  expect(SCENE).toEqual(want)
  for (const scene of Object.values(SCENE)) {
    expect(DEFAULT_META[scene]?.ms).toBe(FRAME_MS)
    expect((DEFAULT_META[scene]?.frames ?? 0) > 1).toBe(true)
  }
})

test('圖格循環：超過張數從頭播；一律原作原尺寸（欄數照 frames.json、不放大）', () => {
  expect(frameAt('idle', 0, 40, DEFAULT_META).index).toBe(0)
  expect(frameAt('idle', 121, 40, DEFAULT_META).index).toBe(1)
  expect(frameAt('think', 5, 60, DEFAULT_META).columns).toBe(12)
  expect(frameAt('agent', 5, 41, DEFAULT_META).columns).toBe(23)
  expect(frameAt('idle', 50, 40, DEFAULT_META)).toEqual({ scene: 'idle', index: 50, columns: 8, left: 0, file: 'idle/050.png' })
})

/** 人狗左緣在側欄裡的原生像素位置（每欄 32px）：往右圖第 q 子步在圖裡 x＝3＋8q，往左圖 x＝41−8q */
const spriteX = (g: ReturnType<typeof walkGeom>) => g.origin * 32 + (g.left ? 41 - 8 * (g.img % 4) : 3 + 8 * (g.img % 4))

test('遛狗路線：左緣外→整個走出右緣→停一下→轉身從右緣外走回→整個走出左緣→停一下；走的時候每張 8px×WALK_STRIDE（每秒 15 張）', () => {
  for (const cols of [23, 41, 60]) {
    const L = walkLegs(cols)
    const paneW = cols * 32
    const S = 404
    let prev = walkGeom(0, cols)
    expect(spriteX(prev) + S <= 0).toBe(true) // 一開始整個在左緣外
    let maxX = -1e9
    let minX = 1e9
    let turns = 0
    for (let f = WALK_STRIDE; f < L.cycle + 3 * WALK_STRIDE; f += WALK_STRIDE) {
      const g = walkGeom(f, cols)
      if (g.left !== prev.left) turns++
      if (g.moving && prev.moving && g.left === prev.left) {
        expect(spriteX(g) - spriteX(prev)).toBe((g.left ? -8 : 8) * WALK_STRIDE) // 每次換圖剛好 WALK_STRIDE 個子步
        expect(g.img).toBe((prev.img + WALK_STRIDE) % 16) // 腳步連續播（隔張）
        if (WALK_STRIDE > 1) expect(walkGeom(f + 1, cols)).toEqual(g) // 跳張時中間那張不換圖
      }
      if (!g.moving) expect(spriteX(g) >= paneW || spriteX(g) + S <= 0).toBe(true) // 停在畫面外
      maxX = Math.max(maxX, spriteX(g))
      minX = Math.min(minX, spriteX(g))
      prev = g
    }
    expect(maxX >= paneW).toBe(true)
    expect(minX + S <= 0).toBe(true)
    expect(turns).toBe(2)
    expect(L.cycle).toBe(2 * (cols + 14) * 4 + 2 * WALK_PAUSE_FRAMES)
  }
})

test('遛狗每張都是一個 PNG 檔：中間用原圖＋paddingLeft，邊緣用預先裁好的圖，整個在外面用透明圖；寬度不超出側欄', () => {
  const cols = 41
  const seen = new Set<string>()
  for (let f = 0; f < walkLegs(cols).cycle; f++) {
    const w = walkFrame(f, cols)
    expect(w.left >= 0 && w.left + w.columns <= cols).toBe(true)
    expect(w.file).toMatch(/^(walk|walk_left)\/\d{3}\.png$|^walk_cut\/(walk|walk_left)\/\d{3}_[LR]\d+\.png$|^walk_cut\/blank\.png$/)
    seen.add(w.file.replace(/\d{3}/, 'N').replace(/[LR]\d+/, m => m[0]!))
  }
  expect([...seen].sort()).toEqual(['walk/N.png', 'walk_cut/blank.png', 'walk_cut/walk/N_L.png', 'walk_cut/walk/N_R.png', 'walk_cut/walk_left/N_L.png', 'walk_cut/walk_left/N_R.png', 'walk_left/N.png'].sort())
  // 剛走進左緣：去掉左邊 13 欄、只剩 1 欄
  expect(walkFrame(0, cols)).toEqual({ scene: 'walk_cut/walk/L13', file: 'walk_cut/walk/000_L13.png', index: 0, columns: 1, left: 0 })
  // 右緣：原點在第 35 欄時只露出 6 欄
  const f = (35 + 13) * 4
  expect(walkFrame(f, cols)).toEqual({ scene: 'walk_cut/walk/R6', file: 'walk_cut/walk/000_R6.png', index: 0, columns: 6, left: 35 })
})

test('遛狗速度＝原作：每張 33ms、每 4 張移 1 欄（41 欄側欄單程 220 張≈7.3 秒）', () => {
  expect(walkLegs(41).right * FRAME_MS).toBe(220 * 33)
  for (let f = 1; f < 200; f++) {
    const a = walkFrame(f - 1, 41)
    const b = walkFrame(f, 41)
    if (f % 4 !== 0) expect(b.left).toBe(a.left) // 同一欄內只換圖（blit），不重排
  }
})

test('格數與台詞跟著時間走', () => {
  const p = { ...startPet(0), mode: 'read' as Mode, now: 1250 }
  expect(frameOf(p)).toBe(Math.floor(1250 / FRAME_MS))
  const idle = { ...startPet(0), now: 0 }
  expect([...typedLine(LINES, idle)].length).toBe(1)
  const later = { ...idle, now: 7000 }
  expect(typedLine(LINES, later)).toBe(LINES[0])
  expect(typedLine(LINES, { ...idle, now: 8000 })).not.toBe(LINES[0])
  expect(LINES.length).toBe(65)
  expect(new Set(LINES).size).toBe(LINES.length)
})

test('可給圖的列數：dash 扣儀表板與分隔線，兩種都扣台詞圖 2 列', () => {
  expect(availRows('dash', 40)).toBe(17)
  expect(availRows('tab', 40)).toBe(38)
})

test('送出問題→思考；讀檔→放大鏡（停滿 3 秒才換）', async ($, on) => {
  fakeDash(on)
  const clock = mock.clock(on, { now: 100_000 })
  on('prompt.submit', (_, e) => ({ text: e.text }))
  on('tool.call', () => ({ result: {} }))

  expect(await shown($)).toBe('Clawd：待命中')
  await $.prompt.submit({ text: 'hi', asUser: true } as never)
  expect(await shown($)).toBe('Clawd：思考中…')
  await $.tool.call({ tool: 'Read', file_path: '/a' })
  // 才剛開始思考，放大鏡排隊中
  expect(await shown($)).toBe('Clawd：思考中…')
  await clock.advance(3000)
  expect(await shown($)).toBe('Clawd：翻代碼')
})

test('工具回傳錯誤→抓 bug', async ($, on) => {
  fakeDash(on)
  const clock = mock.clock(on, { now: 200_000 })
  on('tool.call', () => ({ result: 'boom', isError: true }) as never)

  await $.tool.call({ tool: 'Bash', command: 'false' })
  await clock.advance(3000)
  expect(await shown($)).toBe('Clawd：抓蟲子！')
})

test('subagent 的 turn.complete 不會提早打勾，主對話完成才打勾', async ($, on) => {
  fakeDash(on)
  const clock = mock.clock(on, { now: 300_000 })
  on('prompt.submit', (_, e) => ({ text: e.text }))
  on('turn.complete', () => ({ text: '' }))

  await $.prompt.submit({ text: 'go', asUser: true } as never)
  await clock.advance(3000)
  await $.turn.complete({ ...DONE, agentId: 'a1' })
  await clock.advance(3000)
  expect(await shown($)).toBe('Clawd：思考中…')
  await $.turn.complete({ ...DONE })
  expect(await shown($)).toBe('Clawd：搞定！')
  await clock.advance(3500)
  expect(await shown($)).toBe('Clawd：待命中')
})

test('派子代理時，子代理自己的工具操作不蓋掉互傳任務卡', async ($, on) => {
  fakeDash(on)
  const clock = mock.clock(on, { now: 400_000 })
  let release: () => void = () => undefined
  on('tool.call', (_, e) =>
    e.tool === 'Agent'
      ? new Promise(resolve => { release = () => resolve({ result: {} } as never) })
      : { result: {} },
  )

  const agentCall = $.tool.call({ tool: 'Agent', prompt: 'x', description: 'x' } as never)
  await clock.settle()
  expect(await shown($)).toBe('Clawd：召喚分身')
  await clock.advance(3000)
  await $.tool.call({ tool: 'Bash', command: 'ls', agentId: 'a1' } as never)
  await clock.advance(3000)
  expect(await shown($)).toBe('Clawd：召喚分身')
  release()
  await agentCall
})

test('側邊欄：閒置 5 分鐘睡著，送出問題立刻醒來思考', async ($, on) => {
  fakeDash(on)
  const clock = mock.clock(on, { now: 500_000 })
  on('prompt.submit', (_, e) => ({ text: e.text }))
  on('turn.complete', () => ({ text: '' }))

  await $.prompt.submit({ text: 'go', asUser: true } as never)
  await $.turn.complete({ ...DONE })
  await clock.advance(6000) // 思考停滿 3 秒 → 搞定 3 秒 → 待命
  expect(await shown($)).toBe('Clawd：待命中')
  await clock.advance(SLEEP_MS)
  expect(await shown($)).toBe('Clawd：睡著了 Zzz')
  await $.prompt.submit({ text: 'wake', asUser: true } as never)
  expect(await shown($)).toBe('Clawd：思考中…')
})

test('側邊欄：剛開 session 待命，閒置 40 秒後牽狗散步', async ($, on) => {
  fakeDash(on)
  const clock = mock.clock(on, { now: 900_000 })
  expect(await shown($)).toBe('Clawd：待命中')
  await clock.advance(1000)
  expect(await shown($)).toBe('Clawd：待命中')
  await clock.advance(WALK_EVERY_MS - WALK_MS)
  expect(await shown($)).toBe('Clawd：遛狗中')
})

test('能不能畫圖：要停靠右邊、全螢幕、而且空間夠', () => {
  expect(canDrawImage('dock', true, 40, 18)).toBe(true)
  expect(canDrawImage('dock', undefined, 40, 18)).toBe(true)
  expect(canDrawImage('full', true, 40, 18)).toBe(true)
  expect(canDrawImage('inline', true, 86, 18)).toBe(false) // 側邊欄跑到下方
  expect(canDrawImage('dock', false, 40, 18)).toBe(false) // 非全螢幕模式
  expect(canDrawImage('dock', true, 40, availRows('dash', 23))).toBe(false) // 扣掉額度區只剩 0 列
  expect(canDrawImage('dock', true, 40, availRows('dash', 26))).toBe(true) // 剩 3 列剛好放原尺寸
  expect(canDrawImage('dock', true, 20, 18)).toBe(false) // 太窄
  expect(canDrawImage('dock', true, 40, availRows('dash', undefined))).toBe(false)
})

test('側邊欄沒停靠右邊或不是全螢幕：不畫圖，只顯示一行文字', async ($, on) => {
  fakeDash(on)
  const clock = mock.clock(on, { now: 700_000 })
  on('tool.call', () => ({ result: {} }))
  const cases = [
    { ...PANE, surface: 'terminal' as const, props: { ...PANE.props, placement: 'inline' as const, bodyColumns: 86 } },
    { ...PANE, surface: 'terminal' as const, viewport: { columns: 120, rows: 40, isFullscreen: false } },
    { ...PANE, surface: 'terminal' as const, props: { ...PANE.props, bodyColumns: 20 } },
  ]
  for (const target of cases) {
    const ui = await $.ui.mount(target)
    expect(await ui.find({ type: 'Image' })).toBeUndefined()
    expect((await ui.find({ type: 'Text', text: /^💬 / })) !== undefined).toBe(true)
    await ui.unmount()
  }
  await $.tool.call({ tool: 'Bash', command: 'ls' })
  await clock.settle()
  const ui = await $.ui.mount(cases[0] as (typeof cases)[0])
  expect((await ui.find({ type: 'Text', text: /^Clawd：/ }))?.text).toBe('Clawd：敲終端')
  expect(await ui.find({ type: 'Image' })).toBeUndefined()
  await ui.unmount()
  // 停靠右邊又夠大：照常畫圖
  expect(await shown($)).toBe('Clawd：敲終端')
})

test('/clawd 示範：12 種動作＋2 段小動畫依序播，播完回待命；有活動就中斷', () => {
  const d = startDemo(1000)
  let at = 0
  const seen: string[] = []
  for (const [m, ms] of DEMO) {
    expect(view({ ...d, now: 1000 + at + 10 }).mode).toBe(m)
    seen.push(m)
    at += ms
  }
  expect(new Set(seen).size).toBe(15)
  expect(seen).toContain('onsen')
  expect(view({ ...d, now: 1000 + DEMO_MS + 10 }).mode).toBe('idle')
  const busy = request(settle(d, 2000), 'read', 2000)
  expect(view(busy).mode).toBe('read')
})

test('/clawd 分頁、/clawd 儀表板 切換位置（pm-dash 下方那條路測試框架掛不上，實機驗）', async ($, on) => {
  fakeDash(on)
  mock.clock(on, { now: 1_000_000 })
  const toTab = await $.command.run({ command: 'clawd', args: '分頁' } as never)
  expect(String(toTab.text)).toMatch(/分頁/)
  expect(await shown($)).toBe('Clawd：待命中')
  const toDash = await $.command.run({ command: 'clawd', args: '儀表板' } as never)
  expect(String(toDash.text)).toMatch(/儀表板下方/)
  const demo = await $.command.run({ command: 'clawd', args: '' } as never)
  expect(String(demo.text)).toMatch(/示範開始/)
})

test('自己的分頁：整欄給 Clawd，原尺寸（idle 8 欄、3 列，不放大）', async ($, on) => {
  fakeDash(on)
  mock.clock(on, { now: 1_100_000 })
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal', props: { ...PANE.props, bodyColumns: 46 } })
  const img = await ui.find({ type: 'Image', key: 'clawd' })
  expect(img?.props.columns).toBe(8)
  expect(img?.props.rows).toBe(3)
  expect(await ui.find({ type: 'Text', text: 'pm-dash 額度區' })).toBeUndefined()
  await ui.unmount()
})

test('台詞每 66ms（動畫 2 張）打一個字，跟原作一樣快；一句停 8 秒', () => {
  expect(TYPE_MS).toBe(66)
  expect(TYPE_MS).toBe(FRAME_MS * 2)
  const idle = { ...startPet(0), now: 0 }
  expect([...typedLine(LINES, { ...idle, now: 65 })].length).toBe(1)
  expect([...typedLine(LINES, { ...idle, now: 66 })].length).toBe(2)
  expect([...typedLine(LINES, { ...idle, now: 66 * 5 })].length).toBe(Math.min(6, [...(LINES[0] as string)].length))
})

test('小人靠左、台詞是 Claude 橙', async ($, on) => {
  fakeDash(on)
  mock.clock(on, { now: 1_200_000 })
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal', props: { ...PANE.props, bodyColumns: 46 } })
  const line = await ui.find({ type: 'Text', text: /^💬 / })
  expect(String(line?.props.color).toLowerCase()).toBe('#d97757')
  await ui.unmount()
  expect(frameAt('idle', 10, 46, DEFAULT_META).left).toBe(0)
})

test('台詞圖：太寬就縮字級放進側欄，縮到 0.5 倍還放不下就退回文字；快取資料夾依內容＋顏色＋大小', () => {
  expect(fitSaySize(30, 41)).toBe(1.1)
  expect(fitSaySize(60, 41)).toBe(0.75)
  expect(fitSaySize(120, 41)).toBeUndefined()
  expect(sayHash('a\n#d97757\n64\n1.1')).not.toBe(sayHash('a\n#d97757\n64\n0.75'))
})

test('畫不出台詞圖（測試環境沒有 osascript）時退回終端機文字', async ($, on) => {
  fakeDash(on)
  const clock = mock.clock(on, { now: 1_300_000 })
  await clock.advance(500)
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  expect((await ui.find({ type: 'Text', text: /^💬 / })) !== undefined).toBe(true)
  await ui.unmount()
})

test('待命小動畫：每分鐘的待命時段 15～25 秒間播一段（抓蝴蝶或伸懶腰），播完回待命；遛狗、睡著時段不播', () => {
  const seen = new Set<string>()
  for (let since = 0; since < 200_000; since += 7_000) {
    for (let cycle = 0; cycle < 5; cycle++) {
      const ex = extraFor(since, cycle)
      expect(ex.at >= 15_000 && ex.at < 25_000).toBe(true)
      expect(ex.at + EXTRA_MS[ex.mode] < WALK_EVERY_MS - WALK_MS).toBe(true)
      seen.add(ex.mode)
      const at = (t: number) => view({ ...startPet(since), now: since + cycle * WALK_EVERY_MS + t })
      if (cycle * WALK_EVERY_MS + ex.at >= ONSEN_FROM_MS && cycle * WALK_EVERY_MS < SLEEP_MS) {
        // 2 分鐘後已經在泡溫泉，不再播
        expect(at(ex.at).mode).toBe('onsen')
        expect(at(ex.at + 100).mode).toBe('onsen')
      } else if (cycle * WALK_EVERY_MS + ex.at + EXTRA_MS[ex.mode] < ONSEN_FROM_MS) {
        expect(at(ex.at - 1).mode).toBe('idle')
        expect(at(ex.at).mode).toBe(ex.mode)
        expect(at(ex.at).frame).toBe(0)
        expect(at(ex.at + EXTRA_MS[ex.mode] - 1).mode).toBe(ex.mode)
        expect(at(ex.at + EXTRA_MS[ex.mode]).mode).toBe('idle')
      }
    }
  }
  expect([...seen].sort()).toEqual(['catch', 'stretch'])
  expect(isIdleLike('catch') && isIdleLike('stretch') && isIdleLike('idle')).toBe(true)
  expect(isIdleLike('walk')).toBe(false)
})

test('待命小動畫中有工具動作：立刻中斷換成工具動作', () => {
  const ex = extraFor(0, 0)
  const p = { ...startPet(0), now: ex.at + 100 }
  expect(view(p).mode).toBe(ex.mode)
  const busy = request(p, 'read', ex.at + 100)
  expect(view(busy).mode).toBe('read')
})

test('/clawd 示範期間台詞照常逐字打出（since 在未來時改用示範開始時間算），shown 隨時間增加', () => {
  const start = 2_000_000
  const d = startDemo(start)
  let prev = 0
  for (let t = 0; t < 600; t += TYPE_MS) {
    const { line, shown } = lineAt(LINES, { ...d, now: start + t })
    expect(shown >= prev).toBe(true)
    if (shown < [...line].length) expect(shown).toBe(Math.floor(t / TYPE_MS) + 1)
    prev = shown
  }
  expect(prev > 1).toBe(true)
})

test('思考滿 8 秒播一段小動畫，之後每段播完隔 20～30 秒再播；字幕「▲ 思考中（…）」、不講台詞', () => {
  const since = 3_000_000
  const think = { ...startPet(0), mode: 'think' as Mode, since, queue: [] }
  const at = (t: number) => view({ ...think, now: since + t })
  expect(at(THINK_EXTRA_FIRST_MS - 1).mode).toBe('think')
  const first = at(THINK_EXTRA_FIRST_MS)
  expect(['catch', 'stretch']).toContain(first.mode)
  expect(first.during).toBe('think')
  expect(first.frame).toBe(0)
  const p = { ...think, now: since + THINK_EXTRA_FIRST_MS + 500 }
  expect(talking(p)).toBe(false)
  expect(caption(p)).toBe(`▲ 思考中（${first.mode === 'catch' ? '抓蝴蝶' : '伸懶腰'}）`)
  expect(textLine(p)).toMatch(/^Clawd：思考中（/)
  // 掃 5 分鐘：每段開始的間隔＝上一段長度＋20～30 秒；兩種都會出現
  const starts: { t: number; mode: Mode }[] = []
  let prev = 'think'
  for (let t = 0; t < 300_000; t += FRAME_MS) {
    const v = at(t)
    if (v.mode !== 'think' && prev === 'think') starts.push({ t, mode: v.mode })
    prev = v.mode
  }
  expect(starts.length >= 9).toBe(true)
  expect(new Set(starts.map(x => x.mode)).size).toBe(2)
  for (let i = 1; i < starts.length; i++) {
    const gap = starts[i]!.t - starts[i - 1]!.t - EXTRA_MS[starts[i - 1]!.mode as 'catch' | 'stretch']
    expect(gap >= THINK_EXTRA_GAP_MS - FRAME_MS && gap <= THINK_EXTRA_GAP_MS + THINK_EXTRA_GAP_SPREAD_MS + FRAME_MS).toBe(true)
  }
})

test('思考中的小動畫：工具、出錯、搞定一來立刻中斷；其他工具動作中不播', () => {
  const since = 3_000_000
  const now = since + THINK_EXTRA_FIRST_MS + 300
  const think = { ...startPet(0), mode: 'think' as Mode, since, queue: [], now }
  expect(view(think).during).toBe('think')
  for (const m of ['read', 'term', 'bug', 'done'] as Mode[]) expect(view(request(think, m, now)).mode).toBe(m)
  for (const m of ['read', 'write', 'term', 'web', 'agent', 'tool', 'bug'] as Mode[]) {
    for (let t = 0; t < 120_000; t += 1000) expect(view({ ...think, mode: m, now: since + t }).mode).toBe(m)
  }
})

test('沒裝 pm-dash：開 session 4 秒內都沒被 pm-dash 側欄叫去畫，就改開自己的側欄分頁（實機另驗）', async ($, on) => {
  expect(fallbackToTab('dash', false)).toBe(true) // 沒裝或沒開 pm-dash
  expect(fallbackToTab('dash', true)).toBe(false) // 有 pm-dash：照常接在它下面
  expect(fallbackToTab('tab', false)).toBe(false) // 本來就用自己的分頁
  mock.clock(on, { now: 5_000_000 })
  const r = await $.command.run({ command: 'clawd', args: '儀表板' } as never)
  expect(String(r.text)).toMatch(/沒裝 pm-dash/)
})

test('等太久去泡溫泉：2 分鐘前不泡、2～5 分鐘泡（每分鐘 40～60 秒照樣遛狗）、5 分鐘睡著', () => {
  const at = (t: number) => view({ ...startPet(0), now: t })
  for (let t = 0; t < ONSEN_FROM_MS; t += 500) expect(at(t).mode === 'onsen').toBe(false)
  expect(at(ONSEN_FROM_MS - 1).mode).toBe('walk')
  expect(at(ONSEN_FROM_MS).mode).toBe('onsen')
  expect(at(ONSEN_FROM_MS).frame).toBe(0)
  for (let t = ONSEN_FROM_MS; t < SLEEP_MS; t += 500) {
    const phase = t % WALK_EVERY_MS
    expect(at(t).mode).toBe(phase >= WALK_EVERY_MS - WALK_MS ? 'walk' : 'onsen')
  }
  expect(at(SLEEP_MS - 1).mode).toBe('walk')
  expect(at(SLEEP_MS).mode).toBe('sleep')
  // 遛完狗回來接著泡，動畫連續（格數照閒置時間算）
  expect(at(3 * WALK_EVERY_MS).frame).toBe(Math.floor((3 * WALK_EVERY_MS - ONSEN_FROM_MS) / FRAME_MS))
  // 泡溫泉會講台詞（字幕 ♨），有工具動作立刻中斷
  const p = { ...startPet(0), now: ONSEN_FROM_MS + 5000 }
  expect(talking(p)).toBe(true)
  expect(caption(p).startsWith('♨ ')).toBe(true)
  const busy = request(settle(p, p.now), 'term', p.now)
  expect(view(busy).mode).toBe('term')
  // 場景 12 欄、150 張，在 frames.json 裡
  expect(frameAt('onsen', 151, 40, DEFAULT_META)).toEqual({ scene: 'onsen', index: 1, columns: 12, left: 0, file: 'onsen/001.png' })
})

test('溫泉台詞：泡溫泉時一般句與溫泉句交錯（約一半），一般待命不會出現溫泉句', () => {
  const onsen = { ...startPet(0), now: ONSEN_FROM_MS + 1000 }
  const idle = { ...startPet(0), now: 1000 }
  expect(linesFor(idle, LINES, ONSEN_LINES)).toBe(LINES)
  const mixed = linesFor(onsen, LINES, ONSEN_LINES)
  expect(mixed.length).toBe(LINES.length * 2)
  expect(mixed.filter(l => ONSEN_LINES.includes(l)).length).toBe(LINES.length)
  expect(ONSEN_LINES).toContain('先泡一下，等你')
  expect(ONSEN_LINES).toContain('水溫剛好')
  // 實際輪播：泡溫泉 2 分鐘內（扣掉遛狗）會講到溫泉句；一般待命 2 分鐘內一句都沒有
  const said = (from: number, to: number) => {
    const out = new Set<string>()
    for (let t = from; t < to; t += 1000) {
      const p = { ...startPet(0), now: t }
      if (talking(p)) out.add(lineAt(linesNow(p), p).line)
    }
    return [...out]
  }
  const inOnsen = said(ONSEN_FROM_MS, SLEEP_MS)
  expect(inOnsen.some(l => ONSEN_LINES.includes(l))).toBe(true)
  expect(inOnsen.some(l => LINES.includes(l))).toBe(true)
  expect(said(0, ONSEN_FROM_MS).some(l => ONSEN_LINES.includes(l))).toBe(false)
})

test('/clawd 示範含泡溫泉一段（約 6 秒），示範時講溫泉句的輪播表', () => {
  const seg = DEMO.find(([m]) => m === 'onsen')
  expect(seg?.[1]).toBe(6000)
  let at = 0
  for (const [m, ms] of DEMO) {
    if (m === 'onsen') break
    at += ms
  }
  const p = { ...startDemo(0), now: at + 100 }
  expect(view(p).mode).toBe('onsen')
  expect(linesNow(p).length).toBe(LINES.length * 2)
})
