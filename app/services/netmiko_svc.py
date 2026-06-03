import os
import time
import logging
from datetime import datetime
import concurrent.futures
from paramiko.transport import Transport
from netmiko import ConnectHandler
from flask import current_app
from app import db
from app.models import Device, BackupLog

# ==========================================================
# 【核心黑科技补丁】：强制向下兼容 eNSP 的老旧 SSH 算法
# 解决 "no matching key exchange method found"
# ==========================================================
try:
    if 'diffie-hellman-group1-sha1' not in Transport._preferred_kex:
        Transport._preferred_kex = (
                                       'diffie-hellman-group1-sha1',
                                       'diffie-hellman-group14-sha1',
                                       'diffie-hellman-group-exchange-sha1'
                                   ) + Transport._preferred_kex
except Exception as e:
    logging.warning(f"SSH 算法兼容补丁加载失败: {e}")


def _build_netmiko_dict(device) -> dict:
    """
    根据 Device 对象构建 netmiko 连接所需的字典参数
    加入 SSH 免密认证 (Key-based Authentication) 逻辑，并动态适配 Telnet/SSH
    """
    # 1. 确定基础厂商
    vendor = getattr(device, 'vendor', 'huawei').lower()
    device_type = 'huawei' if 'huawei' in vendor else 'hp_comware'

    # 2. 精准匹配协议（强制转小写，防止大小写导致匹配失败）
    protocol = getattr(device, 'protocol', 'ssh').lower()
    if protocol == 'telnet':
        device_type += '_telnet'

    netmiko_dict = {
        'device_type': device_type,
        'host': device.ip_address,
        'username': device.username,
        'port': device.port,

        # 【关键修复】：eNSP 模拟器响应较慢，将全局延迟因子调大至 3.0
        'global_delay_factor': 3.0,
        # 【关键修复】：连接超时时间延长到 15 秒
        'timeout': 30,
        'auth_timeout': 60,
        # 【关键修复】：开启全局会话日志，供排错使用
        'session_log': 'netmiko_session.log',
    }

    # 3. 动态判断认证方式
    if getattr(device, 'auth_method', 'password') == 'key' and getattr(device, 'priv_key_path', None):
        netmiko_dict['use_keys'] = True
        netmiko_dict['key_file'] = device.priv_key_path
        netmiko_dict['password'] = ''  # 清空密码以防冲突
    else:
        netmiko_dict['password'] = device.device_password

    return netmiko_dict


