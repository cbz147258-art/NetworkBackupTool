"""
Flask 应用工厂初始化模块 (app/__init__.py)
"""
import os
from flask import Flask, redirect, url_for
from flask_sqlalchemy import SQLAlchemy
from config import Config

db = SQLAlchemy()

def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)

    # 确保备份目录存在
    if not os.path.exists(app.config['BACKUP_DIR']):
        os.makedirs(app.config['BACKUP_DIR'])

    db.init_app(app)

    # ==========================================================
    # 蓝图 (Blueprint) 注册区域：将分散的路由模块挂载到主程序
    # ==========================================================
    from app.routes.auth import auth_bp
    from app.routes.backup import backup_bp
    from app.routes.dashboard import dashboard_bp
    from app.routes.device import device_bp
    from app.routes.chat import chat_bp

    app.register_blueprint(auth_bp, url_prefix='/auth')
    app.register_blueprint(backup_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(device_bp)
    app.register_blueprint(chat_bp)

    # 【防 404 核心机制】：访问根目录时，自动重定向到登录页面
    @app.route('/')
    def index():
        return redirect(url_for('auth.login'))

    return app