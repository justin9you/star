import { describe, it, expect, vi, beforeEach } from 'vitest'
import { authApi } from '../../src/services/authApi'
import { request } from '../../src/services/api'

vi.mock('../../src/services/api', () => ({
  request: {
    get: vi.fn(),
    post: vi.fn(),
    put: vi.fn(),
    delete: vi.fn(),
  },
}))

describe('authApi.changePassword', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('posts old and new password to /auth/change-password', async () => {
    vi.mocked(request.post).mockResolvedValue({ success: true, message: '密码修改成功' })

    await authApi.changePassword('oldPass123', 'newPass456')

    expect(request.post).toHaveBeenCalledWith('/auth/change-password', {
      old_password: 'oldPass123',
      new_password: 'newPass456',
    })
  })

  it('propagates the rejection when the backend refuses the change', async () => {
    vi.mocked(request.post).mockRejectedValue(new Error('原密码不正确'))

    await expect(authApi.changePassword('wrongOld', 'newPass456')).rejects.toThrow('原密码不正确')
  })
})
