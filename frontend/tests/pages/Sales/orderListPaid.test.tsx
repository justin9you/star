import { describe, it, expect, vi } from 'vitest'
import { render, screen } from '../../utils'
import OrderList from '../../../src/pages/Sales/OrderList'

vi.mock('../../../src/services/salesApi', () => ({
  salesApi: {
    getOrders: vi.fn().mockResolvedValue({
      items: [{
        id: 1, order_no: 'XS-1', customer_name: '张三', total_amount: 300, discount_amount: 0, subsidy_amount: 0,
        final_amount: 300, paid_amount: 150.5, payment_status: '部分付款', status: '正常', created_at: '2026-12-16T10:00:00',
      }],
      total: 1,
    }),
  },
}))

describe('订单列表', () => {
  it('部分付款的已付金额精确到分，不四舍五入', async () => {
    render(<OrderList />)
    expect(await screen.findByText('已付 ¥150.50')).toBeInTheDocument()
  })
})
