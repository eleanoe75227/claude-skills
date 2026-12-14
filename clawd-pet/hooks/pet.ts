// Clawd 狀態機（純函式，時間由呼叫端傳入，方便測試）

/**
 * 12 種動作：idle 待命、think 思考、read 翻代碼、write 寫代碼、term 敲終端、web 上網、agent 召喚分身、tool 用工具、bug 抓蟲子、done 搞定、sleep 睡著了、walk 遛狗；
 * 加上待命時偶爾播的 2 段小動畫（0.4.2）：catch 跳起來抓蝴蝶、stretch 伸懶腰打哈欠；
 * 0.5.0：onsen 等太久（閒置 2～5 分鐘）去跟水豚泡溫泉。
 */
export type Mode = 'idle' | 'think' | 'read' | 'write' | 'term' | 'web' | 'agent' | 'tool' | 'bug' | 'done' | 'sleep' | 'walk' | 'catch' | 'stretch' | 'onsen'

export type Pet = {
  /** 目前的動作（存下來的只有 idle 與工作類動作；睡著／遛狗由 view() 依閒置時間推出來） */
  mode: Mode
  /** 這個動作從什麼時候開始（ms） */
  since: number
  /** 還沒滿最短停留時間時，排隊等著換上的動作：最多一個工具動作＋最後的「搞定」 */
  queue: Mode[]
  /** 最近一次重畫用的時間（ms），計時器推進它來觸發重畫 */
  now: number
  /** /clawd 示範開始時間（ms）：示範期間依序播 12 種動作，有任何活動就中斷 */
  demo?: number
}

/** 每個動作至少停留 3 秒，免得一閃而過 */
export const MIN_MS = 3000
/** 每張圖停留時間：照 Pixel Buddy 的 assets/frames.json（每張 33ms，所有場景相同） */
export const FRAME_MS = 33
/** 閒置台詞：每句 8 秒；每 66ms 打一個字（＝動畫每 2 張，跟 Pixel Buddy 原作一樣快） */
export const LINE_MS = 8000
export const TYPE_MS = 66
/** 閒置超過 5 分鐘睡著；有任何活動（換成別的動作）立刻醒 */
export const SLEEP_MS = 5 * 60_000
/** 閒置（未睡著）時每 60 秒裡的最後 20 秒牽小狗從左走到右，其他時間待命 */
export const WALK_EVERY_MS = 60_000
export const WALK_MS = 20_000
/** 0.5.0：閒置滿 2 分鐘（到 5 分鐘睡著前），原本站著打台詞的時段改成跟水豚泡溫泉；遛狗照舊、抓蝴蝶／伸懶腰不再播 */
export const ONSEN_FROM_MS = 2 * 60_000

export const startPet = (now = 0): Pet => ({ mode: 'idle', since: now, queue: [], now })
/** 剛載入、還不知道現在幾點時的初始值（since 負數）：第一次 settle 時從當下起算 */
export const UNSTARTED: Pet = { mode: 'idle', since: -1, queue: [], now: -1 }

const STORED: readonly Mode[] = ['idle', 'think', 'read', 'write', 'term', 'web', 'agent', 'tool', 'bug', 'done']

/** 舊版存下的狀態（沒有 queue 欄位、或第 1 輪的動作名稱如 run）重新載入後一律從閒置重來 */
export const normalize = (p: Pet | undefined): Pet =>
  p &&
  STORED.includes(p.mode) &&
  Array.isArray(p.queue) &&
  p.queue.every(q => STORED.includes(q)) &&
  typeof p.since === 'number' &&
  typeof p.now === 'number'
    ? p
    : startPet(typeof p?.now === 'number' ? p.now : 0)

const READ_TOOLS = /^(Read|Grep|Glob|LS|NotebookRead)$/
const WRITE_TOOLS = /^(Edit|Write|MultiEdit|NotebookEdit)$/
const TERM_TOOLS = /^(Bash|BashOutput|KillBash|KillShell)$/
const WEB_TOOLS = /^(WebFetch|WebSearch)$|^mcp__.*(browser|chrome|playwright|puppeteer)/i
const AGENT_TOOLS = /^(Agent|Task)$/

