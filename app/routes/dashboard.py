"""
仪表盘业务路由模块 (app/routes/dashboard.py)
用于渲染登录成功后的系统主页视图。
"""
from datetime import datetime, timedelta
from flask import Blueprint, render_template
from sqlalchemy import func
from app import db
from app.models import Device, BackupLog
from app.routes.auth import login_required

# 定义蓝图
dashboard_bp = Blueprint('dashboard', __name__)


@dashboard_bp.route('/')
@login_required
def index():
    """大屏数据统计接口"""
    # 1. 统计纳管设备总数
    total_devices = db.session.query(Device).count()

    # 2. 统计今日备份情况 (获取今天 00:00:00 的时间点)
    today_start = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)

    today_success = db.session.query(BackupLog).filter(
        BackupLog.timestamp >= today_start,
        BackupLog.status == '成功'
    ).count()

    today_fail = db.session.query(BackupLog).filter(
        BackupLog.timestamp >= today_start,
        BackupLog.status != '成功'  # 失败或异常
    ).count()

    # 3. 统计设备厂商分布 (供饼图使用)
    vendor_counts = db.session.query(Device.vendor, func.count(Device.id)).group_by(Device.vendor).all()
    # 转换为 ECharts 需要的字典列表格式: [{'name': 'Huawei', 'value': 1}, ...]
    vendor_data = [{"name": row[0], "value": row[1]} for row in vendor_counts]

    # 4. 统计过去 7 天的备份趋势 (供折线图使用)
    trend_dates = []
    trend_success = []
    trend_fail = []

    # 倒序循环，从 6 天前一直到今天 (0)
    for i in range(6, -1, -1):
        d_start = today_start - timedelta(days=i)
        d_end = d_start + timedelta(days=1)

        # X 轴显示的日期标签，例如 "03-05"
        trend_dates.append(d_start.strftime('%m-%d'))

        # 统计每一天的成功与失败次数
        s_count = db.session.query(BackupLog).filter(
            BackupLog.timestamp >= d_start,
            BackupLog.timestamp < d_end,
            BackupLog.status == '成功'
        ).count()
        f_count = db.session.query(BackupLog).filter(
            BackupLog.timestamp >= d_start,
            BackupLog.timestamp < d_end,
            BackupLog.status != '成功'
        ).count()

        trend_success.append(s_count)
        trend_fail.append(f_count)

    # 5. 渲染模板并传递数据
    return render_template('dashboard.html',
                           total_devices=total_devices,
                           today_success=today_success,
                           today_fail=today_fail,
                           vendor_data=vendor_data,
                           trend_dates=trend_dates,
                           trend_success=trend_success,
                           trend_fail=trend_fail)