import { atom, read, update } from 'claude-code'
import type { EngineInterface, MatchedHook, Register } from 'claude-code'

import type { Pet } from '../types'
import { LINES, ONSEN_LINES } from './lines'
import { DEMO_MS, FRAME_MS, LABEL, linesFor, startDemo, UNSTARTED, talking, lineAt, modeForTool, request, settle, typedLine, view } from './pet'
import type { Mode } from './pet'

// Clawd 像素寵物：跟著 Claude 的狀態換動作。
// 0.4.0（2026-12-13）：畫面改用 Pixel Buddy（MIT，buildinpublichub）的動畫圖 assets/<場景>/NNN.png，
// 授權見 assets/LICENSE-pixel-buddy；狀態機（pet.ts）仍是自己的。
// 遛狗（0.4.3）：從左緣外走到右緣外、轉身從右緣外走回左緣外，循環；進出邊緣時部分在畫面內、逐步被切掉／露出。
//   逐張 PNG 由 tools/build_walk_frames.py 依側欄大小產生並快取，執行時只 blit 檔案路徑（見「遛狗」一節）。
//   往左是 tools/flip_walk.py 預先翻轉的圖，不在執行時翻轉。
// 泡溫泉（0.5.0）：assets/onsen 由 tools/build_onsen.py 產生（水豚平滑插畫＋像素 Clawd）；閒置 2～5 分鐘時取代站著待命。
// 待命小動畫（0.4.2）：assets/butterfly、assets/stretch 由 tools/build_idle_extras.py 用 idle/000.png 的角色像素產生。
// 畫在哪裡（seat）：
//   dash＝pm-dash 側邊欄底部（中間一條分隔線，跟儀表板分開）
//   tab ＝自己的 Pane「Clawd」。引擎一次只顯示一個 Pane，兩個 mod 各開一個會變成分頁，切到 Clawd 就看不到儀表板。
// 用 /clawd 分頁、/clawd 儀表板 切換，記在 $.store（跨 session）。

export type Seat = 'dash' | 'tab'
const DEFAULT_SEAT: Seat = 'dash'
const STORE_SEAT = 'seat'
const PANE_ID = 'clawd-pet'
const PANE_TITLE = 'Clawd'
/** 開 session 後等多久沒看到 pm-dash 側欄，就改開自己的側欄 */
const DASH_WAIT_MS = 4000
// pm-dash 側欄有沒有叫 Clawd 畫過（有＝有裝 pm-dash 而且側欄開著）
let dashSeen = false
/** 該不該改開自己的側欄：要接在 pm-dash 下面，但 pm-dash 側欄一直沒叫 Clawd 畫（＝沒裝或沒開） */
export const fallbackToTab = (s: Seat, seen: boolean) => s === 'dash' && !seen

/** 側邊欄上方留給 pm-dash 額度區塊的列數（dash 模式才扣） */
export const DASH_ROWS = 20
/** Pixel Buddy 的圖：每張高 192px＝3 列，每欄 32px（原生格子 1:2） */
const NATIVE_ROWS = 3
const IMAGE_KEY = 'clawd'

/** Clawd 動作 → Pixel Buddy 場景資料夾 */
export const SCENE: Record<Mode, string> = {
  idle: 'idle',
  think: 'thinking',
  read: 'search',
  write: 'coding',
  term: 'terminal',
  web: 'browse',
  agent: 'agents',
  tool: 'tools',
  bug: 'bug',
  done: 'success',
  sleep: 'sleep',
  walk: 'walk',
  catch: 'butterfly',
  stretch: 'stretch',
  onsen: 'onsen',
}

/** 往左走的遛狗圖資料夾（張數、子步同 walk） */
const WALK_LEFT = 'walk_left'

