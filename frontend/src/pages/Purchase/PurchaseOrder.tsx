import { useEffect, useState, useRef } from 'react'
import { Alert, Card, Table, Button, Input, InputNumber, Space, Select, AutoComplete, Tag, Divider, message, Row, Col, Statistic } from 'antd'
import type { RefSelectProps } from 'antd'
import { DeleteOutlined, ScanOutlined, LoadingOutlined, SearchOutlined } from '@ant-design/icons'
import { purchaseApi } from '../../services/purchaseApi'
import { inventoryApi } from '../../services/inventoryApi'
import { useProductSearch } from '../../hooks/useProductSearch'
import { formatAmount, usePrivacyStore } from '../../stores/privacyStore'
import type { Warehouse, Product } from '../../types/inventory'
import type { PurchaseOrderItemCreate } from '../../types/purchase'
import { MAX_LEN } from '../../constants/formLimits'

interface OrderItem {
  key: string
  product_id: number
  product_name: string
  product_spec?: string
  product_unit: string
  purchase_price: number
  quantity: number
  unit_price: number
  subtotal: number
  is_gift: boolean
}

/** 扫码接口返回 is_active，商品列表接口返回 status；老数据没有值时视为上架 */
type PurchasableProduct = Product & { is_active?: boolean; same_code_count?: number }
const isDisabled = (p: PurchasableProduct) => p.is_active === false || p.status === false

