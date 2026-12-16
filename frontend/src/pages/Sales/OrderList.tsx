import { useEffect, useState } from 'react'
import { Card, Table, Button, Modal, Descriptions, Tag, Space, Input, Select, DatePicker, App } from 'antd'
import { EyeOutlined, PrinterOutlined } from '@ant-design/icons'
import { useSearchParams } from 'react-router-dom'
import dayjs from 'dayjs'
import { salesApi } from '../../services/salesApi'
import type { SalesOrder, SalesOrderItem } from '../../types/sales'
import PaymentModal from './components/PaymentModal'
import { MAX_LEN } from '../../constants/formLimits'
import { buildReceiptHtml } from './receiptHtml'
import { useElderModeStore } from '../../stores/elderModeStore'
import { scaleColumns, tableScale } from '../../utils/elderTable'

const PAYMENT_STATUS_MAP: Record<string, { color: string; text: string }> = {
  '未付款': { color: 'red', text: '未付款' },
  '部分付款': { color: 'orange', text: '部分付款' },
  '已付款': { color: 'green', text: '已付款' },
}

const ORDER_STATUS_MAP: Record<string, { color: string; text: string }> = {
  '有效': { color: 'blue', text: '正常' },
  '已作废': { color: 'default', text: '已作废' },
}

