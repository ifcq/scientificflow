# ScientificFlow 使用手册

[返回项目首页](../README.md)

## 光纤记录钙信号（Photometry）

右侧 **Builtin → Photometry** 提供通道/事件导入、显式规则时间轴、启动裁剪、零相位滤波、抗混叠降采样、OLS 参考拟合、无参考单指数漂白拟合、ΔF/F 及三种 Z-score。打开[信号处理双画板示例](../examples/photometry/Photometry-processing.sfproject)或[双通道与事件导入示例](../examples/photometry/Photometry-import.sfproject)。已对照 GuPPy 真实公开记录与论文公式验证，见[算法与使用指南](photometry.md)。Session 18 新增 TTL 边沿提取、事件对齐、逐试次基线、PETH 热图及个体 Mean ± SEM。可打开 [PETH 双画板示例](../examples/photometry/Photometry-PETH.sfproject)，查看完整边界/NaN 填充试次、有效 n 和误差带。Session 19 新增动物等权 Group PETH、AUC/峰值/峰值时刻与动物层面统计图表。打开[三动物组统计示例](../examples/photometry/Photometry-group.sfproject)，也可独立导入 [M01](../examples/photometry/M01-PETH.sfobj)、[M02](../examples/photometry/M02-PETH.sfobj)、[M03](../examples/photometry/M03-PETH.sfobj) 的 PETH 结果，创建 Group 后显式运行新统计节点。

## 可扩展结果展示

新版检查器支持标准 `DisplayData`、JSON、PNG/JPEG 以及按 ID 注册的 HTML/JS（React）渲染组件。现有标量、文本、数组、Wave 和集合保留原来的预览。直接打开[展示示例](../examples/Display-demo.sfproject)，或加载[示例脚本](../examples/display_nodes.py)运行。自定义渲染器编写方式详见[结果展示接口](result-renderers.md)。

## 本地节点库

右侧 **Open** 打开 `%LOCALAPPDATA%\ScientificFlow\Nodes`。**UserNodes** 和 **Libraries** 支持多级目录、搜索、右键新建分类、移动、改名和归档。使用 **Import .py** 复制脚本，审阅注册后可跨窗口重用；仅本次试用可选 **Load Python script · session only**。复合节点可保存为 .sfnode。详见[节点库使用说明](node-library.md)和[266 项回归及实际验收](session-library-test-output.txt)。

## 在 Codex 对话里编辑画板

新版桌面窗口的标签栏提供 **Codex → Share board**。需要管理库文件时，先勾选 **Manage node library**。在本机 Codex 中打开此工程并新建对话，可以让它读取当前板、查询函数、批量编辑节点和连线、提交 Python 草稿。默认关闭，切板断开，编辑不会自动运行。新机器使用 `.\desktop\Connect-Codex.ps1` 生成项目专用配置。使用示例、可见数据与限制见[画板接入指南](codex-board.md)。

## 0. 启动 Windows 桌面客户端

已有本机构建时，双击项目根目录的 **ScientificFlow.lnk**。本次并排构建位于 `build\desktop-python\ScientificFlow.exe`，常规构建位于 `build\desktop\ScientificFlow.exe`。应用自动启动本地 Python 子进程，使用 WebView2 显示打包好的界面。日常使用无需浏览器窗口、HTTP 服务、端口配置或 Node.js。

此开发版依赖原目录结构、`.venv`、Python 源码、`scientificflow/web_dist`、EXE 同目录 DLL、Windows x64 的 .NET Framework 4.8 和 WebView2 Runtime。请保留整个项目。移动项目后需重建快捷方式及虚拟环境。重新构建前保存工作并退出桌面窗口。

首次安装/重新构建（项目根目录；已安装并构建时无需重复执行）：

```powershell
py -3.14 -m venv .venv
# 安装数组、Wave 与专业信号处理依赖
.\.venv\Scripts\python.exe -m pip install -r requirements-scientific.lock
Set-Location frontend
npm.cmd ci --ignore-scripts --no-audit --no-fund
Set-Location ..
.\desktop\Build.ps1
.\build\desktop\ScientificFlow.exe
```

已验证开发环境 Node v24.18.0 / npm 11.16.0、CPython 3.14.7。
原定 React 19.3.1、React Flow 13.0.3、TypeScript 7.0.2、Vite 8.4.2、
FastAPI 0.166.0、Uvicorn 0.56.0 已安装；`frontend/package-lock.json` 为实际 npm 锁，
`requirements-web.lock` 为 Windows CPython 3.14 的实际 Python Web 依赖集。
不要关闭 TLS 验证。安装需要可信包源；构建后本地运行无需 npm、CDN 或云服务。

构建脚本通过 Windows 自带的 Framework64 `csc.exe` 编译，并从用户 NuGet 缓存或锁定的 NuGet 地址取得 WebView2 SDK，校验 SHA-256 后提取 DLL 和许可文件。见 [SDK 锁](../desktop/webview2.lock.json) 和 [D21](DECISIONS.md)。

### 自定义 Python 节点

打开 [Python-script.sfproject](../examples/Python-script.sfproject) 查看已保存结果。检查 [python_nodes.py](../examples/python_nodes.py) 后，在右侧 **Load Python script** 选择并确认信任该脚本，再选 Linear transform 点 **Run node**。下方 **Run log** 显示 Python 输出和耗时。仅加载你信任的脚本，模块顶层会在发现和每次调用时执行，子进程拥有本机用户权限。

详见 [使用说明、限制和故障处理](python-nodes.md) 和[实测](session09-isolated-python-test-output.txt)。已打开的旧客户端不会自动升级。保留旧窗口时可以从根目录运行 `.\desktop\Build.ps1 -SideBySide`，用单独的目录构建新版并更新快捷方式。

### Python 示例项目

从桌面客户端点 **Open**，选择 [examples/Python-workflows.sfproject](../examples/Python-workflows.sfproject)。已保存 4 个画板的最近结果。打开和查看不调用节点。练习时可另存新文件，避免覆盖示例。

