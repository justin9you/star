import { describe, it, expect } from 'vitest'
import { parseProfitStats } from '../../src/services/reportApi'

describe('parseProfitStats', () => {
  it('按后端字段名读取，并把 Decimal 序列化出的字符串转成数字', () => {
    const stats = parseProfitStats({
      date: '2026-12-14',
      revenue: '1500.00',
      cost: '1000.00',
      gross_profit: '500.00',
      gross_margin: 33.33,
    })

    expect(stats).toEqual({ revenue: 1500, cost: 1000, gross_profit: 500, gross_margin: 33.33 })
  })

  it('字段缺失或非法时回退为 0，不产生 NaN', () => {
    expect(parseProfitStats({ revenue: 'abc' })).toEqual({ revenue: 0, cost: 0, gross_profit: 0, gross_margin: 0 })
    expect(parseProfitStats(null)).toEqual({ revenue: 0, cost: 0, gross_profit: 0, gross_margin: 0 })
  })
})
