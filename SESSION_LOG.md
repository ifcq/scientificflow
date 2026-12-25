# ScientificFlow · Session 开发记录

本文件按会话追加简要记录；详细实现、真实命令/输出、风险和许可证分别见
[PROGRESS](./docs/PROGRESS.md)、[DECISIONS](./docs/DECISIONS.md) 及 `docs/session*-test-output.txt`。
只记录经验证的事实，不能把实验/方案或尚未测试的功能写成正式完成。

| 日期（Asia/Shanghai） | Session | 变更与验收 |
|---|---|---|
| 2026-12-10 | 01 | 比较 marimo/FuncNodes 等与显式 Python DAG；独立实验验证手动执行、旧结果、对象数据独立与停止边界，16 项实验通过。确定 D01–D06。证据：[日志](./docs/session01-test-output.txt) |
| 2026-12-10 | 02 | 初始化本地 Git、正式包和运行入口、环境锁定；Python 两函数真实调用链，5 项基础+16 实验=21 项通过。离线 wheel 构建/干净环境运行。证据：[日志](./docs/session02-test-output.txt) |
| 2026-12-10 | 03 | 正式注册器、类型和具名端口、独立实例、Required/Configurable/Fixed、完整多输出、自定义数据/NumPy 基本协议。20 基础+1 NumPy+16 实验=37 项通过。证据：[日志](./docs/session03-test-output.txt) |
| 2026-12-10 | 04 | 正式单板 DAG、稳定拓扑、按需显式执行、结果与状态、语义摘要、原子多输出提交、最小执行快照和停止门禁；40 基础+3 NumPy+16 实验=59 项通过。证据：[日志](./docs/session04-test-output.txt) |

## Session 05 · 2026-12-11 · 已完成

**目标：** 原创 Linear 风格 Web 画板及右侧函数库，真实 UI 搭建并运行三节点流程、拒绝错误类型/环路。

### 实施

- 前期网络受限，先完成框架无关 `BoardEditor`，7 项新集成测试；用户选择 B，坚持 React/TypeScript/React Flow 与 FastAPI，随后在本机可信镜像完成安装。实际核验 npm lock、Python 依赖、pip check；不采用替代框架、不关闭证书验证。
- 增加 `frontend/`（真正 React Flow 自定义节点、参数控件、连线及视图）、`scientificflow/web.py`（同源 FastAPI 传输）、`requirements-web.lock`、`tests/web/test_web.py`。
- TypeScript 与生产构建通过；提供只绑定 127.0.0.1 的 Uvicorn 启动入口。用同源令牌与精确命令字段约束，不执行浏览器传入任意代码。修正系统主题导致的画板配色不一致。
- 保留 D01–D12；D13 为阶段性适配和阻塞记录，D14 记录恢复原方案及实际版本与许可。

### 验收

- 69 项自动测试全通过（47/3/3/16）；离线 wheel 实测内嵌 Web 静态资源。
- 用户确认 `http://127.0.0.1:8765/` 正常；Edge 真正 UI 点击放置 n5/n6/n7、连线、Run Scale 获得 20；改 7 后保留 20 Stale，再运行得到 40 Current。str→int 与环路均被拒绝，链接数不变。拖动节点不使结果过期，检查详情及搜索也通过。
- 原有用户节点 n1/n2/n4 保持其未运行/原参数状态。新三节点为本次演示测试；当前尚不能保存业务画板。

证据：[阶段探测日志](./docs/session05-test-output.txt)、
[完整构建/自动化日志](./docs/session05-resolved-test-output.txt)、
[真实浏览器验收](./docs/session05-browser-acceptance.txt)。

### 交接

按用户建议约定根目录 AGENTS、PROJECT_STATUS、SESSION_LOG、HANDOFF 四文件的长期维护职责。
下一 Session 06 做数据-only 结果对象、只读检查器、独立复制/导入/导出；详见 [HANDOFF](./HANDOFF.md)。
**未自动启动 Session 06。**

## Session 06 · 2026-12-11 · 功能/自动验收通过，真实浏览器待补

**目标：** 最小结果对象与只读检查器、独立复制和 data-only 导出/导入，原分析零隐式调用。