/** 工具名稱 → Clawd 動作（一般 MCP 及其他工具＝用工具） */
export function modeForTool(tool: string): Mode {
  if (AGENT_TOOLS.test(tool)) return 'agent'
  if (READ_TOOLS.test(tool)) return 'read'
  if (WRITE_TOOLS.test(tool)) return 'write'
  if (TERM_TOOLS.test(tool)) return 'term'
  if (WEB_TOOLS.test(tool)) return 'web'
  return 'tool'
}

/**
 * 要求換成 m：閒置時立刻換（睡著、遛狗中也是閒置，所以立刻醒）；目前動作已停滿 3 秒就換；否則排隊。
 * 排隊規則：新的工具動作取代還沒輪到的工具動作（只看最新的）；「搞定」接在排隊中的工具動作後面，免得快速工具一閃都看不到。
 * soft＝工具做完回到「思考」這種次要要求：已有排隊的動作就不蓋掉。
 */
export function request(p0: Pet, m: Mode, now: number, soft = false): Pet {
  const p = normalize(p0)
  if (soft && p.queue.length > 0) return p
  if (m === p.mode && p.queue.length === 0) return p
  if (p.queue.length === 0 && (p.mode === 'idle' || now - p.since >= MIN_MS)) return { mode: m, since: now, queue: [], now }
  let queue: Mode[]
  if (m === 'done') queue = [...p.queue.filter(q => q !== 'think' && q !== 'done'), 'done']
  else queue = m === p.mode ? [] : [m]
  return { ...p, queue, now }
}

/**
 * 時間往前走：排隊的動作滿 3 秒後換上；搞定播滿 3 秒回閒置。
 * 計時器停過（側邊欄關著）也能補算：每一步都在它該換的時間點換（上一個動作開始＋3 秒）。
 * since 為負數（UNSTARTED）是還沒開始過的初始值，從 now 起算，免得一開 session 就算成閒置很久而睡著。
 */
export function settle(p0: Pet, now: number): Pet {
  let p = normalize(p0)
  if (p.since < 0) p = { ...p, since: now }
  for (;;) {
    const dueAt = p.since + MIN_MS
    if (now < dueAt) break
    const [head, ...rest] = p.queue
    if (head) p = { mode: head, since: dueAt, queue: rest, now }
    else if (p.mode === 'done') p = { mode: 'idle', since: dueAt, queue: [], now }
    else break
  }
  return p.now === now ? p : { ...p, now }
}

/** 待命小動畫長度（張數×33ms，見 assets/frames.json 的 butterfly 90 張、stretch 75 張） */
export const EXTRA_MS: Record<'catch' | 'stretch', number> = { catch: 90 * 33, stretch: 75 * 33 }
/** 每分鐘的待命時段（0～40 秒）裡，在 15～25 秒之間隨機挑一個時間點播一段 */
export const EXTRA_FROM_MS = 15_000
export const EXTRA_SPREAD_MS = 10_000

/** 固定種子的亂數（0～1）：同一個動作開始時間＋第幾分鐘，結果一樣（view 是純函式） */
function rand(seed: number): number {
  let x = (Math.floor(seed) ^ 0x9e3779b9) >>> 0
  x = Math.imul(x ^ (x >>> 16), 0x85ebca6b) >>> 0
  x = Math.imul(x ^ (x >>> 13), 0xc2b2ae35) >>> 0
  return ((x ^ (x >>> 16)) >>> 0) / 4294967296
}

/** 第 cycle 分鐘的待命小動畫：哪一段、從第幾毫秒開始 */
export function extraFor(since: number, cycle: number): { mode: 'catch' | 'stretch'; at: number } {
  const seed = Math.floor(since / 1000) * 131 + cycle * 7919
  const mode = rand(seed + 1) < 0.5 ? 'catch' : 'stretch'
  return { mode, at: EXTRA_FROM_MS + Math.floor(rand(seed) * EXTRA_SPREAD_MS) }
}

