// Clawd 寵物狀態：mode 目前動作、since 動作開始時間、queue 排隊中的動作（最多一個工具動作＋完成）、now 最近重畫時間（皆 ms）
// 與 hooks/pet.ts 的 Mode 相同（契約檔不能 import）
export type Mode = 'idle' | 'think' | 'read' | 'write' | 'term' | 'web' | 'agent' | 'tool' | 'bug' | 'done' | 'sleep' | 'walk' | 'catch' | 'stretch' | 'onsen'

export type Pet = {
  mode: Mode
  since: number
  queue: Mode[]
  now: number
  demo?: number
}

declare module 'claude-code' {
  interface PluginState {
    'clawd-pet': { pet: Pet }
  }
}