- 增加 `scientificflow/result_objects.py`：闭合类型描述、限量纯数据预览、ZIP_STORED JSON + NPY（禁止 pickle）、严格大小/成员/类型/NPY 头和长度校验；保留标量准确内容、Group 顺序及数组 shape/dtype/内容。仅支持标准定长非结构化数组；未知类型预览降级/磁盘导出拒绝。
- Graph 增加独立存储的 Data source，单输出 result、无输入参数，立即 current，Run Node/All 都跳过。复制/打开旧结果不调用原函数，明确区分未成功与 None；导入不加载原函数或自定义类型代码。BoardEditor 和 FastAPI 同源 API 接入；前端节点结果检查、分页/逐层预览、复制到画板、实际浏览器下载/文件选择上传已实现。
- 新增 7 个基础、4 个 NumPy、3 个 Web 用例。新进程无生产者恢复并显式运行消费者得 15；旧生产值 3 保留于错误后，复制 None；数组 400×500 预览只 8×8；导入大矩阵后下游强制启用写入也只改副本。
- TypeScript/Vite 生产构建，54 基础 + 7 NumPy + 6 Web + 16 实验 = **83 项唯一测试通过**；Web venv 日常环境未装 NumPy，5/6 实测、1 跳过；使用同 ABI 已安装的 NumPy 2.5.3 临时添加用户 site 路径在同一 venv Python 再测全部 6 通过。未修改环境配置或伪造安装；pip check 通过。日志：[实际构建/测试](./docs/session06-test-output.txt)。
- 隔离端口 8767 的 Uvicorn 曾显示已运行；实际 Edge 导航超时，工具进程安全审查因未授权、与项目无关的 Visual Studio HTTPS 遥测终止；未绕过。等待用户本机另开 8766 验收新版实际 UI；不停止旧 8765 或触碰旧画板，未声称新版浏览器测试通过。

决策 D15；未更改 v0.2 原基线及 D03/D04。此轮留在 Session 06，先补浏览器验收，再由用户明确授权 Session 07；详见 [HANDOFF](./HANDOFF.md)。

### Session 06 补验收与界面修整 · 2026-12-11

- 用户实际在项目 .venv 安装锁定 NumPy 2.5.3、启动 8766。Edge 实际操作新建 n4，Run 得 2，Apply 7 不运行旧 2 标 Stale/Old；只读检查器显示 Old successful result retained。Copy to canvas 得 n5 Data source Current 无输入/运行；连接新 n6 Offset，显式 Run 得 5，报告 1 executed/1 skipped；原用户 n1–n3 保持未执行、无连线。
- 用户报告拖动释放后旧位置闪烁、偶发白色难辨光标、要求暗色模式。定位 useEffect 依赖 busy/选择变化时将展示位置投影回旧权威坐标；新增 layout.ts 草稿状态，提交确认/错误恢复原子清除对应草稿；新位置不会因无关视图/主题/选中更新回退。未引入第二个计算模型，布局提交仍是现有 Python move。
- 主题采用全局语义颜色变量、Light/Dark 切换、本地偏好记忆、React Flow forceColorMode 和网格/边/状态/检查器/控件同步；保留默认亮色。自绘本地 SVG 双描边箭头/移动/点击/连接光标，强制高对比模式使用原生光标。实际 OS 光标合成未由截图证实。
- 旧异步程序化下载等待事件超时且未取得文件，改为先准备 blob 再显式点击 Download .sfobj，避免依赖异步模拟点击的用户激活窗口；链接随快照失效回收。合成 array/group 样本已生成于忽略的 build/session06-ui。
- 新增 4 前端布局与 3 主题偏好测试，90 项全过（54/7/6/16/7，无跳过），TypeScript/Vite 和 pip check 通过，依赖锁和 v0.2 不变。真实新版回归时 8766 连接被拒绝，检查无监听；用户需重新启动 8766。不停止旧用户服务，不绕过审查。

当前 **Session 06 最终浏览器验收待补**，未启动 Session 07。证据：[浏览器步骤](./docs/session06-browser-acceptance.txt) · [界面修整测试](./docs/session06-ui-test-output.txt)，接续见 HANDOFF。

### Session 06 新版浏览器回归续验收 · 2026-12-11

- 8766 重新在线；用户已有 n1/n2 未改动。新 n3 Integer Input 运行 2，检查器类型/值正确。主题切到 dark，稳定后截图和 DOM 样式确认画板、节点、工具栏、库、检查器、按钮颜色统一；Export 准备 194 bytes blob，出现可点击的 Download .sfobj，实际点击，尚未确认磁盘保存。
- 暗色拖 n3 坐标 (567,92)→(947,53)；亮色切换保持、再拖→(599,61)；暗色切换保持、刷新后仍 (599,61)、Current 2、主题 dark，未重新执行。真实节点标题光标 computed CSS 本地 data SVG，fallback move；页面截图不含 OS 实际光标，不能证明用户原白色合成问题已完全消失。
- Apply 7 保留 Stale 2，Copy 得 n4 Data source 2；连接 n5 Offset，显式 Run=5（1 executed/1 skipped），实际暗色连线、旧结果、状态标签可读。未改变原 n1/n2。
- 文件上传测试通过实际 Import object 打开 chooser，但浏览器扩展拒绝 setFiles：未开启 Allow access to file URLs。未改权限或绕过。请求用户直接选择合成 array.sfobj、group.sfobj 和刚导出的标量文件；等待文件回导及数组/Group 浏览器证据。90 项自动测试（包括实际 ASGI 上传下载）仍通过，未启动 07。

