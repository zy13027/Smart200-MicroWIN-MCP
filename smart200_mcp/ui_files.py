"""STEP 7-Micro/WIN SMART V3.3 英文界面，文件选项卡的 POU 操作及另存为。"""
import os
from pathlib import Path
import re
import tempfile
import time

import win32api
import win32con as wc
import win32gui as gui
import win32process

from . import autoflow, container, paths, ui
from .ui import UiError

BUILD = "V03.03.00.01"
_HAN = re.compile(r"[\u3400-\u9fff]")
_TITLES = {"Import": "Import Program Block", "Export": "Export Program Block", "Save": "Save As"}


def _wait(check, message, timeout=10):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        result = check()
        if result:
            return result
        time.sleep(0.1)
    raise UiError(message)


def _one(items, label):
    items = list(items)
    if len(items) != 1:
        raise UiError(f"无法确定唯一的{label}，找到 {len(items)} 个。")
    return items[0]


def _path(value, suffix, *, new=False):
    p = Path(value)
    reserved = os.path.isreserved(p) if hasattr(os.path, "isreserved") else p.is_reserved()
    if not p.is_absolute() or p.suffix.lower() != suffix or reserved:
        raise UiError(f"请指定有效的 {suffix} 绝对路径。")
    if new:
        if not p.parent.is_dir() or os.path.lexists(p):
            raise UiError(f"目标目录必须存在，且不能覆盖已有文件：{p}")
    elif not p.is_file():
        raise UiError(f"找不到文件：{p}")
    return p.resolve()


def _project_matches(title, roots, path):
    expected = f"{path.stem} ({path.parent})".casefold()
    return (title.casefold().startswith(path.stem.casefold() + " - ") and
            any(root.casefold() == expected for root in roots))


def _blocks(text):
    blocks = autoflow.split_blocks(text)
    headers = re.findall(r"(?im)^\s*\w+_BLOCK[ \t]+[^\r\n]+:", text)
    kinds = {"ORGANIZATION": "OB", "SUBROUTINE": "SBR", "INTERRUPT": "INT", "FUNCTION": "FB"}
    if not blocks or len(headers) != len(blocks):
        raise UiError("AWL 缺少完整的 POU，或包含无法识别的块头。")
    names = set()
    for b in blocks:
        kind, name, ident = b["kind"], b["name"].casefold(), b["id"]
        if (kind not in kinds or not re.fullmatch(kinds[kind] + r"(?:0|[1-9][0-9]*)", ident)
                or not b["text"].rstrip().endswith("END_" + kind + "_BLOCK")
                or name in names or (name == "main") != (ident == "OB1")):
            raise UiError(f"POU 类型、名称或编号不正确，或块名重复：{b['name']} ({ident})")
        names.add(name)
    return [{k: b[k] for k in ("name", "id", "networks")} for b in blocks]


def _source(path, replace_program):
    raw = path.read_bytes()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        try:
            text = raw.decode("mbcs")
        except UnicodeDecodeError as e:
            raise UiError("无法按 UTF-8 或系统 ANSI 代码页读取 AWL。") from e
    if "\0" in text:
        raise UiError("不支持含空字符的 AWL，请使用 UTF-8 或系统 ANSI 编码。")
    text = "\r\n".join(text.splitlines()) + "\r\n"
    blocks = _blocks(text)
    if any(b["id"] == "OB1" for b in blocks) and not replace_program:
        raise UiError("导入 MAIN 会替换全部程序块。请使用工程副本并明确指定 replace_program=True。")
    # 本机 V3.3 英文界面把中文块名导成问号，仍会报告导入成功。注释不受影响。
    for b in blocks:
        if _HAN.search(b["name"]):
            raise UiError(f"英文界面导入中文块名可能导致调用失效，未导入：{b['name']}。中文注释可保留。")
    try:
        data = text.encode("mbcs")
    except UnicodeEncodeError as e:
        raise UiError("AWL 含系统 ANSI 代码页无法表示的字符。") from e
    if data.decode("mbcs") != text:
        raise UiError("系统 ANSI 代码页无法无损表示 AWL 内容。")
    return blocks, data


