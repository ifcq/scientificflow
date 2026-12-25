# ScientificFlow 技术选型决策 · Session 01

日期：2026-12-10（Asia/Shanghai）  
需求：`ScientificFlow_开发需求与Codex实施规范_v0.2.md`，完整阅读 §1–16（489 行）。  
基线 SHA-256：`287c156b99b0eaed380d39c9f5bcfcb3cf0d33b1de620d401925d5ccc41842f5`。

## 1. 决策摘要

| 决策 | 结论 | 证据状态 |
|---|---|---|
| D01 执行引擎 | **采用单一轻量 Python DAG，标准库 graphlib.TopologicalSorter + 少量项目自己的显式调度/状态逻辑**；不采用 marimo 或 FuncNodes 作为核心 | 原型已实测，16 项通过 |
| D02 参数与复合 | **显式命名端口 + 一个子图模型**。原函数节点、边界、Constant 和 Compound；For Each 等结构在局部 DAG 上编排 | 原型已实测，非冻结接口 |
| D03 画板 | React + TypeScript + React Flow（@xyflow/react），原创 Linear 风格；Python 为权威图与状态模型 | 官方文档能力评估，未构建 UI |
| D04 通信/Windows | 首选单 Python 进程的本地 FastAPI（HTTP 命令/查询，必要时 WebSocket 事件）+ 静态前端，开发时浏览器、发布时 pywebview/Edge WebView2；Tauri 备选 | 文档评估，未生成安装包 |
| D05 对象格式 | 优先 JSON 元数据 + NPY/NPZ 数据；独立对象不带节点运行记录。HDF5 仅有实证需求时再评估 | Wave NPZ 跨进程实测；正式 schema 待 §6 对象阶段 |
| D06 执行停止 | 串行后台执行，协作式停止 + 提交门禁；线程无法可靠强杀任意外部调用，必要时再引入进程 | 线程及循环停止原型实测 |

**结论：Session 01 核心技术门槛可通过，不存在已发现的不可实现需求冲突。** 不需要改变产品需求。D01/D02 为核心架构依据；后续若更换需真实证据及决策记录。UI/桌面/格式依赖是首选方向而非已验证成品，准确版本在 Session 02–04 的兼容性及锁定工作中确定，不提前开始该 Session。

## 2. 执行框架比较

评价标准按 v0.2 §2.1、§4.3、§5 和 §7：手动按需执行/零隐式运行、结果与计算状态分离、独立对象恢复、参数单一来源、复合/循环、维护和测试成本及发布许可。

| 维度 | marimo | FuncNodes | 轻量 Python DAG（选中） |
|---|---|---|---|
| 基本抽象 | 基于 cell 的变量定义/引用推导 DAG | 函数装饰器、NodeSpace、命名 IO、图形编辑 | 注册定义、实例、命名连线，依赖完全显式 |
| 编辑 vs 运行 | 默认响应式下游更新，支持 lazy/stale；公开 Cell.run 可按引用传值 | 文档默认符合输入后动态触发，输出传播触发下游 | 编辑只修改待执行配置；仅调用 Run 进入计划 |
| 目标与必要祖先 | Cell.run 可计算依赖或传入引用，但需要适配独立节点实例、已保存结果、手动计划和签名 | 图模型贴近需求，但要核实/约束自动触发、按目标选择和状态恢复 | 祖先闭包 + 稳定拓扑 + 跳过新鲜上游，目标显式运行 |
| 旧结果/数据恢复 | 支持代码存储、定义覆盖和嵌入；未查证公开 API 可直接恢复本需求的节点本地旧成功结果/语义签名且保证零调用 | NodeSpace 图序列化及 IO 保存有文档支持；零调用恢复和独立数据-only 契约未实测 | Result 与数据分离；NPZ 文件可在无产生函数的进程直接作为 Source |
| 三类参数、子图 | 需要把动态端口映射到 cell/变量，避免同名定义和自动执行；App.embed 有嵌套但不是本需求的图接口 | 原生 IO 和模块框架有价值；未核实由同一 Constant/Compound 边界实现全部需求 | Required 边界、Configurable 内部 Constant、Fixed 定义；共用 Subgraph，结构化循环复用 |
| 工程负担 | 已成熟的 notebook UI/runtime，但项目不需要第二套 notebook；若自行管理所有状态再套 cell 是重复成本 | Worker/Workermanager 等功能成熟方向，但常规全栈有额外运行服务，core 仍需适配 | 标准库无另一个执行引擎，代码规则集中、测试调用计数直观；重任是自行保证正确状态语义 |
| 许可证 | Apache-2.0 | funcnodes-core 2.4.0 为 AGPLv3+；发布/复用需单独审查 | CPython PSF 许可证，自己的调度代码可独立决定发布许可 |
| 验证方式 | 官方公开文档和包元数据，安装未成功 | 官方公开文档和包元数据，安装未成功 | Windows 本地真实 Python/NumPy 测试 |

### D01 的理由