export default function PurchaseOrder() {
  const [warehouses, setWarehouses] = useState<Warehouse[]>([])
  const [selectedWarehouse, setSelectedWarehouse] = useState<number | null>(null)
  const [items, setItems] = useState<OrderItem[]>([])
  const [inputValue, setInputValue] = useState('')
  const [products, setProducts] = useState<Product[]>([])
  const { loading: searchLoading, search: searchProducts, clear: clearSearch, showList, listProps } = useProductSearch({ onResults: setProducts })
  // 回车选中下拉项时，同一次按键还会触发搜索，用它拦掉后者
  const justSelected = useRef(false)
  const [supplierName, setSupplierName] = useState('')
  const [supplierPhone, setSupplierPhone] = useState('')
  const [remark, setRemark] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [disabledWarning, setDisabledWarning] = useState<string | null>(null)
  const inputRef = useRef<RefSelectProps>(null)
  const { isPrivacyMode } = usePrivacyStore()

  useEffect(() => {
    loadWarehouses()
  }, [])

  useEffect(() => {
    if (inputRef.current) {
      inputRef.current.focus()
    }
  }, [])

  const loadWarehouses = async () => {
    const res = await inventoryApi.getWarehouses(1, 100)
    const list = res.items || []
    setWarehouses(list)
    // 列表按最新创建排序，第一个常是旧货仓；优先选启用的主仓
    const enabled = list.filter(w => w.status)
    const preferred = enabled.find(w => w.type === '主仓') ?? enabled.find(w => w.type !== '旧货专用仓') ?? enabled[0]
    setSelectedWarehouse(preferred?.id ?? null)
  }

  const handleInputChange = (val: string) => {
    setInputValue(val)
    searchProducts(val)
  }

  const tryScanAdd = async (code: string): Promise<boolean> => {
    try {
      const res = await inventoryApi.scanProduct(code)
      if (res.data) {
        const product = res.data as unknown as PurchasableProduct
        // 几个商品共用这个条形码：转为搜索，列出来让用户选
        if ((product.same_code_count ?? 1) > 1) return false
        addProduct(product)
        return true
      }
    } catch {
      // 扫码失败
    }
    return false
  }

  /** 停用的商品只提醒、不加入；提醒留在页面上，连续扫码时也不会错过 */
  const addProduct = (product: PurchasableProduct) => {
    if (isDisabled(product)) {
      setDisabledWarning(`"${product.name}" 已停用，不能进货。如需进货，请先在商品管理里上架`)
      return
    }
    addItem(product)
    message.success(`已添加: ${product.name}`)
  }

  const addItem = (product: Product) => {
    // 扫码是异步的，基于最新明细追加，否则连续扫码时后一件会覆盖前一件
    setItems(prev => prev.some(i => i.product_id === product.id)
      ? prev.map(i =>
          i.product_id === product.id
            ? { ...i, quantity: i.quantity + 1, subtotal: (i.quantity + 1) * i.unit_price }
            : i
        )
      : [...prev, {
          key: `item-${product.id}`,
          product_id: product.id,
          product_name: product.name,
          product_spec: product.spec,
          product_unit: product.unit,
          purchase_price: product.purchase_price,
          quantity: 1,
          unit_price: product.purchase_price,
          subtotal: product.purchase_price,
          is_gift: false,
        }])
  }

  const resetInput = () => {
    setInputValue('')
    clearSearch()
  }

  const focusInput = () => setTimeout(() => inputRef.current?.focus(), 100)

  const handleSearch = async (text: string) => {
    const val = text.trim()
    if (!val || justSelected.current) return
    // 立即清空，扫码枪紧接着扫下一件时不会和这一件的内容连在一起
    resetInput()

    if (await tryScanAdd(val)) {
      focusInput()
      return
    }

    // 不是条码：按当前内容重新搜索，不用输入过程中残留的结果
    setInputValue(current => current || val) // 等待期间已开始输入下一件时不覆盖
    const found = await searchProducts(val)
    if (found?.length === 0) {
      message.info('未找到商品')
    } else if (found) {
      // 只有一个，或名称完全一致时直接添加；否则留着下拉列表让用户自己选，避免加错
      const target = found.length === 1 ? found[0] : found.find(p => p.name.trim() === val)
      if (target) {
        addProduct(target)
        resetInput()
      } else {
        message.info(`找到 ${found.length} 个商品，请从列表中选择`)
        showList()
      }
    }
    focusInput()
  }

  const handleSelect = (productId: number) => {
    justSelected.current = true
    setTimeout(() => { justSelected.current = false }, 0)
    const product = products.find(p => p.id === productId)
    if (product) {
      addProduct(product)
    }
    resetInput()
    focusInput()
  }

  const handleQuantityChange = (productId: number, quantity: number) => {
    if (quantity < 1) return
    setItems(items.map(i =>
      i.product_id === productId
        ? { ...i, quantity, subtotal: quantity * i.unit_price }
        : i
    ))
  }

  const handleUnitPriceChange = (productId: number, unitPrice: number) => {
    setItems(items.map(i =>
      i.product_id === productId
        ? { ...i, unit_price: unitPrice, subtotal: i.quantity * unitPrice }
        : i
    ))
  }

  const handleToggleGift = (productId: number) => {
    setItems(items.map(i => {
      if (i.product_id === productId) {
        const newIsGift = !i.is_gift
        return {
          ...i,
          is_gift: newIsGift,
          unit_price: newIsGift ? 0 : i.purchase_price,
          subtotal: newIsGift ? 0 : i.quantity * i.purchase_price,
        }
      }
      return i
    }))
  }

  const handleRemoveItem = (productId: number) => {
    setItems(items.filter(i => i.product_id !== productId))
  }

  const totalAmount = items.reduce((sum, i) => sum + (i.is_gift ? 0 : i.subtotal), 0)
  const totalQuantity = items.reduce((sum, i) => sum + i.quantity, 0)
  const giftQuantity = items.filter(i => i.is_gift).reduce((sum, i) => sum + i.quantity, 0)

  const handleSubmit = async () => {
    if (!selectedWarehouse) {
      message.error('请选择入库仓库')
      return
    }
    if (items.length === 0) {
      message.error('请添加商品')
      return
    }

    setSubmitting(true)
    try {
      const orderItems: PurchaseOrderItemCreate[] = items.map(i => ({
        product_id: i.product_id,
        quantity: i.quantity,
        unit_price: i.unit_price,
        is_gift: i.is_gift,
      }))

      await purchaseApi.createOrder({
        warehouse_id: selectedWarehouse,
        items: orderItems,
        supplier_name: supplierName || undefined,
        supplier_phone: supplierPhone || undefined,
        remark: remark || undefined,
      })

      message.success('进货单创建成功')
      setItems([])
      setSupplierName('')
      setSupplierPhone('')
      setRemark('')
      setDisabledWarning(null)
    } catch {
      // 失败原因（如商品已停用）已由 api.ts 拦截器统一提示
    } finally {
      setSubmitting(false)
    }
  }

  const options = products.map(p => ({
    value: p.id,
    label: (
      <div style={{ display: 'flex', justifyContent: 'space-between' }}>
        <span>{p.name} {p.brand_name ? `| ${p.brand_name}` : ''}{isDisabled(p) && <Tag style={{ marginLeft: 8 }}>已停用</Tag>}</span>
        {!isPrivacyMode && <span style={{ color: '#666' }}>进价: ¥{p.purchase_price}</span>}
      </div>
    ),
  }))

  const columns = [
    { title: '商品名称', dataIndex: 'product_name', key: 'product_name', ellipsis: true },
    { title: '规格', dataIndex: 'product_spec', key: 'product_spec', width: 100, ellipsis: true },
    { title: '单位', dataIndex: 'product_unit', key: 'product_unit', width: 60 },
    {
      title: '单价', dataIndex: 'unit_price', key: 'unit_price', width: 120,
      render: (v: number, record: OrderItem) => {
        if (record.is_gift) return <Tag color="orange">搭送</Tag>
        // 客户在场时不显示进价，但没填的要看得出来，否则会按 0 元入库
        if (isPrivacyMode) return v > 0 ? formatAmount(v, true) : <Tag color="red">未填进价</Tag>
        return (
          <InputNumber
            min={0} precision={2} size="small" style={{ width: 90 }}
            value={v}
            onChange={(val) => handleUnitPriceChange(record.product_id, val || 0)}
          />
        )
      },
    },
    {
      title: '数量', dataIndex: 'quantity', key: 'quantity', width: 100,
      render: (qty: number, record: OrderItem) => (
        <InputNumber min={1} precision={0} size="small" style={{ width: 70 }}
          value={qty} onChange={v => handleQuantityChange(record.product_id, v || 1)} />
      ),
    },
    {
      title: '小计', dataIndex: 'subtotal', key: 'subtotal', width: 100,
      render: (v: number, record: OrderItem) => record.is_gift ? '-' : formatAmount(v, isPrivacyMode),
    },
    {
      title: '搭送', dataIndex: 'is_gift', key: 'is_gift', width: 60,
      render: (v: boolean, record: OrderItem) => (
        <Button type="link" size="small"
          style={{ color: v ? '#fa8c16' : undefined }}
          onClick={() => handleToggleGift(record.product_id)}>
          {v ? '是' : '否'}
        </Button>
      ),
    },
    {
      title: '', key: 'action', width: 50,
      render: (_: unknown, record: OrderItem) => (
        <Button type="link" size="small" danger icon={<DeleteOutlined />}
          onClick={() => handleRemoveItem(record.product_id)} />
      ),
    },
  ]

  return (
    <Card title="创建进货单">
      <Row gutter={16} style={{ marginBottom: 16 }}>
        <Col span={6}>
          <Space>
            <span>入库仓库:</span>
            <Select style={{ width: 200 }}
              value={selectedWarehouse}
              onChange={setSelectedWarehouse}
              options={warehouses.map(w => ({ value: w.id, label: w.name }))}
            />
          </Space>
        </Col>
        <Col span={12}>
          <Space>
            <span>供应商:</span>
            <Input placeholder="名称" style={{ width: 200 }} value={supplierName}
              maxLength={MAX_LEN.NAME}
              onChange={e => setSupplierName(e.target.value)} />
            <Input placeholder="电话" style={{ width: 200 }} value={supplierPhone}
              maxLength={MAX_LEN.PHONE}
              onChange={e => setSupplierPhone(e.target.value)} />
          </Space>
        </Col>
      </Row>

      <div style={{ marginBottom: 16 }}>
        <AutoComplete
          {...listProps}
          ref={inputRef}
          size="large"
          style={{ width: '100%', maxWidth: 500 }}
          value={inputValue}
          options={options}
          defaultActiveFirstOption={false}
          onSearch={handleInputChange}
          onSelect={(val) => handleSelect(Number(val))}
          onChange={(val) => { if (typeof val === 'string') setInputValue(val) }}
        >
          <Input.Search
            className="scan-add-search"
            placeholder="扫码或搜索商品名称"
            // 不能给 Input.Search 传 loading：加载中它会忽略回车，扫码枪输入快就会漏扫
            prefix={searchLoading ? <LoadingOutlined /> : <ScanOutlined />}
            enterButton={<><SearchOutlined /> 添加</>}
            size="large"
            onSearch={handleSearch}
          />
        </AutoComplete>
        <div className="scan-hint" style={{ marginTop: 8 }}>
          支持扫码枪扫描，或输入商品名称搜索
        </div>
        {disabledWarning && (
          <Alert type="warning" showIcon closable message={disabledWarning}
            onClose={() => setDisabledWarning(null)} style={{ marginTop: 8, maxWidth: 500 }} />
        )}
      </div>

      <Table
        columns={columns}
        dataSource={items}
        rowKey="key"
        pagination={false}
        size="small"
        summary={() => (
          <Table.Summary.Row>
            <Table.Summary.Cell index={0} colSpan={5}><strong>合计</strong></Table.Summary.Cell>
            <Table.Summary.Cell index={5}>
              {!isPrivacyMode && <strong>¥{totalAmount.toFixed(2)}</strong>}
            </Table.Summary.Cell>
            <Table.Summary.Cell index={6} colSpan={2} />
          </Table.Summary.Row>
        )}
      />

      {isPrivacyMode && items.length > 0 && (
        <Alert type="info" showIcon style={{ marginTop: 8 }}
          message="进价已隐藏，会按已填的进价或商品现有进价入库。要查看或修改，请点右上角的「隐私」按钮" />
      )}

      <Divider />

      <Row gutter={24} style={{ marginBottom: 16 }}>
        <Col span={6}>
          <Statistic title="总数量" value={totalQuantity} suffix="件" />
        </Col>
        <Col span={6}>
          <Statistic title="搭送数量" value={giftQuantity} suffix="件" valueStyle={{ color: '#fa8c16' }} />
        </Col>
        <Col span={6}>
          {!isPrivacyMode && (
            <Statistic title="总金额" value={totalAmount} precision={2} prefix="¥" />
          )}
        </Col>
      </Row>

      <Row gutter={16} style={{ marginBottom: 16 }}>
        <Col span={12}>
          <Input placeholder="备注（可选）" value={remark}
            maxLength={MAX_LEN.REMARK}
            onChange={e => setRemark(e.target.value)} />
        </Col>
        <Col span={12} style={{ textAlign: 'right' }}>
          <Space>
            <Button size="large" onClick={() => {
              setItems([])
              setSupplierName('')
              setSupplierPhone('')
              setRemark('')
              setDisabledWarning(null)
            }}>
              清空
            </Button>
            <Button type="primary" size="large" loading={submitting}
              disabled={items.length === 0 || !selectedWarehouse}
              onClick={handleSubmit}>
              确认入库
            </Button>
          </Space>
        </Col>
      </Row>
    </Card>
  )
}