export type SceneMeta ={ frames: number; ms: number; columns: number; subSteps?: number }
export type Meta = Record<string, SceneMeta>
/** 與 assets/frames.json 相同；session.start 會讀檔覆蓋，讀不到才用這份 */
export const DEFAULT_META: Meta = {
  idle: { frames: 120, ms: 33, columns: 8 },
  thinking: { frames: 72, ms: 33, columns: 12 },
  coding: { frames: 120, ms: 33, columns: 14 },
  terminal: { frames: 120, ms: 33, columns: 18 },
  search: { frames: 90, ms: 33, columns: 10 },
  browse: { frames: 90, ms: 33, columns: 17 },
  agents: { frames: 120, ms: 33, columns: 23 },
  tools: { frames: 120, ms: 33, columns: 11 },
  bug: { frames: 90, ms: 33, columns: 11 },
  success: { frames: 60, ms: 33, columns: 13 },
  sleep: { frames: 180, ms: 33, columns: 21 },
  walk: { frames: 16, ms: 33, columns: 14, subSteps: 4 },
  butterfly: { frames: 90, ms: 33, columns: 12 },
  stretch: { frames: 75, ms: 33, columns: 8 },
  onsen: { frames: 150, ms: 33, columns: 12 },
}

const pet = atom({ plugin: 'clawd-pet', key: 'pet' } as const, UNSTARTED as Pet)

let meta: Meta = DEFAULT_META
let seat: Seat = DEFAULT_SEAT
let timer: { cancel: () => void } | undefined
let ticking = false
// 正在跑的 Agent 工具數：子代理的工具操作不蓋掉「召喚分身」
let agentsRunning = 0
// 最近一次畫的內容（判斷只需換圖還是要整個重畫）
let drawnKey = ''
let drawnLayout = ''
let drawnText = ''
let paneRequestId = ''
// 寫入狀態的時間 vs 最近一次畫的時間：寫了卻沒被畫，代表側邊欄沒開，先停計時器省 CPU
let lastWriteAt = 0
let lastDrawAt = 0
let blitWorks = true
// 最近一次畫的是不是圖（沒停靠右邊或空間不夠時只畫一行文字）
let imageShown = true
// 圖區寬（欄）。圖一律原作原尺寸：3 列高，欄數照 frames.json（0.4.3 起不放大）
let bodyColumns = 40

const widest = (m: Meta) => Math.max(...Object.values(SCENE).map(s => m[s]?.columns ?? 1))
const mod = (a: number, n: number) => ((a % n) + n) % n

/**
 * 遛狗（0.4.3，照 Pixel Buddy 原作機制）：assets/walk（往右）、assets/walk_left（往左）各 16 張，每張 14 欄×3 列，
 * 第 i 張人狗已往行進方向偏 (i%4)×8px（¼ 欄）；每 4 張用 paddingLeft 整欄移 1 欄。每張 33ms＝原作速度。
 * 路線：從左緣外往右走到整個走出右緣 → 在外面停 15 張（約 0.5 秒）→ 轉身從右緣外往左走到整個走出左緣 → 停 15 張，循環。
 * 圖有一部分在側欄外時改用 tools/build_walk_cuts.py 預先裁好的圖（assets/walk_cut）：左緣用「去掉左邊 k 欄」、
 * 右緣用「只留左邊 k 欄」；整個在外面用 1 欄寬的透明圖。所以每 33ms 換的永遠只是一個 PNG 檔案路徑。
 */
const WALK_COLS = 14
const WALK_IMAGES = 16
export const WALK_SUBSTEPS = 4
export const WALK_PAUSE_FRAMES = 15
/** 遛狗每幾個 33ms 才換一張（1＝每秒 30 張；2＝每秒 15 張） */
export const WALK_STRIDE = 1
/** 一段（單程＋停頓）的張數。往右圖的人狗在圖裡 x＝3＋8q，往左圖 x＝41−8q（q＝子步），人狗寬 404px */
export const walkLegs = (paneCols: number) => {
  const right = (paneCols + 14) * WALK_SUBSTEPS // 原點欄 −13 … paneCols
  const left = (paneCols + 14) * WALK_SUBSTEPS // 原點欄 paneCols−1 … −14
  return { right, left, cycle: right + left + 2 * WALK_PAUSE_FRAMES }
}

