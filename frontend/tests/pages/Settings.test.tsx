import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, waitFor, within } from '../utils'
import userEvent from '@testing-library/user-event'
import { message } from 'antd'
import Settings from '../../src/pages/Settings'
import { authApi } from '../../src/services/authApi'

const mockNavigate = vi.fn()
vi.mock('react-router-dom', async () => {
  const actual = await vi.importActual<typeof import('react-router-dom')>('react-router-dom')
  return { ...actual, useNavigate: () => mockNavigate }
})

const mockLogout = vi.fn()
vi.mock('../../src/stores/authStore', () => ({
  useAuthStore: () => ({ logout: mockLogout }),
}))

vi.mock('../../src/services/authApi', () => ({
  authApi: {
    changePassword: vi.fn(),
    getCurrentUser: vi.fn().mockResolvedValue({ id: 1, username: 'boss', name: '老板', created_at: '2026-05-06T08:09:10' }),
  },
}))

vi.mock('../../src/services/backupApi', () => ({
  backupApi: {
    list: vi.fn().mockResolvedValue({ success: true, data: [] }),
    create: vi.fn(),
    restore: vi.fn(),
    remove: vi.fn(),
    download: vi.fn(),
  },
}))

vi.mock('antd', async () => {
  const actual = await vi.importActual<typeof import('antd')>('antd')
  return {
    ...actual,
    message: { success: vi.fn(), error: vi.fn(), info: vi.fn(), warning: vi.fn() },
  }
})

async function openChangePasswordModal() {
  const user = userEvent.setup()
  render(<Settings />)
  await user.click(screen.getByRole('button', { name: /修改密码/ }))
  return user
}

describe('Settings - 修改密码', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('两次新密码不一致时提示错误，且不调用接口', async () => {
    const user = await openChangePasswordModal()

    await user.type(screen.getByPlaceholderText('请输入原密码'), 'oldPass123')
    await user.type(screen.getByPlaceholderText('请输入新密码'), 'newPass456')
    await user.type(screen.getByPlaceholderText('请再次输入新密码'), 'differentPass789')
    await user.click(screen.getByRole('button', { name: /确\s*定/ }))

    await waitFor(() => {
      expect(message.error).toHaveBeenCalledWith('两次密码不一致')
    })
    expect(authApi.changePassword).not.toHaveBeenCalled()
    expect(mockLogout).not.toHaveBeenCalled()
  })

  it('修改成功后提示、登出并跳转到登录页', async () => {
    vi.mocked(authApi.changePassword).mockResolvedValue({ success: true, message: '密码修改成功' })
    const user = await openChangePasswordModal()

    await user.type(screen.getByPlaceholderText('请输入原密码'), 'oldPass123')
    await user.type(screen.getByPlaceholderText('请输入新密码'), 'newPass456')
    await user.type(screen.getByPlaceholderText('请再次输入新密码'), 'newPass456')
    await user.click(screen.getByRole('button', { name: /确\s*定/ }))

    await waitFor(() => {
      expect(authApi.changePassword).toHaveBeenCalledWith('oldPass123', 'newPass456')
    })
    expect(message.success).toHaveBeenCalledWith('密码修改成功，请重新登录')
    expect(mockLogout).toHaveBeenCalled()
    expect(mockNavigate).toHaveBeenCalledWith('/login')
  })

  it('后端拒绝修改时不登出、不跳转（错误提示由拦截器统一处理）', async () => {
    vi.mocked(authApi.changePassword).mockRejectedValue(new Error('原密码不正确'))
    const user = await openChangePasswordModal()

    await user.type(screen.getByPlaceholderText('请输入原密码'), 'wrongOldPass')
    await user.type(screen.getByPlaceholderText('请输入新密码'), 'newPass456')
    await user.type(screen.getByPlaceholderText('请再次输入新密码'), 'newPass456')
    await user.click(screen.getByRole('button', { name: /确\s*定/ }))

    await waitFor(() => {
      expect(authApi.changePassword).toHaveBeenCalled()
    })
    expect(mockLogout).not.toHaveBeenCalled()
    expect(mockNavigate).not.toHaveBeenCalled()
  })
})

describe('Settings - 删除备份', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('翻到第 2 页删除时，按该行的文件名删除，而不是按页内行号', async () => {
    const { backupApi } = await import('../../src/services/backupApi')
    const backups = Array.from({ length: 12 }, (_, i) => ({
      filename: `backup_${String(i + 1).padStart(2, '0')}.db`,
      size: 1024,
      created_at: '2026-12-14T10:00:00',
      path: '',
      is_auto: false,
    }))
    vi.mocked(backupApi.list).mockResolvedValue({ success: true, data: backups })
    vi.mocked(backupApi.remove).mockResolvedValue({ success: true })

    const user = userEvent.setup()
    render(<Settings />)
    await user.click(screen.getByRole('tab', { name: /数据备份/ }))
    await screen.findByText('backup_01.db')

    await user.click(screen.getByTitle('2'))
    const row = (await screen.findByText('backup_11.db')).closest('tr') as HTMLElement
    await user.click(within(row).getByRole('button', { name: /删除/ }))

    const popover = await waitFor(() => {
      const el = document.querySelector('.ant-popover:not(.ant-popover-hidden)')
      expect(el).not.toBeNull()
      return el as HTMLElement
    })
    expect(within(popover).getByText(/backup_11\.db/)).toBeTruthy()
    await user.click(within(popover).getByRole('button', { name: /删\s*除/ }))

    await waitFor(() => {
      expect(backupApi.remove).toHaveBeenCalledWith('backup_11.db')
    })
  })
})

describe('Settings - 自动备份状态', () => {
  const item = (filename: string, createdAt: string, isAuto: boolean) => (
    { filename, size: 1024, created_at: createdAt, path: '', is_auto: isAuto }
  )

  async function openBackupTab(data: ReturnType<typeof item>[]) {
    const { backupApi } = await import('../../src/services/backupApi')
    vi.mocked(backupApi.list).mockResolvedValue({ success: true, data })
    const user = userEvent.setup()
    render(<Settings />)
    await user.click(screen.getByRole('tab', { name: /数据备份/ }))
  }

  it('显示最近一次自动备份的时间，不把手动备份算进去', async () => {
    await openBackupTab([
      item('yaxing_backup_20261215_200000.db', '2026-12-15T20:00:00', false),
      item('yaxing_auto_20261213.db', '2026-12-13T08:30:00', true),
      item('yaxing_auto_20261214.db', '2026-12-14T08:31:00', true),
    ])

    expect(await screen.findByText(/最近一次：2026-12-14 08:31:00/)).toBeTruthy()
  })

  it('没有自动备份时明确说明', async () => {
    await openBackupTab([item('yaxing_backup_20261215_200000.db', '2026-12-15T20:00:00', false)])

    expect(await screen.findByText(/还没有自动备份/)).toBeTruthy()
  })
})

describe('Settings - 账户信息', () => {
  it('显示当前登录账号的用户名和创建时间', async () => {
    render(<Settings />)
    expect(await screen.findByText('boss')).toBeInTheDocument()
    expect(screen.getByText('2026-05-06 08:09:10')).toBeInTheDocument()
  })
})
