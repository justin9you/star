import { describe, it, expect } from 'vitest'
import { buildReceiptHtml } from '../../../src/pages/Sales/receiptHtml'

const XSS = '<img src=x onerror="alert(1)">'

function receiptWith(overrides: Record<string, unknown> = {}) {
  return buildReceiptHtml({
    order_no: 'SO001',
    shop_name: '测试店',
    shop_address: '某路 1 号',
    shop_phone: '123',
    customer_name: '张三',
    customer_phone: '138',
    customer_address: '某小区',
    created_at: '2026-03-10T10:00:00',
    total_amount: 100,
    discount_amount: 0,
    subsidy_amount: 0,
    final_amount: 100,
    remark: '',
    items: [{ product_name: '冰箱', product_spec: 'BCD-1', product_unit: '台', quantity: 1, unit_price: 100, subtotal: 100 }],
    old_appliances: [],
    ...overrides,
  })
}

describe('buildReceiptHtml - 文本字段转义', () => {
  it.each([
    ['order_no', { order_no: XSS }],
    ['shop_name', { shop_name: XSS }],
    ['shop_address', { shop_address: XSS }],
    ['shop_phone', { shop_phone: XSS }],
    ['customer_name', { customer_name: XSS }],
    ['customer_phone', { customer_phone: XSS }],
    ['customer_address', { customer_address: XSS }],
    ['remark', { remark: XSS }],
    ['created_at', { created_at: XSS }],
    ['product_name', { items: [{ product_name: XSS, quantity: 1, unit_price: 1, subtotal: 1 }] }],
    ['product_spec', { items: [{ product_name: 'a', product_spec: XSS, quantity: 1, unit_price: 1, subtotal: 1 }] }],
    ['product_unit', { items: [{ product_name: 'a', product_unit: XSS, quantity: 1, unit_price: 1, subtotal: 1 }] }],
    ['旧电器 category', { old_appliances: [{ category: XSS, recycle_price: 10 }] }],
    ['旧电器 remark', { old_appliances: [{ category: '空调', recycle_price: 10, remark: XSS }] }],
  ])('%s 中的 HTML 不会被当作标签', (_field, overrides) => {
    const html = receiptWith(overrides)
    expect(html).not.toContain('<img')
    expect(html).toContain('&lt;img src=x onerror=&quot;alert(1)&quot;&gt;')
  })

  it('有抵扣金额时列在合计里；旧订单没有抵扣，不显示', () => {
    const old_appliances = [{ category: '旧冰箱', recycle_price: 30 }]
    const html = receiptWith({ old_appliances, trade_in_amount: 30, final_amount: 70 })
    expect(html).toMatch(/旧电器抵扣<\/span><span class="v">-¥30\.00/)
    expect(html).toContain('柒拾元整')
    expect(receiptWith({ old_appliances, trade_in_amount: 0 })).not.toContain('旧电器抵扣')
  })

  it('正常内容照常显示', () => {
    const html = receiptWith({ remark: '送货上门' })
    expect(html).toContain('张三')
    expect(html).toContain('冰箱')
    expect(html).toContain('送货上门')
    expect(html).toContain('壹佰元整')
  })
})