## Session 07 · 2026-12-11 · 实现/自动与主要真实 UI 验收通过

- 用户明确要求下一步，确认 Session 06 手动导入/导出测试"还未测试"；保留未验收项，不冒充通过。按授权实施 07，不进 08。
- 新增 project_manager.py（.sfproject v1、独立 BoardEditor、同一 .sfobj 编解码器、严格验证/原子打开、当前状态 clipboard、项目 epoch）；Graph capture/append_records 原子恢复和复制；BoardEditor 位置和 ID remap，FastAPI 同源板/项目 scope。保留旧/错误/None，缺函数占位 Unavailable 标准结果可查，原函数不加载/运行。
- 前端独立 tab/+Board/Rename、完整多选/复制/粘贴键与按钮、Save → Download .sfproject、Open 应用内替换确认、独立视口；原生 prompt 导致浏览器自动化阻塞，改应用内命名对话框并实测。原有界面修复与技术栈保留。
- 实测 63 基础+8 NumPy+7 Web+16 实验+8 frontend = 102 项全过无跳过。Windows 原子写入首次 os.link WinError5，改原生无覆盖 rename 后通过；覆盖须显式且坏文件/序列化失败保持旧文件。fresh process calls=0、缺定义仍可检查数组、ASGI 二进制 Open 实测；生成真实磁盘合成项目 4883 bytes 后 open_file 验证原板 Current5/副本 Stale5。
- 用户独立启动 8768。Edge 第一板 n1/n2 2→5，Shift 多选、Copy(2)、新板空、Paste n3/n4 Current2/5 及新连线；副板改 7 旧2/5 Stale，原板 Current2/5。Save 实际准备 4879 bytes，点击 Download；浏览器文件保存路径及 Open 尚未验证，既有 Edge 文件权限限制不绕过，已请用户手动打开。
- [测试日志](./docs/session07-test-output.txt)、[实际浏览器记录](./docs/session07-browser-acceptance.txt)、D17 [决策](./docs/DECISIONS.md)。仍处 Session 07，待补原生浏览器 Open 验收或用户明确接受该证据边界；Session 08 未开始。

## Session 08 · 2026-12-11 · 功能、真实 UI 及自动回归完成

- 用户明确继续原定 Session08，完成构建后实际启动独立 8769；不动旧服务、保留 S06/S07 原生文件往返未证实边界。
- 新增 scoped Subgraph（subgraph.py）：成员、类型端口内部边、边界和控制映射、DAG/目标单入验证。普通包装节点实际 Constant 与 raw 函数绑定，唯一参数对象；Graph 稳定签名和实际运行快照跟随该本地 Constant。展开/折叠不执行、不使结果过期；外部同型输入覆盖本地，禁用编辑，断开保留原值；Fixed 无外部控制。保存 .sfproject v2 展开标志，读 v1；复制保留展开布局、实例和结果独立。
- Group 8 基础操作、稳定闭合组工厂 ID 和固定类型/数量、空 Group、顺序及嵌套；基础 Constant、数值列表/比较/四则；NumPy 数组转换。Wave 最小单通道有限实数 signal、均匀秒时间、正 Hz/单位/标签及切片；标准 .sfobj wave 数据-only (NPY signal/time)，Group[Wave]、结果/分支隔离、稳定指纹、≤256 点只读预览。
- 前端 Group operations 类型/arity 对话框、原位参数子图和旁路提示、Wave SVG 只读图；无第二调度器、不新增依赖。
- 117 项无跳过：72 核心、13 NumPy、8 Web ASGI、16 实验、8 frontend（比 07 新增 15 项）；TypeScript/Vite build、pip check 成功。非阻塞模块指令/JS 体积提示如实记录。实测打开 Session07 v1 项目，生成 build/session08-ui/wave.sfobj、group-wave.sfobj、acceptance.sfproject；v2 实际保存重开恢复两板、展开、Group[int] (2,9) 与 Group[Wave]，Run All 零执行节点。
- 8769 实际 Edge：Integer Input 2 → Offset 默认 5；展开 const:amount 和 raw/边界，7 Apply 后旧5 Stale，折叠仍7；外接 amount 后本地7保持、边被旁路、Run 4；Group[int] 两成员 [2,4]、成员2详情 4；独立画板列表→数组→Wave 4 samples/4 Hz/0.75000 s，实际浅/暗 SVG 预览均可读，最后恢复原浅色偏好。长节点可 Fold/Fit view 操作。没有执行文件选择，不冒充原生文件回导通过。
- 证据 [测试](./docs/session08-test-output.txt)、[浏览器](./docs/session08-browser-acceptance.txt)、[D18](./docs/DECISIONS.md)。本轮不实现任意复合编辑、高级执行、正式绘图、专业算法；**Session 09 尚未开始，等待明确下一步。**