/**
 * 思考中也偶爾播小動畫（0.4.5）：思考持續滿 8 秒播第一段，之後每段播完再隔 20～30 秒（隨機）播下一段；
 * 抓蝴蝶／伸懶腰各 50%。種子用思考開始時間，view 仍是純函式。工具、出錯、搞定一來 mode 就換掉，自然中斷。
 */
export const THINK_EXTRA_FIRST_MS = 8_000
export const THINK_EXTRA_GAP_MS = 20_000
export const THINK_EXTRA_GAP_SPREAD_MS = 10_000
export function thinkExtraAt(since: number, t: number): { mode: 'catch' | 'stretch'; at: number } | undefined {
  let at = THINK_EXTRA_FIRST_MS
  for (let k = 0; k < 10_000; k++) {
    const seed = Math.floor(since / 1000) * 104729 + k * 6151
    const mode = rand(seed + 3) < 0.5 ? 'catch' : 'stretch'
    const end = at + EXTRA_MS[mode]
    if (t < at) return undefined
    if (t < end) return { mode, at }
    at = end + THINK_EXTRA_GAP_MS + Math.floor(rand(seed + 5) * THINK_EXTRA_GAP_SPREAD_MS)
  }
  return undefined
}

/** /clawd 示範：12 種動作＋2 段待命小動畫依序各演一段（毫秒），遛狗演一段 */
export const DEMO: readonly [Mode, number][] = [
  ['idle', 4000], ['think', 4000], ['read', 4000], ['write', 4000], ['term', 4000], ['web', 4000],
  ['agent', 4000], ['tool', 4000], ['bug', 4000], ['done', 4000], ['catch', EXTRA_MS.catch], ['stretch', EXTRA_MS.stretch],
  ['onsen', 6000], ['sleep', 5000], ['walk', 10000],
]
export const DEMO_MS = DEMO.reduce((a, [, ms]) => a + ms, 0)
export const startDemo = (now: number): Pet => ({ mode: 'idle', since: now + DEMO_MS, queue: [], now, demo: now })

function demoView(t: number): { mode: Mode; frame: number } | undefined {
  let at = 0
  for (const [m, ms] of DEMO) {
    if (t < at + ms) {
      return { mode: m, frame: Math.floor((t - at) / FRAME_MS) }
    }
    at += ms
  }
  return undefined
}

/** 實際要畫的動作與格數（從動作開始算第幾張，不取餘數；循環由畫圖端依場景張數處理）：閒置時依閒置多久換成待命／遛狗／睡著 */
export function view(p0: Pet): { mode: Mode; frame: number; during?: 'think' } {
  const p = normalize(p0)
  if (typeof p.demo === 'number' && p.mode === 'idle') {
    const d = demoView(p.now - p.demo)
    if (d) return d
  }
  const t = p.since < 0 ? 0 : Math.max(0, p.now - p.since)
  if (p.mode === 'think') {
    const ex = thinkExtraAt(p.since, t)
    if (ex) return { mode: ex.mode, frame: Math.floor((t - ex.at) / FRAME_MS), during: 'think' }
  }
  if (p.mode !== 'idle') return { mode: p.mode, frame: Math.floor(t / FRAME_MS) }
  if (t >= SLEEP_MS) return { mode: 'sleep', frame: Math.floor((t - SLEEP_MS) / FRAME_MS) }
  const phase = t % WALK_EVERY_MS
  const walkFrom = WALK_EVERY_MS - WALK_MS
  if (phase >= walkFrom) return { mode: 'walk', frame: Math.floor((phase - walkFrom) / FRAME_MS) }
  // 等太久（2 分鐘起）：去泡溫泉，每分鐘遛完狗回來接著泡（格數照閒置時間算，動畫連續）
  if (t >= ONSEN_FROM_MS) return { mode: 'onsen', frame: Math.floor((t - ONSEN_FROM_MS) / FRAME_MS) }
  // 待命中每分鐘播一段小動畫，播完回待命
  const ex = extraFor(p.since, Math.floor(t / WALK_EVERY_MS))
  if (phase >= ex.at && phase < ex.at + EXTRA_MS[ex.mode]) return { mode: ex.mode, frame: Math.floor((phase - ex.at) / FRAME_MS) }
  return { mode: 'idle', frame: Math.floor(t / FRAME_MS) }
}

