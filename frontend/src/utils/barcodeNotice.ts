import { message } from 'antd'
import type { ApiResponse } from '../types/common'

/** 保存商品后，如果条形码和别的商品重复就提醒；不阻止保存，厂家同系列可能共用一个码 */
export function warnSharedBarcode(res: ApiResponse) {
  const names = (res?.data as { barcode_shared_with?: string[] } | undefined)?.barcode_shared_with
  if (!names?.length) return
  const shown = names.slice(0, 3).join('、') + (names.length > 3 ? ` 等 ${names.length} 个商品` : '')
  message.warning(`这个条形码和「${shown}」相同，扫码时会让你选择。如果是录错了，请改正`, 8)
}
