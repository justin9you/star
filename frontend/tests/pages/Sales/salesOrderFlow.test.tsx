import { describe, it, expect, vi, beforeEach } from 'vitest'
import { useState } from 'react'
import { App } from 'antd'
import userEvent from '@testing-library/user-event'
import { render, screen, waitFor, fireEvent, act } from '../../utils'
import { CustomerStep } from '../../../src/pages/Sales/components/CustomerStep'
import { ConfirmStep } from '../../../src/pages/Sales/components/ConfirmStep'
import { salesApi } from '../../../src/services/salesApi'
import type { SalesOrderState } from '../../../src/pages/Sales/types'

vi.mock('../../../src/services/salesApi', () => ({
  salesApi: { getCustomers: vi.fn(), createCustomer: vi.fn(), createOrder: vi.fn() },
}))
const api = vi.mocked(salesApi)

const customer = (id: number, name: string) => ({
  id, name, phone: `1380000000${id}`, province: '江苏省', city: '苏州市', district: '吴中区', town: '临湖镇', created_at: '',
})
const ZHANG = customer(1, '张三')
const LI = customer(2, '李四')
const after = (ms: number) => new Promise(resolve => setTimeout(resolve, ms))

const BASE: SalesOrderState = {
  customers: [ZHANG, LI], products: [], warehouses: [], brands: [], categories: [],
  selectedCustomer: null,
  orderItems: [{ key: 'a', product_id: 1, product_name: '冰箱', quantity: 1, unit_price: 200, unit: '台', subtotal: 200 }],
  discountAmount: 0, subsidyAmount: 0, orderRemark: '', oldAppliances: [],
}

function Harness({ step, initial = {} }: { step: 'customer' | 'confirm'; initial?: Partial<SalesOrderState> }) {
  const [state, setState] = useState<SalesOrderState>({ ...BASE, ...initial })
  const update = (u: Partial<SalesOrderState>) => setState(prev => ({ ...prev, ...u }))
  const props = { state, onStateChange: update, onNext: vi.fn(), onPrev: vi.fn() }
  return (
    <App>
      {step === 'customer' && <CustomerStep {...props} onCustomersUpdate={customers => update({ customers })} />}
      <ConfirmStep {...props} />
      <output data-testid="customers">{state.customers.map(c => c.name).join(',')}</output>
    </App>
  )
}

const search = (text: string) => fireEvent.change(screen.getAllByRole('combobox')[0], { target: { value: text } })
/** 确认页的「客户」一栏 */
const confirmedCustomer = () => document.querySelector('.ant-descriptions-item-content')!.textContent

beforeEach(() => {
  Object.values(api).forEach(fn => fn.mockReset())
})

