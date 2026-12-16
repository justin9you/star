import { useState } from 'react'
import { message } from 'antd'
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, waitFor, within, fireEvent, act } from '../utils'
import userEvent from '@testing-library/user-event'
import PurchaseOrder from '../../src/pages/Purchase/PurchaseOrder'
import { ProductStep } from '../../src/pages/Sales/components/ProductStep'
import { inventoryApi } from '../../src/services/inventoryApi'
import type { SalesOrderState } from '../../src/pages/Sales/types'

vi.mock('../../src/services/inventoryApi', () => ({
  inventoryApi: { getProducts: vi.fn(), scanProduct: vi.fn(), createProduct: vi.fn(), getWarehouses: vi.fn() },
}))

const api = vi.mocked(inventoryApi)
const product = (id: number, name: string) => ({
  id, name, unit: '台', purchase_price: 50, sale_price: 100, has_stock: true, is_active: true,
})
const FRIDGE = product(1, '海尔冰箱')
const WASHER = product(2, '海尔洗衣机')
const OTHER = product(9, '无关商品')

const INITIAL: SalesOrderState = {
  customers: [], products: [], warehouses: [], brands: [], categories: [],
  selectedCustomer: null, orderItems: [], discountAmount: 0, subsidyAmount: 0, orderRemark: '', oldAppliances: [],
}

function SalesHarness() {
  const [state, setState] = useState(INITIAL)
  const update = (u: Partial<SalesOrderState>) => setState(prev => ({ ...prev, ...u }))
  return <ProductStep state={state} onStateChange={update} onNext={vi.fn()} onPrev={vi.fn()} onProductsUpdate={products => update({ products })} />
}

const input = () => document.querySelector<HTMLInputElement>('.scan-add-search input')!
/** 已加入单据的商品：名称 → 数量 */
const added = () => Object.fromEntries(
  [...document.querySelectorAll<HTMLElement>('tbody tr.ant-table-row')].map(row => [
    row.querySelector('td')!.textContent, within(row).getAllByRole('spinbutton').at(-1)!.getAttribute('value'),
  ])
)

const pressEnter = () => {
  const key = { key: 'Enter', code: 'Enter', keyCode: 13 }
  fireEvent.keyDown(input(), key)
  fireEvent.keyUp(input(), key)
}

const after = <T,>(ms: number, value: T) => new Promise<T>(resolve => setTimeout(() => resolve(value), ms))

// 提示挂在页面外层，不随组件卸载，要手动清掉，否则会认成本条测试的提示
beforeEach(() => act(async () => { message.destroy() }))

