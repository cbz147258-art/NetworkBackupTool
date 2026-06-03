"""
密码加解密服务模块 (app/services/crypto_svc.py)

该模块利用 cryptography 库的 Fernet 对称加密算法，为网络设备密码提供安全的加解密功能。
在网络自动化运维系统中，由于后台脚本需要自动登录设备（如 eNSP/HCL 模拟器中的路由器），
因此不能像用户登录那样使用不可逆的哈希算法（如 SHA256），必须使用可逆的对称加密。
本模块从全局配置中读取唯一密钥，确保密文只有在本系统中才能被解密。
"""

from cryptography.fernet import Fernet
from config import Config

# 从全局配置文件中获取预先生成并持久化存储的 Fernet 密钥
# 初始化 Fernet 加密套件实例
fernet_suite = Fernet(Config.FERNET_KEY)


def encrypt_password(plain_text: str) -> str:
    """
    将明文密码加密为安全的密文字符串。

    参数:
        plain_text (str): 用户输入的明文密码。

    返回:
        str: 加密后的密文字符串（解码为 utf-8 格式便于存入数据库）。

    异常处理:
        如果传入为空，则直接返回空字符串，避免加密异常。
    """
    if not plain_text:
        return ""
    # Fernet 需要 bytes 类型，因此先将明文 encode，加密后再 decode 成字符串存入 SQLite
    cipher_text_bytes = fernet_suite.encrypt(plain_text.encode('utf-8'))
    return cipher_text_bytes.decode('utf-8')


def decrypt_password(cipher_text: str) -> str:
    """
    将数据库中存储的密文字符串解密还原为明文密码，供 Netmiko 建立 SSH/Telnet 连接时使用。

    参数:
        cipher_text (str): 数据库中读取的加密字符串。

    返回:
        str: 解密后的明文密码。
    """
    if not cipher_text:
        return ""
    try:
        # 将密文字符串 encode 为 bytes，解密后再 decode 还原为明文字符串
        plain_text_bytes = fernet_suite.decrypt(cipher_text.encode('utf-8'))
        return plain_text_bytes.decode('utf-8')
    except Exception as e:
        # 在实际运维环境中，若密钥被意外重置，解密将失败。
        # 捕获异常可防止整个连接线程崩溃
        print(f"解密密码失败: {str(e)}")
        return ""