## Session 09 · 2026-12-11 · 实现/自动回归完成，浏览器验收待补

- 用户明确授权 Session09，且特别要求“运行期间节点是不允许修改参数了，也不能更改节点连接了，相当于运行期间是一个锁住的状态”。记录 D19 和 AGENTS #7，不修改 v0.2 原基线 SHA。运行、暂停/Step 等待、授权等待、Stop 未结束，全项目锁定；完成才可编辑，没有后台延迟参数应用。
- Graph 增多目标稳定计划、一个 Condition 和同一 worker 状态机（running/pausing/paused/awaiting_authorization/stopping/idle）、逐实际节点 Step、暂停和恢复、可取消等待，保留原原子提交/缓存/分支隔离。后端 Graph/BoardEditor/ProjectManager 拒绝编辑，ASGI 409；前端锁定控件和显示 Editing locked，结果查看、缩放平移及切板查看保持。
- FunctionDefinition.effect 声明及按本次真实调用一次性批准，展示冻结实参，nonce+节点精确匹配，Stop 拒绝和重放均无副作用调用；ExecutionReceipt data-only 可作顺序依赖。同步调用需要效果授权时失败不运行，不做任意 Python 沙箱；外部效果不可回滚。项目 .sfproject v3 存 effect 定义契约，读取 v1/v2，纯签名不变，授权不保存。
- 130 项无跳过（79 核心、13 科学、10 ASGI、16 实验、12 Node），构建和 pip check 通过。新增 7 核心、2 ASGI、4 frontend；两个旧运行中编辑测试更新为新锁定约束；原实验历史未改。实测原 v1/v2 文件恢复旧状态与展开且零调用。
- 用户确认启动 8770 独立合成验收服务，测试模块仅有等待和内存 receipt；Edge 打开本地页面时自动审批因额度上限被拒绝，未执行浏览器操作且不绕过，已请求用户手动验收 Step/锁定/Resume；浏览器真实观察尚未取得。旧 8769 等未停止。具体手工用例和证据：[测试日志](./docs/session09-test-output.txt)、[浏览器](./docs/session09-browser-acceptance.txt)、[D19](./docs/DECISIONS.md)。
- **不开始 Session10**，先补验收或用户明确接受自动回归证据边界，再按 HANDOFF 接续局部流程模板/快照、外部输入封装与显式实例定义更新。

### Session 09 补验收 · 2026-12-13

- 用户确认未手动验收。Edge 访问 8770 首次拒绝连接，随后超时。自动审批拒绝未获授权的 Visual Studio 遥测外连，终止验收进程。没有重试该外连或修改系统设置。
- 实际复现准备输入副本时请求暂停却执行了函数。修正 Graph 的暂停检查位置，增加线程同步用例，暂停期拒绝断线、Resume 后目标执行一次。已挂载参数控件保留未提交草稿，运行期展示冻结值。端口禁用起止连接并显示无障碍锁定状态。
- 直接静态渲染生产节点、工具栏及授权对话框，新增 4 项前端测试。合计 135 项自动测试全部通过，构建成功。自动审批在最后的 pip check 阶段因同类外连终止回归进程，未取得该项结果，已只读核对 15 个锁版依赖目录。见 [回归日志](./docs/session09-lock-regression.txt) 和 [浏览器记录](./docs/session09-browser-acceptance.txt)。
- 真实浏览器交互、主题和拖动仍待验收，未进入 10。

### Session 09 版本审查 · 2026-12-13

- 135 项既有测试、TypeScript 类型检查及 pip check 复跑通过。额外探针复现自定义函数元数据影响项目重开、后台 SystemExit 后状态错误、浮点列表失去编辑能力，另记录 Wave 漏峰及大画板性能。见[审查与复现记录](./docs/session09-review.md)。
- 只更新审查和接续文档。未修复代码，未做真实浏览器验收，未开始 Session 10。

### Session 09 审查修复与优化 · 2026-12-13

- 统一元数据校验、处理后台 SystemExit，恢复长列表编辑。改进 Wave 预览和大时间起点校验、结果一致性、单步防重放、跨板草稿、批量移动/删除、自动放置、授权面板与大画板性能。600 节点链重开中位耗时 1.735 → 0.432 秒。
- [152 项回归、构建、pip check](./docs/session09-review-test-output.txt)通过。浏览器未授权 8773，合成服务已关闭，保留交互待验项。[客户端可行性评估](./docs/session09-desktop-options.md)仅为方案，未改架构，未进 10。