| 画板 | 可以试的操作 | 预期结果 |
|---|---|---|
| 01 · Branches | 将 Integer Input 的 2 改成 7，点 Apply，单独运行 Scale | n1、n2、n3 得到 7、10、40。Add 保留旧值 7 并显示 Stale，再 Run all 只补算 Add 得 17 |
| 02 · Groups | 检查 Create Group、Sort、Unpack 到 Subtract 的端口 | 输入 9 和 3，经升序排列后输出 3 和 9。按端口相减得到 6 |
| 03 · Wave | 点 Create Wave 和 Slice Wave 的 Inspect result | 原波形 9 点、8 Hz、跨度 1 s，切片保留 5 点，单位 mV |
| 04 · Retry | 将下一行 Constant 的 4 改为 0，Apply 后运行，改为 2 再 Apply 并运行 | 12 ÷ 0 报错并保留 3.0，修正后为 6.0 |

可从项目根目录执行 `.\.venv\Scripts\python.exe -B -m examples.python_workflows examples/my-copy.sfproject` 生成一份新示例。生成脚本会显式运行所有示例节点并保存结果，目标已存在时拒绝覆盖，需要 NumPy。

### 可选的旧版 Web 入口与接口回归

只有需要调试 Web 或运行 `tests/web` 时才需要安装 Web 依赖。用以下命令启动本地 Web 版本。

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-web.lock
.\.venv\Scripts\python.exe -B -m scientificflow.web --port 8765
```

在浏览器打开 `http://127.0.0.1:8765/`（只绑定本机 loopback，不开放局域网）。
单进程运行 Python DAG，前端通过同源受控命令与轮询读状态；没有独立 JS 计算引擎。
关闭终端会结束内存会话。在关闭前手动 **Save → Download project** 保存全部画板及最新结果；
下次启动后用 **Open** 直接恢复。没有自动保存或恢复历史。
已经运行的旧版服务不要直接刷新到新版 bundle；另开新端口启动相应版本，旧画板数据仍在原进程。

### 第一次操作

1. 从右侧 Functions 搜索/点击（或拖拽）Integer Input、Offset、Scale 放置三个节点。
2. 连接 Integer Input 的 `result` 输出 → Offset 的 `value` 输入，
   Offset 的 `result` 输出 → Scale 的 `value` 输入；可拖动端口，也可先点击输出再点击输入。
3. Scale 节点右上运行按钮或选中后点击 Run node。默认 2 → 加 3 → 乘 4，输出 20。
4. 将 Integer Input 的 value 改为 7，点击 Apply 或回车；旧结果保留并标 Stale。
   再显式运行 Scale，输出 40。
5. 在空白处左键拖框选中相交节点和它们之间的连线。只框到连线时可以批量断开。Shift/Ctrl 点击增减选择，按住再框选可追加同类选择。拖动标题移动整组，Esc 清除选择。滚轮缩放，中键拖动或空格加左键平移，Fit view 适应画布。
   右键节点、连线或空白处显示相应菜单。Ctrl+A 全选节点，Delete 删除所选节点和关联连线，或只断开选中的连线。右键连线也可以选择其两端节点。
   点击库节点会优先寻找当前可见空位，排满后向下扩展。手动拖放仍使用指定位置。
   选中节点 Details 查看只读摘要，选中连线 Disconnect（或 Delete 键）断开。
   Text Input 的字符串输出连接数值输入会报类型错误，
   Scale 输出回连 Integer Input 的 value 会报依赖环错误；错误边不写入。
6. 成功输出下点击 **Inspect result**，右侧弹出只读检查器。使用
   **Copy to canvas** 将该输出复制为无输入、不可编辑且已具备结果的 Data source；
   **Export .sfobj** 弹出 Windows 保存对话框（可选 Web 模式另点 **Download .sfobj**）。
   顶部 **Import object** 选择该文件后生成独立 Data source。
   可将其接入后续函数的匹配类型端口，再显式 Run node。导入/查看/复制不会运行原函数。
   旧成功输出可检查、复制或导出；从未成功的输出没有结果，真实 None 显示为 None。
   导出完整输出，即使当前只预览一个成员或切片。
7. 画板标签栏右侧 **Dark mode / Light mode** 可切换亮暗外观，并记住本机偏好。
   节点拖动释放后保留新位置直至后端确认，异常时恢复权威布局；画布光标采用应用内高对比描边。
   重新构建后重启客户端。F5 在画板内是 Run all。
8. **＋ Board** 新建独立画板；点击标签切换，**Rename**/双击当前标签更名。
   画板的结构、参数、结果和画布视口各自独立（视口为当前窗口会话显示偏好）。
9. 点节点标题选择一个节点，Shift/Ctrl 点击追加或取消选择；画布 **Copy**（Ctrl+C）
   复制完整选区的节点、当前参数、结果、必要状态和内部连线。切换画板后 **Paste**
   （Ctrl+V）生成独立新 ID。外部连线不复制；保留旧结果并按现有输入重新判过期，
   Required 外部缺失显示 Missing input。不与其他画板连线，不隐式执行。
   右键 **Cut**（Ctrl+X）剪切节点，右键 **Paste here** 在鼠标位置粘贴。剪贴板限当前项目，重新打开项目时清空。只操作已提交的参数，请先 Apply。
10. 顶部 **Save** 或 Ctrl+S 选择 `.sfproject` 保存位置，覆盖已有文件前会提示。可选 Web 模式另点 **Download project**。
    顶部 **Open** 选择文件、确认替换当前内存工作区，验证成功才替换，不执行任何分析。
    项目运行中拒绝保存/打开；运行工具作用于当前画板，同一项目同时只运行一个计划。
11. **Expand parameters** 原位展开参数内部子图；折叠和展开编辑同一个 Constant。
    外部同型连线覆盖本地值并禁用编辑，展开显示被旁路的内部边；断开后恢复本地值。
    展开节点较高可 Fold 或 Fit view 后操作。Fixed 不显示可编辑控件或外部端口。
    仅改变布局不执行或使结果过期，配置 Apply 保留旧结果直到显式运行。