/** 遛狗第 frame 張（從開始遛狗算的第幾個 33ms）：方向、用第幾張圖、圖的原點在第幾欄（可能 <0 或超出側欄） */
export function walkGeom(frame: number, paneCols: number) {
  const L = walkLegs(paneCols)
  // WALK_STRIDE＝每幾個 33ms 換一張：1＝每秒 30 張（預設，同原作）；2＝每秒 15 張（電腦忙時較穩，走速不變）
  let c = mod(frame - mod(frame, WALK_STRIDE), L.cycle)
  if (c < L.right) return { left: false, img: c % WALK_IMAGES, origin: -13 + Math.floor(c / WALK_SUBSTEPS), moving: true }
  c -= L.right
  if (c < WALK_PAUSE_FRAMES) return { left: false, img: 0, origin: paneCols, moving: false }
  c -= WALK_PAUSE_FRAMES
  if (c < L.left) return { left: true, img: c % WALK_IMAGES, origin: paneCols - 1 - Math.floor(c / WALK_SUBSTEPS), moving: true }
  return { left: true, img: 0, origin: -14, moving: false }
}

/** 遛狗這一張要畫的檔案（相對 assets/）、寬幾欄、往右推幾欄 */
export function walkFrame(frame: number, paneCols: number) {
  const g = walkGeom(frame, paneCols)
  const scene = g.left ? WALK_LEFT : 'walk'
  const n = String(g.img).padStart(3, '0')
  const lo = Math.max(g.origin, 0)
  const hi = Math.min(g.origin + WALK_COLS, paneCols)
  if (hi <= lo) return { scene: 'walk_cut', file: 'walk_cut/blank.png', index: 0, columns: 1, left: 0 }
  if (g.origin < 0) return { scene: `walk_cut/${scene}/L${-g.origin}`, file: `walk_cut/${scene}/${n}_L${-g.origin}.png`, index: g.img, columns: WALK_COLS + g.origin, left: 0 }
  if (hi < g.origin + WALK_COLS) return { scene: `walk_cut/${scene}/R${hi - g.origin}`, file: `walk_cut/${scene}/${n}_R${hi - g.origin}.png`, index: g.img, columns: hi - g.origin, left: g.origin }
  return { scene, file: `${scene}/${n}.png`, index: g.img, columns: WALK_COLS, left: g.origin }
}

/** 台詞畫成圖時佔的列數（render-text.js 在 textSize 1.1 時畫 2 列高） */
const SAY_ROWS = 2
/** 可給圖的列數：dash 模式扣掉儀表板區與分隔線，兩種都再扣字幕（台詞圖 2 列） */
export const availRows = (s: Seat, bodyRows: number | undefined) => (bodyRows ?? 0) - (s === 'dash' ? DASH_ROWS + 1 : 0) - SAY_ROWS

/** 能不能畫圖：要停靠在右邊（dock／full）、終端機是全螢幕模式（isFullscreen 不是 false），而且原尺寸（最寬的場景、3 列）放得下 */
export const canDrawImage = (placement: string, isFullscreen: boolean | undefined, columns: number, rows: number, m: Meta = DEFAULT_META) =>
  (placement === 'dock' || placement === 'full') && isFullscreen !== false && columns >= widest(m) && rows >= NATIVE_ROWS

/**
 * 這一刻要畫哪張圖、多寬、往右推幾欄。一律原作原尺寸（0.4.3 起不放大）：每欄 32px、3 列高、欄數照 frames.json。
 * 遛狗見 walkFrame。
 */
export function frameAt(mode: Mode, frame: number, width: number, m: Meta = meta): { scene: string; index: number; columns: number; left: number; file: string } {
  const scene = SCENE[mode]
  const sm = m[scene] ?? DEFAULT_META[scene]!
  if (mode === 'walk') return walkFrame(frame, width)
  const index = mod(frame, sm.frames)
  return { scene, index, columns: sm.columns, left: 0, file: `${scene}/${String(index).padStart(3, '0')}.png` }
}

/** 這一刻輪播的台詞：泡溫泉時一般句與溫泉句交錯 */
export const linesNow = (p: Pet) => linesFor(p, LINES, ONSEN_LINES)
/** 台詞前面的小圖示：泡溫泉用 ♨，其他 💬 */
const talkMark = (p: Pet) => (view(p).mode === 'onsen' ? '♨' : '💬')

/** 只畫文字時的那一行：待命講台詞，其他「Clawd：動作名」 */
export const textLine = (p: Pet) => (talking(p) ? `${talkMark(p)} ${typedLine(linesNow(p), p)}` : `Clawd：${thinkLabel(p)}`)

