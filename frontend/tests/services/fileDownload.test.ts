import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { AxiosError } from 'axios'
import type { InternalAxiosRequestConfig } from 'axios'
import instance, { setMessageApi } from '../../src/services/api'
import { reportApi } from '../../src/services/reportApi'
import { backupApi } from '../../src/services/backupApi'

const originalAdapter = instance.defaults.adapter
const error = vi.fn()
let sent: InternalAxiosRequestConfig

const replyWith = (status: number, body: BlobPart) => {
  instance.defaults.adapter = async (config) => {
    sent = config
    const response = { status, statusText: '', headers: {}, config, data: new Blob([body]) }
    if (status >= 400) throw new AxiosError('failed', undefined, config, null, response)
    return response
  }
}

describe('下载文件', () => {
  beforeEach(() => {
    error.mockReset()
    setMessageApi({ success: vi.fn(), error, info: vi.fn(), warning: vi.fn() })
    // 旧实现直接用 fetch：无论状态码都返回内容
    vi.stubGlobal('fetch', vi.fn(async () => new Response('{"detail":"x"}', { status: 400 })))
  })
  afterEach(() => {
    instance.defaults.adapter = originalAdapter
    setMessageApi(null)
    vi.unstubAllGlobals()
  })

  it('导出成功时返回文件内容，并带上筛选条件', async () => {
    replyWith(200, 'excel')
    const blob = await reportApi.exportReport('2026-12-01', '2026-12-02', 'inventory', 'xlsx', 3)
    expect(blob.size).toBe(5)
    expect(sent.params).toMatchObject({ report_type: 'inventory', format: 'xlsx', warehouse_id: 3 })
    expect(JSON.parse(sent.data)).toEqual({ start_date: '2026-12-01', end_date: '2026-12-02' })
  })

  it('导出失败时报错并显示后端给出的原因，不把错误内容当成文件', async () => {
    replyWith(400, JSON.stringify({ detail: '导出范围不能超过 366 天' }))
    await expect(reportApi.exportReport('2024-01-01', '2026-01-01', 'sales')).rejects.toThrow()
    expect(error).toHaveBeenCalledWith('导出范围不能超过 366 天')
  })

  it('错误内容不是 JSON 时给出通用提示', async () => {
    replyWith(502, '<html>Bad Gateway</html>')
    await expect(reportApi.exportReport('2026-01-01', '2026-01-01', 'sales')).rejects.toThrow()
    expect(error).toHaveBeenCalledWith('请求失败')
  })

  it('下载备份失败时同样显示原因', async () => {
    replyWith(400, JSON.stringify({ detail: '无效的文件名' }))
    await expect(backupApi.download('a b.db')).rejects.toThrow()
    expect(error).toHaveBeenCalledWith('无效的文件名')
    expect(sent.params).toEqual({ filename: 'a b.db' })
  })
})
