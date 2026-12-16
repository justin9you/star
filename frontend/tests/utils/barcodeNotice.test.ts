import { describe, it, expect, beforeEach } from 'vitest'
import { screen, act } from '@testing-library/react'
import { message } from 'antd'
import { warnSharedBarcode } from '../../src/utils/barcodeNotice'

const save = (names?: string[]) => act(async () => {
  warnSharedBarcode({ success: true, message: '', data: { barcode_shared_with: names } } as never)
})

describe('录入重复条形码时提醒', () => {
  beforeEach(() => act(async () => { message.destroy() }))

  it('说明和哪个商品重复', async () => {
    await save(['格力单冷'])
    expect(await screen.findByText(/和「格力单冷」相同/)).toBeInTheDocument()
  })

  it('重复的很多时只列前三个', async () => {
    await save(['A', 'B', 'C', 'D'])
    expect(await screen.findByText(/「A、B、C 等 4 个商品」/)).toBeInTheDocument()
  })

  it.each([[[]], [undefined]])('没有重复时不提醒', async names => {
    await save(names as string[] | undefined)
    expect(document.querySelector('.ant-message-notice')).not.toBeInTheDocument()
  })
})
