"""
全局配置文件 (config.py)
用于配置 Flask 应用的核心参数、数据库连接路径以及加密密钥的管理。
毕业设计亮点说明：本配置模块实现了 Fernet 密钥的动态生成与本地持久化存储，
避免了每次重启服务器导致密钥重置，从而无法解密数据库中原有设备密码的致命缺陷。
"""

import os
from cryptography.fernet import Fernet

# 获取当前项目根目录的绝对路径
BASE_DIR = os.path.abspath(os.path.dirname(__file__))


def get_or_create_secret_key():
    """
    获取或创建对称加密密钥。
    如果本地存在 secret.key 文件，则读取现有的密钥；
    如果不存在，则使用 Fernet 生成一个新的密钥并保存，确保加解密的一致性。
    """
    key_path = os.path.join(BASE_DIR, 'secret.key')
    if os.path.exists(key_path):
        with open(key_path, 'rb') as key_file:
            return key_file.read()
    else:
        # 生成高强度的 URL 安全的 base64 编码的 32 字节密钥
        new_key = Fernet.generate_key()
        with open(key_path, 'wb') as key_file:
            key_file.write(new_key)
        return new_key


class Config:
    """Flask 应用的全局配置类"""

    # Flask Web 自身的安全密钥 (用于 Session 会话签名，防止伪造)
    SECRET_KEY = os.environ.get('SECRET_KEY') or 'hard-to-guess-string-for-dev'

    # 设备密码的 Fernet 对称加密密钥
    FERNET_KEY = get_or_create_secret_key()

    # SQLite 数据库的本地存储路径配置 (存放于项目根目录下)
    SQLALCHEMY_DATABASE_URI = 'sqlite:///' + os.path.join(BASE_DIR, 'network_backup.db')

    # 关闭 SQLAlchemy 的事件通知系统以节省内存消耗
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # 抓取的网络设备配置文件统一存放的物理目录
    BACKUP_DIR = os.path.join(BASE_DIR, 'backups')