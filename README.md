<p align="center">
  <h1>🔧 网络设备配置备份系统</h1>
  <p><strong>Network Device Configuration Backup & Management Tool</strong></p>
</p>

---

## 📋 项目简介

面向华为（Huawei VRP）和华三（H3C Comware）网络设备的自动化运维平台。基于 Flask + Netmiko 构建，提供设备纳管、配置备份、定时备份、配置下发、差异对比、用户权限管理等功能，支持 eNSP / HCL 模拟器及真实物理设备。

## ✨ 核心功能

- **设备纳管** — 添加/编辑/删除网络设备，支持 SSH 和 Telnet 协议，兼容密钥认证
- **配置备份** — 手动或自动抓取 `display current-configuration` 并存储为文本文件
- **定时备份** — 基于 APScheduler，每台设备可自定义备份间隔，分钟级轮询检查
- **并发引擎** — ThreadPoolExecutor 多线程批量备份，最多 10 路并发
- **配置下发** — 通过 Web 界面将命令行指令批量下发到目标设备
- **差异对比** — 历史配置文件的逐行 HTML 对比，颜色高亮新增/删除/修改
- **用户权限** — Admin / Operator / Guest 三级角色，基于装饰器的路由访问控制
- **操作审计** — 记录所有关键操作日志，满足等保审计溯源要求
- **密码加密** — Fernet 对称加密存储设备密码，密钥持久化确保重启后可解密
- **模拟器兼容** — 内置 eNSP/HCL 老旧 SSH 算法补丁，自动适配 Telnet 端口

## 🛠️ 技术栈

| 组件 | 技术 |
|------|------|
| Web 框架 | Flask 3.0 |
| ORM | Flask-SQLAlchemy（SQLite） |
| 网络自动化 | Netmiko 4.3 |
| 加密 | cryptography（Fernet） |
| 定时任务 | APScheduler 3.10 |
| 前端 | Jinja2 + Bootstrap 5 |
| 差异引擎 | difflib（HtmlDiff） |

## 📁 项目结构

```
NetworkBackupTool/
├── run.py                  # 项目启动入口
├── config.py               # 全局配置（密钥、数据库、备份路径）
├── init_db.py              # 数据库初始化脚本
├── requirements.txt        # Python 依赖清单
├── network_backup.db       # SQLite 数据库文件
├── secret.key              # Fernet 加密密钥
├── backups/                # 备份配置文件存放目录
├── app/
│   ├── __init__.py         # Flask 工厂函数 & Blueprint 注册
│   ├── models.py           # 数据模型（User, Device, BackupLog, OperationLog）
│   ├── routes/
│   │   ├── auth.py         # 登录/注册/用户管理路由
│   │   ├── backup.py       # 备份操作路由
│   │   ├── dashboard.py    # 仪表盘 & 首页路由
│   │   ├── device.py       # 设备 CRUD 路由
│   │   └── chat.py         # 聊天/助手页面路由
│   ├── services/
│   │   ├── netmiko_svc.py  # Netmiko 连接、备份、下发核心引擎
│   │   ├── scheduler.py    # 定时备份调度器
│   │   ├── crypto_svc.py   # Fernet 加解密服务
│   │   └── diff_svc.py     # 配置差异对比服务
│   ├── utils/
│   │   └── decorators.py   # 角色权限装饰器
│   └── templates/          # Jinja2 前端模板
└── .idea/                  # PyCharm IDE 配置
```

## 🚀 快速开始

### 环境要求

- Python 3.10+
- 可访问的目标网络设备（eNSP/HCL 模拟器或真实设备）

### 安装与运行

```bash
# 1. 克隆项目
git clone <repo-url>
cd NetworkBackupTool

# 2. 创建虚拟环境（推荐）
python -m venv venv
venv\Scripts\activate   # Windows
# source venv/bin/activate  # Linux/macOS

# 3. 安装依赖
pip install -r requirements.txt

# 4. 初始化数据库
python init_db.py

# 5. 启动服务
python run.py
```

启动后访问 **http://127.0.0.1:5000/auth/login**，使用默认账号登录。

> 默认管理员账号：`admin` / `admin123`（可通过 `init_db.py` 查看和修改）

## 📖 使用指南

### 1. 设备纳管

在添加设备前，请确保目标设备已开启远程管理服务并配置了管理员账号。

<details>
<summary><b>📲 华为设备 (Huawei VRP) 前置配置</b></summary>

**开启 Telnet：**
```
system-view
telnet server enable
user-interface vty 0 4
 authentication-mode aaa
 quit
aaa
 local-user admin password cipher admin@123
 local-user admin privilege level 15
 local-user admin service-type telnet ssh
 quit
```

**开启 SSH（推荐）：**
```
system-view
rsa local-key-pair create
stelnet server enable
user-interface vty 0 4
 authentication-mode aaa
 protocol inbound ssh
 quit
aaa
 local-user admin password cipher admin@123
 local-user admin privilege level 15
 local-user admin service-type ssh telnet
 quit
```
</details>

<details>
<summary><b>📲 华三设备 (H3C Comware) 前置配置</b></summary>

**开启 Telnet：**
```
system-view
telnet server enable
line vty 0 4
 authentication-mode scheme
 quit
local-user admin class manage
 password simple admin@123
 authorization-attribute user-role network-admin
 service-type telnet ssh
 quit
```

**开启 SSH（推荐）：**
```
system-view
public-key local create rsa
ssh server enable
line vty 0 4
 authentication-mode scheme
 protocol inbound ssh
 quit
local-user admin class manage
 password simple admin@123
 authorization-attribute user-role network-admin
 service-type ssh telnet
 quit
```
</details>

### 2. 配置备份

- **手动备份**：设备列表页选择设备 → 点击「备份」
- **自动备份**：编辑设备 → 开启「自动备份」→ 设置间隔（分钟）
- 系统每分钟检查一次，到达间隔后自动触发备份
- 备份文件保存在 `backups/` 目录，按日期分文件夹存储

### 3. 配置下发

- 进入「部署中心」页面
- 选择目标设备和场景模板（或手动输入命令）
- 系统自动翻译为设备指令并下发执行

### 4. 配置对比

- 在备份日志中选择两个历史备份文件
- 系统生成 HTML 格式的逐行差异对比表
- 绿色 = 新增，红色 = 删除，黄色 = 修改

### 5. 用户管理

| 角色 | 权限 |
|------|------|
| Admin | 全部功能（含用户管理） |
| Operator | 设备管理、备份、下发 |
| Guest | 仅查看（仪表盘、备份记录） |

## ⚠️ 注意事项

1. **权限要求**：设备账号必须拥有最高管理权限（华为 `privilege level 15`，华三 `network-admin`），否则无法执行 `display current-configuration`
2. **密钥安全**：`secret.key` 文件存储 Fernet 密钥，请勿泄露或删除。删除后将无法解密已存储的设备密码
3. **模拟器延迟**：eNSP 模拟器响应较慢，系统已设置 `global_delay_factor=3.0` 和 `timeout=30s`，如仍有超时可适当调大
4. **并发限制**：批量备份最多 10 路并发，避免模拟器宿主机资源耗尽
5. **数据库**：使用 SQLite，生产环境建议迁移至 PostgreSQL/MySQL

## 📄 License

本项目仅用于学习和毕业设计参考。
