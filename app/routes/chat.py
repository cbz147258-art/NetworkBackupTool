import os
# Load .env file manually (no python-dotenv dependency)
_env_path = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), '.env')
if os.path.exists(_env_path):
    with open(_env_path, 'r', encoding='utf-8') as _f:
        for _line in _f:
            _line = _line.strip()
            if _line and not _line.startswith('#') and '=' in _line:
                _k, _v = _line.split('=', 1)
                os.environ.setdefault(_k.strip(), _v.strip())

import json
import urllib.request
from datetime import datetime
from flask import Blueprint, render_template, request, session, jsonify
from app import db
from app.models import Device, BackupLog, User
from app.routes.auth import login_required

chat_bp = Blueprint('chat', __name__)

DEEPSEEK_API_KEY = os.environ.get("DEEPSEEK_API_KEY", "")
DEEPSEEK_API_URL = 'https://api.deepseek.com/chat/completions'
DEEPSEEK_MODEL = 'deepseek-chat'


@chat_bp.route('/chat')
@login_required
def chat_page():
    return render_template('chat.html')


@chat_bp.route('/chat/device_status')
@login_required
def chat_device_status():
    devices = Device.query.all()
    return jsonify({'devices': [{'hostname': d.remark or d.ip_address, 'ip_address': d.ip_address, 'status': d.status or '未知'} for d in devices]})


@chat_bp.route('/chat', methods=['POST'])
@login_required
def chat_ask():
    question = request.form.get('question', '').strip()
    if not question:
        return jsonify({'error': '请输入问题'}), 400

    username = session.get('username', 'unknown')
    now_str = datetime.now().strftime('%Y-%m-%d %H:%M:%S')

    devices = Device.query.all()
    recent_logs = BackupLog.query.order_by(BackupLog.timestamp.desc()).limit(10).all()

    device_summary = chr(10).join([f"- {d.remark or d.ip_address} ({d.ip_address}) - 状态: {d.status or '未知'}" for d in devices]) if devices else '暂无设备数据'
    log_summary = chr(10).join([f"- [{l.timestamp}] {(l.device.remark or l.device.ip_address) if l.device else 'N/A'}: {l.status}" for l in recent_logs]) if recent_logs else '暂无日志数据'

    system_prompt = f"""你是一个专业的网络运维AI助手，帮助管理员管理网络设备。
当前系统有以下设备：
{device_summary}

最近的备份操作日志：
{log_summary}

请根据以上数据回答用户的问题。如果问题超出数据范围，请给出专业的网络运维建议。
回答要简洁、专业，用中文回复。"""

    try:
        body = json.dumps({
            'model': DEEPSEEK_MODEL,
            'messages': [
                {'role': 'system', 'content': system_prompt},
                {'role': 'user', 'content': question}
            ],
            'stream': False,
            'max_tokens': 2000,
            'temperature': 0.3
        }).encode('utf-8')
        req = urllib.request.Request(DEEPSEEK_API_URL, data=body, headers={
            'Authorization': f'Bearer {DEEPSEEK_API_KEY}',
            'Content-Type': 'application/json'
        }, method='POST')
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = json.loads(resp.read().decode('utf-8'))
        answer = data['choices'][0]['message']['content'].strip()
    except Exception as e:
        answer = f'AI请求出错: {str(e)}'

    return jsonify({'answer': answer, 'time': now_str})


@chat_bp.route('/chat/clear')
@login_required
def chat_clear():
    return jsonify({'status': 'ok'})
