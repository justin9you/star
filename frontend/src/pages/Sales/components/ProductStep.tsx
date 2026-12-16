import { useState, useRef, useEffect, type ReactNode } from 'react'
import { Table, Button, Input, InputNumber, Modal, Form, Row, Col, Divider, Alert, message, AutoComplete, Select } from 'antd'
import type { RefSelectProps } from 'antd'
import { SwapOutlined, ScanOutlined, LoadingOutlined, DeleteOutlined, PlusOutlined, SearchOutlined } from '@ant-design/icons'
import { inventoryApi } from '../../../services/inventoryApi'
import { useProductSearch } from '../../../hooks/useProductSearch'
import { usePrivacyStore } from '../../../stores/privacyStore'
import type { StepProps, OrderItem, SalesOrderState } from '../types'
import type { ProductCreate } from '../../../types/inventory'
import { StepFooter } from './StepFooter'
import { MAX_LEN } from '../../../constants/formLimits'
import { warnSharedBarcode } from '../../../utils/barcodeNotice'

const ITEM_COLUMNS = [
  { title: '商品名称', dataIndex: 'product_name', key: 'product_name', ellipsis: true },
  { title: '单位', dataIndex: 'unit', key: 'unit', width: 70, align: 'center' as const },
  { title: '单价', dataIndex: 'unit_price', key: 'unit_price', width: 110, align: 'right' as const, render: (v: number) => `¥${v.toFixed(2)}` },
  { title: '小计', dataIndex: 'subtotal', key: 'subtotal', width: 120, align: 'right' as const, render: (v: number) => `¥${v.toFixed(2)}` },
]

interface ProductStepProps extends StepProps {
  onProductsUpdate: (products: SalesOrderState['products']) => void
}

