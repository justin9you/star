import { useRef, useState } from 'react'
import { inventoryApi } from '../services/inventoryApi'
import type { Product } from '../types/inventory'

const SEARCH_LIMIT = 20

interface Options {
  onlyActive?: boolean
  onResults: (products: Product[]) => void
}

/**
 * 开单、进货共用的商品搜索：只采用最后一次请求的结果。
 * 先发的请求可能后返回，旧结果盖住新结果会让用户加错商品。
 */
export function useProductSearch({ onlyActive, onResults }: Options) {
  const [loading, setLoading] = useState(false)
  // 按回车时组件会自动收起列表；搜到多个需要用户选时，由 showList 重新打开
  const [listOpen, setListOpen] = useState(false)
  const latestRequest = useRef(0)

  const clear = () => {
    latestRequest.current += 1
    setLoading(false)
    setListOpen(false)
    onResults([])
  }

  /** 返回搜索结果；已被更新的搜索取代时返回 null */
  const search = async (keyword: string): Promise<Product[] | null> => {
    const trimmed = keyword.trim()
    if (!trimmed) {
      clear()
      return []
    }
    const requestId = ++latestRequest.current
    setLoading(true)
    try {
      const res = await inventoryApi.getProducts(1, SEARCH_LIMIT, onlyActive ? { keyword: trimmed, onlyActive } : { keyword: trimmed })
      if (requestId !== latestRequest.current) return null
      const products = res.items || []
      onResults(products)
      return products
    } catch {
      // 失败原因已由 api 拦截器统一提示
      return null
    } finally {
      if (requestId === latestRequest.current) setLoading(false)
    }
  }

  return {
    loading, search, clear,
    showList: () => setListOpen(true),
    listProps: { open: listOpen, onOpenChange: setListOpen },
  }
}
