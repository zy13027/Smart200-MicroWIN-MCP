# Smart200 MCP

用 MCP 驱动 S7-200 SMART（STEP 7-Micro/WIN SMART V3）做工程分析、在线通讯与界面自动化。

[GitHub Releases](https://github.com/zy13027/Smart200-MicroWIN-MCP/releases) · [更新日志](CHANGELOG.md)

**V3.3 使用 `smart_ui_*` 工具。** 文件操作适用于 STEP 7-Micro/WIN SMART V3.3.0.1
英文界面。请先打开一个工程副本。V3.2 的原生引擎使用固定地址，在 V3.3 上已禁用。

[![Smart200 MCP 架构总览：离线分析、V3.3 界面、V3.2 原生和 PLC 通讯是独立路径。](docs/architecture.svg)](docs/ARCHITECTURE.md)

[开发者架构指南](docs/ARCHITECTURE.md)：查看模块职责、V3.3 界面调用时序和离线核对数据流。

## 功能与验证范围

| 功能 | 操作 | 验证范围 |
|---|---|---|
| V3.3 项目树 | 读取 CPU 型号、程序块名称和编号 | ST32 工程副本 |
| V3.3 文件操作 | 导入 AWL、按块或连同依赖项导出、工程另存为 | 已重新打开 ST32 测试工程，核对 5 个程序块 |
| V3.3 编译 | 执行编译并读取输出窗口 | 测试工程 0 个错误、0 个警告，已查看 3 个有效梯形图程序段 |
| AWL 静态分析 | 解析程序段、指令及地址，检查程序段结构 | 离线测试，不代替软件编译 |
| V3.3 离线核对 | 对比变量表与读回表、检查符号跟踪 XML、诊断 Windows 代码页 | 仅核对导出文件，不证明工程或 PLC 状态 |
| V3 工程文件 | 识别 `.smartV3` 格式和版本 | 无法离线解析程序内容 |
| V2 工程文件 | 解包 `.smart`、读取符号和块名、比较工程 | 历史样本通过，本次未复测私有工程 |
| V3.2 原生引擎 | XML 导出、符号表修改、脚本和部署 | 仅限旧版本，V3.3 禁用 |
| PLC 通信 | snap7 读取 CPU 信息、读写存储区 | 未连接实际 PLC 验证 |

## V3.3 快速开始

需要 Windows 和 Python 3.11 或更高版本。V3.3 界面操作无需编译 DLL 或安装注入器。
从 [v0.3.0 发布页](https://github.com/zy13027/Smart200-MicroWIN-MCP/releases/tag/v0.3.0)
下载 wheel，在下载目录运行以下 PowerShell 命令：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install .\smart200_mcp-0.3.0-py3-none-any.whl
claude mcp add smart200 -s user -- (Resolve-Path .\.venv\Scripts\smart200-mcp.exe).Path
```

使用其他 MCP 客户端时，将同一个 `smart200-mcp.exe` 的绝对路径配置为 stdio 命令。
wheel 和 Python 源码包不含示例工程或 V3.2 原生组件。需要这些文件时，使用仓库检出
或 GitHub 自动生成的仓库源码归档；V3.2 原生工具还需要本地构建注入器。
从仓库根目录运行时，仍可使用原有入口：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
claude mcp add smart200 -s user -- (Resolve-Path .\.venv\Scripts\python.exe).Path (Resolve-Path .\run.py).Path
```

调用 `smart_doctor` 核对可执行文件和模板版本。V3.3 请查看 `ui_file_build_supported`。
`ok` 保留原有含义，表示 V3.2 原生引擎是否就绪，在 V3.3 上为 `false`。
软件通过注册表和常见安装目录自动检测，也可用以下环境变量指定路径。

| 环境变量 | 作用 |
|---|---|
| `SMART200_EXE` | MWSmartV3.exe 完整路径 |
| `SMART200_TEMPLATE` | 空白模板工程路径（默认取安装目录下的 `template.smartV3`） |
| `SMART200_SCRIPT_TIMEOUT` | 单次注入等待上限，默认 180 秒；大工程编译慢可调大 |

从仓库运行时，也可以写进仓库根的 `.smart200_local.json`（已 gitignore）；
使用安装包时请通过上述环境变量配置：

```json
{
  "mwsmart_exe": "D:/smart200/MWSmartV3.exe",
  "blank_template": "D:/smart200/template.smartV3",
  "samples_glob": "回归样本通配路径（可选，只影响 test_all 的部分小节）",
  "truth_project": "UIA 交叉验证过的工程（可选）",
  "truth_pou_names": ["POU名1", "POU名2"]
}
```

## V3.3 导入、编译和另存为

只保留一个 Micro/WIN SMART 工程窗口，展开功能区。先调用 `smart_ui_project_tree` 核对
工程名和块号。下表中的路径均为绝对路径，目标目录须已存在，输出文件必须使用新文件名。
文件操作和编译均需显式指定 `confirm=True`。

| 顺序 | 工具 | 操作和检查 |
|---|---|---|
| 1 | `smart_ui_save_as` | 将当前 `project_path` 另存为 `output_path`（`.smartV3`）。后续用返回的 `project` 作为 `project_path`。 |
| 2 | `smart_ui_import_awl` | 从 `awl_path` 导入 POU。检查 `ok`、`errors`、`warnings` 和每个块的 `assigned_id`。 |
| 3 | `smart_ui_compile`、`smart_ui_output` | 等待编译结束，核对本次编译的块列表、错误和警告。按钮已触发不代表编译通过。 |
| 4 | `smart_ui_save_as` | 核对无误后将结果另存为新的工程文件。 |
| 5 | `smart_ui_export_awl` | 可重新打开结果工程复核。默认 `block="OB1"`，所有程序块写入同一 `awl_path`。按名称或编号选其他块时，可指定 `include_dependencies=True` 同时导出依赖项。 |

**导入 MAIN 会替换整个程序**，因此还需 `replace_program=True`。请保留原工程。
同名块冲突或出现保存更改的提示时，工具取消导入。即使软件显示导入成功，
也可能同时报告错误并改变当前工程。出错时先检查输出窗口，避免保存错误结果。
工具不会自动改写调用指令中的块号，也不会把 AWL 当作完整工程备份。

涉及运动控制块时，请根据导入报告在 LAD 中复核默认输入。Modbus RTU 程序段请对照
同版本 LAD 导出，核对调用前后的 `EN` 保存与恢复；静态预检不能替代编译与人工复核。

**中文兼容性。** 本机英文界面可读写中文 AWL 文件名和中文注释。实测导入中文块名时，
软件将其显示为问号，调用该块时编译报错。另存为中文工程名时软件也会报错。
工具在操作前检查这两种情况并停止，不自动改名。AWL 支持 UTF-8 或系统 ANSI 编码，
导入时在临时目录转换为系统 ANSI 编码和 CRLF 换行，保留原文件。

## V3.2 示例工程（`examples/demo_station/`）

一个从空白模板从零生成、五关验证过的完整工程，可以直接抄改：
**双工位自动上料·加工·出料站，18 块 / 231 网络 / 635 条指令 / 158 种指令助记符**。

| | |
|---|---|
| 骨架 | SCR 顺序控制 7 步（初始/上料/夹紧/加工/松开/出料/完成）|
| 覆盖 | 位逻辑全集、三种基准定时器、`CTU/CTD/CTUD`、模拟量标定与实数运算、|
| | 数学逻辑与移位、块传送/表格/码制转换、比较跳转循环、自由口与以太网通信、|
| | 高速计数与脉冲输出、实时时钟、字符串指令、PID（放定时中断里）|
| I/O | 30 个符号，CPU ST32 |

`src/*.awl` 是源码（UTF-8，直接改），`README.md` 里有块结构表、I/O 与 V 区分配、
重建方法，以及**这份工程踩过也验过的几条硬规矩**。

另有 `examples/instruction_probe/`：问软件"这条指令你到底认不认"的可复跑探针。
实测 22 条的结论是只有 `NETR`/`NETW` 不支持 —— 别凭印象回避指令。

## V3.2 原生引擎示例（不适用于 V3.3）

```python
smart_deploy(
    awl_files=["motor.awl"],
    symbols={"电机启动": "I0.0", "电机运行": "Q0.0"},   # 可选：给 I/O 命名
    open_after=True,                                    # 顺手打开给人看
)
```

它一次注入里把**设符号 → 导程序 → 编译 → 五关验证 → 保存**全干完。
别拆成 `smart_set_symbols` + `smart_deploy` + `smart_open_project` 三次调用 ——
每次调用都要重启一个 MicroWIN 实例（约 16 秒等工程载入），拆开就是三倍时间。

## 工具（31 个）

| 用途 | 工具 |
|---|---|
| 环境检查、打开工程 | `smart_doctor`、`smart_open_project` |
| 界面操作 | `smart_ui_project_tree`、`smart_ui_output`、`smart_ui_compile` |
| V3.3 文件操作 | `smart_ui_import_awl`、`smart_ui_export_awl`、`smart_ui_save_as` |
| 离线分析 | `smart_probe`、`smart_list_projects`、`smart_awl_analyze`、`smart_check_stl` |
| V3.3 离线核对 | `smart_check_bindings`、`smart_check_table_readback`、`smart_diagnose_text` |
| V2 工程解析 | `smart_analyze`、`smart_symbols`、`smart_function_blocks`、`smart_compare` |
| PLC 通信 | `smart_plc_info`、`smart_plc_read`、`smart_plc_write` |
| 仅 V3.2 原生引擎 | `smart_deploy`、`smart_validate_project`、`smart_overview`、`smart_export_all`、`smart_export_blocks`、`smart_set_symbols`、`smart_run_workflow`、`smart_import_blocks`、`smart_compile_and_export` |

## V3.2 五关验证（`smart_deploy`）

**血泪教训：软件的 `COMPILE ret=0` 不能当通过判据。** 无效程序段会被标红并
**排除在编译之外**，其余照常编译 → 返回成功，据此报"已验证"会骗人（真踩过）。

| 关 | 干什么 | 性质 |
|---|---|---|
| 1 静态预检 | `stlcheck.py`：一个 Network 只能有一条 rung | 离线秒级，**启发式** |
| 2 导入+编译 | 抓语法与交叉引用错误（`CALL`/`ATCH` 指向不存在的块） | 必要不充分 |
| 3 **引擎真值** | `POU_IsValidNet` 逐网络问软件本人 | **权威判据** |
| 4 往返导出 | 逐块**逐条**核对指令流 + 网络数，抓静默丢弃 | 抓"说成功其实没做" |
| 5 落盘校验 | 比对工程文件指纹，证明真的写进磁盘了 | 前四关都在同一个内存实例里问软件自己 |

第 3 关才是权威：第 1 关是我写的规则、可能有盲区，第 3 关是软件自己的答案。
两者在已知样本上完全一致（坏样本精确命中 9/9、好样本零误报），不一致时以第 3 关为准。

第 5 关补的是另一个洞：**前四关全在同一个内存实例里问软件自己，软件说"存好了"不等于文件变了**。实测过 `SAVE` 返回 `ret=0`、却把内容写进同名的 `.smart`(V2)、原 `.smartV3` 字节不变 —— 四关全绿但工程是空的。

### 用 AWL 干活必须知道的几条（都是实测踩出来的）

- **主程序的关键字是 `ORGANIZATION_BLOCK`，不是 `PROGRAM_BLOCK`**。写错了
  `IMPORTPOU` 照样返回 `ret=0`，但**什么都没导进去**（第 4 关才抓得到）。
- **导入 OB1 会替换整个程序集** —— 先导入的子程序会被抹掉。所以主程序必须排最前
  （`smart_deploy` 会自动重排并在报告里说明）。这与"导出 OB1 会把所有块一起导出"对称。
- 其余按依赖排：被 `CALL` 的子程序、被 `ATCH` 的中断程序要在引用它们的块之前。
- **一个 .awl 含多个 BLOCK 时导入只吃到一个** → 拆成多个文件。
- **导出会连依赖块一起导出**（`PRJ_ExportPOU` 最后那个 bool 传的 true），所以导出的
  .awl 里常有好几个 BLOCK —— 核对时要先切出目标块那一段，否则网络数对不上。
- **未定义的符号名会让整个网络变成无效程序段**（不是编译报错），第 3 关能抓到。
- **S7-200 SMART 没有 `NETR`/`NETW`**（那是 S7-200 的 PPI 指令）。以太网 S7 通信用
  `GET VB780` / `PUT VB800`。写错的助记符不报错，而是被当成未定义符号 → 整段无效。
  `smart_check_stl` 里有实测出来的黑名单，离线就能挡住。
- **AWL 直接用 UTF-8 写就行**：编码与行尾会自动规范成软件要的 ANSI+CRLF。
  （引擎的 `IMPORTPOU` 只吃 ANSI，直接喂 UTF-8 会 `ret=0` 但块名导成乱码，
  随后按中文块名找就是"块未找到"。）遇到 GBK 表示不了的字符会报出**行号+具体字符**，
  不会静默替换成 `?`。
- **落盘一律用 `SAVEAS`，别用 `SAVE`**：对 `.smartV3` 工程，`PRJ_Save` 会把内容
  静默写进同名的 `.smart`(V2)、原文件字节不变，而且照样 `ret=0`。
- **从工程导出的 AWL 用的是符号名不是绝对地址**（软件会把符号表里有名字的地址替换掉），
  所以导出件**依赖那份符号表**。`smart_export_all` 会一并导出 `symbols.json`，
  拿整个目录就能原样重建工程。

## 编程语言：只有 LAD / FBD / STL，没有 SCL

S7-200 SMART 只有**梯形图 LAD / 功能块图 FBD / 语句表 STL** 三种，
**没有 SCL/ST，也没有 GRAPH/SFC** —— 要写 SCL 得上 S7-1200/1500 + 博途。
三条实测依据：DLL 与主 exe 里没有 `SCL`/`Structured` 字符串；
语言实现类正好三个（`MWLadObjMgr` / `MWFbdObjMgr` / `MWTxtObjMgr`）；
`LANGUAGE` 枚举只接受 0(文本/STL) 和 2(LAD)。

**关键认知：语言是【整个工程】的一个设置，不是每个块各自的属性**
（引擎里是 `PRJ_GetLang`/`PRJ_SetLang`，前缀 `PRJ_` 不是 `POU_`）。
所以 AWL（= STL 文本）导入后在软件里显示成梯形图很正常 —— 工程语言默认是 LAD，
同一份程序的不同视图而已。要看语句表，在软件界面上切视图即可，整个工程一起变。

## V3.2 原生引擎的符号表操作

给 I/O 地址命名后，AWL 里就能直接写符号名，可读性和现场维护性好得多：

```python
smart_deploy(["motor.awl"], symbols={"电机启动": "I0.0", "电机停止": "I0.1", "电机运行": "Q0.0"})
```

```
Network 1
	LD     电机启动
	O      电机运行
	AN     电机停止
	=      电机运行
```

**原理（踩了很多弯路才搞清）**：

- **符号表在引擎里叫 GVT（全局变量表）**，一个工程有 7 张：
  `I/O 变量`、`变量表 1`、`常量表 1`、`POU Variables`、`系统变量表`、`FB实例表`、`系统运动控制变量表`。
- **绝对地址符号走「I/O 变量」表**：这张表本来就把每个 I/O 点列全了、地址是现成的，
  所以是**改那一行的名字**，不是新建行 —— 在空行上 `SetAddressValue` 恒报 6019，新行设不了地址。
- **「变量表 1」是 V 区变量表，不是符号表**：那里只给名字和类型，**地址由编译器自动分配**
  （实测分到 `DB2.DBX0.0`）。想绑死 `I0.0` 这种绝对地址就别用它。
- **符号表必须用 SAVEAS 落盘**：`PRJ_Save` 不保存变量表 —— 存完重开符号全没了（踩过）。
  `smart_deploy` 带 `symbols` 时会自动 SAVEAS 到临时文件再替换回去。
- **未定义的符号名不报编译错，而是让整个网络变成无效程序段** —— 第 3 关抓得到。

## 安全红线（照搬 TIA MCP 的教训）

1. **注入只允许打到本模块自己启动的实例**（`engine._OWN_PIDS` 白名单，机器强制）。
   以前这里是个从没人往里加 PID 的黑名单，等于没有防护。
2. UI 层**只接管已打开的实例**，绝不替你打开/新建工程去顶掉正在编辑的内容
3. 绝不按进程名批量杀 `MWSmartV3.exe`
4. 写 PLC、点编译等会改变状态的操作，一律要求显式 `confirm=True`
5. 找不到控件/解不开文件就抛异常，**绝不静默返回空**——那会把失败伪装成成功
6. V3.2 的 `smart_deploy` 在修改已有工程前备份到 `<工程>.bak`。V3.3 界面操作请先另存为副本。
7. 原生引擎退出时清理自己启动的实例。通过 `smart_open_project` 打开的窗口保留给用户。
8. **注入串行化**：命令/结果文件全局只有一份，并发会串台且串台结果看着像正常结果

## 测试

```powershell
python tests/test_v33.py        # 版本检查、文件保护和界面操作
python tests/test_bindings.py   # 全局变量读回与符号跟踪
python -m unittest discover -s tests -p test_localisation.py # 原生 CSV 读回与代码页诊断
python tests/test_stlcheck.py   # 网络结构 / SMART 不支持的助记符
python tests/test_enginelog.py  # 引擎日志判据
python tests/test_persist.py    # 落盘校验 + 第4关往返判据
python tests/test_encoding.py   # AWL 编码与行尾规范化
python tests/test_report.py     # deploy 报告裁剪
python tests/test_export.py     # 拆块 / 符号表读取 / 调用关系解析
python tests/test_all.py        # 容器/解析层，部分小节需真实工程样本（缺了打印 SKIP）
```

测试脚本不连接 PLC。未配置私有工程样本时，相关检查会显示 `SKIP`。

每套都含**反向哨兵**（哨兵若 PASS 就说明测试本身坏了）。关键修复还做过
**故障注入验证** —— 把修复改回去，确认测试真的会 FAIL，再还原并核对文件 MD5。
不做这步就不知道哨兵是不是永远 PASS。

几个测试是补的欠账，都对应真实存在过的 bug：

- `test_enginelog`：判据以前散在各处且零覆盖，于是"日志里路径带引号、
  判据按不带引号匹配"的 bug 长期存活（导入成功却恒报失败）。
- `test_persist`：第 4 关原来只比对助记符**种类集合**，源里 20 条 `MOVW`、
  回来只剩 3 条也算过；而且正则只认 `[A-Z]` 开头，把 `=` 线圈和整个
  `+I -D *R /D` 四则运算族**整族漏掉** —— 往返核对等于从没检查过它们。
- `test_report`：报告裁剪决定使用者能看到什么，写错了就是
  "排错信息被悄悄吃掉"，和判据写错一样危险。

**教训：判据自己有洞时，它会一路 PASS，看起来一切正常。**
唯一的发现办法是把判据抽成独立函数、给它本身写单测。
## 已知边界

- ~~枚举不了工程里有哪些块~~ —— **已解决**：`POU_GetCount` 按 MW_IDType 枚举确实恒返 0，
  但导出 OB1 会把所有块一起带出来，拆开就得到完整块列表。`smart_overview` 走这条路。
- **切换编程语言没打通**：`PRJ_SetLang` 调用 `ret=0` 但语言不变，存盘后重开仍是原值。
  在软件界面上切视图是一秒钟的事，暂未继续投入。
- 下载到 PLC 未打通（`PRJ_Download` 未接线，snap7 层未经真机验证）
- 不还原逐网络 LAD/STL 逻辑（定长记录字段布局未逆向完，强行输出等于编造）
- 离线拿不到当前 CPU 型号（工程存模块 ID），改由 UI 层读
- `project_name` 是工程内部名，可能与文件名不同（另存改名后不同步），两者都对
- V3.3 的文件操作只验证了 V3.3.0.1 英文界面。其他语言、版本和自定义功能区布局未经验证。

详细逆向记录见 [docs/FORMAT.md](docs/FORMAT.md)。