def _import_report(requested, actual, lines, failure=None):
    """导入成功提示、错误数和项目树是三个独立判据。"""
    summary = [m.groups() for s in lines
               if (m := re.fullmatch(r"Total Errors:\s*(\d+),\s*Total Warnings:\s*(\d+)", s.strip()))]
    errors, warnings = map(int, summary[0]) if len(summary) == 1 else (None, None)
    assigned = []
    for block in requested:
        ids = [p["id"] for p in actual if p["name"].casefold() == block["name"].casefold()]
        assigned.append({"name": block["name"], "requested_id": block["id"],
                         "assigned_id": ids[0] if len(ids) == 1 else None})
    ok = (not failure and errors == 0 and "Import was Successful" in lines
          and not any(re.search(r"(?i)\berror\b|import failed|invalid network", s) for s in lines)
          and all(b["assigned_id"] and b["assigned_id"].rstrip("0123456789") ==
                  b["requested_id"].rstrip("0123456789") for b in assigned))
    return {"ok": ok, "blocks": assigned, "errors": errors, "warnings": warnings, "output": lines,
            "saved": False, "compiled": False,
            "note": ("请核对实际编号，编译并另存为。" if ok else
                     "导入未通过核对。当前工程可能已改变，请检查输出窗口，不要覆盖原工程。" + (failure or ""))}


def _named(parent, kind, name):
    return _one((e for e in parent.descendants(control_type=kind)
                 if e.window_text() == name), name)


