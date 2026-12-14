/**
 * 登記表「只打日期，自動補現在時間」（Google 試算表 Apps Script，簡易觸發 onEdit）
 *
 * 安裝：試算表 → 擴充功能 → Apps Script → 貼上整段 → 改下面三個設定 → 存檔。
 *       簡易觸發，不用授權、不用另設觸發器。時區照試算表設定（檔案 → 設定 → 時區）。
 *
 * 行為（只對「人手動輸入單一格」生效；腳本／API 寫入、整塊貼上都不觸發，不會干擾撈信腳本）：
 *   - 只打日期（12/14、12-14、2026/12/14）→ 補上現在的時:分 → 2026/12/14 15:32
 *   - 打「.」「。」「now」「現在」→ 填入現在日期時間
 *   - 已經打了完整日期時間（12/14 9:30）→ 不動
 * 寫入後該格格式設成 FORMAT。建議整欄先設成同一個格式，人填的和腳本寫的才會長得一樣。
 */

// ===== 設定 =====
const SHEET_NAME = '報修登記';                              // 要生效的分頁名稱；留空字串＝所有分頁
const HEADER_ROW = 1;                                       // 欄名在第幾列（資料從下一列開始）
const COL_NAMES = ['日期', '完成時間', '認領時間'];          // 要自動補時間的欄名（照欄名找，欄位調順序、隱藏都不影響）
const FORMAT = 'yyyy/mm/dd hh:mm';
// ================

function onEdit(e) {
  const rg = e.range, sh = rg.getSheet();
  if (SHEET_NAME && sh.getName() !== SHEET_NAME) return;
  if (rg.getNumRows() > 1 || rg.getNumColumns() > 1) return;
  if (rg.getRow() <= HEADER_ROW) return;
  const header = String(sh.getRange(HEADER_ROW, rg.getColumn()).getValue()).trim();
  if (COL_NAMES.indexOf(header) < 0) return;

  const v = rg.getValue(), now = new Date();
  let d = null;
  if (v instanceof Date) {
    if (v.getHours() === 0 && v.getMinutes() === 0 && v.getSeconds() === 0) d = v;  // 只打日期
    else return;                                                                       // 已含時間
  } else if (typeof v === 'string') {
    const t = v.trim().toLowerCase();
    if (['.', '。', 'now', '現在'].indexOf(t) >= 0) d = now;
    else {
      const m = t.match(/^(?:(\d{4})[\/\-.])?(\d{1,2})[\/\-.](\d{1,2})$/);         // 只有日期的文字
      if (!m) return;
      d = new Date(m[1] ? +m[1] : now.getFullYear(), +m[2] - 1, +m[3]);
    }
  } else return;
  rg.setValue(new Date(d.getFullYear(), d.getMonth(), d.getDate(), now.getHours(), now.getMinutes()));
  rg.setNumberFormat(FORMAT);
}
