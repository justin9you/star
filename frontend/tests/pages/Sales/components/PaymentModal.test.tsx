import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, waitFor } from '../../../utils'
import userEvent from '@testing-library/user-event'
import PaymentModal from '../../../../src/pages/Sales/components/PaymentModal'
import { salesApi } from '../../../../src/services/salesApi'

vi.mock('../../../../src/services/salesApi', () => ({
  salesApi: {
    getPayments: vi.fn(),
    addPayment: vi.fn(),
  },
}))

function okButton(): HTMLButtonElement {
  return screen.getByRole('button', { name: /确认收款/ }) as HTMLButtonElement
}

describe('PaymentModal - 收全款', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  // 4919.16 - 4707.63 在浮点下是 211.52999999999975，填入 211.53 曾被判为超额
  it('部分付款订单点收全款后，确认按钮可用并按剩余金额提交', async () => {
    vi.mocked(salesApi.getPayments).mockResolvedValue({
      success: true,
      data: { payments: [], total_paid: 4707.63 },
    })
    vi.mocked(salesApi.addPayment).mockResolvedValue({ success: true })
    const onSuccess = vi.fn()

    const user = userEvent.setup()
    render(<PaymentModal open orderId={1} finalAmount={4919.16} onSuccess={onSuccess} onCancel={vi.fn()} />)
    await waitFor(() => expect(salesApi.getPayments).toHaveBeenCalledWith(1))
    await screen.findByText(/¥211\.53/)

    await user.click(screen.getByRole('button', { name: /收全款/ }))

    await waitFor(() => expect(okButton().disabled).toBe(false))
    expect(screen.queryByText(/收款金额超出待收金额/)).toBeNull()

    await user.click(okButton())
    await waitFor(() => {
      expect(salesApi.addPayment).toHaveBeenCalledWith(1, [
        expect.objectContaining({ payment_method: '现金', amount: 211.53 }),
      ])
    })
  })
})