describe.each([
  ['销售开单', SalesHarness],
  ['进货单', PurchaseOrder],
])('%s - 扫码和搜索商品', (_name, Page) => {
  beforeEach(() => {
    Object.values(api).forEach(fn => fn.mockReset())
    api.getWarehouses.mockResolvedValue({ items: [{ id: 1, name: '主仓', type: '主仓', status: true }], total: 1 } as never)
    api.getProducts.mockResolvedValue({ items: [], total: 0 } as never)
    api.scanProduct.mockRejectedValue(new Error('404'))
  })

  it('按一次回车只查一次条码', async () => {
    api.scanProduct.mockResolvedValue({ data: FRIDGE } as never)
    render(<Page />)
    await userEvent.type(input(), 'X1{Enter}')
    await waitFor(() => expect(added()).toEqual({ 海尔冰箱: '1' }))
    expect(api.scanProduct).toHaveBeenCalledTimes(1)
  })

  it('回车时按当前输入的内容查，不用之前残留的结果', async () => {
    // 输入第一个字时的结果先回来；输完整名称后的结果还没回来就按了回车
    api.getProducts.mockImplementation(((_p: number, _s: number, f: { keyword: string }) =>
      f.keyword === '海尔冰箱' ? after(80, { items: [FRIDGE], total: 1 }) : after(0, { items: [OTHER], total: 1 })) as never)
    render(<Page />)
    fireEvent.change(input(), { target: { value: '海' } })
    await waitFor(() => expect(api.getProducts).toHaveBeenCalled())
    await after(30, null)
    fireEvent.change(input(), { target: { value: '海尔冰箱' } })
    pressEnter()
    await waitFor(() => expect(added()).toEqual({ 海尔冰箱: '1' }))
  })

  it('用方向键选中第二个再回车，只加入选中的那个', async () => {
    api.getProducts.mockResolvedValue({ items: [FRIDGE, WASHER], total: 2 } as never)
    render(<Page />)
    await userEvent.type(input(), '海尔')
    await screen.findAllByText(/海尔洗衣机/)
    const press = (key: string, keyCode: number) => {
      fireEvent.keyDown(input(), { key, code: key, keyCode, which: keyCode })
      fireEvent.keyUp(input(), { key, code: key, keyCode, which: keyCode })
    }
    press('ArrowDown', 40)
    press('ArrowDown', 40)
    expect(document.querySelector('.ant-select-item-option-active')).toHaveTextContent('海尔洗衣机')
    press('Enter', 13)
    await after(150, null)
    expect(added()).toEqual({ 海尔洗衣机: '1' })
  })

  it('连续快速扫两个商品，两个都会加入', async () => {
    api.scanProduct.mockImplementation(((code: string) => after(60, { data: code === 'A' ? FRIDGE : WASHER })) as never)
    render(<Page />)
    for (const code of ['A', 'B']) {
      fireEvent.change(input(), { target: { value: code } })
      pressEnter()
    }
    await after(200, null)
    expect(added()).toEqual({ 海尔冰箱: '1', 海尔洗衣机: '1' })
  })

  it('搜到多个商品时按回车，列表保持打开供选择', async () => {
    api.getProducts.mockResolvedValue({ items: [FRIDGE, WASHER], total: 2 } as never)
    render(<Page />)
    await userEvent.type(input(), '海尔')
    await screen.findAllByText(/海尔洗衣机/)
    pressEnter()
    expect(await screen.findByText('找到 2 个商品，请从列表中选择')).toBeInTheDocument()
    await after(300, null)
    expect(document.querySelector('.ant-select-dropdown')).not.toHaveClass('ant-select-dropdown-hidden')
    await userEvent.click(document.querySelectorAll('.ant-select-item-option')[1])
    expect(added()).toEqual({ 海尔洗衣机: '1' })
    await waitFor(() => expect(document.querySelector('.ant-select-dropdown:not(.ant-select-dropdown-hidden)')).toBeNull())
  })

  it('扫到几个商品共用的条形码时不自动加，列出来让用户选', async () => {
    api.scanProduct.mockResolvedValue({ data: { ...FRIDGE, same_code_count: 2 } } as never)
    api.getProducts.mockResolvedValue({ items: [FRIDGE, WASHER], total: 2 } as never)
    render(<Page />)
    fireEvent.change(input(), { target: { value: '690001' } })
    pressEnter()
    expect(await screen.findByText('找到 2 个商品，请从列表中选择')).toBeInTheDocument()
    expect(added()).toEqual({})
    await userEvent.click(document.querySelectorAll('.ant-select-item-option')[1])
    expect(added()).toEqual({ 海尔洗衣机: '1' })
  })

  it('数量只能是整数', async () => {
    api.scanProduct.mockResolvedValue({ data: FRIDGE } as never)
    render(<Page />)
    await userEvent.type(input(), 'X1{Enter}')
    await waitFor(() => expect(added()).toEqual({ 海尔冰箱: '1' }))
    const quantity = [...document.querySelectorAll<HTMLInputElement>('tbody tr.ant-table-row input')].at(-1)!
    fireEvent.change(quantity, { target: { value: '2.4' } })
    fireEvent.blur(quantity)
    expect(added()).toEqual({ 海尔冰箱: '2' })
  })
})

describe('进货单 - 默认入库仓库', () => {
  beforeEach(() => Object.values(api).forEach(fn => fn.mockReset()))

  it('默认选启用的主仓，而不是最新建的旧货仓', async () => {
    api.getWarehouses.mockResolvedValue({
      items: [
        { id: 3, name: '旧货仓库', type: '旧货专用仓', status: true },
        { id: 2, name: '停用主仓', type: '主仓', status: false },
        { id: 1, name: '主仓库', type: '主仓', status: true },
      ], total: 3,
    } as never)
    render(<PurchaseOrder />)
    expect(await screen.findByTitle('主仓库')).toBeInTheDocument()
  })
})

describe('进货单 - 停用商品', () => {
  beforeEach(() => {
    Object.values(api).forEach(fn => fn.mockReset())
    api.getWarehouses.mockResolvedValue({ items: [{ id: 1, name: '主仓', type: '主仓', status: true }], total: 1 } as never)
    api.getProducts.mockResolvedValue({ items: [], total: 0 } as never)
    api.scanProduct.mockRejectedValue(new Error('404'))
  })

  it('扫到停用商品时提醒，不加入进货单', async () => {
    api.scanProduct.mockResolvedValue({ data: { ...FRIDGE, is_active: false } } as never)
    render(<PurchaseOrder />)
    await userEvent.type(input(), 'X1{Enter}')
    expect(await screen.findByText(/海尔冰箱.*已停用，不能进货/)).toBeInTheDocument()
    expect(added()).toEqual({})
  })

  it('搜索结果里标明已停用，选中时提醒，不加入进货单', async () => {
    const disabled = { ...WASHER, is_active: undefined, status: false }
    api.getProducts.mockResolvedValue({ items: [{ ...FRIDGE, status: true }, disabled], total: 2 } as never)
    render(<PurchaseOrder />)
    await userEvent.type(input(), '海尔')
    const option = (await screen.findByText('已停用')).closest('.ant-select-item-option')!
    expect(option).toHaveTextContent('海尔洗衣机')
    await userEvent.click(option)
    expect(await screen.findByText(/海尔洗衣机.*已停用，不能进货/)).toBeInTheDocument()
    expect(added()).toEqual({})
  })
})
