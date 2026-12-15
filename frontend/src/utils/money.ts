/**
 * 金额工具：一律换算成整数「分」再计算和比较，避免浮点误差
 * （例如 4919.16 - 4707.63 = 211.52999999999975）。
 */

/** 元 → 分（整数）。接受数字或后端 Decimal 序列化出的字符串，非法值按 0 */
export function toCents(amount: unknown): number {
  const n = typeof amount === 'number' ? amount : Number(amount)
  return Number.isFinite(n) ? Math.round(n * 100) : 0
}

const DIGITS = ['零', '壹', '贰', '叁', '肆', '伍', '陆', '柒', '捌', '玖']
const SMALL_UNITS = ['', '拾', '佰', '仟']
const GROUP_UNITS = ['', '万', '亿', '万亿']

/** 1–9999 的四位一组转大写，组内连续的零只写一个，末尾的零不写 */
function groupToChinese(group: number): string {
  let text = ''
  let pendingZero = false
  for (let i = 3; i >= 0; i--) {
    const d = Math.floor(group / 10 ** i) % 10
    if (d === 0) {
      pendingZero = text !== ''
      continue
    }
    if (pendingZero) text += '零'
    text += DIGITS[d] + SMALL_UNITS[i]
    pendingZero = false
  }
  return text
}

/** 正整数转大写（不含「元」），按万、亿分组 */
function integerToChinese(n: number): string {
  const groups: number[] = []
  for (let rest = n; rest > 0; rest = Math.floor(rest / 10000)) {
    groups.push(rest % 10000)
  }

  let text = ''
  let skippedZeroGroup = false
  for (let g = groups.length - 1; g >= 0; g--) {
    const group = groups[g]
    if (group === 0) {
      skippedZeroGroup = text !== ''
      continue
    }
    // 高位已有内容，且中间隔着整组的零或本组不足四位（如 1,0001）时补一个「零」
    if (text !== '' && (skippedZeroGroup || group < 1000)) text += '零'
    text += groupToChinese(group) + GROUP_UNITS[g]
    skippedZeroGroup = false
  }
  return text
}

/** 金额转人民币大写，如 1.13 → 壹元壹角叁分，100000 → 壹拾万元整 */
export function amountToChinese(amount: unknown): string {
  const cents = toCents(amount)
  if (cents === 0) return '零元整'

  const abs = Math.abs(cents)
  const yuan = Math.floor(abs / 100)
  const jiao = Math.floor(abs / 10) % 10
  const fen = abs % 10

  let text = yuan > 0 ? integerToChinese(yuan) + '元' : ''
  if (jiao > 0) text += DIGITS[jiao] + '角'
  else if (fen > 0 && yuan > 0) text += '零'
  text += fen > 0 ? DIGITS[fen] + '分' : '整'

  return (cents < 0 ? '负' : '') + text
}
