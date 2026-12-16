import { amountToChinese } from '../../utils/money'
import { escapeHtml as esc } from '../../utils/html'

/**
 * 生成销售收据的完整 HTML，用于写入打印 iframe。
 * iframe 与应用同源，所有来自数据的文本都必须经 esc 转义，否则备注等字段里的 HTML 会被执行。
 */
export function buildReceiptHtml(d: Record<string, unknown>): string {
  const items = (d.items as Array<{ product_name: string; product_spec?: string; product_unit?: string; quantity: number; unit_price: number; subtotal: number }>) || []
  const oldItems = (d.old_appliances as Array<{ category: string; recycle_price: number; remark?: string }>) || []
  const shopMeta = [esc(d.shop_address), d.shop_phone ? '电话 ' + esc(d.shop_phone) : '']
    .filter(Boolean).join('　·　')
  return `<!DOCTYPE html>
<html><head><title>销售单 - ${esc(d.order_no)}</title>
<style>
@page { size: A4; margin: 16mm; }
* { margin: 0; padding: 0; box-sizing: border-box; }
body {
  font-family: "Microsoft YaHei", "PingFang SC", "Helvetica Neue", Arial, sans-serif;
  font-size: 13px; color: #1a1a1a; line-height: 1.5;
  -webkit-print-color-adjust: exact; print-color-adjust: exact;
}
.receipt { width: 100%; max-width: 720px; margin: 0 auto; }
.r-head { display: flex; justify-content: space-between; align-items: flex-start; padding-bottom: 14px; border-bottom: 2px solid #1a1a1a; }
.r-shop .name { font-size: 24px; font-weight: 800; letter-spacing: 2px; }
.r-shop .meta { margin-top: 6px; font-size: 12px; color: #777; }
.r-doc { text-align: right; flex-shrink: 0; padding-left: 24px; }
.r-doc .doc-title { font-size: 20px; font-weight: 700; letter-spacing: 6px; }
.r-doc .doc-no { margin-top: 8px; font-size: 12px; color: #555; }
.r-doc .doc-no b { color: #1a1a1a; font-weight: 700; }
.r-info { display: flex; flex-wrap: wrap; gap: 6px 36px; padding: 14px 2px; border-bottom: 1px solid #e2e2e2; font-size: 13px; }
.r-info .cell { min-width: 38%; }
.r-info .full { width: 100%; }
.r-info .k { color: #999; margin-right: 10px; }
.sec-title { font-size: 13px; font-weight: 700; margin: 18px 0 8px; padding-left: 10px; position: relative; }
.sec-title::before { content: ''; position: absolute; left: 0; top: 2px; bottom: 2px; width: 3px; background: #1a1a1a; }
table.items, table.old { width: 100%; border-collapse: collapse; }
.items { font-size: 13px; }
.items thead th { text-align: left; padding: 9px 10px; border-bottom: 1.5px solid #1a1a1a; font-weight: 700; }
.items tbody td { padding: 9px 10px; border-bottom: 1px solid #eee; }
.items tbody tr:last-child td { border-bottom: 1.5px solid #1a1a1a; }
.spec { color: #999; font-size: 12px; }
.c { text-align: center; } .r { text-align: right; font-variant-numeric: tabular-nums; }
.totals { display: flex; justify-content: flex-end; margin-top: 16px; }
.totals .box { width: 320px; }
.totals .row { display: flex; justify-content: space-between; padding: 5px 2px; font-size: 13px; color: #555; }
.totals .row .v { font-variant-numeric: tabular-nums; color: #1a1a1a; }
.totals .grand { display: flex; justify-content: space-between; align-items: center; margin-top: 8px; padding: 12px 16px; border: 2px solid #1a1a1a; }
.totals .grand .lbl { font-weight: 700; font-size: 14px; }
.totals .grand .amt { font-size: 22px; font-weight: 800; font-variant-numeric: tabular-nums; }
.cn { margin-top: 10px; text-align: right; font-size: 12px; color: #777; }
.cn b { color: #1a1a1a; font-weight: 600; }
.old th { text-align: left; padding: 7px 10px; border-bottom: 1px solid #1a1a1a; background: #f6f6f6; font-weight: 700; font-size: 12.5px; }
.old td { padding: 7px 10px; border-bottom: 1px solid #eee; font-size: 12.5px; }
.items thead th.r, .old th.r { text-align: right; }
.remark { margin-top: 16px; font-size: 12.5px; color: #444; }
.remark .k { color: #999; }
.sign { margin-top: 40px; display: flex; gap: 56px; font-size: 13px; }
.sign .item { flex: 1; display: flex; align-items: flex-end; color: #555; }
.sign .line { flex: 1; border-bottom: 1px solid #1a1a1a; margin-left: 10px; }
.note { margin-top: 18px; font-size: 12px; color: #555; letter-spacing: 1px; }
.foot { margin-top: 14px; padding-top: 10px; border-top: 1px dashed #ccc; display: flex; justify-content: space-between; font-size: 11px; color: #aaa; }
</style>
</head><body>
<div class="receipt">
<div class="r-head">
  <div class="r-shop">
    <div class="name">${esc(d.shop_name || '亚星电子经营部')}</div>
    ${shopMeta ? `<div class="meta">${shopMeta}</div>` : ''}
  </div>
  <div class="r-doc">
    <div class="doc-title">销 售 单</div>
    <div class="doc-no">单号 <b>${esc(d.order_no)}</b></div>
    <div class="doc-no">日期 ${esc(String(d.created_at || '').slice(0, 10))}</div>
  </div>
</div>

<div class="r-info">
  <div class="cell"><span class="k">客户</span>${esc(d.customer_name)}</div>
  <div class="cell"><span class="k">电话</span>${esc(d.customer_phone)}</div>
  <div class="full"><span class="k">地址</span>${esc(d.customer_address)}</div>
</div>

<div class="sec-title">商品明细</div>
<table class="items">
  <thead><tr>
    <th>品名</th>
    <th class="r" style="width:14%">数量</th>
    <th class="r" style="width:18%">单价</th>
    <th class="r" style="width:18%">小计</th>
  </tr></thead>
  <tbody>
  ${items.map(i => `<tr>
    <td>${esc(i.product_name)}${i.product_spec ? ' <span class="spec">' + esc(i.product_spec) + '</span>' : ''}</td>
    <td class="r">${esc(i.quantity)}${esc(i.product_unit)}</td>
    <td class="r">¥${Number(i.unit_price).toFixed(2)}</td>
    <td class="r">¥${Number(i.subtotal).toFixed(2)}</td>
  </tr>`).join('')}
  </tbody>
</table>

<div class="totals">
  <div class="box">
    <div class="row"><span>商品总额</span><span class="v">¥${Number(d.total_amount).toFixed(2)}</span></div>
    ${Number(d.discount_amount) > 0 ? `<div class="row"><span>优惠金额</span><span class="v">-¥${Number(d.discount_amount).toFixed(2)}</span></div>` : ''}
    ${Number(d.subsidy_amount) > 0 ? `<div class="row"><span>国补金额</span><span class="v">-¥${Number(d.subsidy_amount).toFixed(2)}</span></div>` : ''}
    ${Number(d.trade_in_amount) > 0 ? `<div class="row"><span>旧电器抵扣</span><span class="v">-¥${Number(d.trade_in_amount).toFixed(2)}</span></div>` : ''}
    <div class="grand"><span class="lbl">客户实付</span><span class="amt">¥${Number(d.final_amount).toFixed(2)}</span></div>
  </div>
</div>
<div class="cn">大写金额：<b>${amountToChinese(d.final_amount)}</b></div>

${oldItems.length > 0 ? `
<div class="sec-title">以旧换新</div>
<table class="old">
  <thead><tr><th>类型</th><th class="r" style="width:22%">抵扣价</th><th class="r" style="width:34%">备注</th></tr></thead>
  <tbody>
  ${oldItems.map(o => `<tr><td>${esc(o.category)}</td><td class="r">¥${Number(o.recycle_price).toFixed(2)}</td><td class="r">${esc(o.remark || '-')}</td></tr>`).join('')}
  </tbody>
</table>
` : ''}

${d.remark ? `<div class="remark"><span class="k">备注：</span>${esc(d.remark)}</div>` : ''}

<div class="sign">
  <div class="item">收款人<span class="line"></span></div>
  <div class="item">客户签字<span class="line"></span></div>
</div>

<div class="note">注：本收据经盖章有效。</div>

<div class="foot">
  <span>开单时间 ${esc(d.created_at)}</span>
  <span>打印时间 ${new Date().toLocaleString('zh-CN')}</span>
</div>
</div>
</body></html>`
}
