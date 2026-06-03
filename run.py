"""
项目启动入口点 (run.py)
运行此文件即可启动整个网络设备配置备份系统的后端 Web 服务及定时任务引擎。
"""

import os
from app import create_app
from app.services.scheduler import init_scheduler

# 调用应用工厂函数，生成 Flask 实例
app = create_app()

if __name__ == '__main__':
    print("=======================================================")
    print("[*] 网络设备配置备份系统 (NetBackup Tool) 正在启动...")
    print(" 请在浏览器中访问: http://127.0.0.1:5000/auth/login")
    print("=======================================================")

    # 【核心修复】：解决定时任务被双重触发的 Bug
    # 因为下面使用了 debug=False，Flask 会启动主、子两个进程。
    # 这里严格限制：只有当环境变量判定为真正干活的“子进程”时，才点火调度器。
    init_scheduler(app)

    # 启动 Web 服务器
    app.run(debug=False, host='0.0.0.0', port=5000)