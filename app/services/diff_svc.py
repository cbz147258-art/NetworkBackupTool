"""
配置差异对比服务模块 (app/services/diff_svc.py)

本模块负责处理设备历史配置文件的差异分析。
核心算法使用 Python 标准库 difflib.HtmlDiff，它能够按行比对两个文本文件，
并自动生成左右分栏的 HTML 对比表格。
为了适配我们在 PRD 中要求的 UI 规范，本模块在生成表格时会自动注入自定义样式类，
方便前端在使用 Bootstrap 5 时进行颜色高亮（新增绿色、删除红色、修改黄色）。
"""

import os
import difflib
from flask import current_app


def generate_diff_html(file1_name: str, file2_name: str) -> str:
    """
    对比两个配置文件的内容，并返回一段 HTML 格式的对比表格代码。

    参数:
        file1_name (str): 旧版本的配置文件名 (存在于 backups 目录下)
        file2_name (str): 新版本的配置文件名

    返回:
        str: 包含 <table> 结构的 HTML 字符串。如果文件不存在则返回错误提示的 HTML。
    """
    # 获取全局配置中物理备份文件夹的绝对路径
    backup_dir = current_app.config['BACKUP_DIR']

    path1 = os.path.join(backup_dir, file1_name)
    path2 = os.path.join(backup_dir, file2_name)

    # 检查文件是否在物理磁盘上真实存在
    if not os.path.exists(path1) or not os.path.exists(path2):
        return "<div class='alert alert-danger'>错误：未能在服务器本地找到指定的历史配置文件，可能已被物理删除。</div>"

    try:
        # 读取旧版本文件内容
        with open(path1, 'r', encoding='utf-8') as f1:
            lines1 = f1.readlines()

        # 读取新版本文件内容
        with open(path2, 'r', encoding='utf-8') as f2:
            lines2 = f2.readlines()

        # 初始化 HtmlDiff 实例
        # tabsize=4: 将制表符转换为 4 个空格，保证排版整齐
        # wrapcolumn=80: 超过 80 个字符自动换行，防止长指令把表格撑破
        html_differ = difflib.HtmlDiff(tabsize=4, wrapcolumn=80)

        # make_table 方法只生成 <table> 标签及其内容，不会生成 <html><head> 等外层结构
        # 这样我们可以非常方便地把它嵌入到我们的 Jinja2 模板中
        diff_table = html_differ.make_table(
            lines1, lines2,
            fromdesc=f'旧版本 ({file1_name})',
            todesc=f'新版本 ({file2_name})',
            context=True,  # 只显示有差异的上下文行，而不是整个动辄上千行的文件
            numlines=3  # 差异点上下各保留 3 行作为上下文
        )

        # 对 difflib 原生的样式类进行简单的替换，以便前端更好地套用醒目的颜色
        # difflib 原生类名：diff_add (新增), diff_sub (删除), diff_chg (修改)
        diff_table = diff_table.replace('class="diff_add"', 'class="diff_add bg-success text-white"')
        diff_table = diff_table.replace('class="diff_sub"', 'class="diff_sub bg-danger text-white"')
        diff_table = diff_table.replace('class="diff_chg"', 'class="diff_chg bg-warning text-dark"')

        # 给生成的表格加上 Bootstrap 5 的响应式表格样式
        diff_table = diff_table.replace('class="diff"',
                                        'class="table table-bordered table-sm font-monospace diff-table"')

        return diff_table

    except Exception as e:
        return f"<div class='alert alert-danger'>差异对比生成时发生严重异常：{str(e)}</div>"