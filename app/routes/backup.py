"""
备份与比对业务路由模块 (app/routes/backup.py)
"""
import os
import difflib
from datetime import datetime, timedelta
from flask import Blueprint, render_template, request, flash, redirect, url_for, session, current_app
from app.models import Device, BackupLog, OperationLog, User
from app import db
from app.routes.auth import login_required
from app.utils.decorators import operator_required
from app.services.netmiko_svc import backup_single_device
from app.services.diff_svc import generate_diff_html

backup_bp = Blueprint('backup', __name__, url_prefix='/backup')

@backup_bp.route('/view/<int:log_id>')
@login_required
def view_backup_file(log_id):
    """查看单次备份的配置文件原文"""
    log = db.get_or_404(BackupLog, log_id)
    if not log.file_path:
        return "数据库中没有记录该备份的文件路径。", 404

    backup_dir = current_app.config['BACKUP_DIR']
    filepath = os.path.join(backup_dir, log.file_path)

    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            content = f.read()
        return content
    except FileNotFoundError:
        return f"文件丢失：在服务器路径 {filepath} 下找不到该配置文件。", 404
    except Exception as e:
        return f"读取文件时发生未知错误: {str(e)}", 500

@backup_bp.route('/logs')
@login_required
def log_list():
    """展示系统的历史备份日志列表 (支持多维度组合检索)"""
    device_id = request.args.get('device_id', type=int)
    status_filter = request.args.get('status')
    start_date = request.args.get('start_date')
    end_date = request.args.get('end_date')

    query = BackupLog.query.join(Device).order_by(BackupLog.timestamp.desc())

    if device_id:
        query = query.filter(BackupLog.device_id == device_id)
    if status_filter:
        query = query.filter(BackupLog.status == status_filter)
    if start_date:
        try:
            start_obj = datetime.strptime(start_date, '%Y-%m-%d')
            query = query.filter(BackupLog.timestamp >= start_obj)
        except ValueError:
            pass
    if end_date:
        try:
            end_obj = datetime.strptime(end_date, '%Y-%m-%d') + timedelta(days=1)
            query = query.filter(BackupLog.timestamp < end_obj)
        except ValueError:
            pass

    logs = query.all()
    devices = db.session.query(Device).all()

    return render_template('backup_logs.html', logs=logs, devices=devices)


@backup_bp.route('/trigger/<int:device_id>', methods=['POST'])
@login_required
@operator_required
def trigger_backup(device_id):
    """手动触发单台设备的备份"""
    device = db.get_or_404(Device, device_id)

    # 获取当前用户的 ID
    user_id = session.get('user_id')

    # 从数据库查询当前登录用户的用户名
    current_user = db.session.get(User, user_id)
    # 如果找到了用户就用用户名，否则备用显示为 '未知用户'
    operator_name = current_user.username if current_user else '未知用户'

    op_log = OperationLog(
        user_id=user_id,
        action=f"手动触发设备 {device.ip_address} 的配置备份"
    )
    db.session.add(op_log)
    db.session.commit()

    # 将真实用户名传入 triggered_by，并同时传入 user_id 以建立数据库外键关联
    result = backup_single_device(device_id, triggered_by=operator_name, user_id=user_id)

    if result and result.get('status') == '成功':
        flash(f'设备 {device.ip_address} 备份成功！', 'success')
    else:
        msg = result.get('message') if result else "未知系统错误"
        flash(f'设备 {device.ip_address} 备份失败：{msg}', 'danger')

    return redirect(url_for('device.list_devices'))

# ===== 对比 =====
@backup_bp.route('/diff', methods=['GET'])
@login_required
def compare_view():
    """对比两个版本之间的差异"""
    log1_id = request.args.get('log1_id', type=int)
    log2_id = request.args.get('log2_id', type=int)

    if not log1_id or not log2_id:
        flash('⚠️ 必须勾选两个历史版本才能进行对比！', 'warning')
        return redirect(url_for('backup.log_list'))

    log1 = db.get_or_404(BackupLog, log1_id)
    log2 = db.get_or_404(BackupLog, log2_id)

    if log1.timestamp > log2.timestamp:
        log1, log2 = log2, log1

    backup_dir = current_app.config['BACKUP_DIR']
    file1_path = os.path.join(backup_dir, log1.file_path) if log1.file_path else None
    file2_path = os.path.join(backup_dir, log2.file_path) if log2.file_path else None

    def read_file_lines(filepath):
        if not filepath or not os.path.exists(filepath):
            return []
        with open(filepath, 'r', encoding='utf-8') as f:
            return f.readlines()

    lines1 = read_file_lines(file1_path)
    lines2 = read_file_lines(file2_path)

    differ = difflib.HtmlDiff(wrapcolumn=90)
    diff_html = differ.make_table(
        lines1, lines2,
        fromdesc=f"← 旧版本 (ID: {log1.id}) [{log1.timestamp.strftime('%Y-%m-%d %H:%M:%S')}]",
        todesc=f"新版本 (ID: {log2.id}) [{log2.timestamp.strftime('%Y-%m-%d %H:%M:%S')}] →",
        context=True,
        numlines=5
    )

    return render_template('compare.html', diff_html=diff_html, device=log1.device)