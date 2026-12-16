import { DOWNLOAD_CONFIG, request } from './api'
import type { ApiResponse } from '../types/common'

export interface BackupItem {
  filename: string
  size: number
  created_at: string
  path: string
  is_auto: boolean
}

export const backupApi = {
  list: async (): Promise<ApiResponse<BackupItem[]>> => {
    return request.get('/backup/list')
  },

  create: async (): Promise<ApiResponse> => {
    return request.post('/backup/create')
  },

  restore: async (filename: string): Promise<ApiResponse> => {
    return request.post('/backup/restore', null, { params: { filename } })
  },

  // 按文件名删除：列表序号会随分页、新增备份变化，不能用来定位文件
  remove: async (filename: string): Promise<ApiResponse> => {
    return request.delete(`/backup/${encodeURIComponent(filename)}`)
  },

  download: async (filename: string): Promise<Blob> => {
    return request.get<Blob>('/backup/download', { ...DOWNLOAD_CONFIG, params: { filename } })
  },
}