describe('开单 - 选择客户', () => {
  it('选好客户后再搜别人，已选客户仍然显示', async () => {
    api.getCustomers.mockResolvedValue({ items: [LI], total: 1 } as never)
    render(<Harness step="customer" initial={{ selectedCustomer: ZHANG }} />)
    search('李')
    await waitFor(() => expect(api.getCustomers).toHaveBeenCalled())
    await after(20)
    expect(confirmedCustomer()).toBe('张三')
    expect(screen.queryByText(/请先搜索选择客户/)).not.toBeInTheDocument()
  })

  it('从列表选中客户后，确认页显示这个客户', async () => {
    api.getCustomers.mockResolvedValue({ items: [ZHANG, LI], total: 2 } as never)
    render(<Harness step="customer" />)
    search('李')
    await userEvent.click(await screen.findByText('李四 - 13800000002'))
    expect(confirmedCustomer()).toBe('李四')
  })

  it('清空搜索词后恢复完整列表', async () => {
    api.getCustomers.mockImplementation((async (_p: number, _s: number, keyword?: string) =>
      keyword ? { items: [LI], total: 1 } : { items: [ZHANG, LI], total: 2 }) as never)
    render(<Harness step="customer" />)
    search('李')
    await waitFor(() => expect(screen.queryByText('张三 - 13800000001')).not.toBeInTheDocument())
    search('')
    expect(await screen.findByText('张三 - 13800000001')).toBeInTheDocument()
  })

  it('先发后到的旧搜索结果不会覆盖新结果', async () => {
    const reply: Record<string, (value: unknown) => void> = {}
    api.getCustomers.mockImplementation(((_p: number, _s: number, keyword: string) =>
      new Promise(resolve => { reply[keyword] = resolve })) as never)
    render(<Harness step="customer" initial={{ customers: [] }} />)
    search('张')
    search('李')
    await act(async () => { reply['李']({ items: [LI], total: 1 }) })
    await act(async () => { reply['张']({ items: [ZHANG], total: 1 }) })
    expect(screen.getByTestId('customers')).toHaveTextContent(/^李四$/)
  })

  it('新建客户成功但刷新列表失败时，仍然选中新客户，不提示失败', async () => {
    api.createCustomer.mockResolvedValue({ success: true, data: { id: 3, name: '王五' } } as never)
    api.getCustomers.mockRejectedValue(new Error('网络错误'))
    render(<Harness step="customer" />)
    fireEvent.mouseDown(screen.getAllByRole('combobox')[0])
    await userEvent.click(await screen.findByText(/新增客户/, { selector: '.customer-add-footer' }))
    await userEvent.type(await screen.findByPlaceholderText('请输入客户姓名'), '王五')
    await userEvent.type(screen.getByPlaceholderText('请输入联系电话'), '13900000000')
    await userEvent.click(screen.getByRole('button', { name: /^添\s*加$/ }))
    await waitFor(() => expect(confirmedCustomer()).toBe('王五'))
    expect(screen.queryByText('添加失败')).not.toBeInTheDocument()
  })
})

describe('开单 - 确认页金额', () => {
  const selected = { selectedCustomer: ZHANG }
  const submit = () => screen.getByRole('button', { name: /确认开单/ })

  it('优惠加国补超过商品总额时说明原因，不能提交', () => {
    render(<Harness step="confirm" initial={{ ...selected, discountAmount: 300 }} />)
    expect(screen.getByText(/之和超过商品总额/)).toBeInTheDocument()
    expect(submit()).toBeDisabled()
  })

  it('刚好抵完（含小数误差）时可以提交', () => {
    const orderItems = [{ ...BASE.orderItems[0], unit_price: 0.3, subtotal: 0.3 }]
    render(<Harness step="confirm" initial={{ ...selected, orderItems, discountAmount: 0.1, subsidyAmount: 0.2 }} />)
    expect(screen.getByText('¥0.00')).toBeInTheDocument()
    expect(submit()).toBeEnabled()
  })

  it('旧电器抵扣价从客户实付里扣，并单独列出', () => {
    const oldAppliances = [{ category: '旧冰箱', recycle_price: 30 }, { category: '旧空调', recycle_price: 20.5 }, { category: '旧电视' }]
    render(<Harness step="confirm" initial={{ ...selected, oldAppliances, discountAmount: 10, subsidyAmount: 40 }} />)
    expect(screen.getByText('旧电器抵扣').parentElement).toHaveTextContent('-¥50.50')
    expect(screen.getByText('客户实付').parentElement).toHaveTextContent('¥99.50')
  })

  it('没有旧电器时不显示抵扣一行', () => {
    render(<Harness step="confirm" initial={selected} />)
    expect(screen.queryByText('旧电器抵扣')).not.toBeInTheDocument()
  })

  it('抵扣价超过商品总额时说明原因，不能提交', () => {
    render(<Harness step="confirm" initial={{ ...selected, oldAppliances: [{ category: '旧冰箱', recycle_price: 201 }] }} />)
    expect(screen.getByText(/旧电器抵扣之和超过商品总额/)).toBeInTheDocument()
    expect(submit()).toBeDisabled()
  })
})
