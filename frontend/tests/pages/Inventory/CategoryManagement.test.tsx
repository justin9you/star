import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, waitFor, fireEvent } from '../../utils'
import CategoryManagement from '../../../src/pages/Inventory/CategoryManagement'
import { inventoryApi } from '../../../src/services/inventoryApi'

vi.mock('../../../src/services/inventoryApi', () => ({
  inventoryApi: { getCategories: vi.fn(), updateCategory: vi.fn() },
}))

const CATEGORIES = [
  { id: 1, name: '大家电', code: 'T', parent_id: null, sort: 0, status: true },
  { id: 2, name: '冰箱', code: 'M', parent_id: 1, sort: 0, status: true },
]
const update = vi.mocked(inventoryApi.updateCategory)

const openEdit = async (index: number) => {
  render(<CategoryManagement />)
  fireEvent.click((await screen.findAllByRole('button', { name: /编辑/ }))[index])
  await screen.findByText('编辑类型')
}

describe('类型管理 - 父级类型', () => {
  beforeEach(() => {
    vi.mocked(inventoryApi.getCategories).mockReset().mockResolvedValue({ items: CATEGORIES, total: 2 } as never)
    update.mockReset().mockResolvedValue({} as never)
  })

  it('清除父级后保存，明确告诉后端改为顶级分类', async () => {
    await openEdit(1)
    fireEvent.mouseDown(document.querySelector('.ant-select-clear')!)
    fireEvent.click(screen.getByRole('button', { name: /确\s*定/ }))
    await waitFor(() => expect(update).toHaveBeenCalled())
    expect(update.mock.calls[0][1]).toHaveProperty('parent_id', null)
  })

  it('可选的父级里不包含正在编辑的类型自己', async () => {
    await openEdit(0)
    fireEvent.mouseDown(document.querySelector('.ant-modal .ant-select-selector')!)
    await waitFor(() => expect(document.querySelector('.ant-select-dropdown')).toBeInTheDocument())
    expect(document.querySelectorAll('.ant-select-dropdown .ant-select-tree-title')).toHaveLength(0)
  })
})
