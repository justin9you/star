/** antd 5 在 React 19 下需要适配，否则 message.xxx 和 Modal.confirm 不显示，也不报错 */
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { Modal, message } from 'antd'
import userEvent from '@testing-library/user-event'
import { render, screen, waitFor, act } from '../utils'
import PurchaseOrderList from '../../src/pages/Purchase/PurchaseOrderList'
import BrandManagement from '../../src/pages/Inventory/BrandManagement'
import { purchaseApi } from '../../src/services/purchaseApi'
import { inventoryApi } from '../../src/services/inventoryApi'
import mainSource from '../../src/main.tsx?raw'

vi.mock('../../src/services/purchaseApi', () => ({
  purchaseApi: { getOrders: vi.fn(), getOrder: vi.fn(), cancelOrder: vi.fn() },
}))
vi.mock('../../src/services/inventoryApi', () => ({
  inventoryApi: { getBrands: vi.fn(), createBrand: vi.fn(), deleteBrand: vi.fn() },
}))

const purchase = vi.mocked(purchaseApi)
const inventory = vi.mocked(inventoryApi)

beforeEach(() => {
  act(() => { message.destroy(); Modal.destroyAll() })
  purchase.getOrders.mockResolvedValue({
    items: [{ id: 7, order_no: 'JH-7', status: '已入库', total_quantity: 1, gift_quantity: 0, total_amount: 100 }], total: 1,
  } as never)
  inventory.getBrands.mockResolvedValue({ items: [], total: 0 } as never)
})

describe('提示和确认框能显示出来', () => {
  it('程序入口加载了 React 19 适配', () => {
    expect(mainSource).toContain("import './utils/antdReact19'")
  })

  it('进货单点作废会弹出确认框，确认后才作废并提示成功', async () => {
    purchase.cancelOrder.mockResolvedValue({ success: true } as never)
    render(<PurchaseOrderList />)
    await userEvent.click(await screen.findByRole('button', { name: /作\s*废/ }))
    expect(await screen.findByText(/库存将反向扣减/)).toBeInTheDocument()
    expect(purchase.cancelOrder).not.toHaveBeenCalled()
    await userEvent.click(screen.getByRole('button', { name: '确认作废' }))
    await waitFor(() => expect(purchase.cancelOrder).toHaveBeenCalledWith(7))
    expect(await screen.findByText('进货单已作废')).toBeInTheDocument()
  })
})

describe('失败时不重复提示', () => {
  it('表单没填完只在输入框下提示，不弹「操作失败」', async () => {
    render(<BrandManagement />)
    await userEvent.click(screen.getByRole('button', { name: /新\s*增|添\s*加|新建/ }))
    await userEvent.click(await screen.findByRole('button', { name: /^(确\s*定|保\s*存|OK)$/ }))
    await waitFor(() => expect(document.querySelector('.ant-form-item-explain-error')).toBeInTheDocument())
    expect(document.querySelector('.ant-message-notice')).not.toBeInTheDocument()
    expect(inventory.createBrand).not.toHaveBeenCalled()
  })
})