12. 右侧 **Group operations** 选择 Create Group / Append / Merge / Get Item /
    Select / Unpack / Length / Sort。配置元素类型；创建与解包时指定数量。
    例如 Create Group · int 两个成员，连接两个整数输出、Run、Inspect result 逐成员浏览；
    再将 Group 输出连接 Length · int 得长度，或 Unpack · int 得多个同型输出。
13. **Float list**（默认 [0.0,1.0,2.0,3.0]）→ **Float array**（values）→
    **Create Wave**（signal）；将 sampling_rate 改 4.0 并 Apply，运行后显示
    4 samples · 4 Hz。Inspect result 查看 0–0.75 s 只读信号曲线；可连接 Slice Wave。
    这不是正式绘图模块或 Photometry 分析。
14. 选中一个或用 Shift/Ctrl 多选节点，**Run selected** 会执行全部所选目标与必要的上游，公共依赖只一次。
    **Step** 启动所选目标计划（无选择则全板），一次实际执行一个节点，跳过已有有效的非目标上游；
    停在下一可执行节点前。再次 Step 前进一步，**Resume** 连续执行同一冻结计划。
    **Pause** 请求在当前调用安全完成后、下一调用之前暂停；**Stop** 请求取消，不强杀任意 Python。
15. 按最新用户要求，运行、暂停、Step 等待、等待授权、停止等待均显示 **Editing locked**。
    参数控件、端口、节点拖移、库放置、删除、复制粘贴、项目写/打开和保存禁用；只可查看、选择、切板查看、缩放平移和控制执行。
    运行前用 Apply 提交参数。运行时显示已提交值，执行真正结束后解锁。桌面端保存和关闭时提示未提交参数的数量，保存只写已应用值。运行期间可预览结果，不能新发起独立对象导出。同一项目内切板或折叠会保留未提交草稿，草稿不参与运行或保存，刷新页面或打开项目会丢弃。
16. 声明了外部操作的节点实际将要执行时，先显示 **Authorize external operation?** 和冻结输入摘要。
    **Authorize once** 只批准这一节点的一次调用，**Stop without approving** 停止并不调用它。
    **View canvas** 或 Esc 暂时收起弹窗，切回运行画板后可用 **Review approval** 返回，未经批准不会继续。
    流程依赖或打开文件不会自动许可外部操作。框架不是 Python 安全沙箱；已实际执行的外部效果不可保证回滚。

运行按钮由后台线程执行，Stop 是协作式请求，不强制中断任意 Python。
UI 提供显式项目保存恢复，不提供完整历史、云同步或未实现的工具。

Web 回归入口（先构建）：

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests/web -v
```

这里使用真正的 FastAPI ASGI 请求经过中间件、路由和 Graph，浏览器实际 UI 操作另验收。

## 1. 环境与启动（Windows PowerShell）

已验证 CPython **3.14.7 x64**（`.python-version` 开发版本）；本阶段支持范围为 3.14 系列（`>=3.14,<3.15`）。
建议在源码根目录执行以下命令。开发虚拟环境只用于开发这份仓库，不是产品中的每项目环境管理功能。

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -B -m scientificflow
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
```

如果系统没有 `py` 启动器，用已确认版本为 3.14 的 `python` 替换第一行。
核心示例与测试依赖 Python 标准库，建好虚拟环境后无需从包源下载依赖。
无需启动 HTTP 服务、Node 进程、数据库或其他后台服务。

实际示例输出：

```json
{"add": 5, "multiply": 20}
```

示例使用真实 DAG：三个独立的演示输入节点分别输出 2、3、4，显式连至已注册的
Add 和 Multiply；运行 Multiply 会准备必要上游，得到 20（共五次函数调用）。
演示输入是普通注册函数，不是未来的特殊 Constant 节点。
导入 Python 模块不会执行分析；只有显式运行才调用函数。CLI 示例独立于图形化画板。

## 2. 依赖与包安装

| 范围 | 声明 |
|---|---|
| Python 基础运行时 | `pyproject.toml`：Python 3.14 系列，必需第三方运行时依赖为空 |
| Web 运行时 | `web` extra：FastAPI 0.166.0、Uvicorn 0.56.0；完整实际版本见 `requirements-web.lock` |
| Web 前端 | React/TypeScript/React Flow/Vite；具体版本和完整 npm 解析树见 `frontend/package.json`、`frontend/package-lock.json` |
| Python 构建工具 | `pyproject.toml`：`setuptools==84.0.0` |
| 可选科学类型、信号处理与 TDMS 导入 | `scientific` extra：`numpy==2.5.3`、`scipy==1.18.1`、`npTDMS==1.14.0`，见 `requirements-scientific.lock` |
| Session 01 科学数据实验 | `requirements-experiments.lock`：`numpy==2.5.3` |
| pywebview、Plotly.js | 尚未引入代码所需依赖 |

可选安装本地 Python 包（包构建依赖需要能从可信包源或事先准备好的 wheel 获取）：

```powershell
.\.venv\Scripts\python.exe -m pip install .
.\.venv\Scripts\python.exe -B -m scientificflow
```

若包源不可用，走第 1 节源码启动路径即可；不要求为基础核心测试安装构建工具。
离线分发程序的最终 Windows 环境与第三方依赖由 Session 15 验收。

## 3. 测试入口

| 测试套件 | 命令 | 依赖 |
|---|---|---|
| 生产包注册/类型/端口、DAG、标准独立对象 | `python -B -m unittest discover -s tests -v` | 标准库 |
| 生产科学数据、DAG 与 Photometry 数值验证 | `python -B -m unittest discover -s tests/scientific -v` | requirements-scientific.lock |
| Web HTTP/ASGI 集成 | `python -B -m unittest discover -s tests/web -v` | requirements-web.lock + 已构建的前端资源；数组上传测试需 NumPy |
| 前端布局与主题回归 | `cd frontend; npm test` | Node 24（无新增包） |
| Session 01 隔离技术实验 | `python -B -m unittest discover -s experiments/session01 -v` | NumPy 2.5.3 |

