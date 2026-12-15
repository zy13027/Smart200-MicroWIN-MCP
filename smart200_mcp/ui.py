"""UI 自动化层：驱动已运行的 STEP 7-Micro/WIN SMART V3（Ribbon 界面，UIAutomation）。

红线（照搬 TIA MCP 的教训，不重犯）：
  1. 只接管【已经打开】的实例，绝不 OpenProject / 新建工程去顶掉用户正在编辑的工程。
  2. 绝不按进程名批量杀 MWSmartV3.exe。
  3. 编译等会改变软件状态的动作，必须调用方显式 confirm=True。
  4. 找不到控件就抛异常，绝不 catch 后静默返回空 —— 那会把失败伪装成成功。

V3.3 英文界面已用空白工程副本验证项目树、编译和输出窗口。
"""

import re

from pywinauto import Desktop

APP_CLASS = "SmartApp"
_POU_RE = re.compile(r"^(?P<name>.+?)\s*\((?P<id>OB\d+|SBR\d+|INT\d+|FB\d+)\)$")


class UiError(Exception):
    pass


def find_app():
    """返回已打开的 MicroWIN 主窗口。没有则抛异常（不代劳启动）。"""
    matches = []
    for w in Desktop(backend="uia").windows():
        try:
            if w.element_info.class_name == APP_CLASS:
                matches.append(w)
        except Exception:
            continue
    if len(matches) == 1:
        return matches[0]
    if matches:
        raise UiError("检测到多个 MicroWIN 窗口，无法确定目标工程。")
    raise UiError("未找到已运行的 STEP 7-Micro/WIN SMART。请先手动打开软件和工程；"
                  "本工具不会替你启动或打开工程，以免顶掉你正在编辑的内容。")


def read_project_tree():
    """只读读取当前工程：文件名、CPU 型号、POU 列表。已实测。"""
    app = find_app()
    title = app.window_text()
    nodes = app.descendants(control_type="TreeItem")
    items = [node.window_text().strip() for node in nodes]
    for node, text in zip(nodes, items):
        if text in ("Program Block", "程序块") and node.get_expand_state() == 0:
            node.expand()
            try:
                items = [item.window_text().strip() for item in app.descendants(control_type="TreeItem")]
            finally:
                node.collapse()
            break
    cpu = next((t for t in items if t.startswith("CPU ")), None)
    pous = []
    for t in items:
        m = _POU_RE.match(t)
        if m:
            pous.append({"name": m.group("name"), "id": m.group("id")})
    return {
        "window_title": title,
        "project_file": title.split(" - ")[0] if " - " in title else title,
        "cpu": cpu,
        "pous": pous,
        "pou_count": len(pous),
    }


def read_output_window():
    """读输出窗口文本（编译结果/错误列表）。只读。"""
    app = find_app()
    for pane in app.descendants(control_type="Pane"):
        if pane.window_text() in ("Output Window", "输出窗口"):
            return {"lines": [item.window_text() for item in pane.descendants(control_type="ListItem")]}
    raise UiError("未找到输出窗口，请先在 MicroWIN 中显示该窗口。")


def compile_project(confirm=False):
    """调用 Ribbon 的编译按钮，结果需从输出窗口回读。"""
    if not confirm:
        raise UiError("编译会操作当前工程，需显式传 confirm=True。")
    app = find_app()
    buttons = [b for b in app.descendants(control_type="Button")
               if b.window_text() in ("Compile", "编译") and b.is_enabled()]
    if len(buttons) != 1:
        raise UiError("无法确定唯一可用的编译按钮，请检查 Ribbon 选项卡。")
    button = buttons[0]
    label = button.window_text()
    button.invoke()
    return {"clicked": label, "note": "请用 smart_ui_output 回读结果", "verified": False}
