import { describe, it, expect, vi } from 'vitest'
import { render, screen, within } from '../../utils'
import OrderList from '../../../src/pages/Sales/OrderList'

vi.mock('../../../src/services/salesApi', () => ({
  salesApi: {
    getOrders: vi.fn().mockResolvedValue({
      items: [{
        id: 1, order_no: 'XS-1', customer_name: '张三', total_amount: 300, discount_amount: 0, subsidy_amount: 0,
        final_amount: 300, paid_amount: 150.5, payment_status: '部分付款', status: '正常', created_at: '2026-12-16T10:00:00',
      }, {
        id: 2, order_no: 'XS-2', customer_name: '李四', total_amount: 300, discount_amount: 0, subsidy_amount: 0,
        final_amount: 300, paid_amount: 300, payment_status: '已付款', status: '已作废', created_at: '2026-12-16T11:00:00',
      }],
      total: 2,
    }),
  },
}))

describe('订单列表', () => {
  it('部分付款的已付金额精确到分，不四舍五入', async () => {
    render(<OrderList />)
    expect(await screen.findByText('已付 ¥150.50')).toBeInTheDocument()
  })

  it('作废的订单在付款状态里直接标明已作废，不再显示已付款', async () => {
    render(<OrderList />)
    const row = (await screen.findByText('XS-2')).closest('tr')!
    expect(within(row).getAllByText('已作废')).toHaveLength(2)
    expect(within(row).queryByText('已付款')).not.toBeInTheDocument()
  })
})