在虚拟环境中运行基础测试可使用第 1 节的 Python 路径。
完整科学类型、信号处理和实验测试安装锁定的 NumPy 与 SciPy（两套实验共用 NumPy 版本）：

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-scientific.lock
.\.venv\Scripts\python.exe -B -m unittest discover -s tests/scientific -v
.\.venv\Scripts\python.exe -B -m unittest discover -s experiments/session01 -v
```

不要把实验代码作为正式软件实现或依赖，实验套件与正式测试独立，均长期保留。
各会话新增功能的回归测试放入 `tests/`，使用合成数据、真实调用计数和明确断言；
必要时增加集成/端到端测试，不隐式跳过失败项。

## 4. 函数注册协议（Session 03）

以下示例可以直接放到 Python 文件中运行。装饰器只注册定义并返回原函数，不进行计算。
默认库使用 `node`、`library`；测试或自定义独立库也可用 `FunctionLibrary().node`。

```python
from scientificflow.function_library import node, library, Required, Configurable, Fixed
from scientificflow.graph_runtime import invoke_node

@node(
    id="example.scale", version="1", name="Scale", category="Math",
    inputs={"value": Required(), "factor": Configurable(unit="ratio"), "bias": Fixed()},
    outputs=("scaled", "description"),
)
def scale(value: int, factor: int = 3, bias: int = 1) -> tuple[int, str]:
    return value * factor + bias, "scaled"

definition = library.get("example.scale")
first = definition.instantiate("scale-1")
second = definition.instantiate("scale-2")
first.constants["factor"].set(5)  # 仅编辑唯一的 Constant 值，不计算
assert second.constants["factor"].value == 3
assert invoke_node(first, {"value": 2}) == {"scaled": 11, "description": "scaled"}
```

- 无默认值自动为 Required；有默认值自动为 Configurable；Fixed 必须显式声明。
  `Configurable(default=...)` / `Fixed(value=...)` 可明确提供值，无值或不兼容的默认值拒绝注册。
  显式 Required 即使有 Python 默认值也必须绑定。Fixed 无输入端口，也不能由调用覆盖。
- 定义 ID 默认为模块名 + 函数限定名，可显式提供稳定 ID；同库重复 ID 或重复注册同一函数拒绝。
  定义版本由注册者声明，定义语义（包含 Fixed 值）改变时应增加版本；同一实例绑定原定义，
  不随其他库的定义改变。图层负责同一画板 node ID 的唯一性。
- 输入和输出均使用方向内唯一、稳定的端口名称作为 ID。按名称绑定，不依赖字典顺序。
  普通同步函数允许命名参数和 keyword-only 参数；无注解、位置专用参数、`*args`、`**kwargs`、
  协程、生成器及未支持注解给出注册错误。
- 不声明 `outputs` 时只有 `result` 一个端口（包括 tuple 和自定义对象）；一个名称只重命名；
  两个或更多名称要求长度匹配的固定 `tuple[T1, T2, ...]`，各元素按声明映射。
  单次调用接口 `invoke_node` 先校验全部实参，调用一次，再检查全部输出，返回完整映射或抛出异常；
  DAG 状态与提交由下一节的 Graph 管理。
- 基础类型：`int`、`float`、`bool`、`str`、`None`、`FileObject`、
  `list[T]`、固定 `tuple[...]`、`Group[T]`、`T | None`。
  不静默转换 int/float/bool；端口类型精确匹配，非空 T/None 可进入 nullable T，
  反向不允许。Group 值形如 `Group("int", (3, 1, 2))`，空 Group 也必须明确元素类型。
  FileObject 只持有路径，不读取文件。
- 自定义数据类须先使用 `library.types.register(MyData, "my.MyData")` 注册；
  可提供受信任的校验和复制适配器。用于 DAG 时还要具备稳定内容指纹：
  基础数据字段构成的 dataclass 自动支持；其他对象注册 `fingerprinter=`（确定性 bytes）。
  基础容器递归复制以隔离持有值，数组使用分离的只读副本。
  Python 用户代码受信任；这不是安全沙箱。标准独立对象格式与只读预览见下文；
  未知自定义类型仅显示安全摘要并支持受信任的内存复制，暂不支持标准磁盘导出。

启用科学数组端口时，可用已安装的 NumPy 2.5.3 及：

```python
import numpy as np
from scientificflow.function_library import node, library
library.types.register_numpy()

@node()
def count(data: np.ndarray) -> int:
    return int(data.size)
```

数组类型不接受 object dtype；DAG 指纹包含 dtype、shape、内容（结构化 dtype 的字段布局及字段值，
不比较无意义填充字节），任意 dtype.metadata 暂须用明确的自定义数据类型处理。
不强制安装 NumPy 才能启动基础功能。
实例中的 Configurable 以唯一的 Constant 记录持值；Session 08 的实际 Subgraph 带成员、边界和局部边，
折叠/展开控件复用该值，不另建独立参数系统。用户自建复合在 Session 11 复用此表示扩展。

## 5. DAG 手动执行（Session 04）

```python
from scientificflow.function_library import FunctionLibrary
from scientificflow.graph_runtime import Graph

lib = FunctionLibrary()

@lib.node()
def source(value: int = 2) -> int:
    return value

@lib.node()
def double(x: int) -> int:
    return x * 2

graph = Graph()
graph.add_node("A", lib.definition_for(source))
graph.add_node("B", lib.definition_for(double))
graph.connect("A", "result", "B", "x")
assert graph.last_result("B") is None
assert graph.run_node("B").executed == ("A", "B")
assert graph.last_result("B") == {"result": 4}