### Session 09 补充 · Windows 桌面客户端与选区编辑（09.5）

- 按用户要求更新 [D21](./docs/DECISIONS.md)，双击根目录 ScientificFlow.lnk 启动 WinForms/WebView2 与本机 Python，桌面路径无需 HTTP。新增节点及内部连线框选、单独框线、右键菜单、剪切和批量断线。保留 D19 全项目编辑锁。
- [163 项回归、构建与监听检查](./docs/session095-test-output.txt)通过。[原生窗口](./docs/session095-desktop-acceptance.md)验证了 Step/Resume 得 20、选区移动与编辑、项目重开、独立对象导出和导入。慢调用停止与授权弹窗仍待桌面实测。开发版依赖项目目录，未制作安装器，未进入 Session 10。

### Session 09 补验与需求对照（2026-12-14）

- 独立桌面验收版通过 10 秒慢调用 Pause/Resume/Stop、拒绝/一次批准/重跑重问、切板只读和待授权退出。新增两项真实管道测试，[165 项回归与构建](./docs/session09-desktop-review-test-output.txt)通过。
- [客户端审查](./docs/session09-desktop-review.md)记录窄窗口 Stop 和弹窗键盘焦点缺陷及两项优化，未改产品行为。[GraphNotebook v0.1 逐条对照](./docs/session09-graphnotebook-gap.md)列出最低场景及 R09/R11 规则冲突。保持现有基线，未进入 Session 10。

### Session 09 补充，Python 节点全库验证（2026-12-14）

- 修复窄窗口控制入口、授权焦点、运行期导出、未提交参数保存与退出提示，独立桌面验收通过。保持仅显式执行。
- [四画板示例](./examples/Python-workflows.sfproject)已由正式客户端打开核验。全库 24 个 Python 定义和 8 种 Group 操作均经后台执行和保存恢复验证，另测失败重试和分支隔离。[170 项回归与构建](./docs/session09-python-test-output.txt)通过。暂缓 R，未进入 Session 10。

### Session 09 补充，可信 Python 文件与独立进程（2026-12-14）

- 按用户要求继续 Python 优先路线。桌面新增 Load Python script 和 Run log。可信单文件独立注册、自定义函数一次一进程、重开可查看标准结果、同契约重新关联，运行时摘要仅用于外部节点。新旧客户端并排构建，旧窗口保留。
- [179 项测试及构建](./docs/session09-isolated-python-test-output.txt)通过，16 MiB 数组的 tracemalloc 项目导出峰值 66.01 → 34.01 MiB。[D22](./docs/DECISIONS.md) 与[示例指南](./docs/python-nodes.md)记录限制。未改缓存基本规则，未进入 Session 10 或接入 R。

## Session 10 · 局部流程与实例版本（2026-12-14）

- 用户指定进入 Session 10，明确不做权限沙箱。保留可信 Python 进程、脚本加载确认和 D19 的运行锁与单次副作用授权。R 暂缓。
- 实现模板、局部快照、跨界数据源及右键 Copy snapshot，导入时校验并追加。显式版本更新仅影响选中实例。修复恢复配置值意外替代缺失外部输入，以及快照错误修改无关分支签名。
- [196 项回归、构建和原生窗口记录](./docs/session10-test-output.txt)通过。快照 2 → 5 → 20，Run all 跳过三项。另存模板并跨板导入后无结果，保留两条连线。真实脚本升级有集成测试，未做生产窗口升级点击。见 [D23](./docs/DECISIONS.md) 与 [进度](./docs/PROGRESS.md)。未启动 Session 11。

## Session 11 · 复合节点（2026-12-15）

- 采用 [D24](./docs/DECISIONS.md)。复用 Subgraph、Constant 和单一 Graph，支持框选组合、原位展开、端口配置、嵌套、解组、库模板及项目/选区往返。失败或停止保留上次完整对外输出。
- [214 项自动回归与桌面实测](./docs/session11-test-output.txt)通过。验证内外编辑同步、2 → 7 → 28、解组后 0 执行 3 跳过。修复展开边框越界、自连接和下游快照带入未发布结果。Ctrl+G 在本机被 Game Bar 截获，按钮可用。已提供[双板示例](./examples/Compound-demo.sfproject)。未进入 Session 12。

## Session 12 · 循环与条件结构（2026-12-15 至 12-17）

- [D25](./docs/DECISIONS.md) 实现 For Each、For Range 次数模式与 If/Else 的局部 DAG、可视化边框、结构编辑器、有序多输出和整体提交。保存与恢复支持 v6，保留旧格式读取。修复只服务于未选分支的上游仍执行或阻塞计划、拖入 Else 落到 If 的问题。
- [236 项自动回归和桌面记录](./docs/session12-test-output.txt)通过。桌面实测创建、接线、分支切换、保存和重开。两处循环输出分别为 [3,4,5] 和 [6,7,8]，重新运行全跳过。提供[示例项目](./examples/Control-frames.sfproject)。桌面标题在全跳过后也可能显示星号。尚未进入 Session 13。