export function ProductStep({ state, onStateChange, onNext, onPrev, onProductsUpdate }: ProductStepProps) {
  const [inputValue, setInputValue] = useState('')
  const [noStockWarning, setNoStockWarning] = useState<string | null>(null)
  const { loading: searchLoading, search: searchProducts, clear: clearSearch, showList, listProps } = useProductSearch({
    onlyActive: true,
    onResults: onProductsUpdate,
  })
  // 回车选中下拉项时，同一次按键还会触发搜索，用它拦掉后者
  const justSelected = useRef(false)
  // 扫码是异步的，连续扫码时要基于最新的明细追加，否则后一件会覆盖前一件
  const orderItemsRef = useRef(state.orderItems)
  const inputRef = useRef<RefSelectProps>(null)
  const { isPrivacyMode } = usePrivacyStore()

  // 旧电器弹窗
  const [oldApplianceModalOpen, setOldApplianceModalOpen] = useState(false)
  const [oldForm] = Form.useForm()

  // 快捷添加商品弹窗
  const [productModalOpen, setProductModalOpen] = useState(false)
  const [productForm] = Form.useForm()

  useEffect(() => {
    if (inputRef.current) {
      inputRef.current.focus()
    }
  }, [])

  useEffect(() => {
    orderItemsRef.current = state.orderItems
  }, [state.orderItems])

  const totalAmount = state.orderItems.reduce((sum, i) => sum + i.subtotal, 0)

  const addItem = (product: { id: number; name: string; sale_price: number; unit: string }) => {
    const items = orderItemsRef.current
    const existing = items.find(i => i.product_id === product.id)
    const nextItems = existing
      ? items.map(i =>
          i.product_id === product.id
            ? { ...i, quantity: i.quantity + 1, subtotal: (i.quantity + 1) * i.unit_price }
            : i
        )
      : [...items, {
          key: `item-${product.id}`,
          product_id: product.id,
          product_name: product.name,
          quantity: 1,
          unit_price: product.sale_price,
          unit: product.unit,
          subtotal: product.sale_price,
        }]
    orderItemsRef.current = nextItems
    onStateChange({ orderItems: nextItems })
  }

  // 尝试扫码添加，如果成功返回 true
  const tryScanAdd = async (code: string): Promise<boolean> => {
    try {
      const res = await inventoryApi.scanProduct(code)
      if (res.data) {
        const product = res.data as { id: number; name: string; sale_price: number; unit: string; has_stock: boolean; is_active: boolean; same_code_count?: number }
        // 几个商品共用这个条形码：转为搜索，列出来让用户选
        if ((product.same_code_count ?? 1) > 1) return false
        if (!product.is_active) {
          setNoStockWarning(`"${product.name}" 已停用，不能销售`)
          return true
        }
        if (!product.has_stock) {
          setNoStockWarning(`"${product.name}" 库存不足`)
          return true
        }
        addItem(product)
        message.success(`已添加: ${product.name}`)
        return true
      }
    } catch {
      // 扫码失败，继续搜索
    }
    return false
  }

  // 输入变化时
  const handleInputChange = (val: string) => {
    setInputValue(val)
    searchProducts(val)
  }

  const resetInput = () => {
    setInputValue('')
    clearSearch()
  }

  const focusInput = () => setTimeout(() => inputRef.current?.focus(), 100)

  // 回车或点击搜索按钮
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
    if (found?.length === 1) {
      addItem(found[0])
      message.success(`已添加: ${found[0].name}`)
      resetInput()
    } else if (found?.length === 0) {
      message.info('未找到商品，可手动添加')
      showList()
    } else if (found) {
      message.info(`找到 ${found.length} 个商品，请从列表中选择`)
      showList()
    }
    focusInput()
  }

  // 选择下拉项
  const handleSelect = (productId: number) => {
    justSelected.current = true
    setTimeout(() => { justSelected.current = false }, 0)
    const product = state.products.find(p => p.id === productId)
    if (product) {
      addItem(product)
      message.success(`已添加: ${product.name}`)
    }
    resetInput()
    focusInput()
  }

  const handleRemoveItem = (productId: number) => {
    onStateChange({ orderItems: state.orderItems.filter(i => i.product_id !== productId) })
  }

  const handleQuantityChange = (productId: number, quantity: number) => {
    if (quantity < 1) return
    onStateChange({
      orderItems: state.orderItems.map(i =>
        i.product_id === productId
          ? { ...i, quantity, subtotal: quantity * i.unit_price }
          : i
      ),
    })
  }

  const handleAddOldAppliance = async () => {
    try {
      const values = await oldForm.validateFields()
      const oldWh = state.warehouses.find(w => w.type === '旧货专用仓')
      onStateChange({ oldAppliances: [...state.oldAppliances, { ...values, recycle_price: values.recycle_price ?? 0, warehouse_id: oldWh?.id }] })
      setOldApplianceModalOpen(false)
      oldForm.resetFields()
      message.success('已添加旧电器')
    } catch {
      // validation failed
    }
  }

  const handleRemoveOldAppliance = (index: number) => {
    onStateChange({ oldAppliances: state.oldAppliances.filter((_, i) => i !== index) })
  }

  const handleOldPriceChange = (index: number, price: number) => {
    const p = price < 0 ? 0 : price
    onStateChange({
      oldAppliances: state.oldAppliances.map((o, i) => i === index ? { ...o, recycle_price: p } : o),
    })
  }

  const handleAddProductSubmit = async () => {
    let values: ProductCreate
    try {
      values = await productForm.validateFields()
    } catch {
      return // 表单已在字段下方提示
    }
    // 隐私模式下不显示进货价，先按 0 保存
    const costMissing = isPrivacyMode && values.purchase_price === undefined
    try {
      const res = await inventoryApi.createProduct(costMissing ? { ...values, purchase_price: 0 } : values)
      warnSharedBarcode(res)
    } catch {
      return // 失败原因已由 api 拦截器提示
    }
    message.success('商品添加成功')
    if (costMissing) {
      message.warning('还没有填写进货价，请稍后在商品管理里补上，否则利润会算高', 6)
    }
    setProductModalOpen(false)
    productForm.resetFields()
    try {
      const prodRes = await inventoryApi.getProducts(1, 100, { onlyActive: true })
      onProductsUpdate(prodRes.items || [])
    } catch {
      // 商品已建好，只是刷新列表失败，搜索时会重新查
    }
  }

  const columnsWithActions = [
    ...ITEM_COLUMNS,
    {
      title: '数量', dataIndex: 'quantity', key: 'quantity', width: 120,
      render: (qty: number, record: OrderItem) => (
        <InputNumber min={1} precision={0} value={qty} onChange={v => handleQuantityChange(record.product_id, v || 1)} size="small" style={{ width: 80 }} />
      ),
    },
    {
      title: '', key: 'action', width: 60,
      render: (_: unknown, record: OrderItem) => (
        <Button type="link" size="small" danger icon={<DeleteOutlined />} onClick={() => handleRemoveItem(record.product_id)} />
      ),
    },
  ]

  const oldColumnsWithActions = [
    { title: '旧电器类型', dataIndex: 'category', key: 'category', ellipsis: true },
    {
      title: '抵扣价', dataIndex: 'recycle_price', key: 'recycle_price', width: 160,
      render: (v: number, _record: unknown, index: number) => (
        <InputNumber
          min={0}
          precision={2}
          prefix="¥"
          size="small"
          value={v}
          onChange={(val) => handleOldPriceChange(index, val ?? 0)}
          style={{ width: 130 }}
        />
      ),
    },
    { title: '备注', dataIndex: 'remark', key: 'remark', ellipsis: true, render: (v: string) => v || '-' },
    {
      title: '', key: 'action', width: 60,
      render: (_: unknown, __: unknown, index: number) => (
        <Button type="link" size="small" danger icon={<DeleteOutlined />} onClick={() => handleRemoveOldAppliance(index)} />
      ),
    },
  ]

  // 自动完成选项
  const options: { value: number | 'add_new'; label: ReactNode }[] = state.products.map(p => ({
    value: p.id,
    label: (
      <div style={{ display: 'flex', justifyContent: 'space-between' }}>
        <span>{p.name} {p.brand_name ? `| ${p.brand_name}` : ''}</span>
        <span style={{ color: '#cf1322' }}>¥{p.sale_price}</span>
      </div>
    ),
  }))

  // 无结果时添加选项
  if (inputValue.trim() && state.products.length === 0 && !searchLoading) {
    options.push({
      value: 'add_new',
      label: (
        <Button type="link" icon={<PlusOutlined />} style={{ padding: 0 }}>
          添加新商品 "{inputValue}"
        </Button>
      ),
    })
  }

  return (
    <>
      {/* 统一输入区：扫码 + 搜索 + 添加旧电器 */}
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 16, marginBottom: 16 }}>
        <div style={{ flex: 1, maxWidth: 500 }}>
        <AutoComplete
          {...listProps}
          ref={inputRef}
          style={{ width: '100%' }}
          value={inputValue}
          options={options}
          defaultActiveFirstOption={false}
          onSearch={handleInputChange}
          onSelect={(val) => {
            if (val === 'add_new') {
              productForm.setFieldsValue({ name: inputValue })
              setProductModalOpen(true)
              resetInput()
            } else {
              handleSelect(Number(val))
            }
          }}
          onChange={(val) => {
            if (typeof val === 'string') {
              setInputValue(val)
            }
          }}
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
          支持扫码枪直接扫描，或输入商品名称搜索选择
        </div>
        </div>
        <Button icon={<SwapOutlined />} onClick={() => setOldApplianceModalOpen(true)}>添加旧电器</Button>
      </div>

      {/* 无货警告 */}
      {noStockWarning && (
        <Alert
          message={noStockWarning}
          type="warning"
          showIcon
          closable
          onClose={() => setNoStockWarning(null)}
          style={{ marginBottom: 16 }}
        />
      )}

      <Table
        columns={columnsWithActions}
        dataSource={state.orderItems}
        rowKey="key"
        pagination={false}
        size="small"
        summary={() => (
          <Table.Summary.Row>
            <Table.Summary.Cell index={0} colSpan={3}><strong>合计</strong></Table.Summary.Cell>
            <Table.Summary.Cell index={3} align="right"><strong>¥{totalAmount.toFixed(2)}</strong></Table.Summary.Cell>
            <Table.Summary.Cell index={4} colSpan={2} />
          </Table.Summary.Row>
        )}
      />

      {state.oldAppliances.length > 0 && (
        <>
          <Divider orientation="left">以旧换新</Divider>
          <Table
            columns={oldColumnsWithActions}
            dataSource={state.oldAppliances.map((o, i) => ({ ...o, key: `old-${i}` }))}
            rowKey="key"
            pagination={false}
            size="small"
          />
        </>
      )}

      <StepFooter>
        <Button size="large" onClick={onPrev}>上一步</Button>
        <Button type="primary" size="large" disabled={state.orderItems.length === 0} onClick={onNext}>
          下一步：确认开单
        </Button>
      </StepFooter>

      {/* 添加旧电器弹窗 */}
      <Modal
        title="添加旧电器"
        open={oldApplianceModalOpen}
        onOk={handleAddOldAppliance}
        onCancel={() => setOldApplianceModalOpen(false)}
        okText="添加"
        cancelText="取消"
      >
        <Form form={oldForm} layout="vertical">
          <Form.Item name="category" label="旧电器类型" rules={[{ required: true, message: '请输入类型' }]}>
            <Input placeholder="如：旧冰箱、旧空调" autoComplete="off" maxLength={MAX_LEN.NAME} />
          </Form.Item>
          <Form.Item name="recycle_price" label="抵扣价">
            <InputNumber prefix="¥" min={0} precision={2} style={{ width: '100%' }} />
          </Form.Item>
          <Form.Item name="remark" label="备注">
            <Input placeholder="如：型号、新旧程度、外观等" autoComplete="off" maxLength={MAX_LEN.REMARK} />
          </Form.Item>
        </Form>
      </Modal>

      {/* 快捷添加商品弹窗 */}
      <Modal
        title="快捷添加商品"
        open={productModalOpen}
        onOk={handleAddProductSubmit}
        onCancel={() => setProductModalOpen(false)}
        okText="添加"
        cancelText="取消"
        width={500}
      >
        <Form form={productForm} layout="vertical">
          <Form.Item name="name" label="商品名称" rules={[{ required: true }]}>
            <Input placeholder="请输入商品名称" autoComplete="off" maxLength={MAX_LEN.NAME} />
          </Form.Item>
          <Form.Item name="brand_id" label="品牌" rules={[{ required: true }]}>
            <Select placeholder="请选择品牌" options={state.brands.map(b => ({ value: b.id, label: b.name }))} />
          </Form.Item>
          <Form.Item name="category_id" label="类型" rules={[{ required: true }]}>
            <Select placeholder="请选择类型" options={state.categories.map(c => ({ value: c.id, label: c.name }))} />
          </Form.Item>
          <Form.Item name="spec" label="规格">
            <Input placeholder="如：200L/1.5匹/8kg" autoComplete="off" maxLength={MAX_LEN.SPEC} />
          </Form.Item>
          <Row gutter={16}>
            {!isPrivacyMode && (
              <Col span={12}>
                <Form.Item name="purchase_price" label="进货价" rules={[{ required: !isPrivacyMode }]}>
                  <InputNumber prefix="¥" min={0} precision={2} style={{ width: '100%' }} />
                </Form.Item>
              </Col>
            )}
            <Col span={isPrivacyMode ? 24 : 12}>
              <Form.Item name="sale_price" label="销售价" rules={[{ required: true }]}>
                <InputNumber prefix="¥" min={0} precision={2} style={{ width: '100%' }} />
              </Form.Item>
            </Col>
          </Row>
          <Form.Item name="unit" label="单位" initialValue="台">
            <Select options={[{ value: '台', label: '台' }, { value: '套', label: '套' }, { value: '件', label: '件' }]} />
          </Form.Item>
        </Form>
      </Modal>
    </>
  )
}