graph.set_parameter("A", "value", 7)  # 不执行
assert graph.state("B").dirty
assert graph.last_result("B") == {"result": 4}  # 旧结果保留
assert graph.run_node("A").executed == ("A",)
assert graph.run_node("B").executed == ("B",)
assert graph.last_result("B") == {"result": 14}
assert graph.run_all().executed == ()  # 已有效的节点跳过
```

| 接口 | 行为 |
|---|---|
| `Graph()` | 一个独立画板的图和节点状态，不共享实例 |
| `add_node` / `remove_node` | 放置、删除；节点 ID 由调用者提供 |
| `connect(source_node, source_port, target_node, target_port)` / `disconnect(target_node, target_port)` | 检查端口、类型、单一连入和环；出错不改变图 |
| `set_parameter` / `parameter_value` / `parameter_editable` | 实际 Constant 的单一来源；有外部连接时禁用本地修改，断开恢复原本地值 |
| `plan_node` / `plan_all` | 查看候选稳定拓扑计划及缺失 Required 错误；不运行 |
| `run_node` | 目标及必要上游；有效祖先跳过，普通目标始终执行；数据源永远跳过 |
| `run_all` | 仅更新缺失/过期节点；前驱成功后重新判定是否仍需运行 |
| `state` / `states` / `last_result` | 状态和分离的结果副本；未成功运行是 None，真实空值是 `{"result": None}` |
| `request_stop` | 请求协作式停止，当前 Python 调用结束后禁止迟到提交；不强杀线程 |

运行返回 `RunReport`（结果状态、已成功提交节点、跳过节点、失败/取消节点及错误）。
无效计划在执行任何分析前抛出 `GraphValidationError`；
函数/输出校验失败返回 failed，保留旧结果并停止计划，之前成功节点不回滚。
节点的 dirty、running、error、cancelled 与 has_result 分离。
同定义、同有效输入和同内容重复执行不使下游过期；定义版本、实际参数或输入语义改变时即使数值相同也过期。
每节点只保存最近成功数据与简短语义签名，无历史记录。

Graph 的运行接口在调用线程同步执行，供 UI 通过单个后台 worker 调用；
运行时锁定结构/定义、固定本计划 Constant 的值引用。Session 09 用户明确更改原建议：
活跃计划期间不允许编辑任何参数，暂停、Step 间歇、等待授权及请求 Stop 后仍锁定，直至计划结束。
函数调用不持有图锁，读取状态和执行控制可在其他线程进行。
Graph 使用同一 worker 和条件变量推进冻结计划，Step、Run Selected、Pause/Resume 和 Stop 复用原稳定拓扑及提交边界；不另建调度器。
分析函数应为受信任的逻辑纯函数。

## 6. 独立结果对象（Session 06）

`.sfobj` v1 是一个 ZIP_STORED 容器：固定 `object.json`（恰好四个字段 format、
version、type、data），可选 `arrays/0.npy`、`arrays/1.npy` 等。类型描述是闭合的递归
标准类型，不是 Python 表达式；整数用十六进制字符串，浮点用 8 字节 IEEE 754 十六进制，
保持大整数、非有限值和负零；Group 成员按顺序保存。NPY 仅使用标准定长非 object、
非结构化、无 metadata 的 dtype，保持 shape、dtype、字节序和数据内容；结构化记录等
当前仍可作为内存 DAG 对象，但标准导出会明确拒绝，不静默丢失 dtype 语义。
FileObject 保存的是路径字符串，并不复制或访问外部文件。

- 对象文件不保存节点 ID、原函数、参数、签名、分析时间或上游链；
  ZIP 成员时间固定为格式默认值。恢复无需原函数或自定义类型代码。
- 导入严格校验版本、字段、成员名称/数量、重复/未知成员、NPY 头与实际数据长度；
  只接受未压缩 ZIP 和 ZIP64，按块验证并将大数组放入受管理的临时磁盘文件，拒绝 pickle、
  任意文件读取及不支持的数据类型。已取消原 64 MiB 包容量限制。JSON 最大 4 MiB，
  最多 100,000 个数据成员、24 层嵌套，数组数量受成员数限制。
- 检查器展示标量值、最多 2048 字符文本、数组 shape/dtype 与最多 8×8 表格
  （非二维最多 32 个扁平元素）、成员列表每页 32 项并可逐层进入；未知类型安全降级。
  收到输出变化时，检查器重新读取数据并撤销旧下载链接。复制和导出核对预览对应的完整输出，
  若另一窗口已更换结果，请 Refresh 后重试。已下载到磁盘的文件不受影响。
- 数据源持有独立的逻辑不可变结果，直接可连接，没有可编辑输入或待运行分析。
  Graph 在绑定下游输入时提供独立值；达到 8 MiB 的数组使用只读磁盘映射和写时复制，
  用户函数修改私有输入不会影响原存储结果。
  Wave 在 Session 08 已支持 data-only 标准格式与有界只读曲线；FigureSpec 及自定义磁盘编解码在后续会话扩展。

Python 示例（不需要 Web、原生产函数或 NumPy；此处只演示内存字节，不隐式写盘）：

```python
from scientificflow.result_objects import dumps_object, loads_object
from scientificflow.object_system import TypeRegistry, Group
from scientificflow.graph_runtime import Graph