def backup_single_device(device_id: int, triggered_by: str = '系统自动备份', user_id: int = None) -> dict:
    """连接设备并抓取配置，包含按日期分类存储与厂商+备注命名逻辑"""
    from app import create_app
    app = current_app._get_current_object() if current_app else create_app()

    with app.app_context():
        device = db.session.get(Device, device_id)
        if not device:
            return {"status": "失败", "message": "数据库中找不到该设备"}

        # 在创建备份日志时，同时保存 user_id 和 触发者名称
        log = BackupLog(device_id=device.id, triggered_by=triggered_by, user_id=user_id)
        net_connect = None

        try:
            # 直接使用完善后的参数字典，不再需要手动拼接 device_type
            device_dict = _build_netmiko_dict(device)
            vendor = device.vendor.lower()

            print(f"[*] 准备连接 {device.ip_address} (协议: {device.protocol})...")

            # ==========================================================
            # 【排错补丁：核对凭证与强开日志】
            # ==========================================================
            usr = str(device_dict.get('username', ''))
            pwd = str(device_dict.get('password', ''))

            print(f"====== 【底层凭证 】 ======")
            print(f"1. 提取的用户名: [{usr}] (长度: {len(usr)})")
            print(f"2. 提取的密码: [{pwd}] (长度: {len(pwd)})")
            print(f"3. 真实设备类型: {device_dict.get('device_type')}")
            print(f"=================================")

            # 强制将日志生成在项目根目录，确保你能找到！
            import os
            debug_log_path = os.path.join(os.getcwd(), 'netmiko_debug_telnet.log')
            device_dict['session_log'] = debug_log_path
            print(f"[*] 交互日志将写入: {debug_log_path}")

            # 针对 eNSP Telnet 容易丢失首个字符的 Bug，做参数微调
            if 'telnet' in device_dict.get('device_type', ''):
                device_dict['fast_cli'] = False  # 关闭快速模式，给模拟器反应时间
            # ==========================================================

            net_connect = ConnectHandler(**device_dict)

            # ==========================================================
            # 【毕设核心算法：底层流式接收与智能状态机】
            # ==========================================================
            print("[*] 正在执行防断流、防分页流式抓取算法...")

            # 1. 暴力唤醒并清空通道
            net_connect.write_channel("\n\n")
            time.sleep(1)
            net_connect.write_channel("return\n")
            time.sleep(1)
            net_connect.read_channel()  # 抽干预连接产生的脏数据

            # 2. 尝试下发关闭分页指令
            disable_cmd = "screen-length 0 temporary\n" if 'huawei' in vendor else "screen-length disable\n"
            net_connect.write_channel(disable_cmd)
            time.sleep(1)
            net_connect.read_channel()

            # 3. 下发核心指令
            net_connect.write_channel("dis cu\n")

            # 4. 流式缓冲池
            output = ""
            empty_reads = 0

            for i in range(120):
                time.sleep(1)
                chunk = net_connect.read_channel()

                if chunk:
                    output += chunk
                    empty_reads = 0
                    print(f"[*] 成功拉取数据块: {len(chunk)} 字节")

                    if "---- More ----" in chunk or "  ---- More ----" in chunk:
                        net_connect.write_channel(" ")
                        print("[*] 检测到模拟器分页拦截，已触发自动翻页 [Space]...")
                else:
                    empty_reads += 1

                if empty_reads >= 5 and len(output) > 500:
                    print("[+] 数据流已完全静默，判定抓取结束。")
                    break

                clean_tail = output[-30:].strip()
                if clean_tail.endswith('>') or clean_tail.endswith(']'):
                    if len(output) > 500:
                        print("[+] 捕获到结束提示符，判定抓取结束。")
                        break

            # 5. 严格的兜底质检
            if len(output) < 200:
                raise Exception(f"底层通道过早断开，抓取内容极度残缺。回显: {output[:100]}")
            if "Unrecognized command" in output and len(output) < 500:
                raise Exception(f"模拟器吞字，请重启路由器！回显: {output[:100]}")
            # ==========================================================

            # ==========================================================
            # 【修改】按天建文件夹 & 按“厂商_备注”命名
            # ==========================================================
            # 1. 生成当天的日期文件夹名称 (例如: 2026-03-26)
            date_str = datetime.now().strftime("%Y-%m-%d")
            backup_root = current_app.config['BACKUP_DIR']
            daily_dir = os.path.join(backup_root, date_str)

            # 如果当天的文件夹不存在，就自动创建一个
            if not os.path.exists(daily_dir):
                os.makedirs(daily_dir)

            # 2. 生成文件名：厂商_备注_时间戳 (如果设备没有写备注，就用 IP 地址代替)
            timestamp_str = datetime.now().strftime("%H%M%S")
            safe_remark = device.remark if device.remark else device.ip_address
            # 清理备注中可能导致文件系统报错的特殊字符（如 /、\）
            safe_remark = safe_remark.replace('/', '-').replace('\\', '-')

            filename = f"{device.vendor}_{safe_remark}_{timestamp_str}.txt"

            # 3. 拼接文件的相对路径和绝对路径
            relative_path = os.path.join(date_str, filename)  # 存入数据库的相对路径
            filepath = os.path.join(backup_root, relative_path)  # 实际写入硬盘的绝对路径

            with open(filepath, 'w', encoding='utf-8') as f:
                f.write(output)

            # 更新数据库的日志记录
            log.status = "成功"
            log.file_path = relative_path  # 这里保存带日期的相对路径
            log.message = "配置备份成功"

            # 更新设备的最后备份时间
            device.last_backup_time = datetime.now()
            device.status = "在线"

            db.session.add(log)
            db.session.commit()
            return {"status": "成功", "message": "备份成功", "file_path": relative_path}

        except Exception as e:
            error_msg = str(e) if str(e) else "连接异常或抓取失败"
            print(f"[-] 捕获异常: {error_msg}")
            log.status = "失败"
            log.message = error_msg
            device.status = "异常"
            db.session.add(log)
            db.session.commit()
            return {"status": "失败", "message": error_msg}
        finally:
            if net_connect:
                net_connect.disconnect()