## Codex 画板接入专项（2026-12-17）

- 按用户意见精简控制流，采用外部 Codex 客户端与 ScientificFlow 的项目级 MCP 工具。默认不共享，开启后可在同一画板读取结构、查询函数、批量编辑和提交 Python 草稿。保留显式运行、单次副作用授权及脚本审阅。见 [D26](./docs/DECISIONS.md) 和[试用步骤](./docs/codex-board.md)。
- [250 项自动测试、构建和真实工具联调](./docs/session-codex-test-output.txt)通过。实际 Codex CLI 与桌面 Python 子进程完成 6 项编辑，显式运行得 2、7、28。原生窗口检查了 Codex 开关、共享说明和取消。未代用户启用共享、确认信任或发起模型对话。未进入后续 Session。

## 文件节点库专项（2026-12-18）

- [D27](./docs/DECISIONS.md) 引入目录树、.py 注册契约缓存、.sfnode、文件变动检查与可选的 Codex 文件管理授权。保持实例独立、运行锁、旧模板和手动执行。见[使用指南](./docs/node-library.md)。
- [266 项回归和实测](./docs/session-library-test-output.txt)通过。原生窗口从四级目录搜索、放置和运行复合节点，目录消失后旧值 5 仍在。真实 Codex 进程联调 6 工具，使用临时库和模拟原生脚本信任。未发起自然语言模型对话，未开始其他 Session。

## 结果展示扩展（2026-12-18）

- [D28](./docs/DECISIONS.md) 增加 DisplayData、前端注册接口、JSON/PNG/JPEG 与自定义类型预览。已有标量、文本、数组、Wave、集合维持原预览。提供[开发指南](./docs/result-renderers.md)和示例。
- [274 项自动测试和真实窗口记录](./docs/session-renderers-test-output.txt)通过。原生打开三个独立数据源并查看统计卡片、JSON 和 PNG。真实外部 Python 脚本注册、运行及缺脚本恢复、六工具 Codex 联调通过。首次 Git 基线为 fb6baa8，本轮功能单独提交。

## 大数据存储与执行专项（2026-12-18）

- 用户要求取消原 64/128 MiB 固定容量、改进大数据存储、项目流式保存、执行传输并再次提交 Git。本轮未进入 Photometry。见 [D29](./docs/DECISIONS.md)。
- 标准对象与项目流式编解码、临时磁盘映射及独立写时复制参数、脚本和节点库契约流式读写。现有项目格式与计算签名兼容，保留原有结构/JSON 限制、失败保留旧值及原子保存。
- [实测记录](./docs/session-large-data-test-output.txt)包括 80 MiB 数组子进程执行、160 MiB 项目/快照、80 MiB Wave、ZIP64 边界测试及 512 MiB 对象和 1 GiB 项目实际往返。277 项自动回归、六工具 Codex RPC 和桌面构建通过，未重复人工窗口操作。

## Session 16 · Photometry 导入与算法研究（2026-12-18）

- 用户要求新开分支开始光纤记录钙信号专业开发，算法参考 GuPPy。以 df7da66 新建 codex/photometry，按 v0.2 §11、§13 首轮开发。核查 GuPPy v1.3.0 commit 7b79b947（GPL-3.0）、2021 年论文以及 2.0 beta 的 BSD-3-Clause。独立实现，见 [D30](./docs/DECISIONS.md) 与[指南](./docs/photometry.md)。
- 新增三个普通节点、通用标准 EventSeries 及独立对象编解码/预览，复用 Wave；合成双通道和事件 CSV、可打开的专业[示例项目](./examples/photometry/Photometry-import.sfproject)。
- 284 项自动回归、六工具 Codex RPC、真实桌面 Python 管道、桌面构建均通过。[测试记录](./docs/session16-test-output.txt)。未验证真实实验数据，未进入 Session 17。

## Session 17 · Photometry 核心信号处理（2026-12-18）

- 用户授权 Session 17 在 codex/photometry 继续。以 GuPPy v1.3.0 和 2021 论文为参考，新增 10 个处理节点及显式规则网格 CSV 导入。锁定 SciPy 1.18.1、继续使用 NumPy 2.5.3。见 [D31](./docs/DECISIONS.md) 与[算法指南](./docs/photometry.md)。
- 合成数值及 GuPPy 实际公开 CSV 验证。每路 418,091 点，规则网格最大偏差 0.008450241 样本，首秒裁剪后 417,073 点。移动平均、OLS、ΔF/F 和三种 Z-score 对照通过，ΔF/F 最大误差 3.73e-14。真实 DAG 11 节点并保存重开。公开数据未写入仓库。
- 新增 11 项科学回归，295 项自动测试、六工具 Codex RPC、原生 Python 桌面管道与桌面构建通过。[双画板示例](./examples/photometry/Photometry-processing.sfproject)展示两种处理路径。[实测记录](./docs/session17-test-output.txt)。未启动 Session 18。