- marimo 的 [reactivity](https://docs.marimo.io/guides/reactivity/) 解释自动/延迟求值及变量静态分析；[Cell.run](https://docs.marimo.io/api/cell/) 支持显式传入引用，不应误称其只能自动运行；[App.run / embed](https://docs.marimo.io/api/app/) 可覆盖定义/嵌套。它们不能直接证明具备 v0.2 的节点状态恢复、相同输出不同语义、图实例接口等契约。如果继续使用 marimo，仍需我们自行管理显式连接、状态、局部签名和持久化，并把数据传给 cell；得不偿失。**不判断 marimo 本身做不到，只是不采用为执行引擎。**
- FuncNodes 的 [Introduction](https://linkdlab.github.io/FuncNodes/getting-started/introduction/) 展示装饰器及输入事件触发级联；[Core Components](https://linkdlab.github.io/FuncNodes/dev/architecture/core-components/) 展示 NodeSpace 与可选 IO 序列化（dev 文档，不保证稳定版签名）；[Workers](https://linkdlab.github.io/FuncNodes/dev/components/worker/) 说明 Worker 管理、数据存储、通信等。1.5.1 [IO 文档](https://linkdlab.github.io/FuncNodes/v1.5.1/components/inputs-outputs/) 还提示该版不自动检查全图环，不把这个说明外推成所有新版事实。其自然数据流/函数库值得参考，但把默认响应式触发改为手动又要自建状态语义，存在维护、许可不确定性。**不引入其运行时，不复制源码。**
- [graphlib](https://docs.python.org/3/library/graphlib.html) 只负责图拓扑和环检测，不假称它自带调度、缓存、类型或复合。其输入是各节点的前驱集合，`static_order()` 可得到串行拓扑顺序。我们在显式边、命名实参及祖先闭包基础上定义行为，无需适配这些外部运行时的自动执行。实际测试证明方向可行。

### 安装尝试（如实记录）

当前 Python 无 marimo 或 funcnodes；在系统临时目录先尝试默认 PyPI 镜像（清华）下载二者其中 marimo 返回无候选；再分别运行以下命令（官方 PyPI，只下载、不修改现有 Python 环境）：

```powershell
python -m pip download --index-url https://pypi.org/simple --no-deps --retries 0 --timeout 6 --dest <temp> marimo
python -m pip download --index-url https://pypi.org/simple --no-deps --retries 0 --timeout 6 --dest <temp> funcnodes-core
```

两次各自退出码 1，均显示 `Could not find a version that satisfies the requirement ... (from versions: none)` / `No matching distribution found`。这只是本环境包获取失败，**不证明包不存在、API 不支持或 Python 3.14 不兼容**。未实际运行两套候选，表格中的相应结论仅出自公开文档；选中的 DAG 已独立实跑，足以判断核心可行性，未把别人 API 的未执行示例当测试。若将来重新比较，应在可获取依赖的隔离环境复测：计数 A→B→C/B→D、编辑零调用、目标只执行必要依赖、同语义重复运行、旧结果/零调用恢复、停止，并比较实际适配代码量。

## 3. 选定引擎的最小验证模型

代码：`experiments/session01/probe.py`。只用于技术实验证明，不冻结生产接口。

- `registry()` 以 `inspect.signature` 获取类型/默认值，显式 decorator 注册，每个注册函数仍可普通 Python 调用；最小严格类型匹配、稳定命名端口；缺少注解/默认值/不匹配端口/环拒绝执行。只支持测试所需类型和单输出，不能代替 Session 03 的签名/类型协议。
- 图以节点 ID 为键，节点 links 为参数名→来源节点 ID（原型每节点单一输出）。同层 DAG 先校验，然后取目标祖先闭包；按拓扑迭代，跳过有效祖先，始终显式运行目标，不触及无关分支。使用固定建图顺序/边顺序获得可复现顺序；生产需明确独立分支按创建序号的排序策略和多目标去重。
- 节点最近一次成功记录 `last = (value, signature, token)`，待执行配置和 `error` 独立。signature 含函数定义版本、有效配置/边、上游最近成功计算语义 token；token 为当前 signature 与结果内容的 SHA-256，数组内容比较含 dtype、shape 和字节，Wave 亦包含时间、采样率、单位。只保存当前记录，不建历史、溯源图或对象反查索引。上游待执行时下游即显示过期；同语义、同内容运行 token 不变；改变实际参数/上游语义/定义版本即使数值相同也会改变 token。折叠、布局不进入计算键。
- 对象脱离节点后只剩数据。以 NumPy `np.savez` 演示 Wave 的 signal、time、rate、unit 与类型/格式版本，`np.load(allow_pickle=False)` 恢复。新 Python 进程既无产生函数注册，也无需其源码，直接作为有效 Source 参与新计算。对象数据与节点本地状态不混写。标准结果 schema、JSON/NPY 组织、原子项目保存/打开和局部快照另按 v0.2 §6/8 实现。
- 仅验证常见输入数组原地写被只读标志阻止，且导入/持有值独立拷贝；不保证恶意 Python 不逃逸。生产需对自定义对象/容器的不可变性、输入修改检测与大数组内存成本做取舍。

### D02：共享子图，不造两套参数系统

参数例：`multiply(x: int, factor: int=3, bias: int=0) -> int`。

| 参数 | 注册类型 | 原始函数 | 默认折叠外观 | 编辑权威 |
|---|---|---|---|---|
| x | Required | 命名输入 x | 外部 x 端口 | 外部输入边界 |
| factor | Configurable | 命名输入 factor | 快捷配置数值控件 | 内部 Constant `const:factor` |
| bias | Fixed | 注册值注入调用 | 无外部端口/编辑 | 函数定义版本 |

实现只用 `Subgraph(graph, inputs, outlet, controls)`：普通函数自动包裹为内层 raw 函数、Required 边界、Configurable 常量和真实连线；用户组合多函数也创建同一类型，支持嵌套。controls 保存常量 ID/消费者 ID/端口映射，不保存第二份可编辑值。展开直接编辑内部 Constant，折叠控件通过相同 ID 编辑它；外部暴露参数替换内部连接，控件失效；断开可恢复保留的本地常量。不同包装实例各建图；折叠标志只改变视图。无 Configurable 的函数可直接放置（Add 便是例证）。

For Each 只做有序迭代和收集，同一个 Subgraph 定义按边界值执行局部 DAG，不回连外层；失败/Stop 不发布部分 Group，零次得到空集合。原型验证整数及 Wave 集合；空集合类型由原型已声明的 body 输入输出类型上下文推断，正式 Group 必须保存元素类型。While/For Range/If 将复用此接口与显式状态边界；完整分支、多输出、递归检查、组合/解组无损映射、模板版本/实例更新、外部连接重映射都未在 Session 01 完成。

### D06：停止的真实边界

测试线程在函数内部阻塞（Event），主线程发 Stop；此时线程确实还活着。函数返回后提交门禁拒绝迟到结果，当前节点和未执行下游仍保持上一轮结果，已经提交的前驱不回滚。另测循环第 2 项发 Stop，第 3 项不运行、整个旧 Group 保留。

生产建议：一个串行后台 worker，任务和 UI 命令分离，运行快照锁定结构/定义/实参与输入引用，允许编辑待执行参数、拒绝结构改变；取消使用同步提交门禁/执行令牌，UI 明确显示“停止请求，等待当前调用结束”。本实验没有实现完整快照与 Pause，也未证明线程能中断 NumPy/GIL 长任务。若实测 UI 卡顿或需要硬隔离，再采用进程 worker（停止进程前处理资源、副作用及数据复制），不是双重引擎。

## 4. 前端与 Windows 实现评估（文档级）

### D03：React Flow + 自有设计

采用 React/TypeScript，React Flow 作为 Canvas 视图层，不把其 nodes/edges 当计算引擎。

| v0.2 需求 | React Flow 可提供的入口 | ScientificFlow 负责 |
|---|---|---|
| 缩放、平移、选择、拖拽 | 基础交互与 viewport | 项目/标签/快捷键、框选、跨画板复制 |
| 自定义节点、多个命名端口 | Custom Nodes、Handle(id, type) 等 | 依据后端定义生成显示；后端最终校验类型、端口唯一/循环 |
| 参数、结果、状态 | 节点 React 组件、交互表单等 | 真实 Constant 映射、只读预览摘要、显式 Run/Stop；不在 UI 重算结果 |
| 保存、恢复画布 | nodes/edges/viewport 或实例序列化 | Python 项目索引、类型结果文件、状态恢复；React Flow JSON 仅布局投影 |
| 复合原位展开/循环边框 | parentId、extent: parent、group、动态 Handle、z-index | 统一子图边界映射；可折叠父节点与内部视图、跨边界防绕过、嵌套/重排验收 |

官方证据：[Custom Nodes](https://reactflow.dev/learn/customization/custom-nodes)、[Handle](https://reactflow.dev/api-reference/components/handle)、[动态 handle](https://reactflow.dev/api-reference/hooks/use-update-node-internals)、[Sub Flows](https://reactflow.dev/learn/layouting/sub-flows)、[Save & Restore](https://reactflow.dev/examples/interaction/save-and-restore)。视觉 group/parent 并不等于局部执行作用域，边界约束必须在 Python 验证。复杂子图折叠、端口测量、z-index、性能为后续实测风险。

Linear 风格使用原创设计 token（背景/文字/边框/状态颜色、字体层级、间距、圆角）；顶栏含项目与运行工具/标签，中央画板，右栏固定类别及搜索，详情用可关闭浮层。结果展开/紧凑呈现共享同一模型，颜色加文字/图标，不复制 Linear 的业务布局及品牌。此轮不做 UI mockup 或前端代码；Session 05 采用真实 Python 端到端执行验收。

### D04：本地 Web 开发与 Windows 发布（历史方案，当前入口见 D21）

| 方式 | 评价 | 结论 |
|---|---|---|
| 浏览器 + localhost 后端 | 开发调试简单，直接用现有浏览器；不符合最终独立桌面窗口 | 开发方式，不是最终发布 |
| pywebview + Edge WebView2 | Python 所在进程启动桌面窗，前端静态资源可复用；Windows 需要 WebView2 和 .NET/Python 互操作及冻结依赖 | 首选发布外壳，显式使用 edgechromium；禁止降级到老旧 MSHTML 后假称前端支持 |
| Tauri 2 + Python sidecar | WebView2 复用系统引擎，支持外部二进制；增加 Rust/C++ 构建、进程桥及 Python sidecar 打包 | 如果 pywebview 阻塞，再比较，暂不引入 |
| Electron + Python 子进程 | 成熟跨平台壳及打包，内含浏览器/Node，双运行时增加包体、更新、生命周期维护 | 不首选，无须为桌面壳加入常驻 Node |
| 原生 Qt/PySide 画板 | Python 桌面结合方便，但要重新实现大量图编辑/边界与 UI 交互，难以复用 React Flow | 不首选；只有证实 Web 外壳无法满足关键需求才重新评估 |

参考：[pywebview Web Engine](https://pywebview.flowrl.com/guide/web_engine)、[应用架构](https://pywebview.flowrl.com/3.7/guide/architecture.html)、[Tauri sidecar](https://v2.tauri.app/develop/sidecar/)、[Tauri WebView 版本](https://v2.tauri.app/reference/webview-versions/)、[Tauri 构建前置](https://v2.tauri.app/start/prerequisites/)、[Electron distribution](https://www.electronjs.org/docs/latest/tutorial/distribution-overview)。

首选 **单个本地 Python 后端**，五个逻辑模块而非五服务。FastAPI HTTP 负责命令/图模型/预览；最初可命令返回+短轮询，运行事件需要时接 WebSocket（[官方 API](https://fastapi.tiangolo.com/reference/websockets/)），无需消息队列或数据库。桌面壳载入同源本地静态前端。只绑定 127.0.0.1，校验会话/请求来源（含 WebSocket），不开放任意路径/代码执行 API，不从外部 URL 加载可调用本地权限的页面。大数组仅传句柄/限量预览或局部数据。可改为 pywebview JS 桥以减少 HTTP 依赖，但要对可调试性和事件/二进制协议作真实对比；不同时维护两套 RPC。

发布目标：Windows x64 统一 Python 环境+前端构建资源+常用科学库，离线运行内置功能，单独用户可写目录加载用户函数。PyInstaller/等效目录式打包作为候选，兼顾扩展依赖；不要过早做一文件冻结阻断用户扩展。Windows 实际安装、WebView2 可用性、Python.NET、DLL/动态导入、自定义函数/依赖安装、脱网启动均未验证，需在 Session 15 实际干净环境验收。已安装的是 Windows 11 开发环境，不等于干净目标机。

## 5. 依赖版本与许可证

本轮没有新增第三方依赖文件，也没有锁定正式栈。下表“本机”是实际观察版本；“公开”是检索到的包版本/许可证（2026-12-10），供后续选择，不保证彼此兼容。核心实验只需要 Python 标准库 + NumPy。

| 组件 | 版本及证据 | 许可证/来源 | 用途 |
|---|---|---|---|
| CPython / graphlib / unittest | 本机 3.14.7 x64；实测 | [Python 许可证](https://docs.python.org/3.14/license.html)（PSF 等） | 核心、测试、调度 |
| NumPy | 本机 2.5.3；实测 | [BSD-3-Clause](https://github.com/numpy/numpy/blob/main/LICENSE.txt)，发行包含第三方许可 | 数组、NPZ、合成数据 |
| SciPy | 本机 1.18.1；仅查询版本未调用算法 | [BSD-3-Clause](https://github.com/scipy/scipy/blob/main/LICENSE.txt)，发行包含第三方许可 | 未来成熟算法 |
| marimo | 公开 0.26.1；未安装 | [Apache-2.0](https://pypi.org/project/marimo/) | 放弃作为运行时 |
| funcnodes-core | 公开 2.4.0；未安装 | [AGPLv3+](https://pypi.org/project/funcnodes-core/2.4.0/) | 放弃作为运行时，许可需单独评估 |
| React | 公开 19.3.1 | [MIT](https://www.npmjs.com/package/react) | UI 首选 |
| TypeScript | 公开 7.0.2 | [Apache-2.0](https://www.npmjs.com/package/typescript) | 类型化前端 |
| React Flow | 公开 @xyflow/react 13.0.3 | [MIT](https://www.npmjs.com/package/@xyflow/react) | 节点画板 |
| Vite | 公开 8.4.2，Node 本机 24.18.0、npm 11.16.0 | [MIT](https://www.npmjs.com/package/vite) | 前端开发/打包候选 |
| FastAPI | 公开 0.166.0 | [MIT](https://pypi.org/project/fastapi/) | 本地 API（依赖传递许可待核） |
| pywebview | 公开 6.2.1 | [BSD-3-Clause](https://pypi.org/project/pywebview/) | Windows 首选壳 |
| Plotly.js | 公开 4.3.1 | [MIT](https://www.npmjs.com/package/plotly.js) | P1 绘图候选，仅本地资源 |
| PyInstaller | 公开 6.22.3 | [GPL-2.0 带构建分发例外，部分 Apache-2.0](https://www.pyinstaller.org/en/stable/license.html) | 发布候选 |
| Tauri/Electron | Tauri 2 文档/Electron 备选（未选具体版） | [Tauri MIT/Apache-2.0](https://github.com/tauri-apps/tauri/blob/dev/README.md)、[Electron MIT](https://github.com/electron/electron/blob/main/LICENSE) | 外壳备选 |

依赖锁定应优先验证 CPython 3.14 与上述 Windows 互操作/科学库/所选打包工具的轮子；若不兼容，选择受支持的 3.12/3.13 稳定版本而不改产品语义。前端版本匹配、传递依赖、WebView2 分发条款、科学库 vendored 许可及完整第三方 notices，在正式冻结和发布前核查；项目本身许可证/公开发布政策由用户后续决定。

## 6. 实际测试结果及验收映射

环境：Windows 11 10.0.26300，CPython 3.14.7 x64，NumPy 2.5.3。命令（项目根目录）：

```powershell
python -B -m unittest discover -s experiments/session01 -v
```

**16 tests, OK，退出码 0，末次实测 1.001 s。** 原始输出：`docs/session01-test-output.txt`。用合成数据、真实函数调用计数/结果断言，未依赖实验私有数据。

| 测试 | 实际可复现结果 |
|---|---|
| registration_three_categories | 注册 Add/Multiply，通过 Required/Configurable/Fixed；无注解、缺 Fixed 值、重复注册被拒绝 |
| manual_target_and_branch_retention | 初始 A/B/C/D=5/15/30/60；改 left 2→4，调用 0、四节点过期旧值不变；Run A 只运行 left/A；Run C 只运行 B/C，最终 7/21/42/60，D 保留过期 60 |
| target_prepares_stale_ancestors | 不先运行 A，直接 Run C 执行 left/A/B/C；C=78，D=60 保留旧值 |
| equal_result_different_semantics_and_version | 相同调用 token 保持，下游有效；2+3→1+4 同结果 5 仍过期；定义版本变更同样失效 |
| same_output_changed_config_constant | x=0、factor 3→9，Multiply 输出仍为 0，但 token 改变、下游过期，编辑零调用 |
| validation_cycle_missing_input_wrong_type | 错类型、环和缺失 Required 被拒绝，分析调用=0 |
| named_ports_and_deterministic_topology | 反序连入 ones=3、tens=2，按端口实际得到 23 而非 32；稳定顺序 first/second/digits |
| automatic_wrap_and_authored_compound_share_subgraph | 自动包装与嵌套自建 Compound 为同类型；折叠/展开无计算，编辑同一 Constant、另一实例仍独立；旧结果 7，显式重算 12 |
| connection_driven_parameter_and_restore | 外部 factor=7 后本地控件拒绝修改，结果 14；恢复原常量得到 6；再次暴露可算 14 |
| failed_output_preserves_previous_and_none_is_result | 函数异常/返回错误类型均保留上次结果；None 与未运行明确区分 |
| stop_while_noninterruptible_callback_runs | Stop 请求时回调线程仍活着；返回值未提交，下游未运行，已提交前驱保留 |
| foreach_reuses_subgraph_order_and_atomic_group | (3,1,2) → (6,2,4)，中途失败停在第二项且旧 Group 保留，空输入得到 () |
| wave_data_only_restore_then_compute_in_new_process | Wave NPZ 仅数据字段及类型/格式；新 Python 进程只注册新的 mean，导入源立即有效，mean=3.0，原产生函数未注册亦未调用 |
| scientific_group_through_same_subgraph | 合成 Wave 集合顺序保持，均值 (6.0,2.0)；混合元素类型拒绝且保留旧 Group |
| stop_inside_loop_does_not_publish_partial_collection | 第二项 Stop 后第三项未执行，旧整个 Group 保留 |
| read_only_array_branch_and_content_signature | 常见原地写被拒绝，另一个分支读到原值；dtype、shape 不同签名不同 |

## 7. 后续风险与边界

| 风险/待验证 | 处理及验收位置 |
|---|---|
| 版本定义、类型系统、命名多输出 | §4.2 注册协议冻结；明确 tuple 不猜拆、支持 Group、输出完整检查；Session 03 |
| 失效复杂图、上游回退、相同语义、指纹成本 | 初期明确内容比较，之后增加只在提交时计算/复用内容摘要、按局部传播；不要引入历史记录。Session 04 多目标/菱形/稳定顺序/语义测试 |
| 大数据与逻辑不可变 | 当前 copy/read-only 只是小数据证明；大数组拷贝、NaN/endianness、自定义类型语义、资源释放、路径和数据文件验证；Session 06–07 |
| 在执行中修改参数、定义与结构；取消 race | 当前 Stop 证明提交门禁，不是完整计划快照；Session 09 快照/Step/Run All/Pause、并发和副作用测试 |
| 子图展开/解组无损、复合递归、模板升级 | 当前单输出、直连边界与实例；生产多出口、稳定路径、拒绝递归、重映射并保留状态；Session 08、10–11 |
| 循环集合类型和异常、嵌套控制 | 当前小范围 For Each，未实现 For Range/While/If、类型泛化及迭代状态；Session 12–13 |
| 本地通信、前端规模/错误状态 | React Flow 未本机运行，须真实 UI 验收多端口、折叠、层级节点、布局与大图性能；localhost 权限/安全验证；Session 05 起 |
| Windows 干净机/统一 Python/离线 | 安装包和自定义函数依赖/动态加载未验证；Session 15 |
| 专业科研与 MATLAB | 不在本轮研究算法正确性/许可/真正 FIG；Session 16–20 |

以上是可实现性结论和后续验证事项，而非宣称正式 P0/P1 已交付。不存在要求必须背离 v0.2 才可行的证据。唯一第三方候选实验限制为无法取得包；选择已跑通而更简单的 DAG，不为解决此环境问题增加基础设施。

---

# Session 02 增量决策 · 2026-12-10

延续 D01–D06，不更换核心、前端或桌面选型，不改 v0.2。Session 02 仅仓库、版本/依赖与测试入口、模块边界和最小 Python 调用。

## D07：开发版本及按使用范围锁定依赖

| 范围 | 采用/状态 | 理由 |
|---|---|---|
| Python | 开发版本 CPython **3.14.7 x64**（`.python-version`），当前支持范围 `>=3.14,<3.15`（`pyproject.toml`） | 本机同版本实测；保持已验证基线。不宣称其他 Python 系列已兼容；若 Windows 互操作/科学库阻塞，记录证据再调整 |
| 生产包运行时 | `dependencies = []` | 当前函数调用只依赖标准库；graphlib、unittest 均为标准库。没有未列出的运行时包依赖 |
| Python 构建 | setuptools==84.0.0（`pyproject.toml` 的 build-system） | 已安装版本成功离线 PEP 517 构建 wheel；该版本 backend 的额外构建依赖查询返回 []。实际构建机另有 wheel 0.48.0，但未额外声明为项目依赖 |
| 隔离实验 | NumPy==2.5.3（`requirements-experiments.lock`） | 已实测通过 Session 01 16 项测试；与生产 core 分离，保持历史验收可复现 |
| 测试 | unittest，两个明确 discover 入口 | 项目只用标准库启动/测试；实验明确要求 NumPy，不悄悄跳过 |
| 前端/通信/桌面 | D03/D04 不变；Node v24.18.0、npm 11.16.0 本机可运行。React 19.3.1、React Flow 13.0.3、TypeScript 7.0.2、Vite 8.4.2 为 Session 01 已查候选，尚未进行实际兼容性解析 | Session 02 没有前端代码；不创建未验证的 package-lock.json，也不要求安装未使用的 FastAPI、pywebview、SciPy、Plotly 等。核心接口冻结前（Session 02–04）需解决真实版本兼容和前端锁，UI 集成时验证 |

依赖锁定以当前真正运行的代码为边界：核心无第三方运行时，因此没有需要解析的运行时传递依赖；构建版本与 NumPy 实验版本已明确固定。后续新增依赖时填写精确兼容版本、传递锁文件（视工具而定）、用途和许可证，并实际验证，避免安装尚未使用的组件。setuptools 采用 MIT 许可，NumPy/Python 许可见 §5；正式分发前仍需审查所有打包依赖及 notices，项目本身许可尚未决定。

**网络限制的实际证据：**本轮通过 PyPI 官方 index 尝试下载 `numpy==2.5.3`、`setuptools==84.0.0`、`wheel==0.48.0` 的 wheel，各返回 `No matching distribution found`（退出 1）。npm 的配置镜像与官方 registry 均返回 `ENOTFOUND`（退出 1），因此无法生成或验证真实前端依赖树；uv 离线探测还出现缓存写入 OS error 5（退出 2）。没有尝试绕过环境权限、替换包源配置或修改全局 Python。包下载失败不代表版本不存在或不兼容。

**替代验收：**源码使用新建、无 NumPy 的隔离 venv 运行，不依赖安装任何第三方包；本机已有固定版本 setuptools 可离线构建本项目 wheel，再通过 pip --no-index --no-deps 安装到干净 venv，从非源码目录验证包入口及零运行时依赖。Session 01 实验以本机已安装的固定 NumPy 回归。网络安装构建依赖和 NumPy 的 README 可复现流程本环境无法完整测试，前端兼容/解析锁仍需在包源可用时完成，不能把文档级候选当锁文件。

## D08：最小正式包和五个逻辑模块边界

- Git 仓库本地初始化，main 分支；`pyproject.toml` 定义可构建包版本 0.0.1（开发基线，不是 P0 发布版本），`scientificflow/` 放正式 Python 代码，`tests/` 放正式回归。根目录 flat package 结构便于无网络直接 `python -m scientificflow`，同时可构建标准 wheel，当前不需要额外构建/测试框架。
- `function_library.py` 只有两个普通类型注解示例函数；`graph_runtime.py` 仅显式、一次性 Python 调用边界（invoke_once）。`demo.py` 组合它们，入口模块只在显式调用时运行。此处没有正式注册器、参数类型系统、节点实例、调度、状态持久化，不用 Session 01 的实验代码作生产运行时。
- Object System、Project Manager、Graph Editor 的职责及未来位置见 README；不建立空壳服务或无意义接口。后续仅在具体功能进入本轮范围时创建。正式项目与实验测试隔离；对象和图状态分离，前端只做视图，核心仍为 D01/D02 的单一 DAG。

实测：干净 venv 源码入口返回 `{"add": 5, "multiply": 20}`；5 项正式 smoke 测试全部通过（0.371 s），包括两次真实函数调用、命名参数、异常不吞没/不重复调用、导入零计算、CLI 子进程。离线 wheel 构建/安装成功，外部目录入口返回同一结果，发行包 Requires-Dist 为 None。Session 01 保留的 16 项实验回归全部通过（0.820 s）。真实输出见 `docs/session02-test-output.txt`。

此决策不冻结 Session 03 的装饰器和类型 API，也不将最小 demo 误称 DAG。正式运行时继续按 v0.2 §13 逐轮建设。

---

# Session 03 增量决策 · 2026-12-10

延续 D01–D08，需求不变。仅实现注册层、数据类型与单节点调用契约。

## D09：显式注册、稳定命名端口与定义/实例

采用标准库 `inspect.signature` + `typing.get_type_hints`，`FunctionLibrary.node` 是装饰器工厂；
装饰器完成校验后登记定义并返回原函数，不执行函数、不扫描模块自动暴露任意函数。
默认库提供 `node`；独立库可用于测试、自定义扩展。只接受同步非生成器 Python 函数，
普通命名参数、keyword-only 参数；位置专用、可变实参、缺失或不支持的注解均拒绝。

| 契约 | 实现选择 |
|---|---|
| 定义 | 固定 ID（默认模块 + qualified name，可显式覆盖）、版本、分类/展示名、原函数、完整参数与端口；重复注册拒绝 |
| 实例 | 放置时由调用方提供节点 ID，绑定原定义，独立持有 Constant 记录；节点唯一性留给画板 |
| 输入 | 方向内端口 ID 为参数名；Required 必须显式绑定；Configurable 默认由唯一 Constant 提供，允许显式提供原始端口值；Fixed 不暴露，注册值注入 |
| 三类默认 | 无默认 → Required，有默认 → Configurable；Fixed 显式声明。显式 Required 覆盖默认规则；Configurable/Fixed 值在注册时校验并隔离复制 |
| 单输出 | 默认 `result`；`outputs=("name",)` 只重命名，tuple/结构化数据不拆分 |
| 多输出 | 两个以上唯一名称 + 长度一致的固定 tuple 类型；运行时要求实际 tuple 和完整类型正确 |
| 执行边界 | `invoke_node(instance, inputs)` 按端口绑定并检查全部输入，调用一次，检查全部输出后才返回完整映射；不提交图状态，不重试 |

**D02 保持不变：** 此轮 Constant 是可独立持值、校验编辑的稳定局部 ID 记录，
不是另一份参数表或完整封装。Session 08 把它和原函数放入共享子图并建立真实连线及边界映射；
外部控件将绑定同一 Constant，连接驱动禁用本地编辑。当前 `bind` 的显式 Configurable 输入优先于本地值，
但未实现连线/控件状态。没有 Configurable 不创建 Constant。DAG、结果和失效标记不在此轮实现。

版本是注册者声明的定义版本，代码、参数定义或 Fixed 值语义变化时应更新版本；
库不允许静默覆盖已有 ID，实例持有已注册定义而非每次执行重新查库。
后续 Session 04 在此契约上建立稳定的本地计算签名，Session 10 处理恢复/显式升级，不开设历史版本服务。

## D10：最小类型和对象边界

采用显式 `TypeRegistry` + 不可变 `TypeSpec`，不依赖动态 Python 泛型推断或静默类型转换。
类型 ID 来自固定类型名/注册 ID 及递归类型参数；基础类型精确匹配，特别区分 bool、int、float；
仅允许 T 或 None 进入 T | None。Group/List/tuple 递归校验，固定 tuple 不隐式拆输出。
未声明的 Any、普通未注册 class、裸 list/tuple、可变长 tuple 和除 nullable 外的 union 不支持，
注册时明确报错。自定义具体类须显式注册唯一稳定类型 ID，可提供受信任的复制/校验函数。

- 基础值：int、float、bool、str、None、FileObject（只含非空字符串路径，不访问文件）、
  list[T]、固定 tuple、Group[T]、T | None。Group 当前仅数据载体，显式元素类型 ID、有序 tuple 成员，
  允许明确元素类型的空集合；完整 Group 节点和运算按 Session 08。
- 通过验证并隔离复制输入、输出、默认值和 Constant 值，避免普通修改污染原持有值；
  list 保持 Python list 类型并递归拷贝，可信自定义类默认 deepcopy，由注册者保证自定义协议语义。
  ndarray 使用独立只读副本（保留 dtype/shape），拒绝 object dtype。不是安全沙箱；
  大数组拷贝成本、进一步的只读对象检查、标准序列化与预览在 Session 06 验证。
- NumPy 是可选科学协议依赖：`scientific` extra 精确锁定 `numpy==2.5.3`，
  与已有实验 lock 同版本，BSD-3-Clause（发行含第三方许可，见 §5）。
  使用实际 `register_numpy()` 开启类型，纯核心不导入/安装 NumPy；
  无新增科学算法、前端或桌面依赖。本机已有 NumPy 实测，未验证在线安装。

实测结果：CPython 3.14.7 x64 纯 venv（无 NumPy）基础测试 20 项；
本机 NumPy 2.5.3 科学类型测试 1 项；保留 Session 01 实验 16 项，全部通过。
本地离线 wheel 构建验证包含 Object System 和可选 extra 元数据；安装干净 venv 后从非源码目录实跑成功。
详见 `docs/session03-test-output.txt`。前端依赖锁定仍受 D07 包源阻塞，暂未替换选型或伪造锁文件。

---

# Session 04 增量决策 · 2026-12-10

延续 D01–D10，不改变 v0.2 或核心选型。正式 Python DAG 已实现并运行；
本轮不进入 Session 05 的 Web 画板。

## D11：单画板执行模型、显式计划和状态

- `Graph` 持有本画板独立的 NodeInstance、连接和每节点最近成功记录。
  连线为 (source node ID, source port ID, target node ID, target port ID)，
  按目标端口索引，输入最多一条，输出允许分支。端口先校验 D10 类型兼容；
  新连接以候选边集合做环检查，失败不修改已有连接。删除/断线仅影响当前配置，
  不清除仍存在的节点的旧结果。
- 采用 D01 的标准库 `graphlib.TopologicalSorter`，ready 节点用创建顺序优先队列排序。
  不按随机 ID、节点名词典序、屏幕布局或连接时间绑定或安排实参。
  同一源接到多个端口或菱形依赖也只调度一次。
- `plan_node` 为目标祖先闭包 + 目标的稳定拓扑候选序列；`plan_all` 为当前画板。
  在执行前检查本次候选范围中所有缺失的 Required；无效计划抛出明确错误且分析调用为 0。
  Run Node 不触及不相关或下游节点，即使目标有效仍显式运行。Run All 最小行为是更新缺失/
  过期节点；每一步在前驱成功后重新比较签名，避免仅因上游曾经待执行就重算同语义的下游。
  `RunReport` 提供候选顺序、成功提交/跳过、失败或取消节点与错误，不保留计划历史库。
- Graph 内仍使用 D09 Constant 记录持有唯一 Configurable 值，连接驱动后拒绝本地修改；
  断开恢复之前保留的本地 Constant。真实子图边界、复合与折叠交互按 Session 08/11。
- `NodeState(has_result, dirty, running, error, cancelled, missing_inputs, upstream_dirty)`
  独立描述结果与状态。结果查询返回类型校验后的分离副本；缺结果用 None，
  实际空值用端口字典中 None。失败或取消标记待重试/下游可能过期，
  不删除旧结果；重试成功且同签名/同内容可以恢复下游有效而不重算。
- 最小 `replace_definition` 仅允许显式替换相同 ID、不同版本、计算接口完全一致的定义，
  保留实例 Constant 与旧结果，用于验证函数定义变化的失效规则；
  同一库仍拒绝重复注册，不自动升级，完整定义升级/映射和缺依赖恢复属于 Session 10。

## D12：稳定内容与有效计算语义、原子提交和停止边界

采用长度分帧 SHA-256，不使用 Python hash、随机 ID、时间戳、repr 或 pickle。
每节点只存最新成功的输出映射、调用签名、各输出端口语义 token；输出对象本身没有运行信息，
没有可遍历的溯源链、版本历史或全局对象库。

| 部分 | 比较约定 |
|---|---|
| 类型内容 | 类型 ID + 确定内容。整数、bool、字符串、None、浮点位模式（包含 NaN 位模式和 ±0）、递归 list/tuple/Group、FileObject 路径；顺序有意义 |
| 自定义数据 | 基础字段组成的 dataclass 递归内容；其他受信任类型可注册确定性 bytes `fingerprinter`，未知/循环数据拒绝指纹而非伪造相等或使用对象身份 |
| ndarray | dtype/shape/C 顺序内容；包含结构化字段名称、偏移、子数组与对齐布局，按字段值比较、不比较未定义填充字节。object dtype 仍不支持；任意 dtype.metadata 在 DAG 指纹边界明确拒绝，需自定义数据适配 |
| 定义 | 稳定 ID、声明版本、参数/端口计算接口、实际 Fixed 内容。显示名称、分类、参数单位控件等展示信息不进入签名；注册者需在代码语义变化时明确提高版本 |
| 有效输入 | 未连接 Configurable 使用唯一 Constant 内容摘要；连接输入使用当前上游成功的所选端口 token。None 与无值不同；不把源节点 ID 当作失效依据 |
| 输出端口 token | 调用签名 + 端口 ID + 内容摘要。相同调用语义/内容得到相同 token；参数或定义/输入语义变化，即使返回数字相同也改变 token；仅某个输出内容变化且调用语义未变时只影响消费该端口的分支 |

过期在稳定拓扑中重新判定：缺失、当前配置与最近成功签名不一致、上游待执行、错误/取消均待更新；
编辑或查看不触发分析函数。恢复原相同的待执行值或改连到语义完全相同的上游实例可恢复有效性。
Constant 在图放置/修改时校验并缓存内容摘要，输出内容只在新结果提交前摘要。
大图状态目前整图遍历，低成本优先，后续有性能数据再优化。

运行边界：`invoke_node` 先准备类型正确、分离的输入值，再调用一次并验证所有输出。
Graph 在输出全部通过（包括指纹）后一次替换最近成功记录。
失败或停止不发布部分值，已经成功的前驱不回滚。状态读取、编辑、预览结果不调用分析函数。

同步执行核心可放在调用方后台工作线程，函数实际执行时不持有图锁。
计划启动时持有确定的图结构/定义，并引用当时本地 Constant 的已分离值（编辑是替换值而不是原地修改）。
运行中允许待执行参数编辑，锁定结构修改和下一个运行；计划内部新产生的上游结果按计划传入下游。
停止请求和结果提交使用同一把锁，实际测试 Python 函数阻塞时线程仍活着；
释放函数后拒绝其迟到结果并停止后续计划。不是任意代码强杀或安全沙箱。
无 UI 线程/HTTP 服务，本轮提供运行原语及提交门禁，完整 worker 生命周期、Step/Run Selected/Pause、
副作用声明/授权、项目存储、输入完整性与大数据性能在后续 Sessions 验收。

### 依赖门槛

本轮没有新增第三方依赖，CPython 3.14.7 x64、setuptools 84.0.0、可选 NumPy 2.5.3 计划不变。
已重试 npm 官方源获取候选 React Flow `@xyflow/react@13.0.3` 的版本元数据；
网络域名解析失败 `ENOTFOUND registry.npmjs.org`，退出码 1（真实输出见本轮日志）。
因此 §16.1 的前端版本兼容解析/依赖锁仍受环境限制，未用虚假锁文件或未经验证的替代栈。
进入 Session 05 后须先解决可获取可信包源/已有可信离线缓存的前置条件，
再确认真实 React/TypeScript/React Flow 依赖树并锁定；后端核心验收独立通过，不把 UI 判作已验证。

---

# Session 05 阶段记录 · 2026-12-11（历史阻塞，已由 D14 解决）

## D13：画板后端适配与前端技术路线待决

**外部阻塞的重查证据：**

- Node v24.18.0/npm 11.16.0 可执行。配置镜像 `registry.npmmirror.com` 与
  官方 `registry.npmjs.org` 查询候选 `@xyflow/react@13.0.3` 均报 `ENOTFOUND`、退出 1；
  未发现可用的 React/React Flow 缓存。同时 npm cache 配置读取受保护，没有尝试绕过限制。
- 本机及基础 venv 无 FastAPI/Uvicorn；`pip cache list` 无其本地构建 wheel。
  官方 PyPI 的 `pip download --no-deps fastapi uvicorn` 返回 FastAPI 无候选，
  退出 1；不能据此判断实际发行版本不存在或不兼容。
- 具体环境、真实命令及实际输出见 `docs/session05-test-output.txt`。
  没有伪造 npm 锁文件，也未将未安装代码、静态 mockup 作为 UI 成品。

保留 D01/D02、D09–D12 的单一 Python DAG。已实现与 D03/D04 不冲突的 **传输/前端框架无关**
`BoardEditor`：单画板布局（节点位置）、注册定义元数据、受控编辑命令、仅标量文本控件映射、
后台执行状态及有界数据摘要。它使用 Graph 的真实端口与 Constant，不保存另一份计算状态，
不计算或验证第二套 DAG。Graph 同一锁内创建只读摘要快照，不传大数组全文，不调用未知对象
repr 或复制完整结果。Graph.start_run 在启动后台线程前固定计划与参数引用；
调用方可轮询、编辑待执行参数及请求停止。尚未建立 HTTP 服务或浏览器 UI。
独立多画板、保存、对象检查器、完整参数子图仍按原 Session 顺序执行。
基础 47、NumPy 3、Session 01 回归 16 项，共 66 项通过；没有浏览器级验收结果。

**待用户决定的最小替代方案（未采用）：**

| 路线 | 说明 |
|---|---|
| 原 D03/D04 | 保持 React + TypeScript + React Flow + 本地 FastAPI，等可信 npm/PyPI 或可信离线包实际可用后再安装、锁定、构建；当前环境无法验收 |
| 临时零外部依赖 Web 画板（推荐在当前环境继续） | 原生 HTML/CSS/JS + SVG（浏览器原生 API），Python 标准库本地 HTTP 同源服务；不改变图、数据、执行语义以及 Linear 风格约束。无需第三方下载；必须限制 127.0.0.1、Host/Origin/会话认证、固定静态资源与命令白名单。CPython 标准库 PSF 等许可；不引入额外前端许可包。代价是自行维护有限拖拽、连线和缩放，未来复杂复合 UI/规模可能需要迁移至 React Flow。保持后端命令接口不变以降低迁移风险。实际实现及浏览器验收待用户明确批准后进行 |

当时 D03/D04 原选型保持，替代路线没有擅自实施；已向用户请求选择。后续用户选 B，见 D14。

## D14：坚持原定技术栈并交付真实 Web 画板（2026-12-11）

用户明确选择 B（保持 React/React Flow/FastAPI），在本机 PowerShell 可信包源成功安装原定依赖。
执行环境 npm 官方查询采用 Node 系统 CA 后曾成功（不关闭 TLS）；
工具中的安装/持续启动过程因观察到与目标包源无关的 Visual Studio 遥测连接被安全审查终止，
未绕过审查、未授权未知遥测。用户自主安装依赖并运行本地服务，随后直接核查真实项目文件、锁及测试。
**D03/D04 选型不变，D13 的无框架替代方案未采用，历史网络阻塞已解决。**

| 组件 | 实际安装版本及许可（本地元数据） |
|---|---|
| Python / graphlib / unittest | CPython 3.14.7 x64（PSF 等）；Windows 11 10.0.26300 |
| Node / npm | 24.18.0 / 11.16.0 |
| React / React DOM | 19.3.1 / 19.3.1，MIT |
| @xyflow/react | 13.0.3，MIT |
| TypeScript / Vite | 7.0.2 / 8.4.2，Apache-2.0 / MIT（本地实际包） |
| @types/react / @types/react-dom | 19.3.3 / 19.3.0，MIT |
| FastAPI / Uvicorn | 0.166.0 MIT / 0.56.0 BSD-3-Clause |
| Python Web 全依赖 | requirements-web.lock，14 项精确版本；详细许可见 resolved 测试日志。其中 opentelemetry-api 为 FastAPI 传递依赖，未配置 SDK、exporter 或应用遥测 |
| NumPy | 2.5.3，可选科学依赖；仍实测隔离科学测试 |

`frontend/package-lock.json`（npm lock v3）来自实际安装，完整依赖树含版本/完整性，
SHA-256 `F96E4B2811F6B3F72160445571A993363D6EFD716A599CF5A6E67B66EE92F2B7`。
`requirements-web.lock` 来自已装真实 Windows Python 3.14 依赖集，
SHA-256 `6F36B9FD4E1618A5D5359FE097F2F54E2CC6AD685B1941FBCCD95F12B57BEC34`；
pip check 无冲突。Web 作为可选 extra，纯核心仍不依赖 Web/NumPy。
许可清单为当前包元数据；完整分发 notices 和目标机打包/离线发行验证在 Session 15 完成。

**实现取舍：**

- 一套 Python `Graph` 与 `BoardEditor`；FastAPI `scientificflow/web.py` 仅提供固定静态资源、bootstrap/state、
  精确 JSON 命令。Uvicorn 仅绑定 127.0.0.1，精确 Host、Origin 和本地会话随机令牌检查，
  限制命令体积，不开放任意路径/代码、CORS 或外部资源。用户代码受信任，不能称为完整安全沙箱。
- React Flow 用于真实 UI 拖动、视口和连接展示；后端负责节点实例/连线/参数/计算状态，
  使用实际 13.0.3 的 `useNodesState` / `useEdgesState`（与旧版 changes 数组 API 不同）。
  单画板/内存布局，不复制计算配置。状态短轮询、后台运行及协作停止，不另建服务或引擎。
- 原创中性浅色紧凑布局，固定右侧分类/搜索库，顶栏运行工具与画板标签、可关闭详情；
  已修正系统深色默认造成的画板主题不一致，实际浏览器再次确认。暂仅有限量对象摘要，
  标量简单控件；完整对象检查、复制/导入导出留 Session 06，项目保存/多板留 07，统一参数子图留 08/11。
- Vite 生产构建输出 `scientificflow/web_dist`，本地服务同源加载；离线 wheel 经真实构建核对内嵌 JS/CSS/index。
  增量 setuptools 构建可能残留旧 bundle，已用干净源码副本验证 wheel 精确包含当前 3 项静态文件；
  后续发布在干净构建环境执行。
  生成目录不进入 Git 源文件；真实 package-lock + requirements-web.lock 允许可信源可复建。
  不是 Windows 安装包或全部 MVP。

**实测：** TypeScript/Vite 构建退出 0（rolldown 提示 use client/use no memo 模块指令保留
非阻塞警告）；基础 47、ASGI 3、NumPy 3、Session 01 实验 16，共 69 项通过。
真实 Windows Edge 通过 UI 放置 Integer Input → Offset → Scale、连接、Run 得 20，
改 7 保留 Stale 20，显式重算得到 40 Current；类型/环路拒绝、拖动节点保持结果、
详情关闭和搜索验证。用户亲自运行和测试网页正常。
原用户节点不执行/不修改，新增仅测试流程。库拖放实现未单独实际浏览器回归。
日志：`docs/session05-resolved-test-output.txt`、`docs/session05-browser-acceptance.txt`。

按用户新增约定维护根 AGENTS、PROJECT_STATUS、SESSION_LOG、HANDOFF 作为续会话入口，
保留本文件及详细 PROGRESS/日志作为证据。Session 05 收尾，尚未开始 Session 06。

## D15：独立 data-only 对象 v1 与存储型数据源（2026-12-11）

保留 D01–D14；D05 的 JSON + NPY/NPZ 路线具体化为 .sfobj v1：ZIP_STORED 固定成员
object.json（format/version/type/data）及必要 arrays/{index}.npy。类型闭合递归描述，
不解析模块名/代码，无 pickle、自定义对象反序列化 hook 或磁盘解包。整数十六进制、浮点
IEEE 754 位串、UTF 字符串、FileObject 路径（不访问路径）、固定 tuple、list、Optional、Group、
标准定长 NumPy ndarray；Group 保留顺序/类型。固定 ZIP 成员时间而非生成/执行时间。
对象不含原节点、原函数、版本/参数、执行签名或上游关系；独立复制用 TypeSpec.snapshot。

- 标准恢复使用新 TypeRegistry 与 NumPy allow_pickle=False，不依赖用户注册表。
  校验版本/精确字段、ZIP 名称集合、重复/加密/压缩、成员大小及引用，NPY v1/v2 头长度、
  shape、dtype 和实际字节数。不允许任意文件读写、ZIP 解包、Python 用户代码。
  64 MiB 包、4 MiB manifest、256 arrays、100,000 成员和 24 层。
  v1 排除 object、结构化/metadata/可变长等 dtype，明确拒绝以免丢失语义；已有结构化 ndarray
  内存 DAG 能力不变。未知自定义类型预览降级、可信内存复制可用、磁盘拒绝。
  Wave/FigureSpec、自定义编解码/预览适配按目标类型会话扩展，不提前做通用插件框架。
- Graph _Entry.source 标志及单输出已成功值；无输入/常量，内部防护 callable 不执行；
  Run Node/All 跳过；token 基于类型/内容而非生产者。独立值与节点状态分离，分支独立副本。
- 检查器按请求读取：标量/文本、安全未知摘要、32 成员分页并逐层展开；二维最多 8×8、
  其他数组最多 32 个扁平元素、shape/dtype。不逐轮询复制全阵列，无任意 HTML/JS/repr。
  显式 Refresh；复制/下载以完整最新成功输出为准。
- FastAPI 同源令牌保护的预览、下载、二进制导入；入口大小及失败原子校验。
  浏览器文件选择和下载替代后端任意路径；仍是单一 Python 图和单服务。无新 npm/必需依赖。
  NumPy 已锁定 2.5.3，Web venv 待用户安装，ASGI 全部实测通过（临时同 ABI 本机实装 NumPy）。

54 基础、7 NumPy、6 Web、16 实验共 83 唯一用例通过，TypeScript/Vite、pip check 成功。
纯 Web venv 5 项通过 1 项可选跳过，临时组合依赖后 6 项全过。
跨新进程恢复（无生产库，显式消费者得 15）；失败旧值与 None、分支隔离、
恶意/损坏 NPY 头、实际 HTTP 二进制往返和限量预览有测试。
新版 Edge UI 暂阻塞：8767 显示启动后连接超时，环境未授权 Visual Studio HTTPS 遥测触发
安全终止；不绕过，待用户自己启动 8766。不得以 ASGI 冒充浏览器验收。
[日志](./session06-test-output.txt)。Session 07 复用独立对象编解码器，另存必要节点状态。

## D16：Session 06 界面修整（2026-12-11）

用户要求修复拖动释放闪回、白色光标难辨、支持暗色模式。保留现有单画板架构与后端 move API。
前端投影原先在 busy、选择等变化时重置为旧服务端坐标，导致确认前闪回。
用 BoardSnapshot 与仅 UI 的 LayoutDraft 保留 dragging 或 saving 位置；相应服务端响应/恢复同时
更新 view 和清理草稿，其他视图更新不覆盖手势，拒绝则恢复权威位置。禁用多选手势（当前仅单选），
不隐式移动或执行其他节点。4 前端确定性测试覆盖延迟确认、无关更新与拒绝恢复。

自绘本地双描边 SVG 光标、原生 fallback、forced-colors 时原生光标；不修改系统鼠标设置，
不宣称已定位 OS 合成故障。语义 CSS palette、React Flow forceColorMode 与 grid/edges 同步，
默认保留亮色、按钮即时切换并使用本地 storage 记住偏好；3 测试覆盖保存/恢复、非法值及存储被拒。
没有新的外部资源、依赖、遥测或 Python 计算状态。浏览器真实视觉需要补验。

旧版 Export 实际操作的 download 事件超时、未观察到文件，因此改为用户主动准备完整 data-only
Blob，再由真实可见下载链接触发保存；链接与 exact Blob 对应、替换/卸载时 revoke，
不新增任意路径 API、不更改标准数据格式及认证。用户已在项目 venv 安装 NumPy 2.5.3，
90 个独立自动测试（54+7+6+16+7）均通过，无跳过。真实浏览器旧结果/复制/下游实测通过；
修整后用户的 8766 未监听，继续补文件往返、主题与拖放验收，未启动 Session 07。
[实测日志](./session06-ui-test-output.txt)；[浏览器记录](./session06-browser-acceptance.txt)。

### D16 补验收证据

用户 8766 再次可用，实际 Edge 新版暗色/亮色组件样式、两次拖动与主题/刷新后坐标一致，
n3 旧2→n4 源→n5 Offset=5（1 executed/1 skipped）；明确证实移动光标 CSS data SVG 生效，
未声称截图能观测实际 OS 光标或逐帧闪烁。Export 生成 194 bytes Blob、出现下载链接并点击，
尚未确认磁盘保存；真实文件 chooser 打开，但扩展拒绝 setFiles，原因文件 URL 权限未开启，
未擅自更改权限。请用户直接手动选择合成文件；该限制不影响后端已通过的实际 ASGI round-trip。

## D17：单项目多独立画板及安全手动持久化（2026-12-11）

用户明确授权 Session 07；Session 06 用户确认此前手动文件往返尚未测试，保留该证据边界，
不冒充通过。D01–D16 不变。新增 ProjectManager（单进程内多个 BoardEditor/Graph），
板内节点 ID 与板 ID 隔离；Web 请求显式带项目 epoch 与板 ID（原未带 scope 的默认首板
兼容此前接口测试）；过期项目请求拒绝。当前一个项目最多一个活动运行计划，保存/打开须空闲，
允许切换查看各板，视口当前浏览器会话独立。

采用 v0.2 §8.1 等价格式 .sfproject v1 ZIP_STORED：project.json + objects/{index}.sfobj；
复用 D15 标准类型描述、数据-only 编解码器，保存全部画板顺序、名、节点定义引用与契约、布局、
已提交 Constant（含被连线遮蔽的本地配置）、Fixed 值、连线、最新成功输出/签名和 error/cancelled；
不存分析历史、代码、上游追溯、运行线程、项目原始外部数据、全局对象库、剪贴板或复制环境。
从已注册准确匹配版本与计算接口（含 Fixed）绑定；缺失/不匹配为无执行 guard 的占位节点，
保存的标准结果可看/复制，节点和其下游过期，运行计划提前报错。重新有准确库时恢复；不动态导入。
未知自定义磁盘类型或缺少标准数据解码器（如 NumPy）明确拒绝整包，不静默丢失结果。
Graph.capture/append_records 作为统一快照边界，重建合法 DAG，复原成功签名/重算输出 semantic token，
保留过期、错误和 None。整包 open 候选先验证再原子换 live project；失败不改变当前项目。
ZIP 只允许固定成员/严格 JSON 字段、引用一次、无外部路径/解包/代码执行/pickle，限制
128 MiB、4 MiB manifest、64 boards、1024 nodes、4096 links/objects、每 sfobj 原限额。

显式 Python save_file 默认拒绝覆盖；同目录临时写/flush/fsync 后原子发布：
Windows os.rename 无覆盖；显式 overwrite 时 os.replace；其他平台 os.link。
实际 Windows 沙箱硬链接会 WinError 5，因此用 Windows 原生 no-clobber rename，并经测试验证。
Web 不允许任意服务端文件路径；Save 生成下载 Blob，用户选择保存，是否真正写盘由浏览器掌握；
Open 用户选文件、应用内确认，失败保留现场。默认无自动保存。
完整节点复制缓存仅一份内存 detached capture，所有内部连线 remap 新 ID，外部连线留空且旧结果/过期
状态如实保留；可选择多节点 Shift/Ctrl-click、Ctrl C/V 或按钮，选区复制不执行，不实现后续磁盘模板/
局部快照及自动外部输入 pinning。保存不带剪贴板。项目打开清空缓存并更换 epoch。

实测 102 项（63 基础、8 NumPy、7 Web、16 实验、8 前端）全部通过无跳过；真实新进程恢复旧 6
且 calls=0；版本缺失占位、数组结果、恶意包及覆盖失败防护测试；实际 .sfproject 文件写盘/重开。
Edge 8768 实测双板独立、完整复制粘贴 n1/n2→n3/n4、原 Current 2/5，副本 Apply 7 保留旧2/5 Stale，
Save 生成 4879 bytes 下载链接。原生命名 prompt 阻塞自动化，已改应用内对话框并真实验证。
浏览器最终 Open 本地文件因既有扩展文件权限限制待用户手动确认；不声称已经回导。
[构建测试](./session07-test-output.txt)；[实际 UI](./session07-browser-acceptance.txt)。
不开始 Session 08。

## D18：同一参数子图表示、类型化 Group 工厂与通用 Wave（2026-12-11）

延续 D01–D17，Session08 不增加依赖或计算入口。Subgraph 为作用域内成员/有类型端点/内部边、
边界映射/controls 的共享表示，构造校验成员唯一性、端口兼容、单入、DAG；自动包装内有一个 raw
成员及各实际 Constant，实例 .constants 为原对象引用，不再将 UI 参数另建值存储。
raw_bind 按已连接外部边界优先、内部 Constant 其次、Fixed 定义值绑定；不为普通 wrapper 建第二运行器。
Graph 签名与开始时的 Constant 副本来自同一对象，保持并行分支、旧结果与运行快照语义。
外部覆盖不销毁本地值，断开恢复；Fixed 不暴露。前端显示实际成员/边/边界（本地边旁路时可见但不活跃），
折叠/展开只变布局，BoardEditor 正确保存/复制，项目格式 v2 新增展开标志，读取 v1/v2；
不更改旧结果标准容器限制，不提前实现 Session11 自定义任意 compound 编辑/执行。

Group 工厂 ID 约定 scientificflow.group:<operation>:<element type ID>:<count>，版本 1，
仅已注册的闭合元素类型（含嵌套）及固定枚举操作可重建；Create 0–32 输入、Unpack 1–32 输出，
要求精确组长度，其他操作 arity=0。选择/索引从 0 开始、Select 保留顺序/重复，Sort 仅标量
int/float/str/bool，浮点 NaN 明确拒绝。所有输出和输入走原严格类型及 DAG 语义，空 Group 仍有类型；
Constant 节点为明确运行的身份函数，局部参数仍用同一 Constant；数值列表采用严格 JSON ≤512 项，不 eval。
基础整数/浮点算术、比较、数组转换复用注册机制；科学功能为 NumPy 可选项。

Wave 为最小均匀采样的单通道数据对象，不依赖 Photometry：非空一维等长有限实数 signal、float64 秒
time、严格递增且均匀（步长相对容差 1e-6）、正有限 sampling_rate Hz、有限跨度，unit/name/subject_id/channel
标签；独立拷贝的只读 ndarray 与稳定内容指纹保证分支隔离。uniform 创建、采样索引 slice（stop=-1 到末尾）。
标准 .sfobj v1 扩展 wave 类型描述及 signal/time NPY、rate IEEE 754 表示、标签；复用封闭 data-only
codec、严格清单/长度/值校验，支持嵌套 Group[Wave]，不含原函数或执行逻辑。只读 SVG 预览最多 256
采样点，显示 sample count、Hz、时间跨度，不改变数据，不冒充正式绘图或科研算法。

实测 117 项无跳过（72 核心、13 科学、8 Web、16 实验、8 Node），TypeScript/Vite 生产构建
和 pip check 通过。v1 真实 Session07 项目重开恢复旧状态，v2 合成文件实际写盘重开（13847 B）；
831 B wave.sfobj、1453 B group-wave.sfobj 往返可查。真实 Edge 8769 见参数修改旧结果、外部覆盖
4、Group [2,4] 与 Wave 4 样本/4 Hz/0.75 s，亮暗预览成功。浏览器原生文件对话框往返仍未证实，
不绕过权限；构建大包/模块指令非阻塞提示留待后续。未更改 v0.2 或依赖锁。
[测试](./session08-test-output.txt)、[浏览器](./session08-browser-acceptance.txt)。Session09 未开始。

## D19：全项目运行锁、单计划执行控制与每次副作用授权（2026-12-11）

用户明确授权 Session09 且纠正 §5.2：运行期间节点不得修改参数和连接，运行就是锁住状态。
保留 v0.2 原文件 SHA，不静默改需求；最新指令记录为 AGENTS #7 的长期规则。原允许待执行参数编辑
的两个正式测试改为运行中拒绝、完成后编辑；Session01 的历史实验保持，不代表当前生产模型。
锁适用于运行、暂停请求、Step 间歇、暂停、等待授权，以及 Stop 请求后当前非可中断调用尚未退出。
整个项目仅允许一个活跃计划，禁止结构、参数、定义、布局、复制/粘贴、导入、保存/打开及项目命名等；
只读状态/结果、切板查看、缩放平移、显式执行控制可用。Graph.set_parameter 与结构编辑用同一 idle
守卫，BoardEditor 补布局及完成回调边界，ProjectManager 全局守卫，ASGI 返回 409，UI 禁用并显示锁。
不为待执行参数提供队列，未 Apply 的 UI 文本不是配置，启动显示冻结提交值。

扩展 ExecutionPlan.targets（单目标 target 兼容，选中多目标以稳定原拓扑顺序合并必要祖先，
共享节点至多一次、显式目标强制、有效非目标/源节点跳过）；Run All 只缺失/过期。
同一 Graph/worker RLock + Condition，瞬时执行进度、step budget=1 仅实际调用扣减；
下一需运行节点前安全等待，若没有待执行节点直接完成；Pause 请求当前调用完成时停止推进，
Resume/Step 继续同一冻结计划（选区改变不改变计划）。Stop 唤醒等待、禁止后续调用及迟到提交；
当前 Python/NumPy 不能强制杀死，真实退出才解锁。先前成功不回滚，无历史/全局对象/第二调度器。

受信任注册新增可选 effect 单行描述（<=512字符）；实际执行声明节点前，先绑定并隔离精确冻结
实参，展示操作、节点 ID 及有界实参摘要。随机 request ID 仅作为临时授权匹配而非语义签名，
Authorize once 需准确请求 ID 与节点，不能授权其他节点、重放、跨运行或持久化。Stop without approving
不调用当前 effect；授权后可能无法回滚已发生外部效果。同步非交互 Graph 方法遇实际声明 effect
失败不调用；后台交互方案不默认允许任何写入。不实现具体文件写入节点或 Python 沙箱。
ExecutionReceipt 可选数据-only 标准叶类型（非空 completion detail ≤512），由函数按自身操作返回，
有类型连线建立必要顺序；仅表示返回数据，不保证外部文件存在，不是以后授权或回滚证明。
纯定义签名保持原值，效果声明进入定义契约；.sfproject v3 存 effect，兼容 v1/v2，
旧项目缺定义或与当前 effect 不匹配占位不可执行，保留标准结果。授权、运行计划与历史不持久化。

自动回归130项（79核、13科学、10ASGI、16实验、12前端），无跳过；真实事件慢节点验证暂停/恢复、
锁到 Stop 返回；实际 FastAPI 409/Step/Run Selected/错误及重放授权，纯数据 receipt 与 v3 往返。
实际 v1/v2 合成项目文件原状态/展开/无执行恢复；构建、pip check 通过，依赖和基线锁不变。
测试专用入口 tests.web.session09_acceptance 注册两个不读写外部资源的合成函数，正常入口不注册。
用户已启动 8770；浏览器自动审批因用量额度未 grant origin，不是服务器错误或用户拒绝，
未绕过，真实浏览器验收待补。记录 [日志](./session09-test-output.txt)、
[浏览器证据边界](./session09-browser-acceptance.txt)。Session10 不开始。

## D20 · Session 09 审查修复（2026-12-13）

保留 D19 和现有文件版本。定义元数据在注册、保存和读取时共用校验，拒绝不满足持久化约束的定义，不自动改名。后台调用退出报错，旧值可查且需要重试。数值列表限制为 512 项、16384 字符，单个标量仍为 4096 字符。Wave 保留原始数值，预览在首尾间分 127 段取有序极值。大起点仅在时间轴严格递增、时间分辨率不超过采样间隔千分之一、相对网格偏差不超过一个浮点间距时额外容许步长舍入。

空选区不能同时表示启动与继续，故将 Web 命令改为 start_step 和 continue_step，后者核对一次性 pause_id。临时计划与暂停标识只用于交互和条件查询，绝不参与语义比较或写入项目。检查器复用已有输出端口语义摘要，解决同形数组摘要相同的问题，独立对象内容不变。暂停或运行无变化时条件查询返回 204，变化时仍以整板为准。批量连线在发布前一次验环，交互单边即时校验不变。

证据见[回归记录](./session09-review-test-output.txt)。本轮不加依赖。[Windows 客户端可行性](./session09-desktop-options.md)为文档级评估，尚未验证宿主、桥接和打包，不改变 D03/D04 选型。

## D21 · Windows 桌面入口与画布编辑（Session 09 补充）

用户指定改成桌面客户端，沿用 React Flow、现有网页组件和 Python 核心，不需另搭后端。D03 保持，D04 的默认部署入口改为 WinForms x64 直接托管 WebView2，已有 FastAPI 仅作可选开发/回归入口。任务范围限桌面开发版及画布编辑，不提前实现 Session 10 或 Session 15 的安装分发。

- [宿主](../desktop/ScientificFlow.cs) 将静态构建目录映射到专用虚拟源，限定顶层导航、消息来源并关闭宿主对象、弹窗和下载。文件框在回调返回后由 UI 线程打开。依据微软的[本地内容映射](https://learn.microsoft.com/en-us/microsoft-edge/webview2/concepts/working-with-local-content)、[线程模型](https://learn.microsoft.com/en-us/microsoft-edge/webview2/concepts/threading-model)和[来源检查建议](https://learn.microsoft.com/en-us/microsoft-edge/webview2/concepts/security)。直接托管可显式控制映射、生命周期和文件框，省去 pywebview 的静态服务配置与额外 Python 依赖。[此前评估](./session09-desktop-options.md)是候选方案记录。
- [Python 子进程](../scientificflow/desktop.py)使用标准流逐行 JSON，独立文件授权只由宿主在用户选择文件后附加。页面只发送作用域、操作和参数。项目及对象字节留在 Python，沿用格式校验、临时文件发布及 D19 编辑锁。关闭前提示已提交的变更，关闭管道后请求停止并等待实际返回。受信任函数仍可自行访问本机，解释器异常退出无法恢复未保存的内存状态。
- [WebView2 SDK 1.0.2792.45](https://www.nuget.org/packages/Microsoft.Web.WebView2/1.0.2792.45) 取自本机 NuGet 缓存，[锁文件](../desktop/webview2.lock.json)固定来源和 SHA-256。实查 SDK LICENSE 为 BSD-3-Clause，构建复制 LICENSE.txt、NOTICE.txt。使用 Framework64 csc、net462 托管 DLL 和 win-x64 Loader。系统已有 WebView2 Runtime 158.0.4370.61，未重分发 Runtime。未引入新 Python 或 npm 依赖。干净机器、运行时分发条款、安装器、签名和升级仍需后续验证。
- 将“节点之间练习”按连线处理。左键框选节点附带选区内部连线，单独框线时按屏幕变换后的曲线命中，可以批量断开。剪切捕获成功、原节点移除成功后才替换应用内剪贴板。粘贴生成独立 ID，保留最近结果，丢失外部输入时显示过期。断线必须整批匹配当前源端与目标端。没有跨板连线或系统剪贴板序列化。

见[构建和测试输出](./session095-test-output.txt)及[桌面实测](./session095-desktop-acceptance.md)。

## D22 · Python 优先的桌面扩展（2026-12-14）

用户明确优先 Python、暂缓 R，并同意继续完善自定义函数、运行隔离、环境变化识别、内存与日志。作为 Session 09 执行体验补充；未启动 Session 10 或完整的 Session 15 发布工作。保留 D19 全项目运行锁和现有相同语义不失效的约定。

- 选择原生文件框和单独信任提示，仅允许本次会话显式加载可信单个 .py 文件。项目与独立对象不携带可执行代码。复用标准项目编解码器传递注册信息和默认值，拒绝重复 ID 及无效接口。只有匹配已存契约的缺失节点可以重新关联，其他实例不自动迁移。
- 一次性解释器执行脚本注册及每次实际调用，保留内置可信函数原有串行通路。临时标准对象文件传递输入、输出，避免 pickle 及通过前端传输数组。进程正常退出、完整性与类型校验后仍由 Graph 原子提交。代价为磁盘 I/O 和启动时间，实测简单用户节点一次约 1.2 秒。未采用常驻池，避免在多次调用之间共享可变模块状态。进程隔离不提供权限沙箱。
- 外部函数签名加入主文件字节、Python 版本、平台、机器架构和已安装包名称版本的摘要，旧环境重新加载后结果可见但过期。不会追踪所有动态依赖与同版本二进制差异。当前窗口固定已加载快照。既有内置节点不强制失效，不引入全局历史记录。运行日志仅保留最近计划的 100 条事件，外部输出截取末尾 4096 字节。
- 数组摘要和 NPY 编码使用连续字节视图，其他布局保留兼容路径。保存项目只在内部读取已提交的结果，剪贴板和对外检查仍隔离。未放宽 64 MiB 对象和 128 MiB 项目限制。无新增第三方依赖或文件格式变化。实测见[测试记录](./session09-isolated-python-test-output.txt)，使用方法见[Python 节点](./python-nodes.md)。

## D23 · 局部流程与实例更新（2026-12-14）

用户明确开始 Session 10 并决定不做权限沙箱。脚本仅限可信来源，拥有当前用户权限。沿用 D22 的脚本确认和按次独立进程，保留 D19 执行锁与副作用一次性授权。运行隔离用于处理故障和模块状态。R 仍暂缓。

- 采用不同文件类型和格式标志，复用项目 ZIP、JSON 及标准 .sfobj 编解码。项目 v4 只新增可选的外部可配置端口标记，兼容读 v1–v3。流程文件标记自动带入的数据源，便于导入时剔除它们并保留用户选中的数据源。模板剥离结果和执行状态，显式选中的数据源变为内置同型转发节点，保留连线。这样参数默认值不会悄悄替代原本来自选区外的输入。文件只带契约、参数与相应数据，不嵌入或执行用户脚本。
- 快照只封装有效外部输出，每个来源端口只生成一份。过期、缺失或主动忽略的输入留空。仅对使用了新数据源的分支按拓扑重建签名。原先过期的结果不能据当前输入重新认证，无关分支仍能通过恢复参数复用结果。用户可在复制时选用 Copy snapshot，普通复制与剪切保留旧行为。
- 修改 D22 的重复 ID 规则。仅在用户显式加载同 ID、异版本的外部 Python 定义时替换窗口函数库条目。已有实例持有原定义和脚本字节，项目重开时依据当前库匹配，未匹配可看旧值。显式更新复核原版本、目标版本和完整计算端口契约，保留本地 Constant 和连接，采用新 Fixed、实现与副作用声明。不猜测端口映射或版本先后，不维护版本仓库。未新增依赖。验证见 [Session 10](./session10-test-output.txt)。

## D24 · 用户复合节点（2026-12-15）

按 v0.2 §4.3、§7.3 和 §13 的 Session 11 实现。延续 D19 锁定、D22 可信 Python 及 D23 的显式版本变更。无新增第三方库。未进入 Session 12。

- 每层 Compound 保存独立 ID、名称、成员集合、边界端口与展开状态。严格包含关系决定嵌套，成员只能指向同板的真实叶节点。拒绝重复、部分交叠、自引用、边界回路和超过 24 层的嵌套。按内部节点 ID 与命名端口寻址，复用 Subgraph、Endpoint 和叶节点的 Constant。组合、解组、改名和展开无需重建计算节点。
- 保留同一个 Graph 执行计划和内部真实连线。跨界消费者等待该层全部成员就绪，执行时每个普通节点仍由原调度器调用，继续支持单步、暂停、停止与副作用授权。内部成功结果照常提交。外部可见输出变化前保留上一组完整输出，最后一个成员完成并验证全部有效时同时发布。失败时新内部结果可查看，跨界快照不能取用未发布的中间值。
- 含复合节点的项目和流程写 v5，其他仍写 v4，延续原 ZIP、JSON、标准对象和容量限制。只在必要时保存与内部当前成功结果不同步的整组输出，增加的对象计入文件上限。复制、粘贴和流程导入重映射成员与端口。标准结果可脱离用户脚本检查。
- 桌面库使用本地用户目录中的无结果 .sftemplate 文件。主动保存为新模板，重名拒绝覆盖。每次放置重新解码，已有实例不随库内容改变。无全局对象库和版本服务。测试与边界见 [Session 11 记录](./session11-test-output.txt)。

## D25 · For Each、For Range 与 If/Else（2026-12-17）

按 v0.2 §7.2、§13、§14 完成 Session 12。沿用 D19 的全项目编辑锁、D22 可信 Python 与 D24 的单图执行。未引入新依赖或独立执行引擎。

- 控制结构在外层占一个节点。内部定义、命名绑定、分支与输出次序组成不可变的局部 DAG。每个分支允许 1–128 个已注册普通函数与 1–128 个输出，只能引用本分支更早的类型兼容输出。边框中的步骤卡和 Edit body 负责可视化选择与绑定。Frame port 复用现有参数 Constant。内部步骤按定义顺序实际调用，暂停、单步、停止与授权复用 Graph 的同一条调用通道。
- For Range 选用次数模式，非负整数，索引从 0 开始。For Each 从 Item 绑定推断 Group 元素类型，按输入顺序保留重复项。两种循环分别按输出列收集，零次循环有类型明确的空列。只在所有迭代和列验证完成后整体提交。中间失败、取消或拒绝授权保留最近成功整体。完整结果仍需内存，不持久化每次的中间工作区。
- If/Else 分支必须按序输出相同类型。检查回路时保留所有边。运行时从原始输出终点或明确选中的目标计算所需输入，布尔上游尚未就绪时暂不请求两侧的专用依赖，条件就绪后按冻结拓扑重新筛选。保留共享上游和显式目标。未选分支的局部参数不参与本次实参签名。若要更改已有输出类型或数量且已有结果或外部连线，则要求新建结构。
- 含结构的文件写 v6，复用标准对象、定义契约及签名，兼容项目 v1–v5 和选区 v4/v5。只保存内部定义的必需契约、绑定和边框整体状态。缺脚本仍可查看标准输出，加载匹配定义后重新关联。结构间嵌套、While 和显式累积留给 Session 13。证据见 [Session 12 测试记录](./session12-test-output.txt)。

## D26 · Codex 客户端与当前画板（2026-12-17）

用户明确不需要 While，建议保留 For Each、For Range 和简单 If/Else，复杂流程用 Python。按用户同意的外部 Codex 方案，在 Session 12 后插入本轮画板接入专项。覆盖 D25 末尾和 v0.2 §13 中对 While 的排期，显式累积与复杂控制嵌套暂缓。保留既有 Session 编号，未启动后续绘图、打包、R 或专业模块。

- 在已有 Codex 客户端对话。采用 [Codex 项目级 MCP 配置](https://developers.openai.com/codex/mcp/)和标准库实现的工具子集，对照 [MCP 初始化](https://modelcontextprotocol.io/specification/2025-11-25/basic/lifecycle)、[stdio](https://modelcontextprotocol.io/specification/2025-11-25/basic/transports) 和 [tools](https://modelcontextprotocol.io/specification/2025-11-25/server/tools)。不引入 SDK 依赖、内嵌聊天、额外 API Key 或常驻 Web 服务。仅开发验证阶段使用本机 Codex CLI 0.178.0-alpha.5 的实验性 App Server RPC 做工具发现与调用，不随 ScientificFlow 分发。未新增第三方依赖，沿用 Python 3.14.7 标准库及原许可。
- 仅当用户开启当前画板时，创建本机用户目录下的短期会话。跨进程采用同目录临时写入和原子改名的 JSON 请求与响应。客户端只读写临时消息，桌面端每 200 ms 通过原标准流消费至多一条，沿用现有命令串行、编辑锁、原生文件框和标题提示。不写项目文件做同步。关闭共享清理，异常退出 15 秒后不再发现无心跳会话。每条消息最多 256 KiB，过期请求不执行。8 秒超时不能保证请求未提交，需要重新核对画板。此方案简化桌面部署，但用户目录中的同账号进程也能访问，异常退出可能残留临时文件。只适用于受信任的本机环境。
- 共享范围是当前板的结构、状态和可编辑数值/布尔配置、已注册函数目录。不会通过这些工具返回原始结果、文本/列表常量内容、日志、文件授权和脚本正文。工具结果可能进入 Codex 上下文。MCP 不能限制其他已授权的本地工具。会话和修订号只用于交互，绝不参与计算失效判断。切板、打开项目或关窗断开。多窗口并存须指定会话。
- 编辑白名单使用 BoardEditor 的同一套类型、端口和环检查。空闲时在独立 Constant 与布局上验证，引用只读最近成功输出，整批通过才发布。保留一份可撤销的最近外部编辑，运行或其他编辑前即失效，不建立计算历史。未被界面收到的批次阻止排队中的本地运行或保存。D19 执行锁与授权不变。
- Python 提案以显示文本和一次性标识交付，仅做语法检查。用户选择新 .py 文件并在原生提示确认后才保存和加载，使用相同字节，禁止覆盖。注册会执行模块代码，D22 的受信任约束不变。加载成功只改变会话函数库及匹配缺失定义，定义升级仍需原有显式操作。详见[使用指南](./codex-board.md)与[验证记录](./session-codex-test-output.txt)。

## D27 · 文件节点库与可选 Codex 库管理（2026-12-18）

用户同意文件化节点库、按本机目录多级分类，并让 Codex 创建和管理节点库。本轮是专项目标，不改变 v0.2 原文件和其他 Session 范围。保留 D19、D22–D26 的实例独立、显式执行、脚本信任与画板共享边界。没有新增第三方依赖。

- 应用同级的 [Builtin](../scientificflow/Builtin) 分类索引只保存已注册定义 ID 或特殊结构入口，真实函数沿用原注册器。用户数据在当前账号的 Nodes/UserNodes 与 Nodes/Libraries。名称和路径取自磁盘，搜索保留父路径。空闲每 2.5 秒检查文件路径、尺寸、修改时间和文件标识，变化后才读取 Python 内容；手动刷新可强制重扫。原位外部编辑若同时保留全部文件属性可能需手动刷新。文件属性仅供目录检查，不作计算失效依据。
- 普通 Python 文件保留源码。文件注册须审阅并原生确认，注册契约复用现有 data-only 项目编码。NodeContracts 在库外按脚本和环境摘要缓存，不嵌入源码，重新使用前核对内容。移动或重启后恢复匹配的调用适配器和加载时模块名，无需在启动时执行用户代码。当前文件变化会移除对应旧目录项，已放置实例仍持有原实现。重名定义拒绝或标为冲突，不依赖目录遍历顺序。保留仅会话加载入口。缓存与本机同账号进程均在可信边界内，不宣称权限隔离。
- .sfnode 是原有无结果模板容器，放置时必须能解码为单个根复合节点。不会写入新的项目版本。旧目录 Compounds 的 .sftemplate 兼容读取。文件只允许库内相对路径，拒绝路径穿越、重解析点及覆盖。归档到库外 ArchivedNodes，保护已有文件。完整库的分发可复制目录，接收端重新审阅，当前不提供压缩包管理。
- D26 新增独立的可选库授权。list_library 仅返回相对路径和状态；manage_library 仅允许建目录、移动改名、归档、保存已有复合和放置复合，校验窗口修订和文件库版本；propose_python 可指定新文件的相对路径，需用户审阅和确认才能安装。未开放读取脚本内容、授权、任意执行和项目保存。不同窗口共享磁盘，检查后与落盘间仍存在外部并发操作的时间窗口，不提供多用户并发事务保证。
- [使用说明](./node-library.md)和[验证记录](./session-library-test-output.txt)包含实际运行的桌面窗口、真实 Codex RPC 及模拟信任响应的边界。

## D28 · 结果展示接口（2026-12-18）

用户希望结果对象具备 JSON 或图片展示方式，前端预留 HTML/JS 扩展接口，基础类型保持现行显示，并将本版提交 Git。按 v0.2 §6.2 实施本专项。

- 统一结果检查器的渲染入口 ResultContent。保留原 scalar/text/array/members/wave/unknown JSON 和 UI。前端以 registerResultRenderer 注册组件 ID，可选指定已有类型 ID。自定义组件在可信前端源码中注册，通过原构建入口发布。数据对象提供 renderer ID，无法选择未注册的脚本或 URL。未注册 ID 回退 JSON 或标准预览，组件渲染异常使用 React 错误边界回退。继续采用现有 CSP。
- 增加标准 DisplayData，保存 renderer ID 与有限 JSON 数据，内置 json 和 image 渲染。image 由 PNG/JPEG 字节构造 Base64 数据，控制在 256 KiB 原始图片和 512 KiB JSON 内。JSON 要求有限数值、可精确传给 JS 的整数、字符串键及有界嵌套。用不可变 JSON 文本持有内容，.data 返回独立对象。renderer ID 属于展示类型解释字段。既有 .sfobj v1 与 .sfproject 格式延续，增加标准类型 display。新类型需新版读取，旧类型兼容性回归通过。没有将用户 HTML/JS 存进项目。
- TypeRegistry.register 增加可选 preview 参数。仅对已有标准预览无法处理的受信任自定义类型，使用独立值快照获得 DisplayData；异常回落类型摘要。任意自定义类的磁盘和脚本进程传递仍需相应标准编解码，用户可用 DisplayData 作为显式输出或独立展示节点。此适配器只用于预览，保持函数调用、版本与结果失效规则。
- 无新增依赖、模型服务或传输接口。使用[示例脚本](../examples/display_nodes.py)、[独立结果示例](../examples/Display-demo.sfproject)与[接口指南](./result-renderers.md)验证。274 项回归，6 工具真实 Codex RPC 和桌面构建通过。[记录](./session-renderers-test-output.txt)含原生窗口三种展示，组件抛异常触发回退未做真实窗口故障注入。
- 用户要求本轮 Git 化。先将已有工程保存为基线提交 fb6baa8，再提交本轮功能。依照 .gitignore 保留本地配置、虚拟环境和生成产物于工作区外的版本管理范围。未配置远程仓库。

## D29 · 大数据存储、流式保存和执行优化（2026-12-18）

用户同意优先优化大数据，取消原标准对象 64 MiB 与项目 128 MiB 固定容量并提交 Git，暂不开始 Photometry。

- 保留 .sfobj v1、.sfproject v1–v6 及模板、快照、.sfnode 的既有 ZIP_STORED 格式和 data-only 语义。新增 write_object/read_object 与 write_project 流 API；NPY 头、长度、固定 dtype、CRC、项目结构仍校验。通过 ZIP64 支持大成员和大项目。嵌套标准对象使用 1 MiB 内存滚动至临时磁盘的 seekable spool，逐个读写，避免整包 BytesIO 与 blob 列表。原 bytes API 继续可用，适合小对象。项目文件原子写入与候选整体校验不变。注册契约缓存按块校验摘要和读写。
- array_storage.py 使用标准库 tempfile/mmap 和已有 NumPy。8 MiB 是单数组内存及磁盘策略的切换阈值，1 MiB 是分块读写粒度。大 ndarray 和 Wave 数组结果以私有临时文件只读映射保存，独立输入/公开结果用 copy-on-write 映射。写入只影响调用者私有映射，发布新结果重新冻结；逻辑独立且无全局对象库。临时后备文件随最后引用释放关闭。非连续数组按 C 数值次序分块处理，保持旧 SHA-256 长度帧和数据内容签名。Wave 验证分段扫描时间和信号，保持原容差。
- 桌面项目、独立对象、流程、库模板，Web 请求及响应、外部 Python 输入输出均使用流式文件操作。未新增依赖，现有一次一进程调度、日志及结果原子提交不变。跨进程仍需临时数据-only 文件和顺序磁盘 I/O。打开项目需完整验证，保存需原文件、临时输出和单嵌套对象的磁盘空间。Python 算法自身的内存分配和 OS 映射页仍消耗资源，继续保留 4 MiB JSON/manifest、嵌套/成员数量、显示数据和命令结构等边界。没有无限规模承诺。
- [实测记录](./session-large-data-test-output.txt)覆盖实际 80 MiB 输入/输出子进程、160 MiB 项目及快照、80 MiB Wave、CRC 损坏拒绝、重开无隐式计算及模拟降低 ZIP64 切换值。另实测 512 MiB 对象与 1 GiB 项目，实际打开并对全部数据求和，tracemalloc 测到峰值 3.58 MiB（不等于进程总内存）。原 2 GiB ZIP64 切换值以上的真实多 GB 文件仍未专项实测。

## D30 · Photometry 首轮导入及算法选择（Session 16，2026-12-18）

用户明确新开分支开发专业光纤记录钙信号分析，参考 GuPPy。以稳定通用平台 df7da66 创建 codex/photometry；本轮只实现 v0.2 §13 Session 16，保留 D19、D22、D29。

- 实际克隆 GuPPy v1.3.0 commit 7b79b947c3b63014aa4958b44295df3cf9c0fee0，核查 GPL-3.0、readTevTsq.py、preprocess.py、computePsth.py。当前 main commit 05e9c24e13d2d4dafaf5a8cbb80cbc7652189b47 采用 BSD-3-Clause，2.0 仍是 beta，默认 IRWLS 拟合与旧版 OLS 有别。参考论文 DOI 10.1038/s41598-021-03626-9，采用独立实现策略。具体验证证据、拟用公式、参数、数值基线见 [Photometry 指南](./photometry.md)。
- 专业节点注册使用原 FunctionLibrary，默认目录组合在 function_library.py。内置模块 photometry.py 实现 File reference、CSV to Wave、CSV to Events，类别 Photometry/Import 和 Builtin/Photometry 索引。CSV 兼容 GuPPy 选列和稀疏采样率元数据，也允许宽表、自定义时间列、s/ms/us 和明确采样率生成时间轴。复用 Wave 的 dtype/均匀时间栅格校验，不为设备默默补齐或重采样，不逐列独立删除缺失样本。输入时间原点保留。
- 标准通用 EventSeries 保存 float64 秒时间戳和名称、动物 ID，支持空序列及同时间点重复事件。非递减、有限、单维校验，稳定指纹、独立快照、D29 磁盘映射、Group、项目及 .sfobj data-only 序列化。复用数组表格预览，无专用调度器。EventSeries 需要新版解码器，已有格式及 Wave 兼容。
- 合成文件和示例项目供端到端复现。实际通过 284 项自动回归、真实 Python 桌面管道、Python 自定义节点事件输入/输出、缺 CSV 保留旧结果、Codex 六工具、构建与依赖核查。详见[实测记录](./session16-test-output.txt)。未运行 GuPPy 本体、未验证真实实验文件、未开始 Session 17 信号处理；下一轮需按用户授权进行。

## D31 · Photometry 核心信号处理（Session 17，2026-12-18）

用户明确进入 Session 17，仍在 codex/photometry，保持 D19、D29、D30 与稳定 main。

- 引入 SciPy 1.18.1（BSD-3-Clause 及 bundled licenses），已实际解析兼容 wheel scipy-1.18.1-cp314-cp314-win_amd64.whl，其运行依赖 numpy>=2.0.0,<2.8，当前 NumPy 2.5.3 满足。pyproject.toml scientific extra 与 requirements-scientific.lock 精确锁定，本机 pip check 通过。SciPy 按节点调用惰性导入，无通用核心新依赖。环境摘要因安装包改变，旧脚本契约依照 D22/D27 重新审核注册，数据-only 项目结果仍可查看。
- photometry_processing.py 独立实现 10 个普通节点。GuPPy v1.3.0 参考裁剪、双向移动平均及 OLS（不使用实验版 IRWLS 默认）、ΔF/F 百分比和全段、开区间基线、MAD 三种 Z-score。新增 SOS Butterworth 低通和 Kaiser FIR polyphase 整数因子降采样。时间原点与标签保留；参考配对校验样本数、采样率、全时轴、单位及已知动物 ID。OLS 中心化/缩放及分块矩积，发布可查看的拟合 Wave 与系数，ΔF/F 独立节点校验正分母、相对数值下限及用户阈值。
- 无参考漂白采用可选 Savitzky–Golay 平滑、非负 offset/amplitude 与正 tau 的 scipy.optimize.curve_fit（以 elapsed/时长和信号幅度归一化），明确拒绝不可辨识近乎平坦衰减及非有限拟合。该物理约束与 GuPPy v1.3.0 的无约束初始值拟合有别，不声称普遍适用。
- GuPPy 公开教程的真实双通道 CSV 每路 418,091 点，时钟存在最大约 0.00845 样本网格残差，严校验拒绝。新增 CSV to regular-grid Wave 作为显式选择，按用户 <0.5 样本的最大误差容差校验全部时间点，保留数值与首时刻，输出最大偏差，不做插值、删除或静默重采样。默认 0.01 样本，既有 CSV to Wave 契约和严格行为不变。启动瞬态导致未经裁剪的拟合基线出现非正值；按 GuPPy 文档显式 Trim warm-up 一秒后验证成功，事件时间保留原采集时钟。
- [算法参数与数据基准](./photometry.md) 和 [命令输出](./session17-test-output.txt) 记录合成及真实数据验证：ΔF/F 最大绝对误差 3.73e-14，417,073 点/路，11 节点实际 DAG 保存/恢复，三种 Z-score 均达逐点误差容差。无参考模型在该真实信号上拒绝近乎平坦衰减。295 项回归及实际桌面 Python 管道、构建通过。真实 GuPPy GUI 应用未运行；不宣称生物学真值或所有设备支持。未进入 Session 18。

## D32 · 事件对齐、PETH、热图与个体统计（Session 18，2026-12-18）

用户明确进入 Session 18，继续 codex/photometry，复用 D30/D31 Wave、EventSeries 和通用 DAG。核查 GuPPy v1.3.0 7b79b947 的 readTevTsq.py TTL 读取、computePsth.py rowFormation/baselineCorrection/helper_psth 以及 create_Df 旧版均值及误差公式，按照 v0.2 §11.3 独立实现。无新增依赖。

- Extract TTL events 提供阈值、滞回、上升/下降边缘与可选开头高电平；获取实测采样点时刻。Align events 以采集时间轴寻找最近样本（等距选较早），正的前后秒数半样本向上取整，时间列 k/Fs 精确经过零。最低间隔默认 0，正值去除与上次接受事件过近的事件。drop 默认排除不完整窗口，pad 补边 NaN，所有被排除时刻单独 EventSeries。记录外事件均排除。GuPPy 旧版 rowFormation 与时间轴计算存在一位样本/端点偏移，本版用正确采样中心和相对时刻。逐试次基线采用半开 [start,end)，缺完整基线的试次排除，避免将不完整基线作为有效数据。
- PeriEventTrials 标准类型保存相对时间、完整二维矩阵、原事件与实际采样中心时刻、采样速率、动物/通道/单位/事件名及基线校正语义；MeanSEM 标准类型保存相对时间、mean、sem、逐点 n、trial_count、level=individual 和相同解释标签。逐点有效 n，样本标准差 ddof=1 / sqrt(n)；n=0 均值及 SEM 为 NaN，n=1 SEM 为 NaN。GuPPy v1.3.0 采用总体标准差和总试次数，本版统计规则遵循 v0.2 §11.3。两种对象支持 data-only 编解码、Group、稳定指纹、磁盘映射、独立导入导出和用户 Python 节点；不向专业数据类型附加生成元数据。
- 基于 D28 注册 photometry.heatmap 与 photometry.mean_sem 两个可信前端组件。热图保留按序显示和零时刻，灰色缺失、颜色范围与源事件/采样偏差提示；最多 64×128 显示单元。MeanSEM 绘制均值及仅 n≥2 的误差带，最多 256 个显示点，保留零和两端。直接针对已存对象产生只读有界 JSON，另提供 PETH heatmap 普通节点。完整矩阵和曲线为标准数据对象独立保存。预览采样不改变计算或数据。
- 合成测试及实际 GuPPy 公开样例（D31 双通道与同一公开 TTL 文件）完成：5×5088、2912 个 NaN、有效 n=4–5、最近中心最大误差 0.0004848761245170863 s。drop 保留 4 个完整窗口，排除最后的 410.86189556121826 s。独立 NumPy 计算基线/均值/SEM 最大误差分别为 8.88e-16、1.33e-15、2.22e-16，真实 17 节点流程及保存重开通过。308 项回归、实际桌面 Python 管道、前端渲染测试、构建与 Codex 六工具通过。[参数与方法](./photometry.md)，[记录](./session18-test-output.txt)。未运行 GuPPy 应用本体，未重复图形窗口交互；Session 19 多动物统计待用户授权。

## D33 · 多动物等权统计、AUC 与峰值（Session 19，2026-12-18）

- 按用户授权实现 v0.2 §11.3。核查 GuPPy v1.3.0 commit 7b79b947 的 [helperPSTHPeakAndArea 与 averageForGroup](https://github.com/LernerLab/GuPPy/blob/7b79b947c3b63014aa4958b44295df3cf9c0fee0/GuPPy/computePsth.py#L401-L582)，GPL-3.0（D30），依据公式独立实现，无新依赖。旧版 AUC 使用样本索引间距 1 且截断右端点；本项目采用真实秒轴、包含两端的窗口和线性边界插值，积分单位为信号单位·s。支持 max/min/absolute（带符号），并列峰取最早时刻。
- Group MeanSEM 每行一只动物的个体 mean，逐点对有限值等权，SEM=sample SD/sqrt(n)，n=0 均值和 SEM 为 NaN，n=1 SEM 为 NaN。时间栅格形状相等、采样率相对容差 1e-6、时刻绝对容差 1e-6 样本，单位、信号名称、通道、事件与 baseline_corrected 一致。ID 去首尾空白，已知 ID 重复拒绝；缺 ID 须明确将 confirm_independent 设为 true；组结果不可作为单动物输入。存储 group-level MeanSEM 的 subject_ids 与完整 individual_data，trial_count=null，旧个体布局及指纹保持兼容。
- PETH AUC and peak 输出所选曲线的 AUC、峰值、峰时刻，窗口含缺失明确失败。Animal AUC and peak 逐只动物计算，保留缺失行 NaN、4 个可复用标准 Group 输出（ID/面积/峰/时刻），并给出各指标有效动物 n、均值及样本 SEM 的 DisplayData。组曲线的峰与平均动物峰分别定义。表和点图最多显示前 64 只，统计使用全部有效动物。Group PETH 保留完整个体均值，不携带处理溯源。
- 319 项回归、已有 Session 18 项目零执行打开、3/8/15 试次合成动物独立导入后仅执行 4 个新节点、保存恢复和原生 Python 桌面管道通过。GuPPy 公开单动物真实数据指标与独立计算一致；实际多动物原始实验数据尚未验证。详见 [指南](./photometry.md)、[测试记录](./session19-test-output.txt)。Session 20 待授权。

## D34 · 千奥星科单色与三色 TDMS 导入（2026-12-19）

- 用户指定的独立导入专项，复用 FileObject、Wave、原生参数封装和多输出原子提交。两个普通函数注册在 Photometry/Import，并加入 Builtin/Photometry 清单。单色采样率默认 50 Hz 可调，按名选择 TDMS 通道，默认 `未命名 1`。三色固定 40 Hz，从任一路文件按末尾 Cal470/Cal405/Cal580 及相同文件名前缀定位同目录三路、以一致顺序输出三个命名 Wave。缺失文件或通道不唯一时报错；时间轴按仪器采样率从 0 秒生成，原始信号未经变换。样本真实三色文件记录的 `wf_increment=1.0` 与用户指定仪器频率不同，遵循用户给出的 40 Hz。
- 使用 [npTDMS 1.14.0](https://pypi.org/project/npTDMS/1.14.0/)（LGPL-3.0-only，纯 Python wheel，运行依赖 NumPy），按其 [TDMS 读取接口](https://nptdms.readthedocs.io/en/stable/reading.html)按需读取目标通道，已在本机 CPython 3.14.7 / NumPy 2.5.3 安装并锁定。保持核心无科学依赖启动，TDMS 库在显式调用时导入；未来分发需保留 LGPL 许可及相应义务。环境摘要改变，外部 Python 脚本的既有注册契约可能需重新审阅。未开始 Session 20 或 FP01。
- 实测单色 39,297 点（末点 785.92 s）、三色每路 432,684 点（末点 10,817.075 s），数值及生成时间轴逐点一致。三色的三个不同输入路径均得到完整三路 Wave。完整项目保存重开零执行，独立对象往返及缺文件保留旧结果通过。322 项回归，原生窗口未人工复测。[实测记录](./session-tdms-test-output.txt)。

## D35 · 统一 Wave 有效性掩码与 FP01（2026-12-19）

- 用户批准兼容方案 A。Wave 仍为通用单一类型，增加可选布尔 valid_mask（True 有效、无效样本以 NaN 表示）。完整有效掩码规范化为 None，保持旧完整 Wave 的两数组文件格式、类型和指纹。含缺失 Wave 保存第三个标准 NPY，校验形状、dtype 与有效值；持久化只读、内容指纹含掩码、坏段预览断线。保留原严格构造及 CSV 导入，增加缺失保留入口，并使 TDMS 支持缺失数据。
- 按实际 NumPy masked_invalid 和 GuPPy artifact_removal/compute_psth 源码设计；GuPPy 05e9c24e13d2d4dafaf5a8cbb80cbc7652189b47 BSD-3-Clause，NumPy/SciPy 使用已有锁定版本。所有计算采用 NumPy/SciPy 公开 API，无新增运行依赖。旧有限数据计算保持，未适配的节点拒绝缺失，Slice/Trim 保留有效性，Align events 在中心无效时排除，在 pad 下保留外围缺失。
- Q01–10 使用普通节点、显式掩码与授权区间，Group[Array] 组合坏段。掩码 Array 本身没有采集时钟，需由同一 Wave 分支连接。333 项自动回归、四份原项目零执行重开和真实公开 GuPPy 记录数值交叉对照通过。桌面人工验收与真实运动标签验证待补。见 [FP01](photometry-fp01.md) 和 [测试记录](photometry-fp01-test-output.txt)。

## D36 · 稳健参考通道与双指数漂白（2026-12-19）

- 用户要求暂缓所有算法统一 NaN 适配。FP02 的 Tukey/Huber 和双指数拟合沿用 require_complete；ΔF 逐点传播输入无效位置。源码核查 GuPPy 05e9c24... 的有效 chunk 拟合及 NaN 回填，statsmodels v0.14.4 的联合缺失行删除及 SciPy curve_fit 的 nan_policy；pyPhotometry 源码无独立缺失分支。细节见 [FP02](photometry-fp02.md)。
- Tukey 默认 4.685、可调为 Keevers MATLAB 作者建议 1.4；Huber 默认 1.345，中心化加权线性求解、残差中位数中心 MAD、显式收敛失败。与 statsmodels RLM 默认中心 0 的 MAD、MATLAB robustfit 杠杆校正差别明确。双指数参考 pyPhotometry ba908a6447477b2cbabf3f2096c881d5035227d8（GPL-3.0，阅读方法，未复制源码；其固定时间边界与降采样政策适用场景不同），使用既有 SciPy 独立有序 τ 约束和数值可辨识性检查。原有 OLS/单指数/ΔF/F 接口保持，未新增依赖。
- 独立 IRLS 与 curve_fit、5 项新增测试、338 项自动回归、21 节点新对照示例和四份旧项目零执行恢复通过。真实单动物数据稳健回归已验证，双指数不可辨识时拒绝发布结果。桌面人工操作未验收。见 [测试记录](photometry-fp02-test-output.txt)。

## D37 · FP03 动态基线、滚动标准化和 Trial Z（2026-12-19）

- 对照 GuPPy v1.3.0 modified Z、GuPPy 新版 compute_psth、Najafi Lab DffTraces.py（c24ed2a...）、锁定 NumPy/SciPy 与 pandas v2.3.3 源码。Najafi Lab 的 rolling percentile 60 s/10% 实现用离散秩、反射边缘及中位数补 NaN，本项目遵循 N02–05 的完整居中窗与线性分位，复用 SciPy 一维 rank_filter 做相邻秩插值和中位数，NumPy 分块准确窗口均值/标准差与 MAD。无新增运行依赖或外部代码移植。
- N02–05 完整 Wave 输入，输出全时间轴有效性掩码，边缘无有效数据，离散度零仅使 Z 无效。N06 指定闭区间基线普通 Z，排除缺失/零尺度行，保留原行号和均值/SD 诊断；复用 PeriEventTrials。N07 为连接基线节点，已有 Delta F/F (%) 局部支持两个 Wave 有效位置交集；有效分母下限和原完整输入结果保持。用户要求暂缓全面 NaN 适配，其他算法保持原状。
- 344 项回归、独立窗口试次计算、真实公开 GuPPy 数据与合成慢变/瞬变保真比较、两板 13 节点新示例和六份项目重开零执行通过。人工桌面验收待补。见 [节点说明](photometry-fp03.md)、[实测](photometry-fp03-test-output.txt)。

## D38 · FP04 自发瞬变检测与形态（2026-12-19）

- 核对实际 GuPPy v1.3.0 findTransientsFreqAndAmp.py（GPL-3.0）及 05e9c24... transients.py（BSD-3-Clause）。仅在验证命令中执行已核查的纯 processChunks 函数，生产独立实现。按原采集时钟处理连续有效段和窗口拥有范围；跨有效窗使用全段局部极大比较，严格阈值、平台中点、得分优先且同分取早、正负独立。SciPy prominence/curve_fit/trapezoid 使用已有锁定依赖，无新增依赖。
- 现有持久化 codec 不支持结构化 dtype，依原需求采用普通固定 15 列 float64 矩阵（0 行合法）及 EventSeries，不新增核心类型。额外二维布尔排除掩码，单方向有效时长用样点计数/f，双向统计取同时有效区域。完整数据输出不截断，DisplayData/前端表为 64 行只读预览。边界未闭合时仅保留可计算幅度/突出度，其余形态标缺失；相邻重叠事件谷分割标记。保持其他节点 NaN 契约。
- 352 项自动回归通过。真实 GuPPy 两级阈值逐点一致、原160 峰全包含，跨窗新增1峰；合成正负峰、峰形、时间及频率的独立验收通过。七份项目零执行恢复及新 15 节点示例，人工桌面操作待补。见 [FP04 文档](photometry-fp04.md)、[测试记录](photometry-fp04-test-output.txt)。

## D39 · FP05 逐试次响应指标（2026-12-19）

- GuPPy 05e9c24e13d2d4dafaf5a8cbb80cbc7652189b47 峰值/AUC 使用半开索引与可选真实秒轴；Pyfiber 589d97a6... 在每事件 pre/post 区间使用真实时间 Simpson 积分。阅读实际源码（Pyfiber GPL-3.0）并独立实施。复用 Session 19 闭合分析窗、端点线性插值、真实时间梯形、峰并列早时刻；T03 正负面积按过零点分割（负值保留符号）。可选半开基线窗逐行去均值，与项目原有基线语义保持。
- ResponseRecords 使用标准可存储 tuple[str,str,list[str],list[str],numpy.ndarray]，保留 subject_id、event_name、列名/单位及完整数值矩阵（原试次行号、事件时间、中心时间和指标/有效性）。不新增核心数据类型。全无效/空结果保留；所需窗口或基线缺失行 NaN，范围外无关缺失允许。单动物曲线单独节点，拒绝组均值输入；既有动物等权原则不变。
- 359 项自动回归、GuPPy 真实四试次原函数匹配采样窗峰/面积误差0、非整点面积分割误差4.44e−16、新旧项目零调用恢复通过。人工桌面操作待补。见 [FP05 文档](photometry-fp05.md)、[实测记录](photometry-fp05-test-output.txt)。

## D40 · 首个公开源码预览（2026-12-25）

- 用户授权发布到其 GitHub 公开仓库，并委托名称、README 和版本。保留应用名 ScientificFlow，仓库命名为 scientificflow。Git 标签和前端版本采用 0.1.0-alpha.1，Python 包元数据采用等价的 PEP 440 版本 0.1.0a1。
- GitHub 主分支以当前源码快照为起点，包含 FP01–05，测试记录中的本机用户路径已匿名化。运行环境、生成产物、私有实验数据及本地 Git 历史保存在本机。首发内容为源码和构建说明。现阶段公开查看源码，暂不新增开源授权，第三方依赖沿用各自许可。
- 发布不改变现有架构、文件格式与科研算法。详见[发布验证](release-v0.1.0-alpha.1-test-output.txt)及 [GitHub Release](https://github.com/ifcq/scientificflow/releases/tag/v0.1.0-alpha.1)。