/** 思考中播小動畫時字幕寫「思考中（抓蝴蝶）」，其他照動作名 */
const thinkLabel = (p: Pet) => {
  const v = view(p)
  return v.during === 'think' ? `思考中（${LABEL[v.mode]}）` : LABEL[v.mode]
}
export const altText = (p: Pet) => `Clawd：${thinkLabel(p)}`

export const caption = (p: Pet) => {
  const v = view(p).mode
  if (talking(p)) return `${talkMark(p)} ${typedLine(linesNow(p), p)}`
  if (view(p).during === 'think') return `▲ ${thinkLabel(p)}`
  if (v === 'sleep') return `💤 ${LABEL.sleep}`
  if (v === 'walk') return `🐕 ${LABEL.walk}…`
  if (v === 'onsen') return `♨ ${LABEL.onsen}`
  return `▲ ${LABEL[v]}`
}
const lineFor = (p: Pet) => (imageShown ? caption(p) : textLine(p))

const current = (p: Pet) => {
  const v = view(p)
  return frameAt(v.mode, v.frame, bodyColumns)
}
/** 換這些就要整個重畫（圖寬、位置變了）；只有 index 變用 blit 換圖 */
const layoutKey = (p: Pet) => {
  const f = current(p)
  return `${f.scene}:${f.columns}:${f.left}`
}
const frameKey = (p: Pet) => `${layoutKey(p)}:${current(p).index}`

const source = (root: string, p: Pet) => ({ file: `${root}/assets/${current(p).file}`, format: 'png' as const })

// 偵錯：遛狗時每次 blit 的時間點、傳出的 source 大小（應是檔案路徑，幾十～一百多 bytes）、整欄重畫次數、每段秒數
const walk = { blits: [] as number[], redraws: [] as number[], lastBytes: 0, trips: [] as number[], dir: '', dirAt: 0 }
function noteWalk(now: number, frame: number, kind: 'blit' | 'redraw', bytes: number) {
  const a = kind === 'blit' ? walk.blits : walk.redraws
  a.push(now)
  if (a.length > 400) a.splice(0, a.length - 400)
  if (kind === 'blit') walk.lastBytes = bytes
  const dir = walkGeom(frame, bodyColumns).left ? 'left' : 'right'
  if (dir !== walk.dir) {
    if (walk.dir) walk.trips.push(now - walk.dirAt)
    if (walk.trips.length > 10) walk.trips.shift()
    walk.dir = dir
    walk.dirAt = now
  }
}

// ── 台詞畫成圖（照 Pixel Buddy 做法）────────────────────────────────
// 用 scripts/render-text.js（osascript -l JavaScript）以 macOS 系統字型把整句畫成 0.png…N.png（k.png＝前 k 個字＋游標，全部同大小），
// 快取在 ~/Library/Caches/clawd-pet/<內容＋顏色＋大小的 hash>/；打字時用 blit 換 k.png，不必整欄重畫。
// 畫圖失敗（非 macOS、osascript 不能跑）就一直退回終端機文字。動作字幕（▲、🐕、💤）照舊是終端機文字。
const SAY_KEY = 'say'
const SAY_COLOR = '#d97757'
const SAY_SIZE = 1.1
/** 原作傳給 render-text.js 的列高（px）：對應 Pixel Buddy 圖每列 64px */
const SAY_ROW_PX = 64
/** 太寬時縮小字級的下限（render-text.js 本身也夾在 0.5～3） */
const SAY_MIN_SIZE = 0.5

export type Drawn = { dir: string; columns: number; count: number; rows: number }
const say: {
  canDraw: boolean
  cache: string | null
  /** 每句（依目前側欄寬度）畫好的結果；null＝放不下或畫失敗，用終端機文字 */
  done: Map<string, Drawn | null>
  pending: Set<string>
  /** 上次畫好的側欄寬度：寬度變了要重算縮放 */
  width: number
} = { canDraw: true, cache: null, done: new Map(), pending: new Set(), width: 0 }
let drawnSay = -1

export function sayHash(text: string): string {
  let h = 5381
  for (const c of text) h = ((h * 33) ^ (c.codePointAt(0) ?? 0)) >>> 0
  return h.toString(16)
}

