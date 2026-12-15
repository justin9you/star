import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import Login from '../../src/pages/Login'
import { authApi } from '../../src/services/authApi'

vi.mock('../../src/services/authApi', () => ({
  authApi: { login: vi.fn() },
}))

const renderLogin = () => render(<MemoryRouter><Login /></MemoryRouter>)
const submitButton = () => screen.getByRole('button', { name: /登\s*录/ })

describe('Login 登录页', () => {
  beforeEach(() => {
    vi.mocked(authApi.login).mockReset()
  })

  it('打开时用户名和密码都是空的', () => {
    renderLogin()
    expect(screen.getByPlaceholderText('用户名')).toHaveValue('')
    expect(screen.getByPlaceholderText('密码')).toHaveValue('')
  })

  it('什么都不填直接点登录，不会发起登录请求', async () => {
    renderLogin()
    await userEvent.click(submitButton())
    expect(await screen.findByText('请输入密码')).toBeInTheDocument()
    expect(authApi.login).not.toHaveBeenCalled()
  })

  it('用手动输入的账号密码登录', async () => {
    vi.mocked(authApi.login).mockResolvedValue({ access_token: 't', token_type: 'bearer' })
    renderLogin()
    await userEvent.clear(screen.getByPlaceholderText('用户名'))
    await userEvent.type(screen.getByPlaceholderText('用户名'), 'boss')
    await userEvent.clear(screen.getByPlaceholderText('密码'))
    await userEvent.type(screen.getByPlaceholderText('密码'), 'my-pass')
    await userEvent.click(submitButton())
    await waitFor(() => expect(authApi.login).toHaveBeenCalledWith({ username: 'boss', password: 'my-pass' }))
  })
})
