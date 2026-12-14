import { request } from './api'
import type { ApiResponse } from '../types/common'

/** 利润统计，字段名与后端 GET /report/profit 一致；gross_margin 为百分数（0–100） */
export interface ProfitStats {
  revenue: number
  cost: number
  gross_profit: number
  gross_margin: number
}

const toNumber = (v: unknown): number => {
  const n = typeof v === 'number' ? v : Number(v)
  return Number.isFinite(n) ? n : 0
}

/** 后端 Decimal 会序列化成字符串（如 "1500.00"），这里统一转成数字，缺失或非法值按 0 处理 */
export function parseProfitStats(raw: unknown): ProfitStats {
  const r = (raw && typeof raw === 'object' ? raw : {}) as Record<string, unknown>
  return {
    revenue: toNumber(r.revenue),
    cost: toNumber(r.cost),
    gross_profit: toNumber(r.gross_profit),
    gross_margin: toNumber(r.gross_margin),
  }
}

export const reportApi = {
  getDailySales: async (date?: string): Promise<ApiResponse> => {
    const params = date ? `?target_date=${date}` : ''
    return request.get(`/report/daily-sales${params}`)
  },

  getProfit: async (startDate?: string, endDate?: string): Promise<ApiResponse> => {
    const params = new URLSearchParams()
    if (startDate) params.append('start_date', startDate)
    if (endDate) params.append('end_date', endDate)
    return request.get(`/report/profit?${params}`)
  },

  getTopProducts: async (limit = 10, startDate?: string, endDate?: string): Promise<ApiResponse> => {
    const params = new URLSearchParams({ limit: String(limit) })
    if (startDate) params.append('start_date', startDate)
    if (endDate) params.append('end_date', endDate)
    return request.get(`/report/top-products?${params}`)
  },

  getInventoryReport: async (warehouseId?: number): Promise<ApiResponse> => {
    const params = warehouseId ? `?warehouse_id=${warehouseId}` : ''
    return request.get(`/report/inventory${params}`)
  },

  getOldApplianceReport: async (startDate?: string, endDate?: string): Promise<ApiResponse> => {
    const params = new URLSearchParams()
    if (startDate) params.append('start_date', startDate)
    if (endDate) params.append('end_date', endDate)
    return request.get(`/report/old-appliances?${params}`)
  },

  exportReport: async (startDate: string, endDate: string, reportType: string, format = 'xlsx'): Promise<Blob> => {
    const response = await fetch(`/api/v1/report/export?report_type=${reportType}&format=${format}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'Authorization': `Bearer ${localStorage.getItem('token')}` },
      body: JSON.stringify({ start_date: startDate, end_date: endDate })
    })
    return response.blob()
  }
}