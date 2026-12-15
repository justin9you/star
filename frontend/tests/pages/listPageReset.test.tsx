import { describe, it, expect, vi, beforeEach } from 'vitest'
import type { ComponentType } from 'react'
import { render, screen, waitFor, fireEvent } from '../utils'
import userEvent from '@testing-library/user-event'
import BrandManagement from '../../src/pages/Inventory/BrandManagement'
import InventoryList from '../../src/pages/Inventory/InventoryList'
import ProductManagement from '../../src/pages/Inventory/ProductManagement'
import CustomerManagement from '../../src/pages/Sales/CustomerManagement'
import OrderList from '../../src/pages/Sales/OrderList'
import { inventoryApi } from '../../src/services/inventoryApi'
import { salesApi } from '../../src/services/salesApi'

vi.mock('../../src/services/inventoryApi', () => ({
  inventoryApi: {
    getBrands: vi.fn(),
    getCategories: vi.fn(),
    getWarehouses: vi.fn(),
    getInventory: vi.fn(),
    getProducts: vi.fn(),
  },
}))
vi.mock('../../src/services/salesApi', () => ({
  salesApi: { getCustomers: vi.fn(), getOrders: vi.fn() },
}))

const THREE_PAGES = { items: [], total: 45 }
const WAREHOUSES = { items: [{ id: 3, name: '分店仓' }], total: 1 }

type ListApi = ReturnType<typeof vi.fn>
const asMock = (fn: unknown) => fn as ListApi

async function openSecondPage(Page: ComponentType, api: ListApi) {
  const user = userEvent.setup()
  render(<Page />)
  await user.click(await screen.findByTitle('2'))
  await waitFor(() => expect(api.mock.lastCall?.[0]).toBe(2))
  api.mockClear()
  return user
}

/** 改条件后只应多发一次请求，且查的是第 1 页 */
async function expectSingleFirstPageRequest(api: ListApi) {
  await waitFor(() => expect(api).toHaveBeenCalled())
  await new Promise(resolve => setTimeout(resolve, 50))
  expect(api.mock.calls.map(call => call[0])).toEqual([1])
}

async function chooseOption(comboboxIndex: number, label: string) {
  fireEvent.mouseDown(screen.getAllByRole('combobox')[comboboxIndex])
  const option = await waitFor(() => {
    const found = [...document.querySelectorAll('.ant-select-item-option')].find(o => o.textContent === label)
    if (!found) throw new Error(`没有选项 ${label}`)
    return found
  })
  fireEvent.click(option)
}

describe('列表页修改搜索或筛选条件后回到第 1 页', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    for (const fn of [inventoryApi.getBrands, inventoryApi.getCategories, inventoryApi.getInventory,
      inventoryApi.getProducts, salesApi.getCustomers, salesApi.getOrders]) {
      asMock(fn).mockResolvedValue(THREE_PAGES)
    }
    asMock(inventoryApi.getWarehouses).mockResolvedValue(WAREHOUSES)
  })

  it.each([
    ['品牌', BrandManagement, inventoryApi.getBrands, '搜索品牌'],
    ['库存', InventoryList, inventoryApi.getInventory, '搜索商品名称'],
    ['商品', ProductManagement, inventoryApi.getProducts, '搜索商品名称/二维码/条形码'],
    ['客户', CustomerManagement, salesApi.getCustomers, '搜索姓名/电话'],
    ['销售订单', OrderList, salesApi.getOrders, '搜索订单号'],
  ] as [string, ComponentType, unknown, string][])('%s：搜索', async (_name, Page, fn, placeholder) => {
    const api = asMock(fn)
    const user = await openSecondPage(Page, api)

    await user.type(screen.getByPlaceholderText(placeholder), '海{Enter}')

    await expectSingleFirstPageRequest(api)
  })

  it('库存：仅看库存不足', async () => {
    const api = asMock(inventoryApi.getInventory)
    const user = await openSecondPage(InventoryList, api)

    await user.click(screen.getByText('仅看库存不足'))

    await expectSingleFirstPageRequest(api)
  })

  it('库存：关闭“库存不足”提示条', async () => {
    const api = asMock(inventoryApi.getInventory)
    const user = userEvent.setup()
    render(<InventoryList />)
    await user.click(await screen.findByText('仅看库存不足'))
    await user.click(await screen.findByTitle('2'))
    await waitFor(() => expect(api.mock.lastCall?.[0]).toBe(2))
    api.mockClear()

    await user.click(document.querySelector('.ant-alert-close-icon')!)

    await expectSingleFirstPageRequest(api)
  })

  it('库存：选择仓库', async () => {
    const api = asMock(inventoryApi.getInventory)
    await openSecondPage(InventoryList, api)

    await chooseOption(0, '分店仓')

    await expectSingleFirstPageRequest(api)
  })

  it.each([
    ['付款状态', 0, '已付款'],
    ['订单状态', 1, '已作废'],
  ])('销售订单：%s', async (_name, index, label) => {
    const api = asMock(salesApi.getOrders)
    await openSecondPage(OrderList, api)

    await chooseOption(index, label)

    await expectSingleFirstPageRequest(api)
  })

  it('销售订单：清空日期', async () => {
    const api = asMock(salesApi.getOrders)
    const user = await openSecondPage(OrderList, api)

    await user.click(document.querySelector('.ant-picker-clear')!)

    await expectSingleFirstPageRequest(api)
  })
})
