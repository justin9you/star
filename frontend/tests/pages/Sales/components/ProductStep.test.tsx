import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, waitFor } from '../../../utils'
import userEvent from '@testing-library/user-event'
import { ProductStep } from '../../../../src/pages/Sales/components/ProductStep'
import { inventoryApi } from '../../../../src/services/inventoryApi'
import type { SalesOrderState } from '../../../../src/pages/Sales/types'

vi.mock('../../../../src/services/inventoryApi', () => ({
  inventoryApi: {
    getProducts: vi.fn(),
    scanProduct: vi.fn(),
    createProduct: vi.fn(),
  },
}))

const getProducts = vi.mocked(inventoryApi.getProducts)
const scanProduct = vi.mocked(inventoryApi.scanProduct)

const EMPTY_STATE: SalesOrderState = {
  customers: [], products: [], warehouses: [], brands: [], categories: [],
  selectedCustomer: null, orderItems: [], discountAmount: 0, subsidyAmount: 0,
  orderRemark: '', oldAppliances: [],
}

function scanResult(isActive: boolean) {
  return {
    success: true,
    data: { id: 7, name: '测试冰箱', sale_price: 100, unit: '台', total_stock: 5, has_stock: true, is_active: isActive },
  } as never
}

function renderStep() {
  const onStateChange = vi.fn()
  render(
    <ProductStep state={EMPTY_STATE} onStateChange={onStateChange} onNext={vi.fn()} onPrev={vi.fn()} onProductsUpdate={vi.fn()} />
  )
  return { onStateChange, input: screen.getAllByRole('combobox')[0] }
}

describe('ProductStep - 停用商品', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    getProducts.mockResolvedValue({ items: [], total: 0 } as never)
  })

  it('搜索时只查上架商品', async () => {
    const user = userEvent.setup()
    const { input } = renderStep()

    await user.type(input, '冰')

    await waitFor(() => expect(getProducts).toHaveBeenCalledWith(1, 20, { keyword: '冰', onlyActive: true }))
  })

  it('扫到停用商品时提示且不加入订单', async () => {
    scanProduct.mockResolvedValue(scanResult(false))
    const user = userEvent.setup()
    const { input, onStateChange } = renderStep()

    await user.type(input, 'X1{Enter}')

    expect(await screen.findByText(/测试冰箱.*已停用/)).toBeInTheDocument()
    expect(onStateChange).not.toHaveBeenCalled()
  })

  it('扫到上架商品时正常加入订单', async () => {
    scanProduct.mockResolvedValue(scanResult(true))
    const user = userEvent.setup()
    const { input, onStateChange } = renderStep()

    await user.type(input, 'X1{Enter}')

    await waitFor(() => expect(onStateChange).toHaveBeenCalledWith(
      { orderItems: [expect.objectContaining({ product_id: 7, quantity: 1 })] }
    ))
  })
})
