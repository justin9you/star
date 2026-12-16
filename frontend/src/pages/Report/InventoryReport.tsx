import { useEffect, useRef, useState } from 'react'
import { Card, Table, Select, Space, Button, message, Tag } from 'antd'
import { DownloadOutlined } from '@ant-design/icons'
import dayjs from 'dayjs'
import { reportApi } from '../../services/reportApi'
import { inventoryApi } from '../../services/inventoryApi'
import type { Warehouse } from '../../types/inventory'

interface InventoryReportItem {
  product_id: number
  product_name: string
  brand_name: string
  category_name: string
  warehouse_name: string
  quantity: number
  min_quantity: number
  is_low_stock: boolean
}

export default function InventoryReport() {
  const [loading, setLoading] = useState(false)
  const [warehouses, setWarehouses] = useState<Warehouse[]>([])
  const [selectedWarehouse, setSelectedWarehouse] = useState<number | undefined>()
  const [reportData, setReportData] = useState<InventoryReportItem[]>([])
  const latestRequest = useRef(0)

  useEffect(() => {
    loadWarehouses()
    loadReport()
  }, [])

  const loadWarehouses = async () => {
    const res = await inventoryApi.getWarehouses(1, 100)
    setWarehouses(res.items || [])
  }

  const loadReport = async (warehouseId?: number) => {
    const requestId = ++latestRequest.current
    setLoading(true)
    try {
      const res = await reportApi.getInventoryReport(warehouseId)
      // 快速切换仓库时，只采用最后一次查询的结果
      if (res.data && requestId === latestRequest.current) setReportData(res.data as InventoryReportItem[])
    } catch {
      // 接口错误由 api.ts 统一提示具体原因，表单错误显示在输入框下
    } finally {
      if (requestId === latestRequest.current) setLoading(false)
    }
  }

  const handleExport = async () => {
    try {
      const today = dayjs().format('YYYY-MM-DD')
      const blob = await reportApi.exportReport(today, today, 'inventory', 'xlsx', selectedWarehouse)
      const url = window.URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = `库存报表_${today}.xlsx`
      a.click()
      window.URL.revokeObjectURL(url)
      message.success('导出成功')
    } catch {
      // 接口错误由 api.ts 统一提示具体原因，表单错误显示在输入框下
    }
  }

  const handleWarehouseChange = (warehouseId: number | undefined) => {
    setSelectedWarehouse(warehouseId)
    loadReport(warehouseId)
  }

  const columns = [
    { title: 'ID', dataIndex: 'product_id', key: 'product_id', width: 60 },
    { title: '商品名称', dataIndex: 'product_name', key: 'product_name', ellipsis: true },
    { title: '品牌', dataIndex: 'brand_name', key: 'brand_name', width: 100, ellipsis: true },
    { title: '类型', dataIndex: 'category_name', key: 'category_name', width: 100, ellipsis: true },
    { title: '仓库', dataIndex: 'warehouse_name', key: 'warehouse_name', width: 120, ellipsis: true },
    {
      title: '当前库存', dataIndex: 'quantity', key: 'quantity', width: 100, sorter: (a: InventoryReportItem, b: InventoryReportItem) => a.quantity - b.quantity,
      render: (qty: number, record: InventoryReportItem) => {
        const isLow = record.is_low_stock || qty <= record.min_quantity
        return isLow ? <Tag color="red">{qty}</Tag> : qty
      }
    },
    { title: '最低库存', dataIndex: 'min_quantity', key: 'min_quantity', width: 100 },
    {
      title: '状态', key: 'status', width: 100,
      render: (_: unknown, record: InventoryReportItem) => {
        const isLow = record.is_low_stock || record.quantity <= record.min_quantity
        return isLow ? <Tag color="red">库存不足</Tag> : <Tag color="green">正常</Tag>
      }
    },
  ]

  const totalQuantity = reportData.reduce((sum, i) => sum + i.quantity, 0)
  const lowStockCount = reportData.filter(i => i.is_low_stock || i.quantity <= i.min_quantity).length

  return (
    <Card
      title="库存报表"
      extra={
        <Space>
          <Select
            placeholder="全部仓库"
            allowClear
            style={{ width: 160 }}
            value={selectedWarehouse}
            onChange={handleWarehouseChange}
            options={warehouses.map(w => ({ value: w.id, label: w.name }))}
          />
          <Button type="primary" icon={<DownloadOutlined />} onClick={handleExport}>导出报表</Button>
        </Space>
      }
    >
      <Space style={{ marginBottom: 16 }} size="large">
        <span>总商品数：<strong>{reportData.length}</strong></span>
        <span>总库存量：<strong>{totalQuantity}</strong></span>
        <span>库存不足：<strong style={{ color: '#cf1322' }}>{lowStockCount}</strong></span>
      </Space>

      <Table
        columns={columns}
        dataSource={reportData}
        rowKey={(record) => `${record.product_id}-${record.warehouse_name}`}
        loading={loading}
        pagination={{
          pageSize: 20,
          showTotal: (t) => `共 ${t} 条`
        }}
      />
    </Card>
  )
}