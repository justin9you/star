import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, fireEvent } from '../../utils'
import CustomerManagement from '../../../src/pages/Sales/CustomerManagement'
import { salesApi } from '../../../src/services/salesApi'

vi.mock('../../../src/services/salesApi', () => ({ salesApi: { getCustomers: vi.fn() } }))

const nameInput = () => screen.getByPlaceholderText('请输入客户姓名')
const contactInput = () => screen.getByPlaceholderText('请输入联系人')
const typeName = (text: string) => fireEvent.change(nameInput(), { target: { value: text } })

describe('新增客户 - 联系人跟随姓名', () => {
  beforeEach(async () => {
    vi.mocked(salesApi.getCustomers).mockReset().mockResolvedValue({ items: [], total: 0 } as never)
    render(<CustomerManagement />)
    fireEvent.click(screen.getByRole('button', { name: /新增客户/ }))
    await screen.findByPlaceholderText('请输入客户姓名')
  })

  it('逐字输入姓名时，联系人保持与完整姓名一致', () => {
    for (const text of ['张', '张三', '张三丰']) typeName(text)
    expect(contactInput()).toHaveValue('张三丰')
  })

  it('手动填过联系人后不再被姓名覆盖', () => {
    typeName('张三')
    fireEvent.change(contactInput(), { target: { value: '李四' } })
    typeName('张三丰')
    expect(contactInput()).toHaveValue('李四')
  })
})
