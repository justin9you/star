import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { render, screen, fireEvent, waitFor, act } from '@testing-library/react'
import InventoryReport from '../../../src/pages/Report/InventoryReport'
import { reportApi } from '../../../src/services/reportApi'
import { inventoryApi } from '../../../src/services/inventoryApi'

vi.mock('../../../src/services/reportApi', () => ({
  reportApi: { getInventoryReport: vi.fn(), exportReport: vi.fn() },
}))
vi.mock('../../../src/services/inventoryApi', () => ({
  inventoryApi: { getWarehouses: vi.fn() },
}))

const getReport = vi.mocked(reportApi.getInventoryReport)
const exportReport = vi.mocked(reportApi.exportReport)

const row = (name: string) => ({
  product_id: 1, product_name: name, brand_name: '', category_name: '',
  warehouse_name: 'W', quantity: 5, min_quantity: 1, is_low_stock: false,
})

const chooseWarehouse = async (name: string) => {
  fireEvent.mouseDown(screen.getByRole('combobox'))
  fireEvent.click(await screen.findByText(name, { selector: '.ant-select-item-option-content' }))
}

describe('库存报表', () => {
  beforeEach(() => {
    getReport.mockReset().mockResolvedValue({ data: [] } as never)
    exportReport.mockReset().mockResolvedValue(new Blob(['x']))
    vi.mocked(inventoryApi.getWarehouses).mockReset().mockResolvedValue({
      items: [{ id: 1, name: '主仓' }, { id: 2, name: '分仓' }], total: 2,
    } as never)
    window.URL.createObjectURL = vi.fn(() => 'blob:x')
    window.URL.revokeObjectURL = vi.fn()
    vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})
  })
  afterEach(() => {
    vi.useRealTimers()
  })

  it('选择仓库后立即按该仓库查询', async () => {
    render(<InventoryReport />)
    await chooseWarehouse('分仓')
    await waitFor(() => expect(getReport).toHaveBeenLastCalledWith(2))
  })

  it('先发后到的旧结果不会覆盖当前仓库的数据', async () => {
    const reply: Record<string, (v: unknown) => void> = {}
    getReport.mockImplementation(((id?: number) =>
      new Promise(resolve => { reply[String(id)] = resolve })) as never)
    render(<InventoryReport />)
    await chooseWarehouse('分仓')
    await act(async () => { reply['2']?.({ data: [row('分仓商品')] }) })
    await act(async () => { reply['undefined']({ data: [row('全部商品')] }) })
    expect(screen.getByText('分仓商品')).toBeInTheDocument()
    expect(screen.queryByText('全部商品')).not.toBeInTheDocument()
  })

  it('导出时带上当前选中的仓库', async () => {
    render(<InventoryReport />)
    await chooseWarehouse('分仓')
    fireEvent.click(screen.getByRole('button', { name: /导出报表/ }))
    await waitFor(() => expect(exportReport).toHaveBeenCalled())
    expect(exportReport.mock.calls[0][4]).toBe(2)
  })

  it('凌晨导出时文件日期用本地日期', async () => {
    vi.useFakeTimers({ toFake: ['Date'] })
    vi.setSystemTime(new Date(2026, 11, 16, 1, 30))
    render(<InventoryReport />)
    fireEvent.click(screen.getByRole('button', { name: /导出报表/ }))
    await waitFor(() => expect(exportReport).toHaveBeenCalled())
    expect(exportReport.mock.calls[0][0]).toBe('2026-12-16')
  })
})
