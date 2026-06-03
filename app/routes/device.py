"""
设备管理业务路由模块 (app/routes/device.py)
"""

from flask import Blueprint, render_template, request, flash, redirect, url_for, session, jsonify
from app.models import Device, OperationLog, BackupLog
from app import db
from app.routes.auth import login_required
from app.utils.decorators import operator_required, admin_required
from app.services.netmiko_svc import generate_commands_from_template, deploy_config_to_device

device_bp = Blueprint('device', __name__, url_prefix='/device')

@device_bp.route('/list')
@login_required
def list_devices():
    devices = db.session.execute(
        db.select(Device).order_by(Device.created_at.desc())
    ).scalars().all()
    return render_template('devices.html', devices=devices)

@device_bp.route('/add', methods=['POST'])
@login_required
@operator_required
def add_device():
    ip_address = request.form.get('ip_address')
    vendor = request.form.get('vendor')
    remark = request.form.get('remark', '')
    protocol = request.form.get('protocol')
    port = request.form.get('port', type=int)
    username = request.form.get('username')
    # 【新增】：接收前端传来的备份间隔（如果没传则默认1440分钟）
    backup_interval = request.form.get('backup_interval', type=int) or 1440

    auth_method = request.form.get('auth_method', 'password')
    password = request.form.get('password', '')
    priv_key_path = request.form.get('priv_key_path', '')

    if not ip_address or not vendor:
        flash('添加失败：设备 IP 地址和厂商类型为必填项！', 'danger')
        return redirect(url_for('device.list_devices'))

    existing_device = Device.query.filter_by(ip_address=ip_address).first()
    if existing_device:
        flash(f'添加失败：IP 地址 {ip_address} 的设备已存在系统中！', 'warning')
        return redirect(url_for('device.list_devices'))

    new_device = Device(
        ip_address=ip_address,
        vendor=vendor,
        remark=remark,
        protocol=protocol,
        port=port,
        username=username,
        auth_method=auth_method,
        priv_key_path=priv_key_path,
        backup_interval=backup_interval, # 【新增】存入备份间隔
        status='未测试'
    )

    if auth_method == 'password':
        new_device.device_password = password

    try:
        db.session.add(new_device)
        op_log = OperationLog(
            user_id=session.get('user_id'),
            action=f"添加新设备：{ip_address} ({vendor}) [认证方式: {auth_method}]"
        )
        db.session.add(op_log)
        db.session.commit()
        flash(f'成功添加设备：{ip_address}', 'success')
    except Exception as e:
        db.session.rollback()
        flash(f'数据库写入异常：{str(e)}', 'danger')

    return redirect(url_for('device.list_devices'))

@device_bp.route('/delete/<int:device_id>', methods=['POST'])
@login_required
def delete_device(device_id):
    if session.get('role') != 'admin':
        flash('越权访问拒绝：只有系统管理员可以删除设备资产！', 'danger')
        return redirect(url_for('device.list_devices'))

    device = db.get_or_404(Device, device_id)
    ip_backup = device.ip_address

    try:
        BackupLog.query.filter_by(device_id=device.id).delete()
        db.session.delete(device)

        op_log = OperationLog(
            user_id=session.get('user_id'),
            action=f"删除了设备及其关联的所有备份记录：{ip_backup}"
        )
        db.session.add(op_log)

        db.session.commit()
        flash(f'设备 {ip_backup} 及其所有历史备份记录已从系统中彻底移除。', 'info')
    except Exception as e:
        db.session.rollback()
        flash(f'删除失败，可能存在数据关联冲突：{str(e)}', 'danger')

    return redirect(url_for('device.list_devices'))


@device_bp.route('/edit/<int:device_id>', methods=['POST'])
@login_required
def edit_device(device_id):
    if session.get('role') != 'admin':
        flash('越权访问拒绝：只有系统管理员可以编辑设备资产！', 'danger')
        return redirect(url_for('device.list_devices'))

    device = db.get_or_404(Device, device_id)

    try:
        device.ip_address = request.form.get('ip_address', device.ip_address)
        device.vendor = request.form.get('vendor', device.vendor)
        device.remark = request.form.get('remark', device.remark)
        device.protocol = request.form.get('protocol', device.protocol)
        device.port = request.form.get('port', type=int) or device.port
        device.username = request.form.get('username', device.username)

        # 【新增】：编辑时更新备份间隔
        device.backup_interval = request.form.get('backup_interval', type=int) or device.backup_interval

        auth_method = request.form.get('auth_method')
        if auth_method:
            device.auth_method = auth_method

        if device.auth_method == 'password':
            new_pwd = request.form.get('password')
            if new_pwd and new_pwd.strip():
                device.device_password = new_pwd.strip()
        elif device.auth_method == 'key':
            new_key = request.form.get('priv_key_path')
            if new_key and new_key.strip():
                device.priv_key_path = new_key.strip()

        op_log = OperationLog(
            user_id=session.get('user_id'),
            action=f"编辑了设备信息：{device.ip_address}"
        )
        db.session.add(op_log)

        db.session.commit()
        flash(f'设备 {device.ip_address} 信息修改成功！', 'success')

    except Exception as e:
        db.session.rollback()
        flash(f'设备修改失败：{str(e)}', 'danger')

    return redirect(url_for('device.list_devices'))

# ==========================================================
# 【新增】：无刷新切换自动备份状态的 API 接口
# ==========================================================
@device_bp.route('/toggle_auto_backup/<int:device_id>', methods=['POST'])
@login_required
@operator_required
def toggle_auto_backup(device_id):
    device = db.session.get(Device, device_id)
    if not device:
        return jsonify({"status": "error", "message": "设备不存在"}), 404

    # 状态取反 (如果开着就关掉，如果关着就打开)
    device.auto_backup = not device.auto_backup
    db.session.commit()

    return jsonify({
        "status": "success",
        "is_auto": device.auto_backup,
        "message": f"已{'开启' if device.auto_backup else '关闭'}自动备份"
    })

@device_bp.route('/deploy/<int:device_id>', methods=['POST'])
@login_required
@operator_required
def deploy_config(device_id):
    data = request.get_json()
    commands = data.get('commands', '')

    if not commands.strip():
        return jsonify({"status": "失败", "message": "命令不能为空！", "output": ""}), 400

    result = deploy_config_to_device(device_id, commands)
    return jsonify(result)


@device_bp.route('/deploy/wizard/<int:device_id>', methods=['POST'])
@login_required
@operator_required
def deploy_wizard(device_id):
    data = request.get_json()
    scenario = data.get('scenario')
    params = data.get('params', {})

    device = db.get_or_404(Device, device_id)
    commands_str = generate_commands_from_template(device.vendor, scenario, params)

    if not commands_str:
        return jsonify({"status": "失败", "message": "无法生成配置命令，请检查参数！", "output": ""}), 400

    result = deploy_config_to_device(device_id, commands_str)
    result['generated_cmds'] = commands_str
    return jsonify(result)

@device_bp.route('/deploy_center', methods=['GET'])
@login_required
def deploy_center_page():
    devices = db.session.query(Device).all()
    return render_template('deploy_center.html', devices=devices)