/** 字級要縮多少才放得下側欄寬度（＞1 倍就不用縮）；縮到下限還放不下回 undefined */
export const fitSaySize = (columns: number, width: number, size = SAY_SIZE) => {
  if (columns <= width) return size
  const next = Math.floor(((size * width) / columns) * 100) / 100
  return next >= SAY_MIN_SIZE ? next : undefined
}

async function renderSay($: EngineInterface, text: string, size: number): Promise<Drawn | null> {
  if (!say.cache) {
    const home = await $.env.get('HOME')
    if (!home) return null
    say.cache = `${home}/Library/Caches/clawd-pet`
  }
  const dir = `${say.cache}/${sayHash(`${text}\n${SAY_COLOR}\n${SAY_ROW_PX}\n${size}`)}`
  try {
    const [columns, count, rows] = (await $.fs.read(`${dir}/info.txt`)).split(' ').map(Number)
    if (columns && rows && count !== undefined && !Number.isNaN(count)) return { dir, columns, count, rows }
  } catch {
    // 還沒畫過
  }
  const ran = await $.process.run(
    ['/usr/bin/osascript', '-l', 'JavaScript', `${$.plugin.root}/scripts/render-text.js`, text, SAY_COLOR, dir, String(SAY_ROW_PX), String(size)],
    { timeoutMs: 15000 },
  )
  const [columns, count, rows] = ran.stdout.trim().split(' ').map(Number)
  if (ran.exitCode !== 0 || !columns || !rows || count === undefined || Number.isNaN(count)) throw new Error(ran.stderr)
  await $.fs.write(`${dir}/info.txt`, `${columns} ${count} ${rows}`).catch(() => undefined)
  return { dir, columns, count, rows }
}

/** 先在背景畫好這句（太寬就縮字級重畫）；畫好後下一個 tick 會發現可以換成圖而重畫一次 */
async function prepareSay($: EngineInterface, text: string, width: number) {
  if (!say.canDraw || !text) return
  if (say.width !== width) {
    say.done.clear()
    say.width = width
  }
  if (say.done.has(text) || say.pending.has(text)) return
  say.pending.add(text)
  try {
    let size: number | undefined = SAY_SIZE
    let d: Drawn | null = null
    while (size !== undefined) {
      d = await renderSay($, text, size)
      if (!d || d.columns <= width) break
      size = fitSaySize(d.columns, width, size)
      d = null
    }
    if (say.width === width) say.done.set(text, d)
  } catch {
    say.canDraw = false
  } finally {
    say.pending.delete(text)
  }
}

/** 現在這句能不能用畫好的台詞圖：待命、畫得出圖、而且已經畫好 */
const sayFor = (p: Pet): { drawn: Drawn; shown: number; line: string } | undefined => {
  if (!imageShown || !talking(p)) return undefined
  const { line, shown } = lineAt(linesNow(p), p)
  const drawn = say.done.get(line)
  return drawn ? { drawn, shown: Math.min(shown, drawn.count), line } : undefined
}
const saySource = (d: Drawn, shown: number) => ({ file: `${d.dir}/${shown}.png`, format: 'png' as const })
/** 換這個才要整欄重畫：用圖時只看是哪一句（打字用 blit），用文字時看整行字 */
const textKey = (p: Pet) => {
  const sy = sayFor(p)
  return sy ? `say:${sy.drawn.dir}` : lineFor(p)
}

function stopTimer() {
  timer?.cancel()
  timer = undefined
}

function ensureTimer($: EngineInterface) {
  if (timer) return
  timer = $.clock.every(FRAME_MS, () => {
    // 上一次還沒做完（例如畫布還在傳）就跳過這次，不排隊
    if (ticking) return
    ticking = true
    void tick($)
      .catch(() => undefined)
      .finally(() => {
        ticking = false
      })
  })
}

async function write($: EngineInterface, fn: (p: Pet) => Pet) {
  const now = await $.clock.now()
  lastWriteAt = now
  await update($, pet, p => fn(p))
}

async function redraw($: EngineInterface, s: Pet, now: number) {
  lastWriteAt = now
  await update($, pet, () => s)
}