export default function OrderList() {
  const { message, modal } = App.useApp()
  const { isElderMode } = useElderModeStore()
  const [searchParams, setSearchParams] = useSearchParams()
  const [orders, setOrders] = useState<SalesOrder[]>([])
  const [total, setTotal] = useState(0)
  const [page, setPage] = useState(1)
  const [loading, setLoading] = useState(false)
  const [keyword, setKeyword] = useState('')
  const [paymentStatus, setPaymentStatus] = useState<string | undefined>()
  const [status, setStatus] = useState<string | undefined>()
  const [dateFilter, setDateFilter] = useState<string>(dayjs().format('YYYY-MM-DD'))
  const [detailOpen, setDetailOpen] = useState(false)
  const [detailOrder, setDetailOrder] = useState<SalesOrder | null>(null)
  const [highlightId, setHighlightId] = useState<number | null>(null)
  const [paymentModalOpen, setPaymentModalOpen] = useState(false)
  const [paymentOrderId, setPaymentOrderId] = useState<number | null>(null)
  const [paymentFinalAmount, setPaymentFinalAmount] = useState(0)

  useEffect(() => {
    loadOrders()
  }, [page, keyword, paymentStatus, status, dateFilter])

  // 处理从开单页面或报表页面跳转过来的情况
  useEffect(() => {
    const highlight = searchParams.get('highlight')
    const autoDetail = searchParams.get('autoDetail')
    const date = searchParams.get('date')
    if (date) {
      setDateFilter(date)
      setPage(1)
    }
    if (highlight && autoDetail) {
      const orderId = parseInt(highlight, 10)
      setHighlightId(orderId)
      handleViewDetail(orderId)
    }
    if (highlight || autoDetail || date) {
      setSearchParams({})
    }
  }, [searchParams])

  const loadOrders = async () => {
    setLoading(true)
    try {
      const res = await salesApi.getOrders(page, 20, {
        orderNo: keyword || undefined,
        paymentStatus,
        status,
        date: dateFilter,
      })
      setOrders(res.items || [])
      setTotal(res.total || 0)
    } finally {
      setLoading(false)
    }
  }

  const handleViewDetail = async (orderId: number) => {
    try {
      const res = await salesApi.getOrder(orderId)
      if (res.data) {
        setDetailOrder(res.data as SalesOrder)
        setDetailOpen(true)
      }
    } catch {
      // 接口错误由 api.ts 统一提示具体原因，表单错误显示在输入框下
    }
  }

  const confirmCancel = (orderId: number) => {
    let reason = ''
    modal.confirm({
      title: '确认作废',
      content: (
        <div>
          <p>确定要作废该订单吗？作废后不可恢复，库存将自动回滚。</p>
          <Input.TextArea
            placeholder="请填写作废原因（如：客户退货、开错单等）"
            rows={2}
            maxLength={MAX_LEN.REMARK}
            showCount
            onChange={e => { reason = e.target.value }}
          />
        </div>
      ),
      okText: '作废',
      okButtonProps: { danger: true },
      cancelText: '取消',
      onOk: () => handleCancel(orderId, reason.trim()),
    })
  }

  const handleCancel = async (orderId: number, cancelReason?: string) => {
    try {
      await salesApi.cancelOrder(orderId, cancelReason || undefined)
      message.success('已作废')
      loadOrders()
    } catch {
      // 接口错误由 api.ts 统一提示具体原因，表单错误显示在输入框下
    }
  }

  const confirmMarkPaid = (orderId: number, finalAmount: number) => {
    setPaymentOrderId(orderId)
    setPaymentFinalAmount(finalAmount)
    setPaymentModalOpen(true)
  }

  const handlePaymentSuccess = () => {
    setPaymentModalOpen(false)
    message.success('收款成功')
    loadOrders()
  }

  const confirmPrint = (orderId: number) => {
    handlePrint(orderId)
  }

  const handlePrint = async (orderId: number) => {
    // 用隐藏 iframe 打印，跳过预览窗口直接弹出打印对话框
    const iframe = document.createElement('iframe')
    iframe.style.position = 'fixed'
    iframe.style.right = '0'
    iframe.style.bottom = '0'
    iframe.style.width = '0'
    iframe.style.height = '0'
    iframe.style.border = 'none'
    document.body.appendChild(iframe)

    try {
      const res = await salesApi.printOrder(orderId)
      if (res.data) {
        const d = res.data as Record<string, unknown>
        const html = buildReceiptHtml(d)
        const doc = iframe.contentDocument || iframe.contentWindow?.document
        if (!doc) {
          message.error('打印失败')
          return
        }
        doc.open()
        doc.write(html)
        doc.close()
        // 等待内容渲染后打印
        setTimeout(() => {
          iframe.contentWindow?.print()
          // 打印对话框关闭后移除 iframe
          setTimeout(() => document.body.removeChild(iframe), 1000)
        }, 300)
      }
    } catch {
      document.body.removeChild(iframe)
      message.error('打印失败')
    }
  }

  const columns = [
    { title: '订单号', dataIndex: 'order_no', key: 'order_no', width: 140 },
    { title: '客户', dataIndex: 'customer_name', key: 'customer_name', width: 85, ellipsis: true },
    {
      title: '总金额', dataIndex: 'total_amount', key: 'total_amount', width: 95,
      render: (v: number) => `¥${v.toFixed(2)}`
    },
    {
      title: '优惠', dataIndex: 'discount_amount', key: 'discount_amount', width: 85,
      render: (v: number) => v ? `¥${v.toFixed(2)}` : '-'
    },
    {
      title: '国补', dataIndex: 'subsidy_amount', key: 'subsidy_amount', width: 85,
      render: (v: number) => v ? `¥${v.toFixed(2)}` : '-'
    },
    {
      title: '旧机抵扣', dataIndex: 'trade_in_amount', key: 'trade_in_amount', width: 85,
      render: (v?: number) => v ? `¥${v.toFixed(2)}` : '-'
    },
    {
      title: '实收', dataIndex: 'final_amount', key: 'final_amount', width: 95,
      render: (v: number) => <strong>¥{v.toFixed(2)}</strong>
    },
    {
      title: '付款状态', dataIndex: 'payment_status', key: 'payment_status', width: 130,
      render: (s: string, record: SalesOrder) => {
        // 「状态」列在普通屏幕上要横向滚动才看得到，作废的单在这里就标明
        if (record.status === '已作废') return <Tag>已作废</Tag>
        const m = PAYMENT_STATUS_MAP[s] || { color: 'default', text: s }
        const paid = record.paid_amount || 0
        if (s === '部分付款') {
          return <Tag color={m.color}>已付 ¥{paid.toFixed(2)}</Tag>
        }
        return <Tag color={m.color}>{m.text}</Tag>
      }
    },
    {
      title: '状态', dataIndex: 'status', key: 'status', width: 80,
      render: (s: string) => {
        const m = ORDER_STATUS_MAP[s] || { color: 'default', text: s }
        return <Tag color={m.color}>{m.text}</Tag>
      }
    },
    {
      title: '创建时间', dataIndex: 'created_at', key: 'created_at', width: 170,
      render: (v: string) => <span style={{ whiteSpace: 'nowrap' }}>{v?.replace('T', ' ').slice(0, 19) || '-'}</span>
    },
    { title: 'ID', dataIndex: 'id', key: 'id', width: 60 },
    {
      title: '操作', key: 'action', width: 260, fixed: 'right' as const,
      render: (_: unknown, record: SalesOrder) => (
        <Space size="small">
          <Button type="link" size="small" icon={<EyeOutlined />} onClick={() => handleViewDetail(record.id)}>详情</Button>
          <Button type="link" size="small" icon={<PrinterOutlined />} onClick={() => confirmPrint(record.id)}>打印</Button>
          {(record.payment_status === '未付款' || record.payment_status === '部分付款') && record.status === '有效' && (
            <Button type="link" size="small" onClick={() => confirmMarkPaid(record.id, record.final_amount)}>收款</Button>
          )}
          {record.status === '有效' && (
            <Button type="link" size="small" danger onClick={() => confirmCancel(record.id)}>作废</Button>
          )}
        </Space>
      )
    },
  ]

  return (
    <Card
      title="订单列表"
      extra={
        <Space wrap>
          <DatePicker
            placeholder="选择日期"
            allowClear
            value={dateFilter ? dayjs(dateFilter) : null}
            onChange={(date) => { setDateFilter(date ? date.format('YYYY-MM-DD') : ''); setPage(1) }}
          />
          <Input.Search autoComplete="off"
            placeholder="搜索订单号"
            onSearch={(v) => { setKeyword(v); setPage(1) }}
            allowClear
            style={{ width: 420 }}
          />
          <Select
            placeholder="付款状态"
            allowClear
            style={{ width: 120 }}
            value={paymentStatus}
            onChange={(v) => { setPaymentStatus(v); setPage(1) }}
            options={[
              { value: '未付款', label: '未付款' },
              { value: '部分付款', label: '部分付款' },
              { value: '已付款', label: '已付款' },
            ]}
          />
          <Select
            placeholder="订单状态"
            allowClear
            style={{ width: 120 }}
            value={status}
            onChange={(v) => { setStatus(v); setPage(1) }}
            options={[
              { value: '有效', label: '正常' },
              { value: '已作废', label: '已作废' },
            ]}
          />
        </Space>
      }
    >
      <Table
        size="middle"
        columns={scaleColumns(columns, isElderMode)}
        dataSource={orders}
        rowKey="id"
        loading={loading}
        scroll={{ x: 1370 * tableScale(isElderMode) }}
        rowClassName={(record) => record.id === highlightId ? 'highlight-row' : ''}
        pagination={{
          current: page,
          total,
          pageSize: 20,
          onChange: setPage,
          showTotal: (t) => `共 ${t} 条`
        }}
      />

      <Modal
        title={`订单详情 - ${detailOrder?.order_no || ''}`}
        open={detailOpen}
        onCancel={() => setDetailOpen(false)}
        footer={null}
        width={960}
      >
        {detailOrder && (
          <>
            <Descriptions column={2} bordered size="small">
              <Descriptions.Item label="订单号">{detailOrder.order_no}</Descriptions.Item>
              <Descriptions.Item label="客户">{detailOrder.customer_name}</Descriptions.Item>
              <Descriptions.Item label="电话">{detailOrder.customer_phone || '-'}</Descriptions.Item>
              <Descriptions.Item label="地址" span={2}>{detailOrder.customer_address || '-'}</Descriptions.Item>
              <Descriptions.Item label="总金额">¥{detailOrder.total_amount?.toFixed(2)}</Descriptions.Item>
              <Descriptions.Item label="优惠">¥{detailOrder.discount_amount?.toFixed(2)}</Descriptions.Item>
              <Descriptions.Item label="国补">¥{(detailOrder.subsidy_amount || 0).toFixed(2)}</Descriptions.Item>
              {!!detailOrder.trade_in_amount && (
                <Descriptions.Item label="旧机抵扣">¥{detailOrder.trade_in_amount.toFixed(2)}</Descriptions.Item>
              )}
              <Descriptions.Item label="实收"><strong>¥{detailOrder.final_amount?.toFixed(2)}</strong></Descriptions.Item>
              <Descriptions.Item label="付款状态">
                <Tag color={PAYMENT_STATUS_MAP[detailOrder.payment_status]?.color}>
                  {PAYMENT_STATUS_MAP[detailOrder.payment_status]?.text || detailOrder.payment_status}
                </Tag>
                {detailOrder.paid_amount != null && detailOrder.paid_amount > 0 && (
                  <span style={{ marginLeft: 8, fontSize: 12, color: '#666' }}>
                    已付 ¥{detailOrder.paid_amount.toFixed(2)} / ¥{detailOrder.final_amount?.toFixed(2)}
                  </span>
                )}
              </Descriptions.Item>
              <Descriptions.Item label="订单状态">
                <Tag color={ORDER_STATUS_MAP[detailOrder.status]?.color}>
                  {ORDER_STATUS_MAP[detailOrder.status]?.text || detailOrder.status}
                </Tag>
              </Descriptions.Item>
              <Descriptions.Item label="开单人">{detailOrder.created_by_name || '-'}</Descriptions.Item>
              <Descriptions.Item label="创建时间">{detailOrder.created_at?.replace('T', ' ').slice(0, 19)}</Descriptions.Item>
              {detailOrder.status === '已作废' && (
                <Descriptions.Item label="作废原因" span={2}>
                  {detailOrder.cancel_reason || '未填写'}
                  {detailOrder.cancelled_at && (
                    <span style={{ marginLeft: 8, fontSize: 12, color: '#999' }}>
                      （{detailOrder.cancelled_by_name || ''} {detailOrder.cancelled_at.replace('T', ' ').slice(0, 19)}）
                    </span>
                  )}
                </Descriptions.Item>
              )}
            </Descriptions>

            {detailOrder.items && detailOrder.items.length > 0 && (
              <>
                <h4 style={{ marginTop: 16 }}>商品明细</h4>
                <Table
                  columns={[
                    { title: '商品', dataIndex: 'product_name', key: 'product_name', ellipsis: true },
                    { title: '规格', dataIndex: 'product_spec', key: 'product_spec', ellipsis: true, render: (v: string) => v || '-' },
                    { title: '数量', dataIndex: 'quantity', key: 'quantity', render: (v: number, record: SalesOrderItem) => `${v}${record.product_unit || ''}` },
                    { title: '单价', dataIndex: 'unit_price', key: 'unit_price', render: (v: number) => `¥${v.toFixed(2)}` },
                    { title: '小计', dataIndex: 'subtotal', key: 'subtotal', render: (v: number) => `¥${v.toFixed(2)}` },
                  ]}
                  dataSource={detailOrder.items}
                  rowKey="id"
                  pagination={false}
                  size="small"
                />
              </>
            )}

            {detailOrder.old_appliances && detailOrder.old_appliances.length > 0 && (
              <>
                <h4 style={{ marginTop: 16 }}>以旧换新</h4>
                <Table
                  columns={[
                    { title: '类型', dataIndex: 'category', key: 'category', ellipsis: true },
                    { title: '抵扣价', dataIndex: 'recycle_price', key: 'recycle_price', width: 120, render: (v: number) => `¥${v.toFixed(2)}` },
                    { title: '备注', dataIndex: 'remark', key: 'remark', ellipsis: true, render: (v: string) => v || '-' },
                  ]}
                  dataSource={detailOrder.old_appliances}
                  rowKey="id"
                  pagination={false}
                  size="small"
                />
              </>
            )}

            {detailOrder.payments && detailOrder.payments.length > 0 && (
              <>
                <h4 style={{ marginTop: 16 }}>付款记录</h4>
                <Table
                  columns={[
                    { title: '支付方式', dataIndex: 'payment_method', key: 'payment_method', width: 130, ellipsis: true, render: (v: string) => <span style={{ whiteSpace: 'nowrap' }}>{v || '-'}</span> },
                    { title: '金额', dataIndex: 'amount', key: 'amount', width: 100, render: (v: number) => `¥${v.toFixed(2)}` },
                    { title: '备注', dataIndex: 'remark', key: 'remark', ellipsis: true, render: (v: string) => v || '-' },
                    { title: '时间', dataIndex: 'created_at', key: 'created_at', width: 170, render: (v: string) => <span style={{ whiteSpace: 'nowrap' }}>{v?.replace('T', ' ').slice(0, 16) || '-'}</span> },
                  ]}
                  dataSource={detailOrder.payments}
                  rowKey="id"
                  pagination={false}
                  size="small"
                />
              </>
            )}

            {detailOrder.remark && (
              <p style={{ marginTop: 16 }}><strong>备注：</strong>{detailOrder.remark}</p>
            )}
          </>
        )}
      </Modal>

      <PaymentModal
        open={paymentModalOpen}
        orderId={paymentOrderId || 0}
        finalAmount={paymentFinalAmount}
        onSuccess={handlePaymentSuccess}
        onCancel={() => setPaymentModalOpen(false)}
      />
    </Card>
  )
}