# 【修改参数】：同步增加 user_id 参数
def batch_backup_devices(device_ids: list, triggered_by: str = '系统自动备份', user_id: int = None) -> dict:
    """多线程并发引擎"""
    results = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as executor:
        future_to_device = {
            # 【修改】：将 user_id 也传递给底层函数
            executor.submit(backup_single_device, device_id, triggered_by, user_id): device_id
            for device_id in device_ids
        }
        for future in concurrent.futures.as_completed(future_to_device):
            device_id = future_to_device[future]
            try:
                results[device_id] = future.result()
            except Exception as exc:
                results[device_id] = {"status": "失败", "message": f"线程执行异常: {exc}"}
    return results


def deploy_config_to_device(device_id: int, commands: str) -> dict:
    """配置下发核心引擎"""
    from app import create_app
    app = current_app._get_current_object() if current_app else create_app()

    with app.app_context():
        device = db.session.get(Device, device_id)
        if not device:
            return {"status": "失败", "message": "设备不存在"}

        net_connect = None
        try:
            device_dict = _build_netmiko_dict(device)
            vendor = device.vendor.lower()

            print(f"[*] 准备连接 {device.ip_address} 执行配置下发...")
            net_connect = ConnectHandler(**device_dict)

            net_connect.write_channel("\n")
            time.sleep(1)
            net_connect.write_channel("return\n")
            time.sleep(1)
            net_connect.read_channel()

            cmd_list = [cmd.strip() for cmd in commands.split('\n') if cmd.strip()]
            if not cmd_list:
                return {"status": "失败", "message": "下发指令不能为空"}

            print(f"[*] 准备下发 {len(cmd_list)} 条指令...")

            output = net_connect.send_config_set(
                cmd_list,
                read_timeout=120,
                delay_factor=2,
                cmd_verify=False
            )

            print("[+] 配置下发执行完毕！")
            return {"status": "成功", "message": "配置下发完毕", "output": output}

        except Exception as e:
            error_msg = str(e) if str(e) else "连接异常或指令执行失败"
            print(f"[-] 下发失败: {error_msg}")
            return {"status": "失败", "message": error_msg, "output": f"执行中断，错误详情: {error_msg}"}
        finally:
            if net_connect:
                net_connect.save_config()
                net_connect.disconnect()


def generate_commands_from_template(vendor: str, scenario: str, params: dict) -> str:
    """意图翻译引擎"""
    cmds = []
    if scenario == '1':
        cmds.append(f"sysname {params.get('hostname')}")
    elif scenario == '2':
        cmds.append(f"interface {params.get('intf_name')}")
        cmds.append(f"ip address {params.get('ip_address')} {params.get('subnet_mask')}")
        cmds.append("undo shutdown")
    elif scenario == '3':
        cmds.append(f"vlan {params.get('vlan_id')}")
        cmds.append(f"description {params.get('vlan_desc')}")
    elif scenario == '4':
        cmds.append(f"ip route-static {params.get('dest_ip')} {params.get('dest_mask')} {params.get('nexthop')}")
    elif scenario == '5':
        cmds.append(f"interface {params.get('intf_name')}")
        if params.get('port_state') == 'down':
            cmds.append("shutdown")
        else:
            cmds.append("undo shutdown")
    elif scenario == '6':
        cmds.append(f"ospf {params.get('ospf_id')}")
        cmds.append(f"area {params.get('area_id')}")
        cmds.append(f"network {params.get('network')} {params.get('wildcard')}")

    return "\n".join(cmds)