async function tick($: EngineInterface) {
  const now = await $.clock.now()
  const p = await read($, pet)
  const s = settle(p, now)
  // 寫了 3 秒以上都沒被畫：側邊欄沒開，停計時器（側邊欄再畫時會重開）
  if (lastWriteAt - lastDrawAt > 3000 && s.mode === p.mode) {
    stopTimer()
    return
  }
  // 剛載入的初始值：先把起算時間存下來，不然每次重畫都從頭算（待命永遠不會變遛狗、睡著）
  if (p.since < 0) return redraw($, s, now)
  // 只畫文字時：只有那一行變了才重畫
  if (!imageShown) {
    if (lineFor(s) !== drawnText) await redraw($, s, now)
    return
  }
  // 待命時先在背景把這句和下一句畫成圖（不等它）
  if (talking(s) && say.canDraw) {
    const { line, next } = lineAt(linesNow(s), s)
    void prepareSay($, line, bodyColumns)
    void prepareSay($, next, bodyColumns)
  }
  if (layoutKey(s) !== drawnLayout || textKey(s) !== drawnText || !blitWorks) {
    if (layoutKey(s) !== drawnLayout || textKey(s) !== drawnText || frameKey(s) !== drawnKey) {
      await redraw($, s, now)
      if (view(s).mode === 'walk') noteWalk(now, view(s).frame, 'redraw', 0)
    }
    return
  }
  // 台詞圖打字：只換 k.png
  const sy = sayFor(s)
  if (sy && sy.shown !== drawnSay && paneRequestId) {
    const r = await $.ui
      .blit({ requestId: paneRequestId, key: SAY_KEY, source: saySource(sy.drawn, sy.shown) })
      .catch((err: unknown) => ({ deny: String(err) }))
    if (r.deny) {
      blitWorks = false
      return redraw($, s, now)
    }
    drawnSay = sy.shown
  }
  if (frameKey(s) === drawnKey || !paneRequestId) return
  // 只有圖格變：直接換圖，不整個側邊欄重畫
  const src = source($.plugin.root, s)
  const r = await $.ui.blit({ requestId: paneRequestId, key: IMAGE_KEY, source: src }).catch((err: unknown) => ({ deny: String(err) }))
  if (r.deny) {
    blitWorks = false
    await redraw($, s, now)
  } else {
    drawnKey = frameKey(s)
    if (view(s).mode === 'walk') noteWalk(now, view(s).frame, 'blit', JSON.stringify(src).length)
  }
}

// 換動作失敗不能擋住 Claude 幹活：一律吞掉錯誤
async function want($: EngineInterface, m: Mode, soft = false) {
  const now = await $.clock.now()
  await write($, p => request(settle(p, now), m, now, soft))
  ensureTimer($)
}

async function setSeat($: EngineInterface, next: Seat) {
  seat = next
  await $.store.set(STORE_SEAT, next).catch(() => undefined)
  if (next === 'tab') await $.ui.open({ id: PANE_ID, title: PANE_TITLE }).catch(() => undefined)
  else await $.ui.close({ id: PANE_ID }).catch(() => undefined)
  $.ui.invalidate('ui.render')
}

