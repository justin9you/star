import { describe, it, expect, vi, beforeEach } from 'vitest'
import { AxiosError, type AxiosAdapter } from 'axios'
import instance, { setMessageApi } from '../../src/services/api'
import { inventoryApi } from '../../src/services/inventoryApi'

const toast = { success: vi.fn(), error: vi.fn(), info: vi.fn(), warning: vi.fn() }
let requestedUrl = ''

const respondWith = (status: number, data: unknown) => {
  instance.defaults.adapter = (async config => {
    requestedUrl = config.url ?? ''
    throw new AxiosError('failed', undefined, config, null, { status, data, statusText: '', headers: {}, config })
  }) as AxiosAdapter
}

describe('接口报错提示', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    setMessageApi(toast)
  })

  it('扫码查不到商品是正常情况，不弹错误提示', async () => {
    respondWith(404, { detail: '商品不存在' })
    await expect(inventoryApi.scanProduct('海尔')).rejects.toThrow()
    expect(toast.error).not.toHaveBeenCalled()
  })

  it('扫码遇到其他错误仍然提示', async () => {
    respondWith(500, { detail: '数据库出错' })
    await expect(inventoryApi.scanProduct('海尔')).rejects.toThrow()
    expect(toast.error).toHaveBeenCalledTimes(1)
  })

  it('其他接口的 404 照常提示', async () => {
    respondWith(404, {})
    await expect(inventoryApi.getProduct(1)).rejects.toThrow()
    expect(toast.error).toHaveBeenCalledWith('请求的资源不存在')
  })

  it('条码里的特殊字符会转义', async () => {
    respondWith(404, {})
    await expect(inventoryApi.scanProduct('1/2匹?#')).rejects.toThrow()
    expect(requestedUrl).toBe('/inventory/products/scan/1%2F2%E5%8C%B9%3F%23')
  })
})
