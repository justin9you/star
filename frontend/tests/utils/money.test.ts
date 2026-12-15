import { describe, it, expect } from 'vitest'
import { toCents, amountToChinese } from '../../src/utils/money'

describe('toCents', () => {
  it('浮点误差不影响换算结果', () => {
    expect(toCents(4919.16 - 4707.63)).toBe(21153)
    expect(toCents(0.1 + 0.2)).toBe(30)
    expect(toCents(1.13)).toBe(113)
  })

  it('接受后端 Decimal 序列化出的字符串，非法值按 0', () => {
    expect(toCents('1500.00')).toBe(150000)
    expect(toCents('abc')).toBe(0)
    expect(toCents(undefined)).toBe(0)
  })
})

describe('amountToChinese', () => {
  it.each([
    [0, '零元整'],
    [1, '壹元整'],
    [1.13, '壹元壹角叁分'],
    [1.91, '壹元玖角壹分'],
    [1.05, '壹元零伍分'],
    [1.5, '壹元伍角整'],
    [0.05, '伍分'],
    [0.5, '伍角整'],
    [10, '壹拾元整'],
    [101, '壹佰零壹元整'],
    [1001, '壹仟零壹元整'],
    [1010, '壹仟零壹拾元整'],
    [10010, '壹万零壹拾元整'],
    [100000, '壹拾万元整'],
    [1000000, '壹佰万元整'],
    [1000001, '壹佰万零壹元整'],
    [100000000, '壹亿元整'],
    [100010000, '壹亿零壹万元整'],
    [100001234, '壹亿零壹仟贰佰叁拾肆元整'],
    [4999.99, '肆仟玖佰玖拾玖元玖角玖分'],
    [12345.67, '壹万贰仟叁佰肆拾伍元陆角柒分'],
  ])('%s → %s', (amount, expected) => {
    expect(amountToChinese(amount)).toBe(expected)
  })

  it('0.01–9999.99 每隔 7 分取样，大写的角分都与小写一致', () => {
    const DIGITS = '零壹贰叁肆伍陆柒捌玖'
    // 取样十几万个，逐个调用 expect 会超时，所以收集不一致的金额后统一断言
    const mismatches: string[] = []
    for (let cents = 1; cents < 1_000_000; cents += 7) {
      const text = amountToChinese(cents / 100)
      const jiao = Math.floor(cents / 10) % 10
      const fen = cents % 10
      const isJiaoOk = jiao === 0 || text.includes(`${DIGITS[jiao]}角`)
      const isFenOk = text.endsWith(fen > 0 ? `${DIGITS[fen]}分` : '整')
      if (!isJiaoOk || !isFenOk) mismatches.push(`${cents / 100} → ${text}`)
    }
    expect(mismatches).toEqual([])
  })

  it('接受字符串金额', () => {
    expect(amountToChinese('300.00')).toBe('叁佰元整')
  })
})
