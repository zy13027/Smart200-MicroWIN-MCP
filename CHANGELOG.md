# 更新日志 / Changelog

## v0.3.0

- **V3.3.0.1（英文界面）**：通过 `smart_ui_*` 读取项目树、导入和导出 AWL、另存工程，以及编译并核对本次输出。修改操作要求显式确认；请使用工程副本。
- **离线核对**：对比全局变量和原生 CSV 读回、检查符号跟踪 XML、诊断 Windows 代码页；AWL 检查识别 V3.3 Modbus RTU LAD 的 `EN` 保留模式，导入报告提示复核运动控制默认输入。
- **安装**：在本页下载 Windows 用 Python wheel 或源码包，通过 `smart200-mcp` 启动 stdio 服务。原有 `run.py` 仍可从仓库运行。V3.2 原生工具不适用于 V3.3，其组件不包含在 Python 安装包中。

---

- **V3.3.0.1 (English interface):** `smart_ui_*` tools inspect the project tree, import and export AWL, save project copies, and compile with checked output. Changes require explicit confirmation; use a project copy.
- **Offline checks:** compare global bindings and native CSV readbacks, check symbolic trace XML, and diagnose Windows code pages. AWL checks recognise the V3.3 Modbus RTU LAD `EN` preservation pattern; import reports flag motion-control defaults for review.
- **Installation:** download the Python wheel or source distribution for Windows and start the stdio server with `smart200-mcp`. The checkout still supports `run.py`. V3.2 native tools are not supported on V3.3, and their components are not included in the Python packages.

V3.3 support was verified on an English V3.3.0.1 ST32 project copy. Other interface languages and live PLC operation have not been verified.