export const register: Register = on => {
  on('session.start', async ($, e, next) => {
    await $.command.register({
      name: 'clawd',
      description: 'Clawd：不帶參數＝動作示範；「偵錯」看遛狗更新率；「分頁」改用自己的側欄分頁；「儀表板」放回 pm-dash 儀表板下方（沒裝 pm-dash 會自動用自己的分頁）',
    }).catch(() => undefined)
    try {
      meta = { ...DEFAULT_META, ...(JSON.parse(await $.fs.read(`${$.plugin.root}/assets/frames.json`)) as Meta) }
    } catch {
      meta = DEFAULT_META
    }
    const stored = await $.store.get(STORE_SEAT).catch(() => undefined)
    seat = stored === 'tab' || stored === 'dash' ? stored : DEFAULT_SEAT
    if (seat === 'tab') void $.ui.open({ id: PANE_ID, title: PANE_TITLE }).catch(() => undefined)
    // 沒裝 pm-dash（或它的側欄沒開）：開 session 幾秒內都沒輪到畫在它下面，就自動開自己的側欄分頁。
    // 不寫進 $.store：之後裝了 pm-dash，下次開 session 會照常接在它下面。
    dashSeen = false
    if (seat === 'dash') {
      $.clock.after(DASH_WAIT_MS, () => {
        if (fallbackToTab(seat, dashSeen)) {
          seat = 'tab'
          void $.ui.open({ id: PANE_ID, title: PANE_TITLE }).catch(() => undefined)
          $.ui.invalidate('ui.render')
        }
      })
    }
    return next(e)
  })

  on('command.run', { command: 'clawd' }, async ($, e) => {
    const arg = e.args.trim()
    if (/^(分頁|tab)$/i.test(arg)) {
      await setSeat($, 'tab')
      return { text: 'Clawd 改用自己的側欄分頁（有裝 pm-dash 時跟它是兩個分頁，一次只顯示一個；點分頁切換）。改回：/clawd 儀表板' }
    }
    if (/^(偵錯|debug)$/i.test(arg)) {
      // 只算最近一段連續遛狗（兩次事件間隔不到 1 秒）的時間範圍，不把兩次遛狗之間的空檔算進去
      const all = [...walk.blits, ...walk.redraws].sort((x, y) => x - y)
      let k = all.length - 1
      while (k > 0 && all[k]! - all[k - 1]! < 1000) k--
      const from = all[k] ?? 0
      const to = all[all.length - 1] ?? 0
      const span = (to - from) / 1000
      const per = (a: number[]) => (span > 0 ? (a.filter(t => t >= from).length / span).toFixed(1) : '—')
      const b = walk.blits.filter(t => t >= from)
      const fps = per(walk.blits)
      const rps = per(walk.redraws)
      const trips = walk.trips.map(ms => (ms / 1000).toFixed(2)).join('、') || '—'
      return {
        text: `Clawd 偵錯（遛狗）：最近一段遛狗 ${span.toFixed(1)} 秒內 blit ${b.length} 次、每秒約 ${fps} 次，每次傳檔案路徑（source JSON ${walk.lastBytes} bytes）；整欄重畫（每 4 張移 1 欄、換裁切圖）每秒約 ${rps} 次；最近每段秒數（單程＋畫面外停 0.5 秒）：${trips}`,
      }
    }
    if (/^(儀表板|dash)$/i.test(arg)) {
      await setSeat($, 'dash')
      return { text: 'Clawd 放回 pm-dash 儀表板下方（沒裝 pm-dash 時，下次開 session 會自動改用自己的分頁）。改用分頁：/clawd 分頁' }
    }
    const now = await $.clock.now()
    lastWriteAt = now
    await update($, pet, () => startDemo(now))
    ensureTimer($)
    return { text: `Clawd 示範開始：12 種動作＋2 段待命小動畫＋泡溫泉依序演一次，約 ${Math.round(DEMO_MS / 1000)} 秒（側欄要開著；中途叫 Claude 做事會中斷示範）。` }
  })

  // 使用者手動關掉 Clawd 分頁：放回儀表板下方，免得哪裡都看不到
  on('ui.close', async ($, e, next) => {
    const r = await next(e)
    if (e.id === PANE_ID && e.origin.kind === 'person') {
      seat = 'dash'
      await $.store.set(STORE_SEAT, 'dash').catch(() => undefined)
      $.ui.invalidate('ui.render')
    }
    return r
  })

  on('prompt.submit', async ($, e, next) => {
    await want($, 'think').catch(() => undefined)
    return next(e)
  })

  on('tool.call', async ($, e, next) => {
    const isAgent = modeForTool(e.tool) === 'agent'
    // 子代理在跑時，牠們的工具操作不換動作（維持召喚分身）
    const quiet = !isAgent && agentsRunning > 0 && !!e.agentId
    if (isAgent) agentsRunning++
    if (!quiet) await want($, modeForTool(e.tool)).catch(() => undefined)
    try {
      const r = await next(e)
      if (!quiet && 'isError' in r && r.isError) await want($, 'bug').catch(() => undefined)
      else if (!quiet && !isAgent && agentsRunning === 0) await want($, 'think', true).catch(() => undefined)
      return r
    } finally {
      if (isAgent) {
        agentsRunning = Math.max(0, agentsRunning - 1)
        if (agentsRunning === 0) await want($, 'think', true).catch(() => undefined)
      }
    }
  })

  on('turn.complete', async ($, e, next) => {
    // subagent 做完不算，主對話回答完才打勾
    if (!e.agentId) {
      agentsRunning = 0
      await want($, 'done').catch(() => undefined)
    }
    return next(e)
  })

  // dash 模式：接在 pm-dash 側邊欄底部
  // plugin 一定要寫：側邊欄是 pm-dash 開的，matcher 沒寫 plugin 時引擎只給「自己開的」側邊欄
  on('ui.render', { component: 'Pane', requestId: 'pm-dash', plugin: 'pm-dash' }, async ($, e, next) => {
    if (seat !== 'dash') return next(e)
    return drawPane($, e, next, 'dash')
  })
  // tab 模式：自己的 Pane，整欄都給 Clawd
  on('ui.render', { component: 'Pane', requestId: PANE_ID }, async ($, e, next) => drawPane($, e, next, 'tab'))
}

