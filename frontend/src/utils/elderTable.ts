/** 关爱版字号更大，列宽要同比放大，否则金额折行、固定在右侧的操作按钮会被切掉 */
const ELDER_WIDTH_SCALE = 1.2
/** 操作列全是按钮，不能折行或省略，要放得更宽 */
const ELDER_FIXED_SCALE = 1.45

export const tableScale = (isElderMode: boolean) => (isElderMode ? ELDER_WIDTH_SCALE : 1)

export function scaleColumns<T extends { width?: number; fixed?: unknown }>(columns: T[], isElderMode: boolean): T[] {
  if (!isElderMode) return columns
  return columns.map(col => {
    if (!col.width) return col
    return { ...col, width: Math.round(col.width * (col.fixed ? ELDER_FIXED_SCALE : ELDER_WIDTH_SCALE)) }
  })
}
