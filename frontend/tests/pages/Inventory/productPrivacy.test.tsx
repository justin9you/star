/** 商品编辑窗口：隐私模式（客户在场）下不显示进货价，保存时也不能改动它 */
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { Modal, message } from 'antd'
import userEvent from '@testing-library/user-event'
import { render, screen, waitFor, act } from '../../utils'
import ProductManagement from '../../../src/pages/Inventory/ProductManagement'
import { inventoryApi } from '../../../src/services/inventoryApi'
import { usePrivacyStore } from '../../../src/stores/privacyStore'

vi.mock('../../../src/services/inventoryApi', () => ({
  inventoryApi: {
    getProducts: vi.fn(), getBrands: vi.fn(), getCategories: vi.fn(), updateProduct: vi.fn(), createProduct: vi.fn(),
  },
}))

const api = vi.mocked(inventoryApi)
const FRIDGE = {
  id: 1, name: '海尔冰箱', brand_id: 1, category_id: 1, unit: '台', purchase_price: 2345, sale_price: 3000, status: true,
}

const setPrivacy = (isPrivacyMode: boolean) => act(() => { usePrivacyStore.setState({ isPrivacyMode }) })
const visibleContent = () => document.body.textContent + [...document.querySelectorAll('input')].map(i => i.value).join('|')
const openEdit = async () => {
  render(<ProductManagement />)
  await userEvent.click(await screen.findByRole('button', { name: /编\s*辑/ }))
  expect(await screen.findByText('编辑商品')).toBeInTheDocument()
}
const save = async () => {
  await userEvent.click(screen.getByRole('button', { name: /^确\s*定$/ }))
  await waitFor(() => expect(api.updateProduct).toHaveBeenCalled())
  return api.updateProduct.mock.calls[0][1]
}

beforeEach(() => {
  Object.values(api).forEach(fn => fn.mockReset())
  act(() => { message.destroy(); Modal.destroyAll() })
  api.getProducts.mockResolvedValue({ items: [FRIDGE], total: 1 } as never)
  api.getBrands.mockResolvedValue({ items: [{ id: 1, name: '海尔' }], total: 1 } as never)
  api.getCategories.mockResolvedValue({ items: [{ id: 1, name: '冰箱' }], total: 1 } as never)
  api.updateProduct.mockResolvedValue({ success: true } as never)
})

describe('商品编辑窗口的进货价', () => {
  it('隐私模式不显示，保存时不提交进货价，其他内容照常保存', async () => {
    setPrivacy(true)
    await openEdit()
    expect(visibleContent()).not.toContain('2345')
    expect(screen.getByText('***')).toBeInTheDocument()

    const values = await save()
    expect(values).not.toHaveProperty('purchase_price')
    expect(values).toMatchObject({ name: '海尔冰箱', sale_price: 3000 })
  })

  it('隐私模式下能看出还没填进价', async () => {
    api.getProducts.mockResolvedValue({ items: [{ ...FRIDGE, purchase_price: 0 }], total: 1 } as never)
    setPrivacy(true)
    await openEdit()
    expect(screen.getByText('未填进价')).toBeInTheDocument()
  })

  it('复盘模式照常显示和保存', async () => {
    setPrivacy(false)
    await openEdit()
    expect(screen.getByLabelText('进货价')).toHaveValue('2345.00')
    expect(await save()).toMatchObject({ purchase_price: 2345 })
  })

  it('隐私模式下新增商品仍要填进货价', async () => {
    setPrivacy(true)
    render(<ProductManagement />)
    await userEvent.click(await screen.findByRole('button', { name: /新\s*增/ }))
    expect(await screen.findByLabelText('进货价')).toHaveValue('')
  })
})
