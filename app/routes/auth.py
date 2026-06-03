"""
身份验证与权限路由模块 (app/routes/auth.py)

处理用户登录、注销逻辑，并提供核心的 RBAC (基于角色的访问控制) 装饰器。
利用 Flask 的 session 机制保持用户状态，结合 Blueprint 蓝图实现模块化路由。
"""

from functools import wraps
from flask import Blueprint, render_template, redirect, url_for, flash, request, session
from app.models import User
from app import db
from app.models import OperationLog

# 定义身份验证蓝图，后续将在 app/__init__.py 中统一注册
auth_bp = Blueprint('auth', __name__)


def login_required(f):
    """
    基础登录拦截装饰器：
    用于保护需要登录才能访问的视图函数。如果检测到 session 中没有 user_id，
    则强制重定向到登录页面，并在 URL 参数中附带原本想访问的 next 地址。
    """

    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            flash('请先登录系统。', 'danger')
            return redirect(url_for('auth.login', next=request.url))
        return f(*args, **kwargs)

    return decorated_function


def admin_required(f):
    """
    高阶权限拦截装饰器：
    专门用于保护高危接口（如：自动化配置下发、用户管理）。
    不仅要求用户已登录，还要求其角色必须为 'admin'。
    """

    @wraps(f)
    def decorated_function(*args, **kwargs):
        # 1. 先验证是否登录
        if 'user_id' not in session:
            return redirect(url_for('auth.login'))

        # 2. 从数据库查验用户真实角色，防止 session 被恶意篡改
        user = db.session.get(User, session['user_id'])
        if not user or user.role != 'admin':
            flash('越权访问拒绝：只有系统管理员可执行此高危操作！', 'danger')
            # 权限不足时退回系统的控制台主页 (dashboard 蓝图待开发)
            return redirect(url_for('dashboard.index'))

        return f(*args, **kwargs)

    return decorated_function


@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
    """
    处理用户登录逻辑。
    GET 请求：渲染并返回登录页面的 HTML 表单。
    POST 请求：接收前端提交的账号密码，查库核对，成功则写入 Session。
    """
    # 如果用户已经处于登录状态，直接放行到控制台主页
    if 'user_id' in session:
        return redirect(url_for('dashboard.index'))

    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')

        # 查询数据库比对账号
        user = User.query.filter_by(username=username).first()

        # 使用 models.py 中定义的 check_password 方法校验哈希密文
        if user and user.check_password(password):
            # 校验通过，签发 Session 令牌
            session['user_id'] = user.id
            session['username'] = user.username
            session['role'] = user.role
            flash(f'欢迎回来，{user.username}！', 'success')

            # 支持智能跳转：登录后回到之前被拦截的页面
            next_page = request.args.get('next')
            return redirect(next_page or url_for('dashboard.index'))
        else:
            flash('用户名或密码错误，请检查后重试。', 'danger')

    # 渲染登录页面 (我们在 Step 6 会编写美观的 Bootstrap 5 界面)
    return render_template('login.html')


@auth_bp.route('/logout')
def logout():
    """
    处理用户注销逻辑，清空当前 Session，安全退出。
    """
    session.clear()
    flash('您已成功安全退出系统。', 'info')
    return redirect(url_for('auth.login'))


# ==========================================================
# 顶级权限区域：用户管理控制台 (仅限 Admin 访问)
# ==========================================================
from app.utils.decorators import admin_required
from app.models import User
from app import db


@auth_bp.route('/users', methods=['GET'])
@login_required
@admin_required
def manage_users():
    """渲染用户管理大盘"""
    # 按照 ID 升序排列，老 admin 永远在第一行
    users = db.session.execute(db.select(User).order_by(User.id.asc())).scalars().all()
    return render_template('users.html', users=users)


@auth_bp.route('/users/add', methods=['POST'])
@login_required
@admin_required
def add_user():
    """处理注册新用户的请求"""
    username = request.form.get('username')
    password = request.form.get('password')
    role = request.form.get('role')

    # 查重校验
    existing_user = db.session.execute(db.select(User).filter_by(username=username)).scalar_one_or_none()
    if existing_user:
        flash(f'注册失败：用户名 "{username}" 已被占用！', 'danger')
        return redirect(url_for('auth.manage_users'))

    # 创建新用户
    new_user = User(username=username, role=role)
    new_user.set_password(password)

    db.session.add(new_user)
    db.session.commit()
    flash(f'成功注册新账号：{username} (分配权限: {role})', 'success')
    return redirect(url_for('auth.manage_users'))


@auth_bp.route('/users/delete/<int:user_id>', methods=['POST'])
@login_required
@admin_required
def delete_user(user_id):
    """处理删除用户的请求"""
    # 【防呆设计】绝对不能让管理员把自己给删了
    if user_id == session.get('user_id'):
        flash('🚫 危险拦截：您不能注销当前正在登录的管理员账号！', 'danger')
        return redirect(url_for('auth.manage_users'))

    user = db.get_or_404(User, user_id)
    username_backup = user.username

    db.session.delete(user)
    db.session.commit()
    flash(f'员工账号 "{username_backup}" 已被永久吊销。', 'info')
    return redirect(url_for('auth.manage_users'))


@auth_bp.route('/users/role/<int:user_id>', methods=['POST'])
@login_required
@admin_required
def update_role(user_id):
    """处理修改用户角色的请求"""
    # 【防呆设计】不能修改自己的权限，防止管理员把自己降级成游客导致系统失控
    if user_id == session.get('user_id'):
        flash('🚫 危险拦截：为保证系统安全，最高管理员无法修改自身的权限级别！', 'danger')
        return redirect(url_for('auth.manage_users'))

    user = db.get_or_404(User, user_id)
    new_role = request.form.get('role')

    user.role = new_role
    db.session.commit()
    flash(f'权限变更生效：已将 "{user.username}" 的权限调级为 {new_role}。', 'success')
    return redirect(url_for('auth.manage_users'))


@auth_bp.route('/audit_logs', methods=['GET'])
@login_required
@admin_required
def audit_logs():
    """渲染系统操作审计日志页面"""
    # 按照时间倒序查询最新的 200 条操作日志
    # 这里使用了 limit 防止日志过多导致网页卡顿
    logs = db.session.query(OperationLog).order_by(OperationLog.timestamp.desc()).limit(200).all()

    return render_template('operation_logs.html', logs=logs)