class _Session:
    def __init__(self, project, confirm):
        if not confirm:
            raise UiError("文件操作会控制当前 Micro/WIN 窗口，需显式传 confirm=True。")
        self.path = _path(project, ".smartv3")
        self.app = ui.find_app()
        self.hwnd = self.app.element_info.handle
        self.pid = self.app.element_info.process_id
        proc = win32api.OpenProcess(wc.PROCESS_QUERY_LIMITED_INFORMATION, False, self.pid)
        try:
            exe = win32process.GetModuleFileNameEx(proc, 0)
        finally:
            proc.Close()
        if Path(exe).name.lower() != "mwsmartv3.exe" or paths.file_version(exe) != BUILD:
            raise UiError(f"文件操作仅验证过 Micro/WIN SMART {BUILD} 英文界面。")
        if gui.IsIconic(self.hwnd) or not self.app.is_enabled() or self._menus():
            raise UiError("请还原 Micro/WIN 窗口并先关闭菜单或对话框。")
        self._check_project()
        self.ribbon = _one((w for w in ui.children(self.hwnd)
                            if gui.GetClassName(w).startswith("Afx:RibbonBar:")), "功能区")
        self.folder = _named(self.app, "TreeItem", "Program Block")

    def _check_project(self):
        roots = [i.window_text() for i in self.app.descendants(control_type="TreeItem")]
        if not _project_matches(self.app.window_text(), roots, self.path):
            raise UiError(f"当前窗口标题或项目树与指定工程不符：{self.path}")

    def pous(self):
        if self.folder.get_expand_state() == 0:
            self.folder.expand()
        return [(m.groupdict(), node) for node in self.folder.descendants(control_type="TreeItem")
                if (m := ui._POU_RE.fullmatch(node.window_text()))]

    def select(self, node):
        # 另存为后项目树可能仍有选中项，但焦点在编辑器，POU 菜单不可用。
        node.select()
        node.element_info.element.SetFocus()
        if not node.is_selected():
            raise UiError("无法选中项目树中的目标。")

    def _windows(self):
        out = []
        def visit(w, _):
            if gui.IsWindowVisible(w) and win32process.GetWindowThreadProcessId(w)[1] == self.pid:
                out.append(w)
            return True
        gui.EnumWindows(visit, None)
        return out

    def _menus(self):
        return [w for w in self._windows() if gui.GetWindow(w, wc.GW_OWNER) == self.hwnd
                and gui.GetClassName(w).startswith("Afx:")
                and any(gui.GetClassName(c).startswith("Afx:ToolBar:") for c in ui.children(w))]

    def _dialog(self):
        return next((w for w in self._windows() if gui.GetClassName(w) == "#32770"
                     and gui.IsWindowEnabled(w)), None)

    def _post(self, hwnd, msg, key, pos=0):
        if win32process.GetWindowThreadProcessId(hwnd)[1] != self.pid:
            raise UiError("目标窗口已改变，已停止操作。")
        gui.PostMessage(hwnd, msg, key, pos)

    def _key(self, hwnd, key):
        self._post(hwnd, wc.WM_KEYDOWN, key, 1)
        self._post(hwnd, wc.WM_KEYUP, key, 0xc0000001)

    def _arrow(self, command):
        # MFC 的拆分按钮不提供 ExpandCollapse。Invoke(Save) 会直接保存！
        # 只按下当前按钮的下拉箭头，确认弹出本实例的菜单才在原处释放。
        ribbon = ui.window(self.ribbon)
        tab = _named(ribbon, "TabItem", "File")
        if not any(t.window_text() == "File" for t in ribbon.descendants(control_type="ToolBar")):
            rc = tab.rectangle()
            self._press((rc.left + rc.right) // 2, (rc.top + rc.bottom) // 2, dropdown=False)
            _wait(lambda: any(t.window_text() == "File" for t in ribbon.descendants(control_type="ToolBar")),
                  "无法激活 File 选项卡。")
        button = _named(ribbon, "SplitButton", command)
        rc = button.rectangle()
        tall = command == "Save"
        if not button.is_enabled() or (rc.height() > rc.width()) != tall:
            raise UiError(f"{command} 按钮不可用或布局不符，请展开功能区。")
        x = (rc.left + rc.right) // 2 if tall else rc.right - 4
        y = rc.bottom - 4 if tall else (rc.top + rc.bottom) // 2
        self._press(x, y, dropdown=True)
        return _one(self._menus(), command + " 菜单")

    def _press(self, x, y, dropdown):
        pt = gui.ScreenToClient(self.ribbon, (x, y))
        if not gui.PtInRect(gui.GetClientRect(self.ribbon), pt) or not self.app.is_enabled():
            raise UiError("功能区位置或状态已改变。")
        pos = (pt[1] << 16) | pt[0]
        self._post(self.ribbon, wc.WM_MOUSEMOVE, 0, pos)
        self._post(self.ribbon, wc.WM_LBUTTONDOWN, 1, pos)
        try:
            if dropdown:
                _wait(self._menus, "未找到功能区下拉菜单。", 2)
        finally:
            self._post(self.ribbon, wc.WM_LBUTTONUP, 0, pos if not dropdown or self._menus() else -1)

    def _prompt(self, d):
        """只取消已知冲突或确认只读错误信息，绝不代答 Yes。"""
        title = gui.GetWindowText(d)
        dlg = ui.window(d)
        texts = [i.window_text() for i in dlg.descendants(control_type="Text")]
        action = None
        if title == "STEP 7-Micro/WIN SMART V3":
            if f"Save changes to {self.path.stem}?" in texts:
                action = "Cancel"
            elif any(re.fullmatch(r"\d+ error\(s\) were encountered during import, see Output Window for details", s)
                     for s in texts):
                action = "OK"
        elif title == "Conflict during importing":
            action = "Cancel"
        elif title == "Confirm Save As":
            action = "No"
        message = f"{title} {' '.join(texts)}"
        if not action:
            raise UiError("出现未识别的对话框，请检查当前工程：" + message)
        _named(dlg, "Button", action).invoke()
        _wait(lambda: not gui.IsWindow(d), "提示窗口尚未关闭。")
        return message

    def _finish(self, command):
        messages = []
        deadline = time.monotonic() + 45
        ready_since = None
        while time.monotonic() < deadline:
            d = self._dialog()
            if not d and self.app.is_enabled():
                ready_since = ready_since or time.monotonic()
                if time.monotonic() - ready_since >= 0.3:
                    return " ".join(messages) or None
            else:
                ready_since = None
            if d:
                title = gui.GetWindowText(d)
                # V3.3 在实际写文件时会短暂显示 Info 进度窗口。
                if title and title != "Info":
                    messages.append(self._prompt(d))
                    if title == "Confirm Save As":
                        raise UiError("已拒绝覆盖文件。")
            time.sleep(0.1)
        raise UiError(f"{command} 超时，请核对当前工程和输出窗口。")

    def _submit(self, d, command, path):
        # 不同版本的 Windows 文件对话框分别使用 Edit 1001 或 1148。
        # 只在核对标题、所属窗口、文件筛选器、实际文件名之后提交。
        if gui.GetWindow(d, wc.GW_OWNER) != self.hwnd or not gui.IsWindowEnabled(d):
            raise UiError("无法确认文件对话框所属的工程。")
        controls = [w for w in ui.children(d) if gui.IsWindowVisible(w)]
        edit = _one((w for w in controls if gui.GetClassName(w) == "Edit"
                     and gui.GetDlgCtrlID(w) in (1001, 1148)), "文件名输入框")
        types = [ui.window(w, "win32").selected_text() for w in controls
                 if gui.GetClassName(w) == "ComboBox" and gui.SendMessage(w, wc.CB_GETCURSEL, 0, 0) >= 0]
        if not any(f"(*{path.suffix.lower()})" in t.lower() for t in types):
            raise UiError(f"文件类型与 {path.suffix} 不符：{types}")
        # SetValue 后点 Save 可能仍提交旧文件名。模拟编辑控件的替换操作并回读。
        entry = ui.window(edit)
        entry.set_focus()
        gui.SendMessage(edit, wc.EM_SETSEL, 0, -1)
        gui.SendMessage(edit, wc.EM_REPLACESEL, 1, str(path))
        _wait(lambda: entry.get_value() == str(path), "文件名回读不符。", 3)
        if command != "Import" and os.path.lexists(path):
            raise UiError(f"目标文件已存在：{path}")
        if self._dialog() != d or gui.GetWindowText(d) != _TITLES[command]:
            raise UiError("文件对话框已改变。")
        self._key(edit, wc.VK_RETURN)
        _wait(lambda: not gui.IsWindow(d) or self._dialog() not in (d, None),
              "文件对话框没有关闭，请检查输入路径。", 30)

    def _open_dialog(self, command, dependencies):
        menu = self._arrow(command)
        # V3.3 英文版：Save 菜单末项为 Save As，Import 和 Export 首项为 POU。
        self._key(menu, wc.VK_END if command == "Save" else wc.VK_HOME)
        if command == "Export":
            self._key(menu, wc.VK_RIGHT)
            sub = _wait(lambda: [m for m in self._menus() if m != menu], "未找到 POU 导出子菜单。")
            menu = _one(sub, "POU 导出子菜单")
            self._key(menu, wc.VK_END if dependencies else wc.VK_HOME)
        self._key(menu, wc.VK_RETURN)
        return _wait(self._dialog, f"未打开 {_TITLES[command]} 对话框。")

    def file_action(self, command, path, dependencies=False):
        if self._dialog() or self._menus():
            raise UiError("请先关闭已有菜单或对话框。")
        self._check_project()
        try:
            dialog = self._open_dialog(command, dependencies)
        except UiError:
            for menu in self._menus():
                self._post(menu, wc.WM_CLOSE, 0)
            raise
        if gui.GetWindowText(dialog) != _TITLES[command]:
            reason = self._prompt(dialog)
            self._finish(command)
            raise UiError("文件操作已取消，请先处理未保存的更改：" + reason)
        self._submit(dialog, command, path)
        return self._finish(command)


@ui.serialized
def import_awl(project_path, awl_path, confirm=False, replace_program=False):
    source = _path(awl_path, ".awl")
    requested, data = _source(source, replace_program)
    session = _Session(project_path, confirm)
    if not any(b["id"] == "OB1" for b in requested):
        existing = {b["name"].casefold() for b, _ in session.pous()}
        conflicts = [b["name"] for b in requested if b["name"].casefold() in existing]
        if conflicts:
            raise UiError(f"工程中已有同名程序块，未执行覆盖：{conflicts}")
    session.select(session.folder)
    # 软件可能在源文件旁写 .ERR。始终在独立临时目录中导入。
    with tempfile.TemporaryDirectory(prefix="smart200_pou_") as tmp:
        staged = Path(tmp) / "input.awl"
        staged.write_bytes(data)
        failure = session.file_action("Import", staged)
        errors = [p.read_bytes().decode("mbcs", "replace")[:2000] for p in Path(tmp).glob("*.ERR")]
    session._check_project()
    lines = ui.output_lines(session.app)
    actual = [p for p, _ in session.pous()]
    report = _import_report(requested, actual, lines, "\n".join(filter(None, [failure, *errors])))
    checks = _dynamic_inputs(data)
    if checks:
        report["lad_checks"] = checks
        report["note"] += " AWL 导入可能填入轴默认值。请对照原梯形图，重新打开工程核对可选输入。"
    return {"project": str(session.path), "source": str(source), **report}


def _dynamic_inputs(data):
    """AWL 无法区分梯形图中的空引脚和显式引用轴默认值。"""
    checks = []
    for number, line in enumerate(data.decode("mbcs").splitlines(), 1):
        code = line.split("//", 1)[0]
        call = re.match(r"^\s*FBCALL\s+(MC_\w+)\s*,\s*([^,]+),", code, re.I)
        if call:
            fields = re.findall(r"\bDynamic_Default\.(Default_(?:Acc|Decel|Jerk))\b", code, re.I)
            if fields:
                checks.append({"line": number, "instruction": call[1],
                               "instance": call[2].strip(), "defaults": fields})
    return checks


@ui.serialized
def export_awl(project_path, awl_path, block="OB1", include_dependencies=False, confirm=False):
    dest = _path(awl_path, ".awl", new=True)
    session = _Session(project_path, confirm)
    pous = session.pous()
    selected, node = _one(((p, item) for p, item in pous
                           if block.casefold() in (p["name"].casefold(), p["id"].casefold())),
                          f"程序块 {block}")
    session.select(node)
    main = selected["id"] == "OB1"
    failure = session.file_action("Export", dest, main or include_dependencies)
    if failure:
        raise UiError(failure)
    _wait(lambda: dest.is_file() and dest.stat().st_size, "没有生成 AWL 文件。")
    blocks = _blocks(dest.read_bytes().decode("mbcs"))
    expected = {(p["name"], p["id"]) for p, _ in pous} if main else {(selected["name"], selected["id"])}
    exported = {(b["name"], b["id"]) for b in blocks}
    if not expected <= exported or (not include_dependencies and expected != exported):
        raise UiError(f"导出的程序块与项目树不符，请检查 {dest}。")
    return {"ok": True, "project": str(session.path), "path": str(dest),
            "blocks": blocks, "bytes": dest.stat().st_size}


@ui.serialized
def save_as(project_path, output_path, confirm=False):
    dest = _path(output_path, ".smartv3", new=True)
    if _HAN.search(dest.stem):
        raise UiError("本机英文界面另存为中文工程名时会报错，请使用英文工程名。")
    session = _Session(project_path, confirm)
    before = autoflow._fingerprint(session.path)
    failure = session.file_action("Save", dest)
    if failure:
        raise UiError(failure)
    _wait(lambda: dest.is_file() and dest.stat().st_size > 20, "没有生成工程文件。")
    info = container.probe(dest)
    if info["format"] != "V3":
        raise UiError(f"工程文件格式不符：{dest}")
    if not before or autoflow._fingerprint(session.path) != before:
        raise UiError(f"另存为期间原工程文件发生变化，请核对原文件和 {dest}。")
    session.path = dest
    session._check_project()
    return {"ok": True, "source": str(project_path), "source_unchanged": True, "project": str(dest),
            "version": info["version"], "bytes": dest.stat().st_size}
