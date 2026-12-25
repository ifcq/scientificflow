# ScientificFlow · 项目状态

最后更新：2026-12-25（Asia/Shanghai）

当前阶段：**Photometry FP05 逐试次响应指标实现及自动验收完成，人工桌面验收待补。**

公开源码预览版 [v0.1.0-alpha.1](https://github.com/ifcq/scientificflow/releases/tag/v0.1.0-alpha.1) 收录当前实现至 Photometry FP05。构建和自动回归见[发布验证](docs/release-v0.1.0-alpha.1-test-output.txt)。

2026-12-19 用户授权提前分批开发[光纤钙信号扩展需求](docs/photometry-extension-requirements.md)（FP01–13），主线 Session 20 延后。FP01–04 已实现；FP05 T01–03 新增 4 个节点，Photometry 清单 54 项。逐试次 AUC、峰值、正负面积、个体 PETH 正负面积支持完整 records 独立对象，保留试次/动物/事件身份和缺失标志。真实 GuPPy 匹配采样窗 AUC/正负极值误差均0，非网格正负面积和误差 4.44e−16。359 项回归及八份项目零调用恢复通过。人工桌面验收待补。[FP05 节点说明](docs/photometry-fp05.md) / [实测](docs/photometry-fp05-test-output.txt)。后续 FP06。

千奥星科 TDMS 导入专项已完成两个内置 Wave 节点，归入 Photometry/Import。单色默认 50 Hz 可调，三色固定 40 Hz，自动定位同目录三路记录，默认 TDMS 通道 `未命名 1` 可改。四份真实记录逐点一致，322 项自动回归通过。见 [D34](./docs/DECISIONS.md)、[操作说明](./docs/photometry.md) 与 [测试记录](./docs/session-tdms-test-output.txt)。
产品以 [v0.2 开发需求与实施规范](./ScientificFlow_开发需求与Codex实施规范_v0.2.md) 为基线，Session 09 用户最新锁定规则覆盖 §5.2 允许待执行参数编辑的原建议，见 AGENTS 和 D19。

## 1. 阶段进度

| Session | 目标 | 状态 |
|---|---|---|
| 01–04 | 技术验证、环境、注册与类型、单一 DAG | 完成 |
| 05 | 原生 Linear 风格 Web 画板及实际执行 | 完成，真实 Edge 验收 |
| 06 | 只读对象、独立复制/导入导出、界面修整 | 实现及实际主题/拖动/复制通过；原生文件往返未确认 |
| 07 | 多画板、项目保存恢复、完整节点复制 | 实际磁盘/ASGI/真实双板/Save 准备通过；原生浏览器 Open 未确认 |
| 08 | Group、基础变量/数学、通用 Wave、参数封装展开 | 完成，真实 UI 与 117 项自动回归通过 |
| 09 | 执行工具、冻结计划、全项目编辑锁、停止/暂停、副作用授权 | 桌面慢调用与授权已实测，旧 Web 交互待补 |
| 09 补充 | Windows 桌面客户端、框选和右键操作 | 本机开发版已验证，原生项目与对象往返通过 |
| 09 补充 | 桌面 Python 脚本显式加载与运行 | 单文件、一次一进程、日志与重开验证见 D22 |
| 10 | 模板、快照、外部输入、显式定义更新 | 已实现，桌面文件往返和 Python 版本切换回归通过 |
| 11 | 自建 Compound、端口映射、嵌套与模板复用 | 已完成，真实桌面双向参数编辑和解组验证通过 |
| 12 | For Each、For Range 和 If/Else | 已完成，真实桌面创建、连接、运行与项目恢复通过 |
| Codex 专项 | 本地工具、画板编辑、单批撤销、Python 草稿 | 已接入，生产窗口授权后实操待验 |
| 文件节点库专项 | 多级目录、可信 Python、.sfnode 与 Codex 管理 | 完成，见 D27 |
| 结果展示扩展 | DisplayData、渲染器注册和可选类型适配器 | 完成，见 D28 |
| 大数据专项 | 磁盘映射、流式项目和对象、Python 进程传输 | 完成，见 D29 |
| 13–15 | While 取消，累积与复杂嵌套暂缓，绘图和 Windows 打包待定 | 见 D26 |
| 16 | GuPPy 算法与许可核查、CSV 通道/事件导入 | 完成，见 D30 |
| 17 | 启动裁剪、滤波、降采样、参考与漂白拟合、ΔF/F、Z-score | 完成，见 D31 |
| 18 | TTL 事件提取、事件对齐、试次基线、PETH、热图、个体 MeanSEM | 完成，见 D32 |
| 19 | 多动物组统计、AUC/峰值、动物水平统计和图表 | 完成，见 D33 |
| 20–21 | 专业模板、MATLAB 导出验证、完整流程及可选完善 | 待实施 |

## 2. 当前能力

- Python 显式注册、精确类型端口、Required/Configurable/Fixed、独立实例；稳定 DAG 拓扑、语义过期、最新成功/真实 None、失败或停止不提交迟到结果，分支隔离。
- React Flow 画布、搜索/点击或拖放函数、类型连线、Apply、结果只读检查、亮暗主题、拖动状态及高对比应用内光标；OS 光标实际观感仍需用户反馈。
- Session 06 标准 .sfobj 数据-only 数据及独立 Data source；实际 ASGI/磁盘往返，S06 用户明确说前次原生文件测试未做。Session 07 多板/项目 scope/epoch、完整复制粘贴、标准项目安全保存恢复；真实 UI 双板/Save 准备通过，原生浏览器文件回导未确认。
- Session 08 共享 Subgraph，真实 Constant→raw、默认折叠/原位展开，外部旁路及本地恢复，Fixed 不暴露；Group 八种同型有序操作、常量/列表/数学、Wave 单通道均匀数据、NPY data-only codec 及 ≤256 点只读预览。真实 8769 Edge 通过参数 2+3=5、展开改7旧5、外接2得到4，Group [2,4]，Wave 4 samples/4Hz/0.75s 双主题。
- Session 09 Run Selected 多目标共享依赖去重，Run All 仅缺失/过期，Step 一次实际节点（跳过有效非目标上游），暂停等待下一安全边界、Resume 继续同一冻结计划，Stop 标记请求、当前调用安全退出、拦截迟到提交、保留先前成功。Graph 单线程计划与条件变量，无第二调度器。
- **编辑锁覆盖全部活跃阶段（运行/pausing/paused/awaiting_authorization/stopping）与所有画板**。UI 禁用参数、连接、拖动、放置、删/复制等；后端 Graph/BoardEditor/ProjectManager 对修改拒绝（HTTP 409）。仅可看结果、选择、切板查看、平移缩放与执行控制。请求 Stop 后尚未返回的调用仍锁定，真正结束才解锁。无延迟应用的待执行参数。
- 函数注册可声明 effect，实际需要执行时进入一次性授权，展示节点及冻结输入；授权请求 ID 与节点一一对应，错误/重放/停止后无效，无自动写盘或自动批准。纯上游可先计算，无声明的普通纯计算无需批准。可选 ExecutionReceipt 标准数据类型建立操作之间有类型依赖；不是授权或回滚证明。未实现具体外部文件写节点，受信任 Python 不是安全沙箱。
- Session 10 的 .sfproject v4 保存 effect 和缺失的外部可配置输入，兼容 v1/v2/v3；原来的纯定义签名不变，实际 Session 07/08 项目文件已无执行打开恢复 Current/Stale 与展开。授权/活动计划不持久化。
- 默认 WinForms + WebView2，原生文件框，Python 标准流通信。框选节点和内部连线、单独框选连线、整组拖动、右键复制/剪切/粘贴/删除，批量断线先校验全部连接。FastAPI/Uvicorn 仅供可选 Web 调试。Session09 测试服务另有两个合成节点，不写文件或访问网络，正常生产启动不注册测试节点。

- 局部流程可保存为无结果的 .sftemplate 或保留旧结果的 .sfsnapshot。可选将有效跨界输入转成独立数据源，也可保持缺线。右键 Copy snapshot 可跨板粘贴。加载新版本保留原实例，详情中可显式更新兼容定义。详见 [D23](./docs/DECISIONS.md) 和 [操作说明](./README.md)。

- Session 11 复合节点复用已有 Subgraph 和内部 Constant。折叠显示跨界输入、选定参数及输出，可原位展开编辑、添加选区、解组或再次组合。失败保留上次完整输出。旧版 My compounds 只保存无结果模板。无控制结构时，含复合节点写 v5，其余写 v4。见 [D24](./docs/DECISIONS.md) 与[示例](./examples/Compound-demo.sfproject)。

- Session 12 控制流边框可配置局部 DAG、逐项输入、索引、多个输出和分支。循环空输入返回类型明确的空 Group。失败或停止保留上一轮整体结果。未选分支独占上游跳过，显式目标和共享上游仍按需运行。含结构写 v6，兼容旧项目。见 [D25](./docs/DECISIONS.md) 和[控制流示例](./examples/Control-frames.sfproject)。

- [Codex 画板接入](./docs/codex-board.md) 使用项目专用 MCP 配置。Codex 在外部客户端对话，桌面主动共享当前板。支持函数查询、建图、接线、参数和位置编辑、删除及最近一批撤销。生成的 .py 须经用户审阅和信任确认。工具没有运行、批准副作用、项目文件读写或结果正文读取入口。模型上下文可能包含工具返回的板名、函数、结构和数值配置。同一 Windows 账号的其他本地程序能访问共享入口。

- [节点库](./docs/node-library.md)按本地目录浏览，包含只读 Builtin、可写 UserNodes 和 Libraries。导入的 Python 脚本需本机审阅，匹配原代码和环境时从契约恢复。新建 .sfnode、保留旧 My compounds。Codex 的 Manage node library 另行勾选才能管理文件。目录变动不替换画板已有实例。

- [结果展示接口](./docs/result-renderers.md)支持 JSON、PNG/JPEG 数据及自定义 React HTML/JS 渲染器。以可信组件源码和 renderer ID 配对，标准类型展示不变。直接打开[示例](./examples/Display-demo.sfproject)可检查三种展示。

- [D29](./docs/DECISIONS.md) 将标准数组和 Wave 的大数据快照放在本机临时磁盘上，按需映射，独立调用采用写时复制。项目、快照、对象和脚本进程传输均采用分块读写，支持 ZIP64，保留原有项目格式、原子保存、零执行恢复及内容签名。文本/JSON 和结构约束仍保留。完整打开仍扫描数据和校验 CRC；小数据、用户算法内存和磁盘可用空间决定实际规模。

- [D30](./docs/DECISIONS.md) 与 [Photometry 指南](./docs/photometry.md)。Builtin/Photometry 新增 File reference、CSV to Wave、CSV to Events。支持显式列、时间单位、采样率及标签，复用 Wave。标准 EventSeries 保留事件时间和名称、动物 ID，支持项目、独立对象、Group、外部 Python 与只读预览。专业模块最初从本地基线 df7da66 分支开发，公开版包含该模块。

- [D31](./docs/DECISIONS.md) 完成 Photometry 信号处理。新 [双画板示例](./examples/photometry/Photometry-processing.sfproject) 展示参考校正和无参考漂白两条流程。显式规则时间轴导入帮助处理 GuPPy 样例时钟量化误差，启动裁剪保留采集时钟。和原核心共用 Wave、对象存储、显式调度和原子发布。方法详见 [Photometry 指南](./docs/photometry.md)。

- [D32](./docs/DECISIONS.md) 新增 5 个 Photometry 事件分析节点、标准 PeriEventTrials 和 MeanSEM 数据对象、热图和个体 PETH 渲染。使用真实采集时钟最近采样点对齐，完整窗口或 NaN 填充、逐试次基线和逐点有效 n/sample SEM。可直接打开 [PETH 双画板示例](./examples/photometry/Photometry-PETH.sfproject)，支持独立输出跨板复用。见 [Photometry 指南](./docs/photometry.md)。

- [D33](./docs/DECISIONS.md) 新增 3 个 Photometry/Statistics 节点：Group PETH (Mean SEM)、PETH AUC and peak、Animal AUC and peak。MeanSEM 扩展 level=group、逐点有效动物 n、subject_ids 和完整个体均值矩阵；保持 Session 18 个体格式、指纹和项目恢复兼容。具有组均值 ± SEM 曲线、动物级 AUC/峰值点图及统计表。可打开 [组统计项目](./examples/photometry/Photometry-group.sfproject)，三份独立 .sfobj 为合成动物结果。

## 3. 实际环境与运行

| 项目 | 版本 |
|---|---|
| Windows / Python | Windows 11 10.0.26300 / CPython 3.14.7 x64 |
| Node / npm | 24.18.0 / 11.16.0 |
| React / React Flow | 19.3.1 / @xyflow/react 13.0.3 |
| TypeScript / Vite | 7.0.2 / 8.4.2 |
| WebView2 SDK / 本机 Runtime | 1.0.2792.45 / 158.0.4370.61 |
| 可选 FastAPI / Uvicorn | 0.166.0 / 0.56.0 |
| NumPy / SciPy | 2.5.3 / 1.18.1（项目 .venv；requirements-scientific.lock） |

[D21](./docs/DECISIONS.md) 更新 D04，D03 及既有 Python、npm 锁保持。本机双击根目录 **ScientificFlow.lnk** 或 build/desktop-python/ScientificFlow.exe，普通重建默认输出 build/desktop。保留 .venv、源码、web_dist 和 DLL。关闭窗口后可用 `.\desktop\Build.ps1` 重建，见 [README](./README.md)。已有 Web 服务中的内存项目须先手动保存为 .sfproject，再用桌面 Open 恢复。不要混用旧服务与新界面。

## 4. 验收和边界

- **FP05 当前 359 项通过**（179 核心及桌面、99 科学、12 Web、16 实验、53 前端）：4 节点、GuPPy 实测原函数对照、符号面积分割、records 完整往返和八份新旧项目零调用恢复。[测试记录](docs/photometry-fp05-test-output.txt)。
- **FP04 352 项通过**（179 核心及桌面、93 科学、12 Web、16 实验、52 前端）：六个新节点及十四条功能需求，GuPPy 实际源码函数对照、合成峰形及频率数值、新旧项目零调用恢复。[测试记录](docs/photometry-fp04-test-output.txt)。
- **FP03 344 项通过**（179 核心及桌面、86 科学、12 Web、16 实验、51 前端）。六项功能、独立窗口及试次公式、真实 GuPPy 数据、旧项目及新双画板零调用恢复通过。[测试记录](docs/photometry-fp03-test-output.txt)。
- **FP02 338 项通过**（179 核心及桌面、80 科学、12 Web、16 实验、51 前端）。四项新节点、独立 IRLS 与非线性拟合计算、真实样例、对照项目通过。[测试记录](docs/photometry-fp02-test-output.txt)。
- **FP01 333 项通过**（179 核心及桌面、75 科学、12 Web、16 实验、51 前端）。统一 Wave 缺失语义、10 项 QC、旧项目零执行恢复、真实公开样例数值核查通过。[测试记录](docs/photometry-fp01-test-output.txt)。
- **TDMS 专项 322 项通过**（179 核心及桌面、65 科学、12 Web、16 实验、50 前端）。TDMS 新增 3 项科学测试；真实记录单色 39,297 点、三色各 432,684 点，任一路文件作为输入均能得到正确三路，数值误差为 0，参数修改和项目零执行恢复通过。本专项未重复 WinForms 人工点击或桌面构建。[测试记录](./docs/session-tdms-test-output.txt)。
- Session 19 的 319 项回归、六工具 Codex RPC、桌面 Python 管道和前端/桌面构建通过。GuPPy 真实公开单动物记录的 0–2.000486 s 窗口 AUC 1.0874587840284713、峰值 3.4077977833069024、峰值时刻 0.4836556703268866 s，与独立梯形求和和峰搜索完全一致。合成 3 动物（3/8/15 个试次）独立对象导入后仅运行组统计及指标节点，保存重开零额外调用。真实多动物数据仍待实验验证。详见 [Session 19 测试记录](./docs/session19-test-output.txt)。
- **上一轮 308 项通过**（179 核心及桌面、53 科学、12 Web、16 实验、48 前端），另六工具 Codex RPC、实际桌面 Python 管道验证预览/保存/重开/显式运行及桌面构建通过。真实 GuPPy 数据 5 个事件形成 5×5088 试次，最大定位误差 0.485 ms，NaN 填充逐点 n 为 4–5；完整窗口策略保留 4 个试次。实际基线最大误差 8.88e-16、均值 1.33e-15、SEM 2.22e-16，17 节点流程保存重开零执行。详见 [Session 18 测试记录](./docs/session18-test-output.txt)。
- **上一轮 295 项通过**（179 核心及桌面、42 科学、12 Web、16 实验、46 前端），另六工具 Codex RPC、真实 Python 桌面管道、构建通过。GuPPy 公开样例 418,091 点/路、1017.2526 Hz，保留 417,073 点/路后与稳定版公式逐点对照，ΔF/F 最大绝对误差 3.73e-14。真实 11 节点流程运行与 60,118,762 字节项目保存重开通过。详见 [Session 17 测试记录](./docs/session17-test-output.txt)。未运行 GuPPy 应用本体或实现 Session 18。
- **上一轮 284 项通过**（179 核心及桌面、31 科学、12 Web、16 实验、46 前端），另六工具 Codex RPC、原生 Python 桌面管道、构建和示例项目验证通过。见 [Session 16 测试记录](./docs/session16-test-output.txt)。未运行 GuPPy 本体、未使用真实实验数据，暂未开发 Session 17 信号处理节点。
- **上一轮 277 项通过**（179 核心及桌面、24 科学、12 Web、16 实验、46 前端），另六工具 Codex RPC 通过。大数据专项，80 MiB 数组真实 Python 子进程、160 MiB 项目与快照、80 MiB Wave、ZIP64、损坏拒绝和覆盖保存验证通过。另实际创建 512 MiB 对象和 1 GiB 项目，完整恢复及数值验证成功。见[测试记录](./docs/session-large-data-test-output.txt)。
- **上一轮 274 项通过**（179 核心及桌面、21 科学、12 Web、16 实验、46 前端）。另通过六工具 Codex RPC 和原生桌面 JSON、图片、统计卡片恢复展示。见 [D28](./docs/DECISIONS.md) 与[测试记录](./docs/session-renderers-test-output.txt)。扩展组件需前端重建，未验证组件异常回退的真实 UI 故障注入。
- 上一轮 266 项通过（174 核心及桌面、21 科学、12 Web、16 实验、43 前端）。[实际验收记录](./docs/session-library-test-output.txt)含原生四级目录、过滤、复合放置、运行得 5、移除文件不丢结果。真实 Codex 临时线程调用 6 工具，在合成库验证建目录、提案、移动和归档。授信使用测试响应，未代用户确认。见 [D27](./docs/DECISIONS.md)。
- 上一轮 250 项通过（161 核心及桌面、21 科学、12 Web、16 实验、40 前端）。本机 Codex CLI 0.178.0-alpha.5 在临时线程发现和调用四个工具，桌面正式 Python 子进程显式运行得到 2 → 7 → 28。WinForms 实测开启对话框和取消，共享后画面及脚本信任点击未自动验收。见 [D26](./docs/DECISIONS.md) 和[原始测试记录](./docs/session-codex-test-output.txt)。
- Session 12 的 236 项通过（149 核心及桌面、21 科学、12 Web、16 实验、38 前端）。[构建、自动回归和桌面记录](./docs/session12-test-output.txt)。原生窗口验证 For Range → For Each、条件分支、保存重开和 0 执行 3 跳过。停止、逐次授权、分支专用输入、多个输出原子性与外部 Python 脚本有自动测试。Run all 全跳过时原生标题仍可能出现未保存星号。
- Session 11 的 214 项通过（130 核心及桌面、21 科学、12 Web、16 实验、35 前端）。[构建、自动回归及桌面记录](./docs/session11-test-output.txt)。原生窗口实测组合、暴露输出、双向参数、运行、折叠和解组。已修复小窗口标题越界，Ctrl+G 实测被系统浮层截获，可用 Group 按钮。库模板、嵌套、失败、停止和授权通过自动测试。R 暂缓，沿用可信 Python，不开发权限沙箱。
- Session 10 的 196 项通过（117 核心及桌面、21 科学、12 Web、16 实验、30 前端）。[构建、自动回归及桌面记录](./docs/session10-test-output.txt)。原生对话框导入快照、另存模板和跨板导入模板通过。实例升级覆盖真实脚本执行和前端渲染，未在生产窗口完成升级点击。Session 10 的项目用 v4。仅面向受信任脚本，用户明确不要沙箱。
- 上轮 179 项通过（104 核心与桌面、20 科学、12 Web、16 实验、27 前端）。[Python 脚本指南](./docs/python-nodes.md)与[实测日志](./docs/session09-isolated-python-test-output.txt)。正式版重开缺脚本的示例可检查 10.0，验收版预加载样例后运行成功。原生信任确认未自动点击。
- 上轮 170 项通过（97 核心及桌面、19 科学、12 Web、16 实验、26 前端），详见[构建、回归与桌面实测](./docs/session09-python-test-output.txt)。[示例项目](./examples/Python-workflows.sfproject)包含分支、Group、Wave 和失败重试四板。
- 上轮 165 项通过（96 核心及桌面、16 科学、12 Web、16 实验、25 前端），[构建、回归和探针](./docs/session09-desktop-review-test-output.txt)通过。[上轮进程树检查](./docs/session095-test-output.txt)未发现客户端 TCP 监听。
- [桌面实测](./docs/session095-desktop-acceptance.md)通过 Step → Step → Resume、编辑锁、原生项目与对象往返、框选移动、右键复制及粘贴、键盘剪切和删除。[本轮补验](./docs/session09-desktop-review.md)通过慢函数暂停、恢复、停止、拒绝授权、批准一次、重跑重问、切板锁定及待授权关窗。干净机器和安装器未验证。
- 已修复并桌面复测窄窗 Stop、授权框快捷键穿透、执行中导出与未提交草稿提示。已验证全部内置 Python 节点和八种 Group 操作。现支持可信 .py 显式加载，外部节点按次隔离，源码和环境摘要纳入外部节点签名。未提供全局环境还原。大数组已使用临时磁盘映射，见 D29。
- [GraphNotebook v0.1 对照](./docs/session09-graphnotebook-gap.md)的最低场景中两项已验证、一项部分验证、五项未达标。R09 多板并发和 R11 每次重算后失效与现行规则冲突，尚未采纳。

- 上轮 152 项自动测试通过，无跳过。87 核心、16 科学、12 ASGI、16 实验、21 前端。TypeScript/Vite 构建、pip check 通过。实测 600 节点链重开中位数从 1.735 秒降至 0.432 秒，暂停或等待时未变化的轮询可返回 204。详见[完整记录](./docs/session09-review-test-output.txt)。
- [版本审查](./docs/session09-review.md)中的项目元数据、后台退出、浮点列表缺陷已修复。Wave 预览保留分段极值，检查器自动跟随输出并校验复制/导出，Step 使用一次性暂停标识。新增批量移动和删除、可见空位放置、切板草稿恢复和授权窗口收起。Windows [前期评估](./docs/session09-desktop-options.md)已由 D21 更新。
- 真实 Python 事件同步慢节点：运行期间拒绝编辑、Pause requested，释放当前调用后暂停，Resume 沿原计划；取消迟到结果不提交。真实 ASGI Step 后暂停并返回参数/连线/移动 409、Step→Resume 20，Run Selected 复用上游；一次性授权正确 token、错 token/重放/拒绝不执行。
- 12 月 13 日，8773 合成服务启动成功，浏览器审批未允许访问，测试后已关闭该临时进程。旧 Web 版 Session 09 拖动、运行控制、弹窗及 Session 06/07 浏览器文件往返未确认。原 8770 历史记录见浏览器日志。
- 按用户要求取消 While，暂缓复杂嵌套和累积状态。通用正式绘图、MATLAB 导出和自动保存尚待实施。Session 20 等待用户明确授权。

详情：[PROGRESS](./docs/PROGRESS.md) · [DECISIONS](./docs/DECISIONS.md) · [Session 09 实际测试](./docs/session09-test-output.txt) · [浏览器验收/待补](./docs/session09-browser-acceptance.txt) · [HANDOFF](./HANDOFF.md) · [SESSION_LOG](./SESSION_LOG.md)。