## Session 18 · Photometry 事件、PETH 及个体统计（2026-12-18）

- 用户授权 Session 18，在 codex/photometry 继续。新增 5 个普通节点和标准 PeriEventTrials / MeanSEM；TTL 提取、最近样本对齐、基线、个体统计与热图。采用采集时钟、严格逐点有效 n 与样本 SEM，保留完整数据对象和有界前端渲染。见 [D32](./docs/DECISIONS.md) 与 [算法指南](./docs/photometry.md)。
- GuPPy 真实公开样例 5 个事件对齐 5×5088、最近中心最大误差 0.485 ms、NaN 填充有效 n=4–5；drop 保留 4 个。独立 NumPy 基线/均值/SEM 验证误差 8.88e-16/1.33e-15/2.22e-16。实际 17 节点 DAG 与项目恢复通过。新增 [PETH 双画板示例](./examples/photometry/Photometry-PETH.sfproject)。
- 308 项自动回归、六工具 Codex RPC、实际桌面 Python 管道、前端渲染测试与桌面构建通过。[测试记录](./docs/session18-test-output.txt)。未进入 Session 19。

## Session 19 · 多动物 Group MeanSEM、AUC 与峰值（2026-12-18）

- 用户授权 Session 19，在 codex/photometry 继续。核查 GuPPy v1.3.0 组分析和峰值/梯形 AUC，以 v0.2 §11.3 为基线实现动物等权、样本 SEM 与逐点有效 n，显式核对时间栅格及解释标签，重复动物拒绝、缺 ID 需要用户确认。新增 3 个统计节点与 group-level MeanSEM 闭合标准格式，保持个体格式及指纹兼容。见 [D33](./docs/DECISIONS.md)。
- AUC 使用真实秒轴梯形积分，窗口两端线性插值，max/min/absolute 三种带符号峰值和峰值时刻，缺失窗口指标明确不可用。动物逐一指标与统计表、点图和 Mean ± SEM；三份独立合成 PETH 及可运行的[组统计项目](./examples/photometry/Photometry-group.sfproject)。
- 319 项自动回归、Codex 六工具、桌面 Python 管道与构建通过。真实 GuPPy 公开单动物 AUC/峰值与独立计算完全一致，合成动物等权和旧项目零调用恢复通过。见 [实测记录](./docs/session19-test-output.txt)。Session 20 等待用户授权。

## 2026-12-19 · Photometry 扩展需求整理（文档）

新增[光纤钙信号扩展需求](docs/photometry-extension-requirements.md)，61 条功能与指标按优先级分为 FP01–13。仅核查需求、文献和参考实现入口，未启动开发或改变主线 Session 20。

## 2026-12-19 · 千奥星科 TDMS 导入专项

- 按用户指定实现两个普通节点，复用通用 Wave 与 FileObject；单色默认 50 Hz 可调，三色固定 40 Hz，任一 Cal 文件路径定位同目录三路，输出命名为 Cal470、Cal405、Cal580。默认 TDMS 通道 `未命名 1` 可编辑。加入 Builtin/Photometry，新增 npTDMS 1.14.0（LGPL-3.0-only）科学依赖锁。[D34](./docs/DECISIONS.md)。
- 指定真实单色记录 39,297 点、三色每路 432,684 点，全部原始采样值与直接读取一致；改变通道和单色采样率、从三种文件路径导入三路、独立对象导出、21,406,684 字节临时项目保存与零执行重开均通过。322 项自动回归与 pip check 通过，[测试记录](./docs/session-tdms-test-output.txt)。未重复原生窗口人工点击。Session 20 与 FP01 均未开始。

## 2026-12-19 · FP01 兼容性预检（进行中、暂停）

- 用户授权 FP01–13 分批开发，主线 Session 20 延后。直接核对 GuPPy artifact_removal 与 compute_psth 实际源文件及许可。实测 Wave 和 CSV 拒绝非有限值，Array 可以保存恢复 NaN 和布尔掩码，现有下游接口无掩码，Q02/Q05 存在数据契约冲突。按用户指令停止开发等待决策。未新增节点或改变运行行为。[证据及方案](docs/photometry-fp01-compatibility.md)。

## 2026-12-19 · FP01 统一 Wave 缺失处理与质量控制

