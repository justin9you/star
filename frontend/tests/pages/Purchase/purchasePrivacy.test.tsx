/** 进价：隐私模式（客户在场）下进货相关页面都不显示；作废后的进价恢复提示 */
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { Modal, message } from 'antd'
import userEvent from '@testing-library/user-event'
import { render, screen, waitFor, act } from '../../utils'
import PurchaseOrder from '../../../src/pages/Purchase/PurchaseOrder'
import PurchaseOrderList from '../../../src/pages/Purchase/PurchaseOrderList'
import { purchaseApi } from '../../../src/services/purchaseApi'
import { inventoryApi } from '../../../src/services/inventoryApi'
import { usePrivacyStore } from '../../../src/stores/privacyStore'

vi.mock('../../../src/services/purchaseApi', () => ({
  purchaseApi: { getOrders: vi.fn(), getOrder: vi.fn(), cancelOrder: vi.fn(), createOrder: vi.fn() },
}))
vi.mock('../../../src/services/inventoryApi', () => ({
  inventoryApi: { getProducts: vi.fn(), scanProduct: vi.fn(), getWarehouses: vi.fn() },
}))

const purchase = vi.mocked(purchaseApi)
const inventory = vi.mocked(inventoryApi)

const FRIDGE = { id: 1, name: '海尔冰箱', unit: '台', purchase_price: 2345, sale_price: 3000, is_active: true }
const ORDER = {
  id: 7, order_no: 'JH-7', status: '已入库', total_quantity: 1, gift_quantity: 0, total_amount: 2345,
  items: [{ id: 1, product_name: '海尔冰箱', quantity: 1, unit_price: 2345, subtotal: 2345, is_gift: false }],
}

const setPrivacy = (isPrivacyMode: boolean) => act(() => { usePrivacyStore.setState({ isPrivacyMode }) })
const input = () => document.querySelector<HTMLInputElement>('.scan-add-search input')!
/** 页面上的文字和输入框里的值 */
const visibleContent = () => document.body.textContent + [...document.querySelectorAll('input')].map(i => i.value).join('|')

beforeEach(() => {
  // 不用 vi.resetAllMocks：会把 setup.ts 里的 matchMedia 也清掉
  ;[...Object.values(purchase), ...Object.values(inventory)].forEach(fn => fn.mockReset())
  act(() => { message.destroy(); Modal.destroyAll() })
  inventory.getWarehouses.mockResolvedValue({ items: [{ id: 1, name: '主仓', type: '主仓', status: true }], total: 1 } as never)
  inventory.getProducts.mockResolvedValue({ items: [FRIDGE], total: 1 } as never)
  inventory.scanProduct.mockResolvedValue({ data: FRIDGE } as never)
  purchase.getOrders.mockResolvedValue({ items: [ORDER], total: 1 } as never)
  purchase.getOrder.mockResolvedValue({ data: ORDER } as never)
})

describe('创建进货单', () => {
  const scan = async () => {
    render(<PurchaseOrder />)
    await userEvent.type(input(), 'X1{Enter}')
    await waitFor(() => expect(document.querySelector('tbody tr.ant-table-row')).toBeInTheDocument())
  }

  it('隐私模式不显示进价，仍按商品进价入库', async () => {
    setPrivacy(true)
    await scan()
    expect(visibleContent()).not.toContain('2345')
    expect(screen.getByText(/进价已隐藏/)).toBeInTheDocument()

    await userEvent.click(screen.getByRole('button', { name: '确认入库' }))
    await waitFor(() => expect(purchase.createOrder).toHaveBeenCalled())
    expect(purchase.createOrder.mock.calls[0][0].items[0].unit_price).toBe(2345)
  })

  it('隐私模式下搜索结果不显示进价', async () => {
    setPrivacy(true)
    render(<PurchaseOrder />)
    await userEvent.type(input(), '海尔')
    await waitFor(() => expect(document.querySelector('.ant-select-item-option')).toBeInTheDocument())
    expect(visibleContent()).not.toContain('2345')
  })

  it('隐私模式下能看出哪个商品还没填进价', async () => {
    setPrivacy(true)
    inventory.scanProduct.mockResolvedValue({ data: { ...FRIDGE, purchase_price: 0 } } as never)
    await scan()
    expect(screen.getByText('未填进价')).toBeInTheDocument()
  })

  it('复盘模式照常显示并能修改', async () => {
    setPrivacy(false)
    await scan()
    expect(visibleContent()).toContain('2345.00')
    expect(screen.queryByText(/进价已隐藏/)).not.toBeInTheDocument()
  })
})

describe('进货单列表和详情', () => {
  const openDetail = async () => {
    render(<PurchaseOrderList />)
    await userEvent.click(await screen.findByRole('button', { name: /详情/ }))
    await screen.findByText('海尔冰箱')
  }

  it('隐私模式不显示金额', async () => {
    setPrivacy(true)
    await openDetail()
    expect(visibleContent()).not.toContain('2345')
  })

  it('复盘模式照常显示', async () => {
    setPrivacy(false)
    await openDetail()
    expect(screen.getAllByText('¥2345.00')).toHaveLength(4) // 列表总金额、详情总金额、单价、小计
  })
})

describe('作废后的进价提示', () => {
  const cancel = async (data?: object) => {
    purchase.cancelOrder.mockResolvedValue({ success: true, data } as never)
    render(<PurchaseOrderList />)
    await userEvent.click(await screen.findByRole('button', { name: /作\s*废/ }))
    await userEvent.click(await screen.findByRole('button', { name: '确认作废' }))
  }

  it('说明哪些商品的进价恢复了', async () => {
    await cancel({ price_restored: ['海尔冰箱', '海尔洗衣机'], price_unknown: [] })
    expect(await screen.findByText('进货单已作废，进价已恢复：海尔冰箱、海尔洗衣机')).toBeInTheDocument()
  })

  it('旧单没有记录时提醒去核对进价', async () => {
    await cancel({ price_restored: [], price_unknown: ['海尔冰箱'] })
    expect(await screen.findByText('进货单已作废')).toBeInTheDocument()
    expect(await screen.findByText(/海尔冰箱.*没有记录进货前的进价.*核对/)).toBeInTheDocument()
  })
})
