from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from typing import Optional
from datetime import date
import io

from app.database import get_db
from app.schemas.common import ResponseModel
from app.schemas.report import DateRangeRequest
from app.services import report as report_service
from app.services.auth import get_current_user
from app.models.user import User

router = APIRouter()


@router.get("/daily-sales", response_model=ResponseModel)
async def get_daily_sales(
    target_date: Optional[date] = None,
    db: Session = Depends(get_db)
):
    result = report_service.get_daily_sales(db, target_date)
    return ResponseModel(data=result, message="获取成功")


@router.get("/profit", response_model=ResponseModel)
async def get_profit(
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    db: Session = Depends(get_db)
):
    if not start_date:
        start_date = date.today()
    if not end_date:
        end_date = date.today()
    result = report_service.get_profit_stats(db, start_date, end_date)
    return ResponseModel(data=result, message="获取成功")


@router.get("/top-products", response_model=ResponseModel)
async def get_top_products(
    limit: int = Query(10, ge=1, le=50),
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    db: Session = Depends(get_db)
):
    result = report_service.get_top_products(db, limit, start_date, end_date)
    return ResponseModel(data=result, message="获取成功")


@router.get("/inventory", response_model=ResponseModel)
async def get_inventory_report(
    warehouse_id: Optional[int] = None,
    db: Session = Depends(get_db)
):
    result = report_service.get_inventory_report(db, warehouse_id)
    return ResponseModel(data=result, message="获取成功")


@router.get("/old-appliances", response_model=ResponseModel)
async def get_old_appliance_report(
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    db: Session = Depends(get_db)
):
    result = report_service.get_old_appliance_report(db, start_date, end_date)
    return ResponseModel(data=result, message="获取成功")


EXPORT_REPORT_TYPES = ("sales", "profit", "inventory", "old_appliances")
MAX_EXPORT_DAYS = 366

# 导出列：字段 → 中文表头。没列出的字段（内部编号等）不导出
EXPORT_COLUMNS = {
    "sales": {"date": "日期", "total_quantity": "销售件数", "total_orders": "订单数",
              "total_amount": "销售额", "subsidy_amount": "国补", "paid_amount": "实收"},
    "profit": {"date": "开始日期", "revenue": "营业额", "cost": "成本",
               "gross_profit": "毛利", "gross_margin": "毛利率(%)"},
    "inventory": {"product_name": "商品名称", "brand_name": "品牌", "category_name": "类型",
                  "warehouse_name": "仓库", "quantity": "正常库存", "gift_quantity": "搭送库存",
                  "min_quantity": "最低库存", "is_low_stock": "库存不足", "updated_at": "更新时间"},
    "old_appliances": {"category": "旧电器类型", "brand": "品牌", "condition": "成色", "recycle_price": "抵扣价",
                       "warehouse_name": "仓库", "recycle_date": "回收日期", "remark": "备注"},
}
SHEET_TITLES = {"sales": "销售报表", "profit": "利润报表", "inventory": "库存报表", "old_appliances": "旧货报表"}


def _export_value(key: str, value):
    if isinstance(value, bool):
        return "是" if value else "否"
    if key == "updated_at" and value:
        return value.replace("T", " ")[:19]
    if key == "gross_margin":
        return round(value, 2)
    return value


def _column_width(values) -> int:
    """按内容估算列宽，中文按两个字符算，避免打开后显示不全或变成 ####"""
    longest = max(len(str(v or "")) + sum(ord(c) > 0xFF for c in str(v or "")) for v in values)
    return min(longest + 3, 50)


@router.post("/export")
async def export_report(
    request: DateRangeRequest,
    report_type: str = Query(..., description="报表类型：sales/profit/inventory/old_appliances"),
    format: str = Query("xlsx", description="导出格式：xlsx/csv"),
    warehouse_id: Optional[int] = Query(None, description="只导出该仓库，仅库存报表有效"),
    db: Session = Depends(get_db)
):
    from fastapi.responses import StreamingResponse
    from openpyxl import Workbook
    from openpyxl.utils import get_column_letter

    if report_type not in EXPORT_REPORT_TYPES:
        raise HTTPException(status_code=400, detail=f"不支持的报表类型: {report_type}")
    if request.start_date > request.end_date:
        raise HTTPException(status_code=400, detail="开始日期不能晚于结束日期")
    if (request.end_date - request.start_date).days >= MAX_EXPORT_DAYS:
        raise HTTPException(status_code=400, detail=f"导出范围不能超过 {MAX_EXPORT_DAYS} 天")

    data = []
    filename = f"{report_type}_report"
    date_range = f"{request.start_date.isoformat()}_{request.end_date.isoformat()}"

    if report_type == "sales":
        data = report_service.get_sales_by_day(db, request.start_date, request.end_date)
        filename = f"sales_{request.start_date.isoformat()}" if request.start_date == request.end_date \
            else f"sales_{date_range}"
    elif report_type == "profit":
        data = [report_service.get_profit_stats(db, request.start_date, request.end_date)]
        filename = f"profit_{request.start_date.isoformat()}_{request.end_date.isoformat()}"
    elif report_type == "inventory":
        data = report_service.get_inventory_report(db, warehouse_id)
        filename = "inventory_report"
    elif report_type == "old_appliances":
        data = report_service.get_old_appliance_report(db, request.start_date, request.end_date)
        filename = f"old_appliances_{date_range}"

    columns = EXPORT_COLUMNS[report_type]
    headers = list(columns.values())
    rows = [[_export_value(key, item[key]) for key in columns] for item in data]

    if format == "csv":
        import csv
        output = io.StringIO()
        csv.writer(output).writerows([headers, *rows])
        return StreamingResponse(
            io.BytesIO(output.getvalue().encode('utf-8-sig')),
            media_type="text/csv",
            headers={"Content-Disposition": f"attachment; filename={filename}.csv"}
        )
    else:
        wb = Workbook()
        ws = wb.active
        ws.title = SHEET_TITLES[report_type]
        for row in [headers, *rows]:
            ws.append(row)
        ws.freeze_panes = "A2"
        for index, column in enumerate(zip(headers, *rows), start=1):
            ws.column_dimensions[get_column_letter(index)].width = _column_width(column)

        output = io.BytesIO()
        wb.save(output)
        output.seek(0)

        return StreamingResponse(
            output,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f"attachment; filename={filename}.xlsx"}
        )