/** 待命類（會講台詞）：待命本身、待命小動畫、泡溫泉 */
export const isIdleLike = (m: Mode) => m === 'idle' || m === 'catch' || m === 'stretch' || m === 'onsen'
/** 這一刻是不是在講台詞：待命類，而且不是「思考中」播的小動畫（那時字幕是「▲ 思考中（抓蝴蝶）」） */
export const talking = (p: Pet) => {
  const v = view(p)
  return isIdleLike(v.mode) && v.during !== 'think'
}

/** 目前該畫第幾格 */
export const frameOf = (p: Pet): number => view(p).frame

export const LABEL: Record<Mode, string> = {
  idle: '待命中',
  think: '思考中…',
  read: '翻代碼',
  write: '寫代碼',
  term: '敲終端',
  web: '上網查資料',
  agent: '召喚分身',
  tool: '用工具',
  bug: '抓蟲子！',
  done: '搞定！',
  sleep: '睡著了 Zzz',
  walk: '遛狗中',
  catch: '抓蝴蝶',
  stretch: '伸懶腰',
  onsen: '泡溫泉中…',
}

/**
 * 這一刻輪播哪組台詞：泡溫泉時一般台詞與溫泉台詞交錯（約一半是溫泉句），其他時候只用一般台詞。
 * 交錯表：一般第 i 句後面接溫泉第 (i % 溫泉句數) 句，長度＝一般句數×2。
 */
export function linesFor(p: Pet, lines: readonly string[], onsenLines: readonly string[]): readonly string[] {
  if (onsenLines.length === 0 || view(p).mode !== 'onsen') return lines
  return mixLines(lines, onsenLines)
}
const mixed = new WeakMap<readonly string[], readonly string[]>()
export function mixLines(lines: readonly string[], onsenLines: readonly string[]): readonly string[] {
  const hit = mixed.get(lines)
  if (hit && hit.length === lines.length * 2 && hit[1] === onsenLines[0]) return hit
  const out = lines.flatMap((l, i) => [l, onsenLines[i % onsenLines.length] as string])
  mixed.set(lines, out)
  return out
}

/** 閒置台詞：現在是哪一句（整句）、打到第幾個字、下一句是哪句（先畫好用） */
export function lineAt(lines: readonly string[], p: Pet): { line: string; shown: number; next: string } {
  if (lines.length === 0) return { line: '', shown: 0, next: '' }
  // /clawd 示範時 since 設在示範結束後（未來），改用示範開始時間算，否則 t 一直是 0、台詞只打出第一個字
  const base = typeof p.demo === 'number' && p.since > p.now ? p.demo : p.since
  const t = Math.max(0, p.now - base)
  // 起始句跟著動作開始時間變，每次閒置不一定從同一句開始
  const start = Math.floor(p.since / 1000) % lines.length
  const i = (start + Math.floor(t / LINE_MS)) % lines.length
  const line = lines[i] as string
  const shown = Math.min([...line].length, Math.floor((t % LINE_MS) / TYPE_MS) + 1)
  return { line, shown, next: lines[(i + 1) % lines.length] as string }
}

/** 閒置台詞打到目前為止的字（逐字打出） */
export function typedLine(lines: readonly string[], p: Pet): string {
  const { line, shown } = lineAt(lines, p)
  return [...line].slice(0, shown).join('')
}