type PaneHook = MatchedHook<'ui.render', { component: 'Pane' }>

async function drawPane($: Parameters<PaneHook>[0], e: Parameters<PaneHook>[1], next: Parameters<PaneHook>[2], where: Seat) {
  if (where === 'dash') dashSeen = true
  const tree = where === 'dash' ? await next(e) : undefined
  // 先讀狀態：側欄訂閱 Clawd 狀態，一換動作就重畫
  const stored = await read($, pet)
  // 側欄關著時計時器會停；重新畫的時候先畫該換上的動作（畫圖不能寫狀態，下面重開的計時器會補寫）
  const p = settle(stored, await $.clock.now())
  const { Box, Text, Image } = $.ui.resolve(e)
  bodyColumns = e.props.bodyColumns
  const avail = availRows(where, e.props.scroll.bodyRows)
  imageShown = canDrawImage(e.props.placement, e.viewport?.isFullscreen, bodyColumns, avail, meta)
  const text = lineFor(p)
  const sy = sayFor(p)
  paneRequestId = e.requestId
  drawnKey = frameKey(p)
  drawnLayout = layoutKey(p)
  drawnText = textKey(p)
  drawnSay = sy?.shown ?? -1
  lastDrawAt = Math.max(lastDrawAt, p.now, lastWriteAt)
  ensureTimer($)
  // 台詞與動作字幕都用 Claude 橙（跟 Pixel Buddy 原作台詞同色）
  const color = '#D97757'
  const line = sy ? (
    // 台詞圖：寬度已縮到放得下側欄；終端機不能顯示圖時看 alt 文字
    <Box flexDirection="row" width={bodyColumns}>
      <Image key={SAY_KEY} source={saySource(sy.drawn, sy.shown)} columns={sy.drawn.columns} rows={sy.drawn.rows} alt={sy.line} />
    </Box>
  ) : (
    <Box flexDirection="row">
      <Text color={color} bold={!talking(p)} wrap="truncate">
        {text}
      </Text>
    </Box>
  )

  if (!imageShown) {
    return where === 'dash' ? (
      <Box flexDirection="column">
        {tree}
        {line}
      </Box>
    ) : (
      line
    )
  }

  const f = current(p)
  const picture = (
    <Box flexDirection="row" width={bodyColumns} justifyContent="flex-start" paddingLeft={f.left}>
      <Image key={IMAGE_KEY} source={source($.plugin.root, p)} columns={f.columns} rows={NATIVE_ROWS} alt={altText(p)} />
    </Box>
  )

  if (where === 'tab') {
    return (
      <Box flexDirection="column" minHeight={e.props.scroll.bodyRows} justifyContent="center">
        {picture}
        {line}
      </Box>
    )
  }
  return (
    <Box flexDirection="column" minHeight={e.props.scroll.bodyRows}>
      <Box flexDirection="column" flexGrow={1}>
        {tree}
      </Box>
      <Text color="#475569" wrap="truncate">
        {'─'.repeat(Math.max(1, bodyColumns))}
      </Text>
      {picture}
      {line}
    </Box>
  )
}
