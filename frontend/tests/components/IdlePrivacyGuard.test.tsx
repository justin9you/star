import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { render, screen, act } from '@testing-library/react'
import IdlePrivacyGuard from '../../src/components/layout/IdlePrivacyGuard'
import { usePrivacyStore } from '../../src/stores/privacyStore'

const IDLE_MS = 5 * 60 * 1000
const isPrivacyOn = () => usePrivacyStore.getState().isPrivacyMode
const passSeconds = (n: number) => {
  for (let i = 0; i < n; i++) act(() => { vi.advanceTimersByTime(1000) })
}

describe('空闲隐私守卫', () => {
  beforeEach(() => {
    vi.useFakeTimers()
    usePrivacyStore.setState({ isPrivacyMode: false })
  })
  afterEach(() => {
    vi.useRealTimers()
  })

  it('倒计时自动开启过一次后，下次弹窗仍有完整的 10 秒', () => {
    render(<IdlePrivacyGuard />)
    act(() => { vi.advanceTimersByTime(IDLE_MS) })
    passSeconds(9)
    expect(isPrivacyOn()).toBe(false)
    passSeconds(1)
    expect(isPrivacyOn()).toBe(true)

    act(() => { usePrivacyStore.setState({ isPrivacyMode: false }) })
    act(() => { vi.advanceTimersByTime(IDLE_MS) })
    expect(isPrivacyOn()).toBe(false)
    expect(screen.getByText(/是，开启隐私（10s）/)).toBeInTheDocument()
    passSeconds(9)
    expect(isPrivacyOn()).toBe(false)
    passSeconds(1)
    expect(isPrivacyOn()).toBe(true)
  })
})
