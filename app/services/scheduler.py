"""
定时任务调度服务模块 (app/services/scheduler.py)

本模块集成了 APScheduler，用于实现无人值守的自动化网络运维。
【升级版】：从统一的每日定时备份，升级为基于每台设备自定义间隔的轮询引擎。
"""

import atexit
from datetime import datetime
from apscheduler.schedulers.background import BackgroundScheduler
from app.services.netmiko_svc import batch_backup_devices
from app.models import Device, BackupLog


def scheduled_backup_task(app):
    """
    具体的定时执行逻辑：按设备的自定义时间间隔拉取配置

    参数:
        app: Flask 应用实例，用于推入应用上下文。
    """
    # 必须手动推入上下文，否则 SQLAlchemy 无法访问数据库
    with app.app_context():
        # 1. 筛选：只查询开启了【自动备份】的设备
        devices = Device.query.filter_by(auto_backup=True).all()

        to_backup_ids = []
        now = datetime.now()

        # 2. 遍历设备，判断是否达到设定的时间间隔
        for d in devices:
            # 去 BackupLog 表中查询该设备上一次【成功】的备份记录
            last_log = BackupLog.query.filter_by(device_id=d.id, status='成功')\
                        .order_by(BackupLog.timestamp.desc()).first()

            # 规则 A: 如果开启了自动备份，但从来没有成功备份过，立刻加入队列
            if not last_log:
                to_backup_ids.append(d.id)
                continue

            # 规则 B: 计算当前时间与上次成功备份时间的差值（转换为分钟）
            delta = now - last_log.timestamp
            time_diff_minutes = delta.total_seconds() / 60.0

            # 如果距离上次备份的时间大于或等于设定的时间间隔，加入备份队列
            if time_diff_minutes >= d.backup_interval:
                to_backup_ids.append(d.id)

        # 3. 如果队列里有需要备份的设备，触发批量并发备份
        if to_backup_ids:
            print(f"\n[Scheduler] ⏰ 触发自动备份！找到 {len(to_backup_ids)} 台设备到达备份周期...")

            # 调用多线程批量备份接口，明确标注触发者为 "系统自动备份"
            results = batch_backup_devices(to_backup_ids, triggered_by='系统自动备份')

            # 简单统计执行结果
            success_count = sum(1 for res in results.values() if res.get('status') == '成功')
            fail_count = len(to_backup_ids) - success_count
            print(f"[Scheduler] ✅ 自动备份策略执行完毕。成功: {success_count} 台, 失败: {fail_count} 台。\n")


def init_scheduler(app):
    """
    初始化并启动全局定时调度器。

    参数:
        app: Flask 应用实例
    """
    # 使用 BackgroundScheduler，使定时任务在后台守护线程中运行，不阻塞 Web 主线程
    scheduler = BackgroundScheduler(daemon=True)

    # 【核心修改】：将定时任务从 cron(定时触发) 改为 interval(间隔轮询)
    scheduler.add_job(
        func=scheduled_backup_task,
        trigger='interval',
        minutes=1,  # 每分钟扫一次数据库，检查有没有到期的设备
        args=[app],  # 将 Flask 实例传给执行函数
        id='policy_backup_check',
        replace_existing=True
    )

    scheduler.start()
    print("[*] APScheduler 自动化策略巡检引擎已成功点火！每分钟执行一次周期检查。")

    # 注册退出事件：当 Flask Web 服务器停止时，优雅地关闭调度器释放资源
    atexit.register(lambda: scheduler.shutdown())