types = TypeRegistry()
spec = types.resolve(Group[int])
blob = dumps_object(spec, Group("int", (11, 22, 33)))
restored_type, restored_value = loads_object(blob)
graph = Graph()
graph.add_source("data", restored_type, restored_value)
assert graph.preview_result("data", "result", (1,))["text"] == "22"
assert graph.run_all().executed == ()
assert graph.last_result("data")["result"] == Group("int", (11, 22, 33))
```

Graph 还提供 `copy_output(node_id, port_id, new_id)` 和
`export_result(node_id, port_id)`；BoardEditor 提供布局与导入入口。
独立对象与 Session 07 的整个项目文件不同；后者复用此数据协议并另外保存
各画板必要节点状态。

## 7. 项目保存与完整复制（Session 07）

`.sfproject` 是未压缩 ZIP 文件（含控制结构写 v6，仅含普通或复合节点时按需写 v4/v5，兼容读取 v1–v6）：`project.json` 保存项目名称、全部画板、
节点 ID、布局、定义标识及版本/端口/副作用声明契约、配置值、最近成功输出引用、最少成功签名及错误/取消；
`objects/{index}.sfobj` 使用第 6 节同一数据-only 编解码器。不复制函数库、Python 源码、
原始外部文件、历史记录或执行计划。重新打开重建 DAG，按已存成功签名与当前输入判过期，
并保留旧输出，None 与未运行明确区分。已取消原 128 MiB 项目容量限制；仍支持至多 64 画板、1024 节点、
4096 连线/对象和 4 MiB manifest。

- 标准类型可安全恢复，即使原函数缺失或版本/计算接口不匹配：节点标 Unavailable，
  保留标准结果可查看或复制为独立数据源，直接运行给出明确错误。只匹配已经注册的定义，
  不从文件动态导入/执行代码。未知自定义磁盘类型或缺少 NumPy 数据解码器时整个保存/打开
  明确失败，不丢弃数据；失败保持原工作区或旧文件。
- Python API `ProjectManager.save_file(Path(...))` 默认拒绝覆盖，写临时文件、flush/fsync
  后同目录原子发布；显式 `overwrite=True` 才替换。 `open_file` 验证候选全部画板后才
  替换现有项目。Web 仅处理浏览器选择的二进制文件，不传服务端任意路径。浏览器下载完成由
  浏览器管理，UI 的“ready to save”不冒充已写盘。
- 复制缓存只是一份当前选区脱离原实例的临时快照，项目打开时清空；不存入项目或全局资产库。
  普通复制保留所选节点和内部连线。需要把选区外的有效输入一起带走时，用右键菜单的 **Copy snapshot**。

### 大数据文件 API

推荐大对象直接使用文件流：

```python
from scientificflow.result_objects import write_object, read_object

with open("data.sfobj", "wb") as file:
    write_object(file, spec, value)
with open("data.sfobj", "rb") as file:
    restored_type, restored_value = read_object(file)
```

项目使用 `ProjectManager.save_file`、`open_file` 或 `write_project`。桌面文件操作自动采用流式 API。
`dumps_object`、`loads_object` 和 `export_project` 等字节 API 仍可使用，会在内存中暂存完整包。
大数组使用操作系统管理的映射文件，打开仍需完整校验和内容比较，保存和进程传输需要临时磁盘空间。
用户 Python 算法内部的临时数组仍需要相应资源。可选 Web 调试服务流式收发，浏览器下载可能继续缓冲。
实测及限制见 [D29](DECISIONS.md) 和[大数据测试](session-large-data-test-output.txt)。

## 8. 参数子图、Group 和 Wave（Session 08）

普通函数定义实例持有一个 scoped Subgraph，内部成员包含 raw 函数和每个真实
Configurable Constant，类型化内部连线/边界和 control 仅映射、无第二值存储。
Python API `instance.subgraph.local_constant("参数名")` 与 `instance.constants["参数名"]`
引用同一对象；Graph 的签名、运行开始复制及参数绑定使用该对象。
外部输入优先，Fixed 在定义中绑定不暴露。`BoardEditor.set_expanded(node_id, bool)`
只改变展示，项目从 v2 起保存 expanded，当前兼容读取 v1/v2；用户自建任意复合/原位内部编辑在 Session 11。

Group 工厂生成固定稳定接口，Create Group（0–32 个成员，包括空组）、Unpack
（1–32 输出且精确数量），其余操作选择同一元素类型，可使用嵌套的已注册 Group。
Get Item / Select 使用零基索引；Select 的 JSON list[int] 可重排/重复；
Sort 限 int/float/str/bool（NaN 明确拒绝）。数值列表使用 JSON（最多 512 项、16384 字符），
float 项需小数或指数表示，不隐式转型。列表可拉高编辑，Shift+Enter 换行，Enter 提交。
无法完整回显的旧列表允许明确替换。Constant 节点的 result 仍须显式运行生成。

最小 Wave 使用 NumPy，signal 非空一维实数且有限，time 等长 float64 秒、严格递增均匀，
sampling_rate 正有限 Hz；保留 signal dtype 与 unit、name、subject_id、channel 等标签。
支持 `Wave.uniform(signal, sampling_rate, start=0.0, unit="mV")`、`Wave.sliced(start, stop)`
（样本索引，stop=-1 到末尾）。数据-only .sfobj v1 扩展 wave 类型：signal/time NPY 和
精确采样率/标签。支持 Group[Wave]，有界 ≤256 点的只读预览不改变实际数据。
超过 256 点时保留首尾，按 127 段显示各段极值，段内其余局部峰可能省略。建议优先使用相对秒。
大时间起点仅在与均匀网格吻合且时间精度足够时容许浮点舍入误差。
不支持非均匀采样、隐式插值、滤波、专业算法或正式绘图。

```python
import numpy as np
from scientificflow.wave import Wave
from scientificflow.object_system import TypeRegistry
from scientificflow.result_objects import dumps_object, loads_object

types = TypeRegistry()
spec = types.register_wave()
wave = Wave.uniform(np.array([0., 1., 2., 3.]), 4.0, unit="mV")
restored_spec, restored = loads_object(dumps_object(spec, wave))
assert restored.time[-1] == 0.75
assert restored_spec.fingerprint(restored) == spec.fingerprint(wave)
```

实际测试样本在 `build/session08-ui/`：wave.sfobj、group-wave.sfobj 和 acceptance.sfproject。
后者包含两板、展开状态、Group[int] 和 Wave/Group[Wave]；原生 Open 会替换当前项目，
请先 Save。Windows 原生项目和独立对象文件往返已实测。旧版浏览器文件往返待确认。

## 9. 执行控制与副作用（Session 09）

运行计划自身不写入项目文件，已保存的结果也不代表曾授权未来操作。纯函数签名兼容旧项目；
v3 保存声明的 effect，定义匹配时也检查该声明，旧纯定义不能被静默替换为有副作用的定义。

```python
from scientificflow.function_library import FunctionLibrary
from scientificflow.object_system import ExecutionReceipt
from scientificflow.graph_editor import BoardEditor

