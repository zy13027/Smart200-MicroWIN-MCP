"""UI 自动化层：驱动已运行的 STEP 7-Micro/WIN SMART V3（Ribbon 界面，UIAutomation）。

红线（照搬 TIA MCP 的教训，不重犯）：
  1. 只接管【已经打开】的实例，绝不 OpenProject / 新建工程去顶掉用户正在编辑的工程。
  2. 绝不按进程名批量杀 MWSmartV3.exe。
  3. 编译等会改变软件状态的动作，必须调用方显式 confirm=True。
  4. 找不到控件就抛异常，绝不 catch 后静默返回空 —— 那会把失败伪装成成功。

V3.3 英文界面已用空白工程副本验证项目树、编译和输出窗口。
"""

from functools import wraps
import re
import threading
import time

import win32gui
from pywinauto import Desktop

APP_CLASS = "SmartApp"
_POU_RE = re.compile(r"^(?P<name>.+?)\s*\((?P<id>OB\d+|SBR\d+|INT\d+|FB\d+)\)$")


class UiError(Exception):
    pass


_ui_lock = threading.Lock()


def serialized(fn):
    """项目树选择、菜单、输出窗口由同一个实例共享。"""
    @wraps(fn)
    def run(*args, **kwargs):
        if not _ui_lock.acquire(blocking=False):
            raise UiError("另一个 Micro/WIN 界面操作尚未完成。")
        try:
            return fn(*args, **kwargs)
        finally:
            _ui_lock.release()
    return run


def window(handle, backend="uia"):
    spec = Desktop(backend=backend).window(handle=handle, visible_only=False)
    # pywinauto 1.0 将 wrapper_object 改名为 find。
    return spec.find() if hasattr(type(spec), "find") else spec.wrapper_object()


def find_app():
    """返回已打开的 MicroWIN 主窗口。没有则抛异常（不代劳启动）。"""
    matches = []
    def visit(w, _):
        if win32gui.IsWindowVisible(w) and win32gui.GetClassName(w) == APP_CLASS:
            matches.append(w)
        return True
    win32gui.EnumWindows(visit, None)
    if len(matches) == 1:
        return window(matches[0])
    if matches:
        raise UiError("检测到多个 MicroWIN 窗口，无法确定目标工程。")
    raise UiError("未找到已运行的 STEP 7-Micro/WIN SMART。请先手动打开软件和工程；"
                  "本工具不会替你启动或打开工程，以免顶掉你正在编辑的内容。")


@serialized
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


def children(hwnd):
    handles = []
    win32gui.EnumChildWindows(hwnd, lambda w, _: handles.append(w) or True, None)
    return handles


def output_lines(app):
    # V3.3 导入结束后可能自动切换到局部变量表。直接读取输出窗口的列表，
    # 避免把别的选项卡或文件对话框的 ListItem 当作编译结果。
    boxes = {child for pane in children(app.element_info.handle)
             if win32gui.GetWindowText(pane) in ("Output Window", "输出窗口")
             for child in children(pane) if win32gui.GetClassName(child) == "ListBox"}
    if len(boxes) == 1:
        return window(boxes.pop(), "win32").item_texts()
    for pane in app.descendants(control_type="Pane"):
        if pane.window_text() in ("Output Window", "输出窗口"):
            return [item.window_text() for item in pane.descendants(control_type="ListItem")]
    raise UiError("未找到输出窗口，请先在 MicroWIN 中显示该窗口。")


@serialized
def read_output_window():
    """读输出窗口文本（编译结果/错误列表）。只读。"""
    return {"lines": output_lines(find_app())}


@serialized
def compile_project(confirm=False, project_path=None):
    """只在指定工程的功能区调用编译，禁止按屏幕坐标操作。"""
    if confirm is not True or not project_path:
        raise UiError("编译需要指定工程绝对路径并显式传 confirm=True。")
    from .ui_files import _Session
    session = _Session(project_path, confirm)
    _compile_ready(session)
    before = tuple(output_lines(session.app))
    ribbon = window(session.ribbon)
    buttons = [b for b in ribbon.descendants(control_type="Button")
               if b.window_text() in ("Compile", "编译") and b.is_visible() and b.is_enabled()]
    if len(buttons) != 1:
        raise UiError("请在 PLC 选项卡中显示唯一可用的编译按钮。")
    button = buttons[0]
    session._check_project()
    label = button.window_text()
    if (label not in ("Compile", "编译") or button.element_info.process_id != session.pid
            or not button.is_visible() or not button.is_enabled()):
        raise UiError("编译按钮已改变，已停止操作。")
    _compile_ready(session)
    button.invoke()
    result = {"project": str(session.path), "clicked": label, "verified": False}
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        time.sleep(0.2)
        _compile_ready(session)
        lines = tuple(output_lines(session.app))
        totals = _build_totals(lines)
        if lines != before and totals is not None:
            session._check_project()
            _compile_ready(session)
            if tuple(output_lines(session.app)) == lines:
                errors, warnings = totals
                return dict(result, verified=True, ok=errors == 0, errors=errors,
                            warnings=warnings, output=list(lines))
    return dict(result, note="未确认本次编译结果。请核对输出窗口，勿自动重试。")


def _compile_ready(session):
    hwnd = session.hwnd
    if (win32gui.IsIconic(hwnd) or not session.app.is_enabled() or session._dialog()
            or session._menus() or win32gui.GetForegroundWindow() != hwnd):
        raise UiError("工程窗口失去焦点或出现菜单、对话框。请检查当前状态，勿自动确认或重试。")


def _build_totals(lines):
    rows = [s.strip() for s in lines if s.strip()]
    if not rows or not any(s.startswith("Compiling ") for s in rows):
        return None
    pattern = r"Total Errors:\s*(\d+),\s*Total Warnings:\s*(\d+)"
    totals = [m for s in rows if (m := re.fullmatch(pattern, s))]
    if len(totals) != 1 or totals[0].string != rows[-1]:
        return None
    if any(re.search(r"(?i)import|invalid network|\berror\b", s) for s in rows) and int(totals[0][1]) == 0:
        return None
    return tuple(map(int, totals[0].groups()))
