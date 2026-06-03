from functools import wraps
from flask import abort, session

def admin_required(f):
    """仅限 Admin 访问"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if session.get('role') != 'admin':
            abort(403) # 拒绝访问
        return f(*args, **kwargs)
    return decorated_function

def operator_required(f):
    """Admin 和 Operator 均可访问，Guest 拦截"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if session.get('role') not in ['admin', 'operator']:
            abort(403) # 拒绝访问
        return f(*args, **kwargs)
    return decorated_function