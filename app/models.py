"""
数据库模型定义模块 (app/models.py)
利用 Flask-SQLAlchemy 提供的 ORM (对象关系映射) 技术，将面向对象的 Python 类
映射为底层 SQLite 数据库中的关系型数据表。
包含四大核心业务表：用户表(User)、设备表(Device)、备份日志表(BackupLog)和操作审计表(OperationLog)。
"""
from datetime import datetime
from app import db
from werkzeug.security import generate_password_hash, check_password_hash
from app.services.crypto_svc import encrypt_password, decrypt_password

class User(db.Model):
    __tablename__ = 'users'
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(50), unique=True, nullable=False)
    password_hash = db.Column(db.String(128), nullable=False)

    # 角色字段，默认值为 'guest'
    # 约定：'admin' (管理员), 'operator' (操作员), 'guest' (游客)
    role = db.Column(db.String(20), nullable=False, default='guest')

    created_at = db.Column(db.DateTime, default=datetime.now)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)


class Device(db.Model):
    """
    网络设备资产表：存储 eNSP、HCL 模拟器或真实物理设备的连接凭证及基本信息。
    """
    __tablename__ = 'devices'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    ip_address = db.Column(db.String(50), nullable=False, index=True)
    # 厂商类型标识，用于 Netmiko 匹配对应的 device_type (如 'huawei', 'hp_comware')
    vendor = db.Column(db.String(50), nullable=False)

    # 设备备注/别名 (例如：R1, 核心交换机)
    remark = db.Column(db.String(100), default='')

    # ==========================================
    # 自动备份功能相关字段
    # ==========================================
    auto_backup = db.Column(db.Boolean, default=False)  # 自动备份开关，默认关闭
    backup_interval = db.Column(db.Integer, default=1440)  # 备份间隔(分钟)，默认1440分钟(24小时)
    last_backup_time = db.Column(db.DateTime, nullable=True)  # 记录最后一次成功备份的时间
    # ==========================================

    status = db.Column(db.String(50), default='未测试')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    # 模拟器环境常用 Telnet，真机多用 SSH
    protocol = db.Column(db.String(20), default='telnet')
    # 模拟器的 Telnet 端口通常为 23，但也支持自定义
    port = db.Column(db.Integer, default=23)
    username = db.Column(db.String(100), nullable=True)
    # 认证方式与私钥文件路径
    auth_method = db.Column(db.String(20), default='password')  # 值可以是 'password' 或 'key'
    priv_key_path = db.Column(db.String(255), nullable=True)  # 存储私钥在服务器上的绝对路径
    # 存储经 Fernet 对称加密后的设备密码密文
    _device_password = db.Column('device_password', db.String(256), nullable=True)
    # 设备状态标识，如 '在线', '离线', '未测试'
    status = db.Column(db.String(50), default='未测试')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    @property
    def device_password(self):
        """Getter: 获取解密后的设备明文密码，供 Netmiko 连接使用"""
        return decrypt_password(self._device_password)

    @device_password.setter
    def device_password(self, raw_password):
        """Setter: 在保存设备信息时，自动将明文密码加密后存入数据库"""
        self._device_password = encrypt_password(raw_password)


class BackupLog(db.Model):
    __tablename__ = 'backup_logs'
    id = db.Column(db.Integer, primary_key=True)
    device_id = db.Column(db.Integer, db.ForeignKey('devices.id'), nullable=False)

    # 记录是哪个用户触发的操作（允许为空，以防系统自动任务触发）
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)

    status = db.Column(db.String(20), nullable=False)
    file_path = db.Column(db.String(255))
    message = db.Column(db.Text)
    triggered_by = db.Column(db.String(50), default='手动执行')
    timestamp = db.Column(db.DateTime, default=datetime.now)

    # 建立与 User 的关联关系
    user = db.relationship('User', backref=db.backref('backup_logs', lazy=True))
    device = db.relationship('Device', backref=db.backref('backup_logs', lazy=True))


class OperationLog(db.Model):
    """
    操作审计日志表：记录系统中用户的各项关键操作，确保操作可追溯，满足等保审计要求。
    """
    __tablename__ = 'operation_logs'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    # 允许 user_id 为空（针对系统自动触发的定时任务）
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    # 操作动作描述，例如 "下发 VLAN 10 配置到 192.168.56.10"
    action = db.Column(db.String(255), nullable=False)
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)

    user = db.relationship('User', backref=db.backref('operations', lazy=True))