functions = FunctionLibrary()

@functions.node(id="example.receipt", effect="Example: create an in-memory receipt only")
def receipt(value: int = 3) -> ExecutionReceipt:
    return ExecutionReceipt(f"completed: {value}")

board = BoardEditor(functions)
node_id = board.place("example.receipt", 0, 0)
board.run(node_id)  # 后台运行；到实际调用前进入 awaiting_authorization
# 用户查看 board.view()["execution"]["authorization"]，核对 operation 和冻结输入；
# 仅用户确认后，调用 board.authorize_effect(request_id, node_id)；或 board.stop() 拒绝。
```

`effect` 是受信任函数声明的单行副作用/外部依赖描述；实际调用前显示一次性授权请求 ID、节点和冻结输入。
授权不能重放，不进入项目、.sfobj 或普通结果；已有效的非目标上游可以跳过，不要求无意义授权。
同步 `Graph.run_node/run_selected/run_all` 不能交互授权，遇到需要执行的声明副作用节点会失败而不调用；
交互调用使用 BoardEditor 的后台计划。`ExecutionReceipt` 是函数自行返回的可选标准类型，
用普通有类型连线建立两个操作的先后依赖；只含必要完成说明，不是授权、回滚令牌或文件存在证明。

对真实前端执行工具验收，可另开 PowerShell 启动仅含合成延迟和内存 receipt 的测试服务：

```powershell
.\.venv\Scripts\python.exe -B -m tests.web.session09_acceptance --examples --port 8773
```

可选参数 `--examples` 预置单步、慢调用和授权三张未执行的合成画板。测试节点不会出现在正常
`scientificflow.web` 启动的库里。见[复核测试](session09-review-test-output.txt)。
本轮更新了单步接口，前端和服务须配套使用。桌面版已实现，早期[可行性评估](session09-desktop-options.md)仅供参考。

## 10. 复用一段流程（Session 10）

在桌面端框选节点，点 **Save selection** 或右键选择同名操作。保存前先 Apply 参数。**Import flow** 将文件内容追加到当前画板，保留相对布局、展开状态、参数和内部连线，分配新节点 ID，不执行函数。完整项目仍用 **Open**。运行、暂停、单步间歇、等待授权或停止中不能导入、保存选区或更新定义。

| 需要 | 选择 | 导入后的行为 |
|---|---|---|
| 用新数据重复分析 | **Template** · `.sftemplate` | 不带结果或执行状态。选中的 Data source 变成同型 External input，外部输入留空 |
| 保存局部结果 | **Snapshot** · `.sfsnapshot` | 保留最近成功结果和过期状态。默认将选区外有效输出各复制为一个独立数据源，同一端口分支共享一份 |
| 只拿下游和旧结果 | 保存时取消 **Include current external inputs**，或导入时取消 **Use input data saved in snapshots** | 不补选区外数据源，仍可查看下游旧值。选区内显式选择的数据源保留 |

外部上游无有效结果时，端口显示 **Missing input**。重新连线即可使用。原本由外部连线驱动的可配置参数还可以选择 **Use local** 或提交新值。快照不保留选区外的函数和参数。模板仍含已配置的参数，分享前请检查参数中的敏感信息。项目和流程文件均不嵌入或自动加载 Python 脚本。v4 新增可配置端口待接入标记，旧客户端无法读取新版文件。

**快速验证**　用 Import flow 打开[局部快照](../examples/Offset-Scale.sfsnapshot)，Data source → Offset → Scale 显示 2 → 5 → 20。Run all 跳过三个节点。另建空板导入[同一选区的模板](../examples/Offset-Scale.sftemplate)，给 Offset 的 value 接上 Integer Input 再显式运行。另一个[桌面另存的模板](../examples/Selection.sftemplate)包含 External input，给它的 value 接上 Integer Input 即可。Python API 为 `ProjectManager.export_flow(nodes, kind, include_inputs=...)` 和 `import_flow(data, kind, x, y, include_inputs=...)`。示例见 [flow_files.py](../examples/flow_files.py)，生成器拒绝覆盖已有文件。

**更新单个实例**　用 **Load Python script** 加载相同 ID、不同版本的可信脚本。新放置的节点使用刚加载的版本，已放置的节点继续使用原版。选中要更新的实例，在详情中检查版本和副作用，点 **Update instance…** 并确认。兼容时保留连线、本地参数与旧值，等待显式运行。接口不兼容时请另放新节点并手动连线。详见 [Python 节点](python-nodes.md)。

## 11. 复合节点（Session 11）

打开 [Compound-demo.sfproject](../examples/Compound-demo.sfproject) 即可试用。第一板把 Offset 和 Scale 折叠为一张卡，两路输出为 5 和 20。把 `n2.amount` 从 3 改成 5 并点 Apply，旧值仍可见。点 Run all 后两路输出变成 7 和 28，外部 Add 得到 9。第二板可逐层展开，参数和结果与第一板独立。

1. 框选或 Shift 多选至少两个节点，点击画板上的 **◇ Group**，也可以右键选择 **Create compound…**。命名确认后默认折叠。键盘支持 Ctrl+G 和 Ctrl+Shift+G，若被系统浮层截获请用按钮。
2. 点 **Edit ports** 修改名称、选择快捷参数和输出。端口名用内部节点 ID 加端口名区分同名参数。必需输入和已有跨边界连线始终显示。连接驱动时停用本地编辑，断开后可继续用原本的 Constant。Fixed 不可编辑。
3. 点 **Expand** 原位展开，可拖动、改参数、连线和查看内部结果。要加入新成员，先在画板放置并选中外部节点，点边框上的 **+ Selection**。点 **Fold** 折叠。组合已有复合节点与其他节点即可嵌套。部分交叠、递归或会造成边界回路的选择将被拒绝。
4. **Ungroup** 只拆开当前层，保留节点、连线、布局和已有结果。若删除会使一层只剩单个成员或两层完全相同，请先解组再编辑。运行锁定期间仍可查看结果，编辑要等本次执行结束。
5. 桌面选中复合卡片后点 **Save to library**，选择目标目录，保存为 .sfnode。可在右侧搜索、单击或拖入，每次放置都是独立实例。旧版 **My compounds** 模板仍可使用。模板不含结果，选区内数据源会变为需要接线的 External input。要携带当前值可用 **Copy snapshot** 或 **Save selection → Snapshot**。

复合节点共用原画板的串行执行计划。Run node 运行内部末端节点并补算必要的上游，Run all 复用有效结果。内部已成功的步骤各自保留，整组输出在全部就绪后一起更新。失败或停止时外部仍可查看上次完整结果。内含副作用的实际调用仍单次授权。

在没有控制结构的项目、快照和模板中，含复合节点写 v5，其余写 v4。见 [测试记录](session11-test-output.txt)与 [D24](DECISIONS.md)。

## 12. 循环与条件边框（Session 12）

通过 **Open** 打开 [Control-frames.sfproject](../examples/Control-frames.sfproject)。示例已经保存了结果，直接点 **Run all** 会跳过三个结构。选择 **Inspect result** 查看各成员。

| 结构 | 边框输入 | 示例结果 |
|---|---|---|
| For Range | `count` 为非负整数，可以接线，也可以直接编辑。Index 从 0 开始 | 次数 3，每次用 Offset 加 3，得到 `[3, 4, 5]` |
| For Each | `group` 接收有序 Group，Item 逐项取值，Index 为零基位置 | 对上一步的每项再加 3，得到 `[6, 7, 8]` |
| If / Else | `condition` 接收布尔值，也可在卡片上选择 true 或 false | 初始 false 返回 0，改为 true 并 Apply 后保留旧值，显式运行得到 2 |

从右侧 **Control flow** 单击或拖入结构。用 **Edit body** 编辑框内普通节点，或把右侧的普通函数拖到目标分支内。每个分支按显示顺序执行，输入可绑定 Item、Index、同分支较早节点的兼容输出，或选择 **Frame port** 暴露外部输入和本地参数。端口前缀如 `s1_` 对应内部步骤。需要在 If / Else 中使用不同算法时，分别配置两侧并保持输出数目和类型顺序一致。

- 按勾选顺序映射到 `result`、`result_2` 等输出。每个循环输出独立收集为有序同类型 Group。空 Group 或次数为 0 时不调用内部函数，仍返回各自类型的空 Group。次数为负会报错。
- **Step** 按实际函数调用推进，运行期间可暂停、继续或请求停止。每次实际副作用调用单独授权。失败、拒绝或停止均保留上次整组结果。已发生的外部操作无法自动撤销。
- If / Else 只运行被选中的分支及必要上游。单独为另一支供值的节点会跳过。被其他活动路径依赖或被明确选为执行目标时仍运行。
- 要更改已连线的端口，先断开相应连线。若新接口无法兼容已有结果，请放置新结构。结构位于复合节点内部时需先解组再编辑内部定义。每个分支最多 128 个普通步骤和 128 个输出。控制结构间嵌套和跨次累积暂缓。按用户决定，不加入 While。
- 含控制结构的项目、模板与快照使用 v6。使用新版打开，外部 Python 脚本仍需显式加载。大数组使用临时磁盘映射，大批量运行仍需考虑算法工作区、集合和磁盘空间。桌面标题的星号表示可能有修改，即使本次运行全部跳过也可能出现。

[Session 12 测试记录](session12-test-output.txt) · [设计决策 D25](DECISIONS.md)

## 13. 模块边界

| 逻辑模块 | 本轮位置/状态 | 职责与约束 |
|---|---|---|
| Function Library | `scientificflow/function_library.py` | 装饰器注册、类型端口、三类参数、定义/实例、Constant 持值 |
| Parameter Subgraph / Compound | `scientificflow/subgraph.py`、`scientificflow/compound.py` | 实际 Constant、raw 成员、内部边与边界映射，统一局部结构 |
| Standard Nodes / Wave | `scientificflow/standard_nodes.py`、`scientificflow/wave.py` | 稳定 Group 工厂、常量与数学、最小通用 Wave |
| Graph Runtime | `scientificflow/graph_runtime.py`、`scientificflow/structure.py` | 控制结构、单图 DAG、连线校验、稳定计划、显式调用、状态及原子提交 |
| Object System | `scientificflow/object_system.py`、`scientificflow/result_objects.py` | 类型、校验、隔离副本、稳定指纹、只读预览、标准 data-only 编解码 |
| Project Manager | `scientificflow/project_manager.py` | 独立画板、手动保存/恢复、完整复制暂存、验证文件与原子替换；不执行分析函数 |
| Graph Editor | `frontend/`、`scientificflow/graph_editor.py`、`scientificflow/web.py` | React Flow 画板、单板布局、函数元数据、受控 FastAPI 命令、状态摘要、后台运行；Python 后端是权威计算模型，UI 不执行分析 |

CLI 入口 `scientificflow/__main__.py` 调用 `demo.run_demo()`，
由 demo 显式创建注册函数的实例和连线，交给 Graph Runtime 按需执行。
Web 入口 `scientificflow.web` 通过 `ProjectManager` 管理多个独立的 `BoardEditor`/Graph。
依赖方向 Runtime → Function Library → Object System，均不依赖 UI 或项目文件。

- 正式包：`scientificflow/`
- 正式测试：`tests/`
- 技术验证（独立保留）：`experiments/session01/`
- 会话接续：[AGENTS.md](../AGENTS.md)、[PROJECT_STATUS.md](../PROJECT_STATUS.md)、[SESSION_LOG.md](../SESSION_LOG.md)、[HANDOFF.md](../HANDOFF.md)
- 详细决策与证据：[docs/DECISIONS.md](DECISIONS.md)、[docs/PROGRESS.md](PROGRESS.md)

用户的实验项目和数据应保存在独立用户选择的文件夹，不放入软件代码目录。
不引入溯源、历史库、全局对象数据库、云同步、额外服务或其他超出 v0.2 的系统。
