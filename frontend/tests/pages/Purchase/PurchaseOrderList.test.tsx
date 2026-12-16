import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, waitFor } from '../../utils'
import userEvent from '@testing-library/user-event'
import PurchaseOrderList from '../../../src/pages/Purchase/PurchaseOrderList'
import { purchaseApi } from '../../../src/services/purchaseApi'

vi.mock('../../../src/services/purchaseApi', () => ({
  purchaseApi: {
    getOrders: vi.fn(),
    getOrder: vi.fn(),
    cancelOrder: vi.fn(),
  },
}))

// RangePicker 在 jsdom 里难以点选，换成两个按钮直接触发 onChange
vi.mock('antd', async () => {
  const actual = await vi.importActual<typeof import('antd')>('antd')
  type RangeChange = (dates: null, dateStrings: [string, string]) => void
  const RangePicker = ({ onChange }: { onChange?: RangeChange }) => (
    <span>
      <button type="button" onClick={() => onChange?.(null, ['2026-03-01', '2026-03-05'])}>选范围A</button>
      <button type="button" onClick={() => onChange?.(null, ['2026-03-10', '2026-03-10'])}>选范围B</button>
      <button type="button" onClick={() => onChange?.(null, ['', ''])}>清空范围</button>
    </span>
  )
  const DatePicker = Object.assign(actual.DatePicker, { RangePicker })
  return { ...actual, DatePicker }
})

const getOrders = vi.mocked(purchaseApi.getOrders)

function lastFilters() {
  const calls = getOrders.mock.calls
  return calls[calls.length - 1][2]
}

describe('PurchaseOrderList - 日期筛选', () => {
  beforeEach(() => {
    getOrders.mockReset()
    getOrders.mockResolvedValue({ items: [], total: 0, page: 1, page_size: 20 } as never)
  })

  it('每次选日期都用本次选的范围查询，而不是上一次的', async () => {
    const user = userEvent.setup()
    render(<PurchaseOrderList />)
    await waitFor(() => expect(getOrders).toHaveBeenCalledTimes(1))

    await user.click(screen.getByText('选范围A'))
    await waitFor(() => expect(lastFilters()).toEqual({ startDate: '2026-03-01', endDate: '2026-03-05' }))

    await user.click(screen.getByText('选范围B'))
    await waitFor(() => expect(lastFilters()).toEqual({ startDate: '2026-03-10', endDate: '2026-03-10' }))

    await user.click(screen.getByText('清空范围'))
    await waitFor(() => expect(lastFilters()).toEqual({}))
  })
})

describe('PurchaseOrderList - 详情', () => {
  const ORDER = { id: 1, order_no: 'JH-1', status: '已入库', total_quantity: 1, gift_quantity: 0, total_amount: 100, items: [] }

  it('详情加载失败时关闭弹窗，不显示上一张单的内容', async () => {
    const user = userEvent.setup()
    getOrders.mockReset()
    getOrders.mockResolvedValue({ items: [ORDER, { ...ORDER, id: 2, order_no: 'JH-2' }], total: 2 } as never)
    const getOrder = vi.mocked(purchaseApi.getOrder)
    getOrder.mockResolvedValueOnce({ data: ORDER } as never).mockRejectedValueOnce(new Error('网络错误'))
    render(<PurchaseOrderList />)

    const buttons = await screen.findAllByRole('button', { name: /详情/ })
    await user.click(buttons[0])
    expect(await screen.findByText('进货单 JH-1')).toBeVisible()
    await user.click(screen.getByRole('button', { name: 'Close' }))

    await user.click(buttons[1])
    await waitFor(() => expect(getOrder).toHaveBeenCalledTimes(2))
    await waitFor(() => expect(screen.queryByText('进货单 JH-1')).not.toBeInTheDocument())
    await waitFor(() => expect(document.querySelector('.ant-modal-wrap')).not.toBeVisible())
  })
})
