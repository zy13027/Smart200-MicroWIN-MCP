# 开发者架构指南 / Developer architecture

![Smart200 MCP 架构：客户端通过 stdio 连接 Python 服务；服务分别调用离线分析、V3.3 界面、V3.2 旧版后端和 PLC 通讯模块。](architecture.svg)

`smart200-mcp`（安装包）和 `run.py`（源码检出）都调用 [`server.main()`](../smart200_mcp/server.py)。
MCP 客户端按工具名选择执行路径。离线分析不启动 Micro/WIN，V3.3 界面工具不回退到 V3.2
原生后端，界面编译也不会向 PLC 下载程序。

| 修改目标 | 从哪里读代码 | 相关测试入口 |
|---|---|---|
| MCP 工具签名、确认参数、返回值 | [`server.py`](../smart200_mcp/server.py)、[`pyproject.toml`](../pyproject.toml) | [`test_report.py`](../tests/test_report.py)（部署报告） |
| V3.3 工程树、编译、AWL 导入导出、另存为 | [`ui.py`](../smart200_mcp/ui.py)、[`ui_files.py`](../smart200_mcp/ui_files.py)、[`paths.py`](../smart200_mcp/paths.py) | [`test_v33.py`](../tests/test_v33.py) |
| 工程文件探测、V2 解析、AWL 静态分析 | [`container.py`](../smart200_mcp/container.py)、[`project.py`](../smart200_mcp/project.py)、[`awl.py`](../smart200_mcp/awl.py)、[`stlcheck.py`](../smart200_mcp/stlcheck.py) | [`test_all.py`](../tests/test_all.py)、[`test_stlcheck.py`](../tests/test_stlcheck.py) |
| 绑定、读回和代码页诊断 | [`bindings.py`](../smart200_mcp/bindings.py)、[`table_readback.py`](../smart200_mcp/table_readback.py)、[`text_encoding.py`](../smart200_mcp/text_encoding.py) | [`test_bindings.py`](../tests/test_bindings.py)、[`test_localisation.py`](../tests/test_localisation.py) |
| V3.2 原生部署与验证 | [`autoflow.py`](../smart200_mcp/autoflow.py)、[`engine.py`](../smart200_mcp/engine.py)、[`enginelog.py`](../smart200_mcp/enginelog.py) | [`test_enginelog.py`](../tests/test_enginelog.py)、[`test_persist.py`](../tests/test_persist.py)、[`test_export.py`](../tests/test_export.py) |
| PLC 地址解析及 S7 通讯 | [`online.py`](../smart200_mcp/online.py) | [`test_all.py`](../tests/test_all.py)（离线地址解析；未验证真机通讯） |

## V3.3：一次界面操作如何执行

以下流程适用于 V3.3.0.1 英文界面的文件操作和编译。目标是用户已打开的工程副本；
工具通过窗口标题和项目树核对工程，不会替用户打开或挑选另一个窗口。

```mermaid
sequenceDiagram
    participant C as MCP client
    participant S as server.py
    participant U as ui.py / ui_files.py
    participant W as Micro/WIN SMART
    C->>S: Tool call with project path and confirmation
    S->>U: Dispatch the requested operation
    Note over U: Acquire the UI lock or fail if busy
    U->>W: Inspect the existing window, version and project
    alt Preconditions fail
        U-->>S: UiError: do not perform the requested action
        S-->>C: MCP tool error
    else Preconditions pass
        U->>W: Import, export, compile or Save As
        W-->>U: Output, project tree or saved file
        U-->>S: Checked result, unverified status or UiError
        S-->>C: Operation report or MCP tool error
    end
```

不要把「已点击」当作「已成功」。编译需要观察到新的、稳定且有汇总计数的输出；
`verified=True` 表示确认了本次结果，`ok` 才表示零错误。导入核对输出和分配的块号，
但不会自动编译或保存；导出核对文件中的块标识；另存为检查目标格式与原件指纹。
动作执行后才发现异常时，工程可能已经改变，应先人工核对，不要自动重试。

## 离线：输入文件能证明什么

```mermaid
flowchart LR
    P["Project file"] --> H["Probe format and version"]
    H -->|V2 .smart| V2["Parse symbols and block names"]
    H -->|V3 .smartV3| V3["Report header metadata only"]
    A["AWL export"] --> AWL["Analyse instructions and check rung structure"]
    B["Global-variable CSV and optional trace XML"] --> G["Check bindings; compare readback if supplied"]
    R["Expected and actual native CSV exports"] --> T["Compare names, types, addresses and comments"]
    W["Windows code pages and optional text pair"] --> E["Diagnose possible text corruption"]
```

工程文件探测不会读取 V3 程序内容。V3.3 更改后的表格核对，应先重新打开保存后的工程，
从 Micro/WIN 导出读回 CSV，再与预期文件比较。离线报告不能证明工程能够编译、
地址不重叠、PLC 数据有效，或显示端实际使用了哪个代码页。

进一步阅读：[AWL 文本格式](AWL_FORMAT.md) · [工程文件格式](FORMAT.md) · [测试运行方式](../README.md#测试)。