- 用户批准方案 A，统一 Wave 可选只读有效掩码与 NaN；旧完整 Wave 编码/指纹兼容，新增缺失导入入口、断线预览、切片保留掩码和事件对齐缺失策略，未适配旧分析明确拒绝缺失。Q01–10 已注册，原节点输入输出契约保持。见 [D35](docs/DECISIONS.md) 与 [节点公式及源码](docs/photometry-fp01.md)。
- 333 项自动回归通过；真实旧项目四份重开 Run All 零调用。GuPPy 单动物记录 418,091 点，人工三点坏段修复最大误差 0；R² 独立公式误差 0。桌面人工验收及真实运动标签验证尚未测试。下一批 FP02。[实测](docs/photometry-fp01-test-output.txt)。

## 2026-12-19 · FP02 稳健参考与双指数漂白

- 用户要求暂缓全面 NaN 适配，持续分批开发。核实 RegressionSim/GuPPy/statsmodels 权重与缺失处理源码、pyPhotometry 双指数实际拟合。新增四项节点 C01–03、N01，拟合要求完整 Wave，ΔF 逐点传播缺失。无新增依赖。[D36](docs/DECISIONS.md) / [节点文档](docs/photometry-fp02.md)。
- 338 项自动回归、独立数值、两板 21 节点对照项目及原有四份项目零调用恢复通过。真实 GuPPy 418,091 点 OLS/Tukey/Huber/1.4 Tukey 拟合，ΔF 误差 0；约 1 Hz 双指数均提示不可辨识。人工桌面测试待补。下一批 FP03。[实测](docs/photometry-fp02-test-output.txt)。

## 2026-12-19 · FP03 动态基线与归一化

- 按用户指令延续分批任务。核查 GuPPy Z/PETH、Najafi Lab DffTraces、NumPy、SciPy rank_filter、pandas 滑窗源码，新增 N02–06 五项节点；N07 复用旧 Delta F/F (%) 并支持逐点有效性交集。完整时间轴、边缘无效、常量窗 Z 无效、逐试次完整基线规则。[D37](docs/DECISIONS.md) / [节点文档](docs/photometry-fp03.md)。
- 344 项自动回归、真实 GuPPy 20,905 点四项滚窗与逐试次 4×408 独立数学对照、13 节点新示例及六份项目零调用恢复通过。600 s 合成慢变基线及短脉冲比较已记录。桌面人工验收待补。下一批 FP04。[实测](docs/photometry-fp03-test-output.txt)。

## 2026-12-19 · FP04 自发瞬变检测与形态

- 核查 GuPPy 稳定与新版瞬变检测、SciPy 峰值及数值方法实际源码。D01–04、M01–10 以六个普通节点实现，固定数值数组和 EventSeries 标准保存恢复兼容，不引入核心新类型。局部掩码感知分段检测，不跨缺口。[D38](docs/DECISIONS.md) / [节点说明](docs/photometry-fp04.md)。
- 352 项自动回归通过。真实 GuPPy 20,854 点运行原 processChunks 两级阈值误差 0，原160 峰均被检出、跨窗新增1峰；合成 600 s 12/12 已知峰三方法精确检出，单峰形态数值验算通过。两板15节点新示例、七份旧新项目零调用恢复，人工桌面验收待补。下一批 FP05。[实测](docs/photometry-fp04-test-output.txt)。

## 2026-12-19 · FP05 逐试次响应

- 核查 GuPPy 稳定与新版 psth_peak_and_area/compute_psth、Pyfiber 逐事件 AUC、SciPy 梯形源码。T01–03 四节点实现，复用闭合窗口插值；峰值逐行、正负过零精确分割。标准 ResponseRecords 元组保留动物、事件、试次身份和缺失行，可独立导出及 Group 保存。无新增核心数据类型与运行依赖。[D39](docs/DECISIONS.md) / [节点说明](docs/photometry-fp05.md)。
- 359 项自动回归，真实 GuPPy 4×408 试次对照实际峰值与 AUC 原函数误差均0；非网格正负面积和误差4.44e−16。两板11节点示例和八份项目零调用恢复，人工桌面验收待补。下一批 FP06。[实测](docs/photometry-fp05-test-output.txt)。

## 2026-12-25 · 首个公开源码预览

- GitHub 公开发布 ScientificFlow v0.1.0-alpha.1，包含截至 Photometry FP05 的源码、合成示例、依赖锁和开发文档。README 面向首次使用者，原详细操作和接口说明移至 docs/usage.md。 [GitHub Release](https://github.com/ifcq/scientificflow/releases/tag/v0.1.0-alpha.1)。
- Windows 构建和自动回归见[发布验证](docs/release-v0.1.0-alpha.1-test-output.txt)。待补 Photometry 人工桌面验收，下一开发批次仍为 FP06。
