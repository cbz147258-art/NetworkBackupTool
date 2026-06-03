from app import create_app, db
from app.models import User, Device, BackupLog

app = create_app()

with app.app_context():
    print("[*] 正在准备重建数据库结构...")
    db.drop_all()  # 注意：这会清空之前的测试数据！
    db.create_all()

    print("[*] 正在初始化权限账号...")
    # 1. 创建超级管理员
    admin = User(username='admin', role='admin')
    admin.set_password('admin123')
    db.session.add(admin)

    # 2. 创建操作员
    operator = User(username='operator', role='operator')
    operator.set_password('123456')
    db.session.add(operator)

    # 3. 创建游客
    guest = User(username='guest', role='guest')
    guest.set_password('123456')
    db.session.add(guest)

    db.session.commit()
    print("[+] 数据库及账号初始化完美竣工！")
    print("========= 您的测试凭证 =========")
    print("管理员: admin / admin123")
    print("操作员: operator / 123456")
    print("游  客: guest / 123456")
    print("================================")