# ScientificFlow 开发进度

最后更新：2026-12-19（Asia/Shanghai）

当前任务：**Photometry FP05 逐试次 AUC、峰值与正负响应面积实现及自动验收完成，人工桌面验收待补。**

2026-12-19 用户授权优先分批开发[光纤钙信号扩展需求](photometry-extension-requirements.md)。FP01–05 已实现并通过自动验收，暂缓全面 NaN 适配。主线 Session 20 延后，下一算法批次 FP06。
会话接续入口：[PROJECT_STATUS.md](../PROJECT_STATUS.md) / [SESSION_LOG.md](../SESSION_LOG.md) / [HANDOFF.md](../HANDOFF.md)。

## 首个 GitHub 公开源码预览（2026-12-25）

- GitHub 公开发布 ScientificFlow v0.1.0-alpha.1，包含截至 Photometry FP05 的源码、合成示例、依赖锁和开发文档。README 面向首次使用者，原详细操作和接口说明移至 docs/usage.md。 [GitHub Release](https://github.com/ifcq/scientificflow/releases/tag/v0.1.0-alpha.1)。
- 前端和 Windows 桌面构建、自动回归及 CLI 冒烟的实际结果见[发布验证](release-v0.1.0-alpha.1-test-output.txt)。Windows 安装包与 FP01–05 人工桌面验收仍待补，下一开发批次为 FP06。

## FP05 · 逐试次响应（2026-12-19）

- [D39](DECISIONS.md) 新增 `scientificflow/photometry_trials.py`，Trial AUC、Trial peak、Trial positive and negative AUC、Individual PETH positive and negative AUC。共享 Session 19 闭区间采样；正负过零精确分割，保留原行、缺失标志、动物事件及完整标准元组 records。实际 GuPPy/Pyfiber/SciPy 源码核查，无新增依赖。前端新增试次指标表。
- `tests/scientific/test_photometry_fp05_trials.py` 六项及 359 项回归通过。真实 GuPPy 4×408 匹配采样窗口 AUC 与峰值对照原函数误差0；非网格面积分割/基线等价核查、[两画板示例](../examples/photometry/Photometry-trials.sfproject) 和八份新旧项目零执行恢复。人工桌面验收待补。[FP05 文档](photometry-fp05.md)、[实际输出](photometry-fp05-test-output.txt)。下一批 FP06。

## FP04 · 自发钙瞬变与形态（2026-12-19）

- [D38](DECISIONS.md) 实际 GuPPy 稳定版/新版和 SciPy 源码核查，`scientificflow/photometry_transients.py` 新增三个方向可选检测、频率、间隔、形态，D01–04/M01–10 共六个节点。标准 Array/Events 数据可保存；新增瞬变 DisplayData 只读前端表和测试。
- `tests/scientific/test_photometry_fp04_transients.py` 七项科学测试及 352 项回归覆盖并联检测、峰形、缺口、空结果、保存恢复，GuPPy 原函数与真实数据阈值误差 0，新增跨窗峰一个；已知600秒12峰三算法精确检出。[15节点示例](../examples/photometry/Photometry-transients.sfproject) 及七份项目零执行恢复。见 [FP04](photometry-fp04.md)、[实测](photometry-fp04-test-output.txt)。下一批 FP05，桌面人工验收待补。

## FP03 · 动态基线与滚动标准化（2026-12-19）

- [D37](DECISIONS.md) 新增 `scientificflow/photometry_normalization.py`、五个普通节点，N07 复用 Delta F/F (%) 局部掩码支持。核查 GuPPy、Najafi Lab、NumPy、SciPy、pandas 实际源码；采用完整居中窗、秩插值和逐试次基线普通 Z，现有 PeriEventTrials 无需变更。
- `tests/scientific/test_photometry_fp03_normalization.py` 六项测试、344 项回归、真实 GuPPy 窗口/逐试次对照、慢变漂移和短峰合成比较、[两画板示例](../examples/photometry/Photometry-normalization.sfproject) 与旧项目零执行恢复通过。无新增依赖，人工桌面操作待补。[节点说明](photometry-fp03.md) / [实测记录](photometry-fp03-test-output.txt)。

## FP02 · 稳健参考拟合、双指数漂白及 ΔF（2026-12-19）

- [D36](DECISIONS.md)：新增 `scientificflow/photometry_robust.py`，四个普通节点注册与 Builtin 清单。读取 RegressionSim IRLS_dFF.m、GuPPy control_fit、statsmodels 权重/MAD、pyPhotometry 双指数实际拟合源码，以及数据缺失处理分支。完整拟合输入与点对点 ΔF 的掩码传播。无新增运行依赖。
- 新增 `tests/scientific/test_photometry_fp02_robust.py` 五项测试；独立数值、实际工程 DAG、错误留旧结果、338 项回归通过。已运行 [双画板对照](../examples/photometry/Photometry-robust.sfproject) 和旧项目恢复；真实公开 GuPPy 两路 418,091 点。参见 [节点说明](photometry-fp02.md)、[测试记录](photometry-fp02-test-output.txt)。下一批 FP03，桌面人工操作待补。

## FP01 · Wave 缺失语义与质量控制（2026-12-19）

- 用户批准方案 A。[D35](DECISIONS.md) 新增通用 Wave 可选有效掩码、编码/指纹向后兼容、缺失预览、缺失 CSV/Array 引入、TDMS 非有限样本处理，现有分析节点按完整性契约安全拒绝未支持输入，事件对齐与裁剪支持缺失。
- 新增 `scientificflow/photometry_quality.py` 和 10 个 QC 节点，`tests/scientific/test_wave_missing.py`、`test_photometry_fp01_quality.py`、前端缺失曲线回归。原有节点注册 ID 与参数不变。完整说明、输入输出、公式、源码、示例见 [FP01](photometry-fp01.md)。333 项自动回归、真实公开 GuPPy 样本 418,091 点对照、四份已存项目零执行及新 DAG 失败留旧结果通过。[实际输出](photometry-fp01-test-output.txt)。真实原生窗口人工验收以后补，FP02 待接续。

## 千奥星科 TDMS 导入专项（2026-12-19）

- `scientificflow/photometry.py` 新增两个普通 Wave 导入节点；使用现有 FileObject 和可编辑 TDMS 通道名，单色采样率默认 50 Hz，三色采样率固定 40 Hz。三色按共同文件名前缀精确定位同目录 Cal470、Cal405、Cal580，输出名称和 Wave 标签对应。已加入 `scientificflow/Builtin/Photometry/nodes.json`。依赖 npTDMS 1.14.0（LGPL-3.0-only）已锁定。[D34](./DECISIONS.md) 和 [操作说明](./photometry.md)。
- 新增 `tests/scientific/test_photometry_tdms.py` 三项合成 TDMS 容器、真实注册 DAG、目录分类、独立对象恢复和缺文件保留完整旧输出的测试。指定四份实际实验记录（单色 39,297 点，三色每路 432,684 点）与独立读取逐点一致，任一路路径均正确输出三路。实际 21,406,684 字节项目打开零执行，322 项自动回归和 pip check 通过。未重复真实 WinForms 窗口点击或构建。[测试记录](./session-tdms-test-output.txt)。

## Session 19 · 多动物组统计与窗口指标（2026-12-18）

- [D33](./DECISIONS.md) 与 [Photometry 指南](./photometry.md)。新增 photometry_statistics.py，MeanSEM 支持 group level、subject_ids、完整动物均值矩阵、逐点有效 n。现有个体指纹和格式兼容，复用标准对象编解码、磁盘映射、Group 与 DAG。
- 3 个节点分别实现等权 Group PETH、曲线 AUC/峰值、动物逐一指标及描述统计；前端提供 group-level SEM 阴影、AUC/峰值动物点图和数值表。新增三份合成独立 PETH 对象及 7 节点示例画板。
- 合成数值覆盖试次数不相等、缺失、单动物、重复/未填 ID、不同栅格/归一化、绝对带符号峰、非网格窗口及 9.6 MB 动物矩阵。真实 GuPPy 公开单动物 2036 样本窗口 AUC/峰值/时刻与独立计算一致。
- 319 项回归和六工具 Codex RPC、桌面 Python 管道、构建、依赖核查通过，见 [实际记录](./session19-test-output.txt)。Session 20 未启动。

## Session 18 · Photometry 事件、PETH 和个体统计（2026-12-18）

- [D32](./DECISIONS.md)、[Photometry 指南](./photometry.md)。新增 photometry_events.py（5 节点）、peth.py（标准 PeriEventTrials 和 MeanSEM）。在 object_system.py、result_objects.py 增加闭合标准类型、指纹、流式序列化、预览及 Group，复用 array_storage.py。无新增依赖。
- 基于前端已有渲染器接口增加 photometry.tsx，支持全矩阵有界热图、零点、事件中心偏差、NaN 灰色与逐点有效 n/sample SEM 阴影。新增 PETH 双画板示例及生成脚本合成 TTL 文件。
- 读取核查 GuPPy v1.3.0 稳定源码并独立实现。真实公开数据 5 个事件，pad 5×5088，有效 n=4–5，最大中心偏差约 0.485 ms，drop 保留 4 个。基线、均值、SEM 与独立计算的最大误差分别 8.88e-16、1.33e-15、2.22e-16。17 节点真实 DAG、60,799,757 字节项目保存和零执行重开通过。
- 11 项新增科学测试与 2 项前端渲染测试；308 项回归（179 核心、53 科学、12 Web、16 实验、48 前端）全通过，六工具 Codex RPC、原生 Python 桌面 pipe、构建和依赖核查通过。[实测记录](./session18-test-output.txt)。未进入 Session 19。

## Session 17 · Photometry 核心信号处理（2026-12-18）

- [D31](./DECISIONS.md)、[Photometry 指南](./photometry.md)。锁定 SciPy 1.18.1、NumPy 2.5.3，新增 requirements-scientific.lock。photometry_processing.py 实现 10 个处理节点，photometry.py 新增显式规则时间轴导入，原 CSV to Wave 契约不变。
- 实现 warm-up、双向 FIR 移动平均、Butterworth SOS 低通、抗混叠降采样、分块 OLS 参考拟合、可选 SG 平滑正约束单指数拟合、ΔF/F 与全段、基线、MAD Z-score。严格单位、时间轴、分母、离散度及拟合校验。原 Wave、DAG、稳定指纹、原子提交不变。
- 实跑 GuPPy 真实公开双通道样例（418,091 点/路），显式规则网格容差 0.01 样本、裁剪初始 1 s 后保留 417,073 点，ΔF/F 与独立公式最大误差 3.73e-14，三个 Z-score 约 1e-14。真实 11 节点 DAG 和项目零执行恢复通过，实际记录见[测试输出](./session17-test-output.txt)。公开原始数据仅本机验证且不提交。
- 新增 11 项数值与集成测试，295 项回归（179 核心、42 科学、12 Web、16 实验、46 前端），六工具 Codex RPC、真实 Python 桌面 pipe、构建与 pip check 通过。新增双画板合成示例及生成脚本，未重复人工图形窗口交互。Session 18 未启动。

## Session 16 · Photometry 导入与 GuPPy 研究（2026-12-18）

- 分支 codex/photometry 自 df7da66 创建，main 保持稳定版本。按 [D30](./DECISIONS.md) 核实 GuPPy v1.3.0 GPL-3.0 与 2.0 beta BSD-3-Clause。见[源码、论文、公式与下一轮数值基准](./photometry.md)。无新增依赖、未复制上游代码。
- scientificflow/photometry.py 实现 File reference、CSV to Wave、CSV to Events；Builtin/Photometry/nodes.json 进入正式目录库。通用 EventSeries 在 events.py，object_system.py、result_objects.py 增加标准注册、指纹、数据-only 编解码和表格预览。function_library.py 默认目录组合专业注册函数。复用 Wave、磁盘映射及原运行机制。
- examples/photometry/ 含合成双通道和事件 CSV、可打开的示例项目及复现生成脚本。新增 tests/scientific/test_photometry_import.py 7 项，并扩展全目录节点回归。284 项自动回归（179 核心、31 科学、12 Web、16 实验、46 前端），六工具 Codex RPC、实际桌面 Python pipe、构建和 pip check 通过。见[实际记录](./session16-test-output.txt)。
- 严格时间栅格、显式列与单位、采样率一致、空事件序列与重复时间戳均验证；外部 Python 进程 EventSeries 输入输出、独立对象和项目零执行打开通过。实际 WinForms 窗口未重复交互，未使用 GuPPy 本体及真实动物数据。未提前进入 Session 17。

## 大数据存储与执行专项（2026-12-18）

- 见 [D29](./DECISIONS.md)。新增 scientificflow/array_storage.py，object_system.py、wave.py、graph_runtime.py、function_library.py 支持分块稳定签名、只读磁盘映射、写时复制、Wave 分块验证与内部只读引用。result_objects.py、project_manager.py、flow.py、graph_editor.py 提供标准流式数据-only 编解码、ZIP64 和原子项目文件保存。
- desktop.py、web.py、frontend/src/api.ts、python_worker.py 和 node_library.py 将文件、进程传输、定义缓存改为分块读写。移除 64/128 MiB 固定容量限制。保留单一 DAG、显式执行、权限边界与旧格式。无新增依赖。
- tests/scientific/test_large_data.py 三项合成大数据集成测试，含真实子进程、桌面 dispatch、160 MiB 项目及快照、80 MiB Wave、CRC 与 ZIP64。额外 512 MiB 对象、1 GiB 项目的完整数组求和验证。277 项自动回归、六工具 Codex RPC 和桌面构建通过，完整测试见[记录](./session-large-data-test-output.txt)。用户要求本版 Git 化，未进入专业库开发。

## 结果展示扩展（2026-12-18）

- 按用户要求预留 HTML/JS 展示入口，保留现有标量、文本、数组、Wave 和集合预览。scientificflow/display_data.py、object_system.py、result_objects.py 增加 display 标准类型及可选可信自定义预览。frontend/src/result-renderers/ 注册组件并提供 JSON、PNG/JPEG、示例统计卡片。result-inspector.tsx 复用渲染入口，数据预览、复制和导出仍沿用原接口。见 [D28](./DECISIONS.md)。
- 增加 [Display-demo.sfproject](../examples/Display-demo.sfproject)、[display_nodes.py](../examples/display_nodes.py) 和[接口指南](./result-renderers.md)。原生窗口实际打开合成项目，逐个查看三种展示，无运行请求。外部 Python 节点实际执行、独立对象、Group、缺脚本保持结果、适配器失败及前端渲染均有测试。
- Windows 11、Python 3.14.7、NumPy 2.5.3、Node 24.18.0、npm 11.16.0。新增 tests/test_display_data.py 5 项和 frontend/tests/result-renderers.test.mjs 3 项。179 核心、21 科学、12 Web、16 实验、46 前端共 274 项通过。TypeScript/Vite、桌面构建、pip check 与真实 Codex 六工具回归通过。[实际记录](./session-renderers-test-output.txt)。在新窗口验证组件失败降级仍待单独复验。Git 已建立基线 fb6baa8，本轮功能独立提交。

## 文件节点库专项（2026-12-18）

- [D27](./DECISIONS.md) 与[操作指南](./node-library.md)。scientificflow/node_library.py、Builtin 分类索引、python_worker.py、project_manager.py 负责目录发现、文件操作、注册契约缓存与实例分离，pyproject.toml 打包索引。desktop.py 和 desktop/ScientificFlow.cs 增加原生文件和信任交互。board_tools.py 与 mcp_server.py 增加两个库工具和可选安装路径。
- frontend/src/library-panel.tsx、library-tree.ts、workspace.tsx、desktop.ts、types.ts、styles.css 和两个对话框支持目录树、搜索、右键、导入、复合保存、刷新、共享选项与草稿审阅。旧会话加载和旧复合模板仍可使用。
- tests/test_node_library.py 新增 13 项，frontend/tests/library.test.mjs 新增 3 项。调整 test_board_tools、test_python_nodes 和 codex_smoke。Windows 11、CPython 3.14.7、NumPy 2.5.3、Node 24.18.0、npm 11.16.0。[命令与实际输出](./session-library-test-output.txt)含 174 核心与桌面、21 科学、12 ASGI、16 实验、43 前端，266 项通过。pip check 和桌面并排构建通过。Vite 提示主包 564.89 kB 及第三方模块指令。项目 venv 不含构建后端，改用本机现有 setuptools 84.0.0 离线构建，核实六个索引入包。
- WinForms 实际看到 Libraries 下临时多级目录自动出现，折叠后搜索 Pair 并放置 .sfnode，Run all 得 5，目录移除后画板保持 Current。初次测试因读取端标准化 CRLF 导致断言不一致，改为逐字节核对后通过。最后更新搜索折叠保留及缓存一致性校验后完成回归构建，未重复原生交互。
- 真实 Codex CLI 0.178.0-alpha.5 发现并调用 6 工具，隔离临时库确认目录、提案、模拟授权注册、移动和归档。未代替用户开通生产共享或确认可信 Python，未验证完整自然语言驱动。暂未进入其他 Session。

## Codex 画板专项（2026-12-17）

- 用户选择在现有 Codex 客户端对话，通过 ScientificFlow 的工具控制画板。见 [D26](./DECISIONS.md) 和[接入指南](./codex-board.md)。调整旧计划中 While 与复杂控制流的优先级，未新增依赖，未改 v0.2。未进入其他 Session。
- scientificflow/mcp_server.py、board_tools.py、desktop.py 负责工具发现、临时会话、限量结构查询、修订检查、批量编辑和源码提案。graph_editor.py、graph_runtime.py、project_manager.py、python_worker.py 复用命令、Constant、图锁和可信脚本注册。一批最多 40 条，错误不发布。下一次编辑或运行前可撤销最近一批。避免排队的本地运行误用外部刚更新的参数。
- desktop/Connect-Codex.ps1 和 .gitignore 生成并排除本机项目配置。desktop/ScientificFlow.cs、frontend/src/desktop.ts、workspace.tsx、codex-dialog.tsx、styles.css 新增选择共享、轮询、状态、撤销和仅用户可确认的 Python 保存与加载。空闲关闭共享不轮询，切板结束会话。
- tests/test_board_tools.py 新增 12 项，frontend/tests/desktop.test.mjs、execution-render.test.mjs 新增 2 项。Windows 11、CPython 3.14.7、NumPy 2.5.3、Node 24.18.0、npm 11.16.0。[命令、实际输出及验收记录](./session-codex-test-output.txt)含 161 核心及桌面、21 科学、12 Web、16 实验、40 前端，共 250 项全过。pip check、TypeScript、Vite 和 WinForms 并排构建成功。主包 556.67 kB，保留第三方模块指令和包体提示。
- tests/codex_smoke.py 额外使用本机 Codex CLI 0.178.0-alpha.5 临时线程，验证项目级配置、发现与调用四工具，连接生产 desktop.py 子进程。脚本模拟前端轮询，真实六项编辑、三节点、两条线、无结果，拒绝草稿后显式运行得 2、7、28。单元测试另验确认保存新脚本、加载后显式运行得 18。真实桌面点击至共享说明和取消，随后重建。未在生产窗口启用共享或确认信任，未用真实自然语言对话验收。后续优先核对新版窗口联动。

## Session 12 控制结构（2026-12-17）

- v0.2 §7.2、§13 和 §14，见 [D25](./DECISIONS.md)。scientificflow/structure.py 定义 For Each、For Range、If/Else 的类型、索引、局部 DAG 和多列收集。graph_runtime.py 复用单图计划、受控调用和原子输出。graph_editor.py、project_manager.py 提供结构创建编辑、状态、文件 v6 编解码和已加载脚本的重新关联。未增加依赖。
- frontend/src/structure-dialog.tsx、analysis-node.tsx、workspace.tsx、types.ts 和 styles.css 增加 Control flow、分支内函数选择、输入绑定、输出顺序、条件标记和运行信息。拖至某个分支时向该侧添加。已保存结果不允许通过编辑悄悄更改输出契约。
- 发现仅为未选分支供值的外部上游也会执行或因缺输入阻塞。修复后先计算动态布尔条件，再选择需要的路径，未选分支不触发独占上游或授权。共享输入和用户显式目标仍执行。tests/test_structures.py 增加 19 项，含真实用户脚本进程、类型错误、部分失败、停止、单步、授权、缓存与损坏文件。frontend/tests/execution-render.test.mjs 增加 3 项。
- Windows 11 x64、CPython 3.14.7、NumPy 2.5.3、Node 24.18.0、npm 11.16.0。[命令、输出和验收记录](./session12-test-output.txt)含 149 核心、21 科学、12 ASGI、16 实验、38 前端，全部通过。pip check、TypeScript/Vite 和 WinForms 构建通过。主包 552.03 kB，仍有包体及第三方模块指令提示。
- 上一轮桌面操作创建三个结构并接线，For Range 的 Offset 使用 Index，For Each 使用 Item。切换条件后旧值 2 保留至运行，日志只显示 Else，得到 0。12 月 17 日在 build/desktop-python 实际重开 [Control-frames.sfproject](../examples/Control-frames.sfproject)，三处 Current，Run all 为 0 执行 3 跳过。检查两处成员为 [3,4,5] 与 [6,7,8]。将示例改为从左至右的布局并命名，核对结果键未变，再次原生打开验证。全跳过后标题也可能标星，属于已知提示问题。
- 逐次授权、停止、动态条件、多路收集和向 Else 添加函数已做自动测试，未逐项执行桌面点击。未进入 Session 13，后续需明确授权。

## Session 11 复合节点（2026-12-15）

- v0.2 §4.3、§7.3、§13，[D24](./DECISIONS.md)。scientificflow/compound.py、subgraph.py、graph_runtime.py、graph_editor.py 以真实成员和内部端口构建边界，展开折叠只影响显示。支持组合、增补成员、解组、暴露端口/参数和严格嵌套。接线时禁止复合节点自连和边界反馈。运行延续稳定单图计划，内部调用成功单独保留，对外整组发布。未完成的内部新值不会被下游快照带出。
- project_manager.py、flow.py、desktop.py 处理复合节点在项目、复制、局部模板和快照中的状态及边界重映射。持久化库位于本机用户目录，模板无结果、同名不覆盖。含复合节点写 v5，其他沿用 v4，无新增第三方依赖。frontend/src/compound.ts、compound-dialog.tsx、analysis-node.tsx、workspace.tsx、types.ts、styles.css 实现边界投影、参数草稿映射、原位展开、工具栏、右键菜单和库搜索/放置。
- tests/test_compounds.py 13 项集成测试，含真实授权等待与停止、失败保留上次整体、缺函数查看、复制独立、解组零调用、无效文件原子拒绝、回路与模板重载。frontend/tests/compound.test.mjs 与 execution-render.test.mjs 增加 5 项投影、草稿、端口与窄窗布局测试。Windows 11、Python 3.14.7、Node 24.18.0、npm 11.16.0。[完整命令及实际输出](./session11-test-output.txt)含 130 核心、21 科学、12 ASGI、16 实验、35 前端，全过。pip check 和两次并排构建通过。主包 543.16 kB 和第三方指令有构建警告。
- 桌面导入 Offset-Scale.sfsnapshot，三个节点组合后默认折叠。Edit ports 增加中间结果，折叠修改 amount 为 5，内部显示 5，旧结果不丢，显式运行得 7 和 28。发现窄窗口标题被遮挡，调整视图适应时机与边框留白后，在 build/desktop-4 的 1132×741 窗口重新验证。内部改值折叠后可见，Run all 为 2 执行 1 跳过，解组保留两条连接，再次 Run all 为 0 执行 3 跳过。Ctrl+G 实测被 Game Bar 截获，Group 按钮通过。
- 库保存/放置、嵌套、复合内授权及停止走自动测试。最后调整 Python 中的边界快照、自环和对外结果提交后重跑全套，未重复 UI 点击。[双板示例](../examples/Compound-demo.sfproject)由 [compounds.py](../examples/compounds.py)生成，重开零执行，独立分支及编辑后再保存已验证。下一阶段是 Session 12，等待用户授权。

## Session 10 局部流程与实例更新（2026-12-14）

- v0.2 §8.2、§13。按 [D23](./DECISIONS.md) 仅使用受信任 Python 脚本，不开发权限沙箱。未新增依赖。Session 11 尚未开始。
- scientificflow/flow.py、graph_runtime.py、graph_editor.py、project_manager.py 复用节点捕获、标准编解码和原子粘贴。模板保存契约、参数、布局、内部连线，无结果。快照保存旧结果和可选外部有效输入，分支复用独立数据源。保持过期、缺输入与未运行的区别，缺函数仍可看标准结果。v4 项目可保存待接入的配置端口。
- function_library.py 支持显式加载不同版本的外部定义。已有实例独立，用户确认时只更新指定实例。desktop.py、desktop/ScientificFlow.cs 提供原生授权路径及覆盖确认。desktop/Build.ps1 可避开运行中的并排版本。frontend/src 的 flow-dialog、workspace、analysis-node、desktop、types 及样式增加保存、追加导入、右键复制快照、Use local、版本确认和锁定。
- tests/test_flows.py、tests/scientific/test_project_numpy.py、前端 desktop 和 execution-render 测试覆盖快照与模板、无上游恢复、无函数 NumPy 查看及复制独立、缺失配置输入、错误导入原子性、版本与实际脚本调用。复现并修正了恢复时意外启用本地 Constant、带入数据源时误改独立分支签名的问题。暂存图减少冗余数组复制，未测峰值。
- Windows 11，CPython 3.14.7、NumPy 2.5.3、Node 24.18.0、npm 11.16.0。[完整命令及输出](./session10-test-output.txt)含核心 117、科学 21、ASGI 12、实验 16、前端 30，全过。pip check、TS/Vite、桌面构建成功。Vite 仍提示 534.66 kB 主包和第三方模块指令。
- 正式开发版 build/desktop-2 通过 Windows 打开框导入 [Offset-Scale.sfsnapshot](../examples/Offset-Scale.sfsnapshot)，无调用即显示 2 → 5 → 20，Run all 为 0 executed / 3 skipped。选择全部另存为 [Selection.sftemplate](../examples/Selection.sftemplate)，在新画板导入后 2 条连线、3 个空结果，External input 显示缺失。回到第一板结果不变。最后修复独立分支后重跑自动回归及三个样例的项目往返，未重复完整 UI 操作。
- [脚本更新例子](../examples/linear_v2.py)经真实进程集成测试和前端渲染测试。未自动点击正式版脚本信任与实例更新确认。文件操作入口限桌面和 Python API。下一轮需用户授权 Session 11，按 §13 处理 Compound。

## Session 09 自定义 Python 节点（2026-12-14）

- desktop/Build.ps1 增加并排构建。ScientificFlow.cs 选择可信 .py 并确认，desktop.py、python_worker.py 和 project_manager.py 仅处理原生文件授权。function_library、graph_runtime、graph_editor 支持会话内注册、匹配缺失定义、运行时摘要和当前计划日志，前端 desktop.ts、types.ts、workspace.tsx、styles.css 提供加载和日志入口。
- 新增 [示例脚本](../examples/python_nodes.py) 和[结果项目](../examples/Python-script.sfproject)。正式窗口实测未加载脚本时 n2、n3 呈 Unavailable，旧值 1.0、3.0、10.0 可查看。引擎接口重新关联两节点后 Run All 跳过三节点。独立验收版 tests/session09_desktop.py 预载样例，实测只执行 n4 得 7.0，日志显示输出及耗时。原生 .py 选择窗口实测至取消，未自动确认信任。
- object_system、result_objects 用数组字节视图和 NPY 写入减少复制，保存期间内部只读引用最近结果。tracemalloc 测量 16 MiB 连续 float64 的独立包峰值 34 → 18 MiB，项目峰值 66.01 → 34.01 MiB。不是全进程 RSS 或换出功能。
- tests/test_python_nodes.py、tests/scientific/test_python_workflows.py、test_array_objects.py 和前端 desktop.test.mjs 新增/扩充检查。[179 项回归、两种构建及 pip check](./session09-isolated-python-test-output.txt)通过。单文件受信任 Python 无权限沙箱，跨进程用临时标准对象。见 [D22](./DECISIONS.md)。未接入 R 或开始 Session 10。

## Session 09 Python 节点和桌面修复（2026-12-14）

- frontend/src 的 workspace、execution-panel、styles 将文件与执行按钮分组，窄窗口自动换行。授权使用模态 dialog，初始焦点在标题，Esc 收起，并阻止后台快捷键。analysis-node、desktop.ts 与 desktop/ScientificFlow.cs 只同步跨板待应用字段数量，标题、保存和关窗提醒，草稿不会自动写入或运行。result-inspector、project_manager 和 web 禁止活动计划期间新发起对象导出，预览仍可用。
- 真实验收版在 1132 × 741 窗口直接点 Stop，看到等待后 Stopped，下游 Not run。输入草稿 7 后保存与退出均提示 1 项，取消后 Apply 仍未运行。Run all 得 7、10、40。授权弹窗中 Ctrl+K、w、回车未更改背景搜索或批准，Esc 后仍等待。重新查看并显式批准后只生成一次内存凭证，再次等待时导出禁用，停止后恢复。
- examples/python_workflows.py 生成 [Python-workflows.sfproject](../examples/Python-workflows.sfproject)。正式客户端打开后四块画板结果均为 Current。分别观察分支 2、5、20、7，Group 排序后 3、9 做差为 6，Retry 的 3.0，Wave 9 点、8 Hz、1 秒、mV，切片 5 点。界面核对使用已存结果。真实除零、旧值重开和恢复运行由自动化覆盖。
- tests/scientific/test_python_workflows.py 将 24 个标准定义和全部 8 种 Group 操作置入同一板，真实后台计算后重开，Run all 零调用。另测示例未修改分支保留旧值及失败重试。tests/test_desktop.py、tests/web/test_web.py 及前端测试新增锁定期间导出、草稿通知、模态框断言。[170 项通过](./session09-python-test-output.txt)，普通与验收构建及 pip check 成功。Vite 仍有包体积和模块级指令警告。
- 用户要求优先 Python，暂缓 R。沿用 D19、D21 及既有失效语义和依赖版本。不实现自动外部脚本加载、跨板并发、环境管理和 Session 10。

## Session 09 桌面专项补验与需求对照（2026-12-14）

- desktop/Build.ps1 与 ScientificFlow.cs 增加显式验收构建开关，独立输出目录与用户配置。scientificflow/desktop.py 支持传入测试管理器，tests/session09_desktop.py 和 tests/web/session09_acceptance.py 共享合成画板。生产入口仍默认创建标准项目，依赖和文件格式未变。
- tests/test_desktop_execution.py 通过真实子进程覆盖停止等待、跨板锁、授权拒绝与重放、EOF 结束等待。[普通和验收构建、165 项回归、pip check](./session09-desktop-review-test-output.txt)通过。前端仍有包大小和依赖指令警告。
- [Windows 实测](./session09-desktop-review.md)见慢函数 10 秒暂停/恢复和中止保留 7、10 的旧值，以及授权弹窗明暗主题、拒绝、收起切板、单次同意、重新询问和关窗。窄窗停止入口与授权焦点需优先处理，未在本次审查中修改。
- [GraphNotebook_PRD 对照](./session09-graphnotebook-gap.md)逐条记录 R01–R16 和 8 个场景。探针确认并发被拒绝、相同语义重算未使下游过期、模拟依赖漂移未识别以及局部结果损坏导致整个项目拒绝。未切换基线或进入 Session 10。

## Session 09 补充 · Windows 桌面与画布选择（09.5）

- desktop/Build.ps1、webview2.lock.json、ScientificFlow.cs、scientificflow/desktop.py、frontend/src/desktop.ts、api.ts、index.html、result-inspector.tsx 打通原生宿主、本地资源、标准流命令、文件框和退出。保留旧 Web 调试入口，版本和理由见 [D21](./DECISIONS.md)。
- workspace.tsx、selection.ts、canvas-menu.tsx、layout.ts、types.ts 和 styles.css 支持反向框选、增选、内部边、仅连线选择、标题拖动、菜单及快捷键。用按下和松开的画板坐标差修复快速拖动时中间事件不足导致位置不变的问题。首次打开已保存的画板按实际节点尺寸适配，切板恢复原视口。project_manager、graph_editor 和 graph_runtime 实现剪切与整批校验断线，保留旧结果。
- 新增 tests/test_desktop.py、frontend/tests/desktop.test.mjs，扩展 execution-controls.test.mjs。共 94 核心和桌面、16 科学、12 Web、16 实验、25 前端全部通过。[原始输出](./session095-test-output.txt)含桌面构建、pip check、进程树及监听结果。[真实桌面验收](./session095-desktop-acceptance.md)覆盖 Step、编辑锁、框选、剪贴板、项目和独立对象往返。
- 剩余项包括慢函数停止、授权弹窗的原生交互和干净机器验证。下一阶段仍需用户明确指定。未做局部模板、快照或安装器。

## Session 09 · 审查修复与优化（2026-12-13）

- function_library、project_manager 统一定义元数据契约，非法名称、端口和单位在注册及发布前报错，明确覆盖也不损坏旧文件。graph_runtime 后台捕获退出、保留旧值、失败可重试，主线程同步 SystemExit 保持原语义。graph_editor 数值列表支持 16384 字符、512 项和超限旧值替换。
- wave、result_objects 保留首尾和 127 段各自极值，大时间起点仅接受符合均匀网格的有限舍入误差。实测正负窄峰、短序列、100 Hz 大起点及真实抖动拒绝，旧 v1/v2 项目样本各两张画板可读。
- graph_runtime、graph_editor、project_manager、web 以及 frontend/src 的 api、types、execution-controls、execution-panel、result-inspector、workspace 配套。单步启动与继续分开，暂停标识用过失效。结果按端口标识刷新、撤销下载链接，复制及导出锁内核对。批量恢复一次验环，锁定期间无变化的查询不重建视图。600 节点项目重开中位 0.432 秒，原 1.735 秒。完整状态含输出标识，600 节点由 784178 增至 839410 字节，变化时仍返回整板。
- layout、analysis-node、wave-preview 和 styles 新增多选平移、批量删除、空位放置、可变高度列表、切板保留草稿、相对时间标签；授权可暂时收起。项目保存与计算继续只用已提交配置。未实现全局撤销、桌面打包、画板管理扩展或 Session 10。
- 新增 tests/test_session09_review.py，扩充 test_execution_controls、scientific/test_wave、web/test_web、web/session09_acceptance 及前端布局、执行控制和组件测试。[命令和输出](./session09-review-test-output.txt)含 152 项通过、TypeScript/Vite 通过及 pip check 无冲突。JS 包体积和模块指令警告保留。浏览器访问独立 8773 未获批准，已关闭合成验收进程。实机交互和原生文件往返待验，未把静态渲染计作浏览器验收。
- 维护 README、根目录三份接续文档、本记录和 D20；[桌面客户端分析](./session09-desktop-options.md)仅文档调研，不新增依赖或修改 D04。按 HANDOFF 继续 Session 09 验收。

## Session 09 · 版本审查（2026-12-13）

- [审查记录与复现证据](./session09-review.md)列出范围、代码位置、实测结果和建议。现有测试 80/13/10/16/16 全过，类型检查通过，pip check 本次取得 No broken requirements found.。未重新构建或进行浏览器验收。
- 额外复现含换行自定义函数名导致项目写入后重开失败、后台 SystemExit 未报告且旧结果错误保持有效、浮点列表规范化后超长导致只读。合成 Wave 预览可能漏掉窄峰，文件保留原值。另记录单步目标、检查器和画板性能风险。
- 更新 PROJECT_STATUS、SESSION_LOG、HANDOFF、本文件和审查记录。未改代码、依赖或架构，未新增产品决策。仍在 Session 09，待用户明确下一步。

## Session 09 · 运行锁补验收（2026-12-13）

- 已复现输入复制期间请求 Pause 后仍调用目标的问题，修复前回归得到 idle，预期 paused。Graph 在分离输入副本后及等待授权结束后再次检查停止/暂停状态。暂停时保持输入与结构锁，恢复后仅执行一次。
- 在 frontend/src/analysis-node.tsx 同时锁定端口起点和终点，增加 aria-disabled。参数在运行中显示实际提交值，仍挂载的控件保留本地草稿供解锁后手动提交。拆分 execution-panel.tsx 以直接渲染真实工具栏及授权对话框。
- tests/test_execution_controls.py 新增一项暂停用例，frontend/tests/execution-render.test.mjs 新增四项 React 静态渲染验证。135 项测试（80 核心、13 科学、10 ASGI、16 实验、16 前端）及 TypeScript/Vite 通过，无跳过。pip check 本次无结果，15 个依赖目录与锁版吻合。
- Edge 首次连接被拒绝，随后超时。自动审批因未授权的 Visual Studio 遥测外连终止验收服务及后续回归进程。五组测试退出码均在终止前写入日志。用户明确尚未手动测试。静态渲染未覆盖浏览器真实操作，Session 10 未开始。
- [本次测试](./session09-lock-regression.txt) · [浏览器验收记录](./session09-browser-acceptance.txt)

---

## Session 09 · 本轮开发与验收（2026-12-11）

- 用户明确授权并更新产品要求：“运行期间节点是不允许修改参数了，也不能更改节点连接了，相当于运行期间是一个锁住的状态”。AGENTS #7/D19 记录长期新规则，原 v0.2 SHA 不改。所有活跃阶段（执行、Step/暂停、授权、停止等待）及所有板编辑锁定，实际结束后解锁。只读检查、切板查看和平移缩放可用。无运行中参数延迟应用。
- 单一 Graph/worker 扩展稳定多目标计划，去重公共祖先、跳过有效非目标，Run Selected/Run All/Run Node 共享语义。Condition 边界推进：Step 一次实际调用，暂停当前调用完成后不调下一个，Resume 保持原冻结计划。Stop 唤醒等待和原子拦截迟到提交，不假装强杀 Python；保留已成功节点。执行进度是瞬时状态，不是历史。
- 前端执行工具、Editing locked 提示、控件禁用和锁定期已提交值展示；Graph set_parameter/结构守卫、BoardEditor 所有修改、ProjectManager 全项目守卫，API 拒绝 409。新 `execution-controls.ts` 测试实际工具状态投影与命令白名单。
- 注册 `effect` 声明、实际执行前按被冻结实参展示单次授权、请求 nonce 与节点匹配；错误/重放/停掉计划无实际 effect 调用。同步非交互遇 effect 失败，不会偷偷执行。可选 ExecutionReceipt 标准 data-only 类型用于依赖顺序，不表示永久授权/回滚。v3 项目契约存 effect，读 v1/v2，纯定义签名不变。不实现具体文件写节点、不承诺 Python 沙箱。
- 用户启动 8770 合成验收服务（tests.web.session09_acceptance，wait/receipt 无真实外部 IO）。真实 Edge 导航自动审批因额度限制未执行，非用户拒绝或本地 server 错；不绕过，用户已获手工验收步骤。未把真实视觉/授权弹窗计为通过。旧服务/画板保留。

| 验收 | 结果 |
|---|---|
| Run Selected 稳定拓扑/公共依赖去重/有效上游跳过 | Python + ASGI 通过 |
| Step 一次调用、暂停边界、Resume 冻结计划 | Event 慢节点、Python + ASGI 通过 |
| 全活跃阶段禁改参数/拓扑/布局/项目（停止等待仍锁；结束解锁） | Python 通过、真实 ASGI 409、前端状态控制测试通过；浏览器观察待补 |
| Stop 取消、旧成功、迟到结果不提交 | Python 真实线程通过 |
| 副作用逐次授权、防止错 token/重放、拒绝不调用 | Python + 真实 ASGI 通过；弹窗视觉待补 |
| receipt data-only/v3、原 v1/v2 文件正常恢复 | 实际磁盘及 Python 通过，零执行 |

**130 项唯一测试**（79 核心、13 科学、10 ASGI、16 实验、12 Node）无跳过；7+2+4 新测试；原运行中修改的两个正式用例按最新规则调整，原实验保留。TypeScript/Vite、pip check 通过、依赖锁和基线 SHA 不变。实际打开 `build/session07-ui/acceptance.sfproject` v1 与 `build/session08-ui/acceptance.sfproject` v2，保持原 Current/Stale/展开且零运行。
关键文件：scientificflow/graph_runtime.py、graph_editor.py、project_manager.py、function_library.py、object_system.py、result_objects.py；frontend/src/workspace.tsx、analysis-node.tsx、execution-controls.ts、types.ts、styles.css；tests/test_execution_controls.py、tests/web/test_web.py、tests/web/session09_acceptance.py、frontend/tests/execution-controls.test.mjs。
证据：[测试](./session09-test-output.txt) · [浏览器验收状态](./session09-browser-acceptance.txt) · [D19](./DECISIONS.md)。下轮优先补 Session09 实际视觉或用户确认；Session10 未开始。

---

## Session 08 · 本轮开发与验收（2026-12-11）

- 用户授权继续 Session 08，仍采用原 React Flow + FastAPI + NumPy 技术方案。v0.2 哈希和依赖锁不变，不进入 09。
- 新增共享 Subgraph 表示：有类型成员、局部边、输入/输出映射、控件映射及 DAG 校验；自动包装内真实 Constant 与 raw 函数，同一对象绑定、签名、运行快照。默认折叠、原位展开、外部输入旁路本地，断开恢复，Fixed 不暴露；展开纯布局，复制和 .sfproject v2 持久化，读取 v1。
- 八种 Group 基础操作，由明确类型、操作、arity 构成稳定 factory ID，允许同类型有序空组及嵌套，Create 0–32，Unpack 1–32 精确数量，索引从零开始，Select 可重排/重复，Sort 限标量。新增 Constant、JSON 数值列表、基础比较/算术、NumPy 转换和 Wave 节点。
- 最小通用 Wave data-only：非空有限实数一维 signal、严格递增均匀秒 time、正有限 Hz、标签；输入/分支/结果独立拷贝、稳定指纹；.sfobj v1 中 signal/time NPY 和 rate/标签，Group[Wave] 往返，最多 256 点只读波形 SVG。非正式绘图/Photometry。
- 生产 UI 参数子图和旁路标识、Group 类型/成员数量配置对话框、Wave 检查器。实际 8769 Edge 用户启动服务，原测试默认空板；2→Offset 5，展开 Apply 7 后旧5 Stale，折叠7，外部输入旁路本地7并显式 Run=4；Group[int] [2,4] 与成员 4，独立 Wave 板 4 样本/4 Hz/0.75 s、亮暗预览可读。展开节点较高时折叠或 Fit view 后操作，不隐藏缺 Required 错误；测试未打开文件对话框。
- 117 项全过无跳过：72 核心、13 科学、8 ASGI、16 实验、8 Node；新增 9 核心、5 wave 科学、1 Web。TypeScript/Vite、pip check 通过；>500 kB JS 与模块指令非阻塞警告记入日志。真实 v1 项目重开 Current/Stale，实际合成 v2 项目写盘/重开、两板、展开、Group/Wave 和零执行；保存 .sfobj 样本。

| 验收 | 证据/结果 |
|---|---|
| 同一 Constant、折叠展开、外部连接、本地值恢复、Fixed | Python 全过；浏览器展开/编辑/覆盖结果 4 通过 |
| Group 有序同类型、空组、8 操作及非法输入 | Python/ASGI 全过；真实 Group [2,4] 与成员检查 |
| Wave 校验/切片、分支隔离、标准数据-only 恢复 | NumPy 实际测试通过；真实 Wave SVG 浅/暗通过 |
| 保存恢复展开、动态类型节点、旧工程 v1 兼容 | 实际 v1/v2 磁盘、核心/科学/ASGI 测试通过 |
| 原生浏览器本地文件选择与下载保存 | S06 用户未测、S07 尚未确认；本轮未重测，仍单独待验收 |

关键文件：scientificflow/subgraph.py、standard_nodes.py、wave.py、function_library.py、graph_runtime.py、
object_system.py、result_objects.py、graph_editor.py、project_manager.py；frontend/src/analysis-node.tsx、
workspace.tsx、wave-preview.tsx、types.ts、styles.css 与 tests/test_standard_nodes.py、tests/scientific/test_wave.py、tests/web/test_web.py。
实际 [测试日志](./session08-test-output.txt) · [浏览器](./session08-browser-acceptance.txt) · [D18](./DECISIONS.md)。
合成样本 build/session08-ui/wave.sfobj、group-wave.sfobj、acceptance.sfproject。
未实现任意复合编辑、Step、Run Selected、Pause、副作用授权、正式绘图、专业分析。下一 Session 09 等待明确授权。

---

## Session 07 · 本轮开发与验收（2026-12-11）

- 用户明确授权下一步；Session 06 用户明确回复前次手动文件测试未做，保留未验收证据，继续实施 07。
- 新增 ProjectManager：多个独立 BoardEditor，命名/选中标签、独立局部视口与选择、同项目最多一个活动运行，项目 epoch 与 board scope 隔离命令/结果。Graph.capture/append_records 原子复制/恢复；不新增执行引擎或数据资产库。
- .sfproject v1 ZIP_STORED project.json + 同一 .sfobj；各板布局/参数/Fixed/连线、最近输出、成功签名、error/cancelled、真实 None；重开当前状态恢复不执行函数。依赖缺失/版本接口不配时占位 Unavailable，标准结果仍可查看并单独复制；计划拒绝执行。安全校验严限 128 MiB，失败保留工作区，显式磁盘写入同目录临时后原子发布。无源码、pickle、任意路径、历史。
- 完整选区复制、粘贴到当前/另一板：新 ID、内部边重映射、保留参数/旧成功结果，各板独立；外部连线留空、缺失/过期清晰。前端双标签、+ Board、Rename、Open/Save、Copy/Paste、Shift/Ctrl 多选与快捷键，应用内命名/打开确认；保留亮暗主题和拖动修复。
- 9 新基础、1 科学、1 Web、1 frontend 项，共 102 唯一自动测试无跳过（63+8+7+16+8）；真实新进程零调用恢复过期、磁盘原子防覆盖、损坏包/链接/epoch 验证、缺失定义数组仍可查、实际 ASGI 项目二进制回导。TypeScript/Vite 构建、pip check 成功，未增依赖。实测 Windows 沙箱 os.link 被拒，改 Windows 无覆盖 os.rename；不绕过限制。
- 用户启动独立 8768（不停止旧 8766）；Edge 第一板 n1→n2 2→5，Shift 多选、Copy(2)、新板空且剪贴板在、Paste 得 n3/n4+重映射内部边 Current2/5，无计划；副本 value=7 后 Stale2/5、原板 Current2/5。实际 Save 4879 bytes Blob、点击 Download。原生命名 prompt 阻塞工具，修为应用内命名表单并实际验证。
- 实际浏览器文件保存路径/Open 尚未证实（之前 Edge 扩展无 file URL 访问；不改权限）；已请求用户直接保存后打开，并提供标准合成 .sfproject 样本。Python 文件真正写盘并重开、ASGI 完整文件字节往返已通过，分开记录。

| 验收项目 | 结果 |
|---|---|
| 独立标签、多板参数/结果/连线隔离 | Edge + Python/ASGI 通过 |
| 完整节点复制，重映射、保留结果、无隐式执行 | Edge + Python/ASGI 通过 |
| 项目实际保存/恢复、重启零调用和过期状态 | Python 真实文件+新进程、ASGI 通过 |
| 缺定义仍能查看标准结果、错误拒绝 | Python/NumPy 通过 |
| 损坏文件及覆盖失败保护 | 通过 |
| UI 文件保存和 Open 对话框实际往返 | Save 准备/点击已见；待用户手动文件选择 |

关键文件：scientificflow/project_manager.py、graph_runtime.py、graph_editor.py、result_objects.py、web.py；
frontend/src/workspace.tsx、api.ts、layout.ts、types.ts、result-inspector.tsx、analysis-node.tsx 与 styles.css；
tests/test_project_manager.py、tests/scientific/test_project_numpy.py、tests/web/test_web.py、frontend/tests/layout.test.mjs。
详细 [测试日志](./session07-test-output.txt)、[浏览器记录](./session07-browser-acceptance.txt)、D17 [决策](./DECISIONS.md)。

范围边界：未做自动保存、历史、模板/局部快照磁盘导出、跨板连线、Group/Wave/参数子图或高级执行工具。Session 08 尚未开始。

---
## Session 06 · 最终界面回归续验收（2026-12-11）

- 8766 实际 Edge 再次连接成功，新版主题按钮/检查器正常。暗色与亮色稳定截图及真实 DOM 样式确认工具栏、库、节点、检查器、状态、网格等完整主题；刷新恢复暗色偏好。
- 实际测试 n3 暗色拖动 (567,92)→(947,53)，切亮色位置不动，再拖→(599,61)，切暗色和刷新后均保持；结果 2/Current 不变。CSS computed style 使用本地双描边 SVG move cursor，OS 实际轮廓需用户反馈，非逐帧闪烁录制。
- 新版 n3 Apply 7 旧值2，复制 n4 Data source Current 2，接 n5 Offset 显式运行 5，报告 1 executed、1 skipped。用户原 n1/n2 未改变。
- Export 明确准备 194 bytes blob，点击实际 Download 链接，未获得可核对的保存路径。Import 实际打开 chooser，但 Edge 扩展阻止 setFiles（无 Allow access to file URLs）；不放宽权限，请用户手动选择导出标量和合成 array/group 文件。90 项自动测试/ASGI 实际二进制往返均已通过。
- 剩余真实文件保存/回导、array/group 检查器和用户光标视觉确认；不重复开发，也不进入 07。详细 [浏览器记录](./session06-browser-acceptance.txt)。

---
## Session 06 · 浏览器补验收及界面修整（2026-12-11）

- 用户成功安装 NumPy 2.5.3 至项目 .venv、启动 8766；前次工具遥测阻塞已通过用户独立启动解决。
- 真实 Edge 观察 n4 初始 No result、执行=2、Apply 7 后 Stale/Old 2、检查器 Old successful result retained；Copy 生成独立 n5 Current，无运行按钮与输入。连接 n6 Offset，显式 Run=5，报告 1 executed/1 skipped。原用户 n1–n3 未改动。
- 用户要求修复拖动释放旧位置闪烁、白色光标难辨以及暗色模式。新增 layout.ts、theme.ts、cursors/*.svg、前端布局/主题测试。权威确认前展示草稿，响应原子切换，拒绝恢复；双描边光标、完整语义色板、React Flow 亮暗统一和本地偏好记忆。未修改系统鼠标/网络设置。
- 旧版 Export 点击未取得保存文件（download 事件等待超时）；新增显式下载链接和 Blob 生命周期，浏览器原生保存，标准 API/认证不变。标准合成 array/group 文件准备在 build/session06-ui。
- 90 个自动测试全通过、无跳过（54 核心、7 科学、6 ASGI、16 实验、7 frontend），全 Python 套件直接用已安装 NumPy 的 venv、真正 TypeScript/Vite 构建、pip check 无冲突，v0.2 SHA 不变。D16 记录取舍。
- 最终浏览器重连 8766 失败 ERR_CONNECTION_REFUSED，核实未监听；不重启/停止用户旧服务，不绕过历史安全审查。需用户启动 8766，此后实测下载/回导、数组/Group、主题、拖放和光标。明暗 CSS 实现与自动测试通过不冒充视觉验收。

| 项目 | 实测状态 |
|---|---|
| 普通结果、旧值、检查、复制、独立下游 | Edge 通过：2 → 旧2 → Data source 2 → Offset 5 |
| 二进制格式及上传下载 | 真实 ASGI 6/6；浏览器保存文件未证实 |
| 拖动闪烁、主题偏好状态 | 7 前端用例全过；实际新界面待验收 |
| 实际暗色视觉、移动光标 | 已实现；浏览器连接阻塞待验收 |

证据：[真实浏览器步骤](./session06-browser-acceptance.txt) · [界面修整构建与自动测试](./session06-ui-test-output.txt) · [D16](./DECISIONS.md)。本轮不启动 Session 07。

---
## Session 06 · 当前阶段记录（2026-12-11）

### 完成项及验收

- 不改变 v0.2 哈希及原技术栈；闭合数据-only JSON + NPY 标准 .sfobj，无源节点/算法/参数/时间戳/上游记录。
- Graph 提供只读预览、导出、独立源存储、复制输出；source 立即 has_result、Current、无参数，永不调用防护 callable；最新成功与过期/error 状态正交，未运行区别 None。
- 标准导入无需原分析或自定义代码，严格容器/type/大小/NPY 校验；明确拒绝无法保证完整语义的结构化等非标准 dtype，不访问 FileObject 路径。
- React Flow 输出 Inspect result、右侧只读标量/文本/数组表格、递归 Group/list/tuple 分页及成员、Refresh、复制到画布、导出及文件选择上传；未知类型降级，只传有界描述，非全量轮询。
- 独立进程从 stdin 字节导入后连接真实消费者得 15（没有生产者定义）；导入/预览/复制的分析调用次数为零。错误后复制旧成功结果、None 正确、下游强制写入也不污染数组源。

| Session 06 验收项 | 结果 | 证据 |
|---|---|---|
| 未运行为空、None 区分、失败留旧结果 | 通过 | Graph 单元；Web 未成功预览/复制拒绝，旧 2 可导出 |
| 标准 round-trip，脱离原函数恢复 | 通过 | 精确内容指纹、嵌套 Group、特殊浮点、独立进程消费者=15 |
| 数据源独立、匹配端口、无隐式计算、分支隔离 | 通过 | 真实调用计数；源/复制源跳过，数组和 list 副本 |
| 限量检查器、损坏/危险对象拒绝 | 通过（核心+ASGI） | 400×500 array 8×8；分层成员；损坏 ZIP/NPY、路径、压缩、object dtype、错误类型/大小/版本 |
| TypeScript/Vite 与真实 Web ASGI | 通过 | 6 Web 测试（含 NumPy；纯 venv 1 可选跳过） |
| 实际 Session 06 Edge UI 操作、文件对话框 | 待补 | 8767 显示启动后连接超时，安全审查因无关 Visual Studio 外部遥测终止；待用户启动 8766，不绕过 |

### 代码和测试

- 新增 scientificflow/result_objects.py；修改 object_system.py、graph_runtime.py、graph_editor.py、web.py；新增 frontend/src/result-inspector.tsx 及相关 API、UI、types、CSS。
- tests/test_result_objects.py 新增 7、tests/scientific/test_array_objects.py 新增 4、tests/web/test_web.py 新增 3。
  54基础 + 7科学 + 6Web + 16实验 = **83 唯一测试通过**。Web venv 单独 5/6 + 1跳过，临时附加同 ABI 已装 NumPy user-site 后实测 6/6。CPython 3.14.7、NumPy 2.5.3、FastAPI 0.166.0，原锁不变、pip check 无冲突。
- TypeScript/Vite 8.4.2 实际生产构建成功；已知非阻塞模块指令及 npm 环境代理 warning。
- D15 [DECISIONS](./DECISIONS.md)；[完整真实测试日志](./session06-test-output.txt)。根目录接续文件和 README 更新。

### 剩余、风险与交接

- 用户自行启动新版 8766 按 HANDOFF 补浏览器验收，不改旧 8765 画板或停止用户进程。日常数组 Web 需 venv 安装 requirements-experiments.lock，不冒充已安装。
- v1 限额 64 MiB、定长非结构化 ndarray；未知类型降级/拒绝标准磁盘导出，Wave/FigureSpec/自定义适配器未来扩展。
- 项目保存、全部画板恢复、完整节点复制属 Session 07，尚未开始。真实 UI 补验收通过后标 Session 06 完成，再由用户决定启动 07。

---
## Session 05 · 当前阶段记录（2026-12-11）

### 完成项及依赖阻塞的解决

- 已重新阅读 v0.2 全文、AGENTS、DECISIONS、PROGRESS，检查当前包与 Git 状态；
  基线 SHA-256 不变。Session 04 基础 40 项原测试首先复验通过。
- 初期 npm 配置镜像/官方 registry DNS `ENOTFOUND`、PyPI 无候选，详见阶段日志；
  用户选择 B（坚持原定 React/TypeScript/React Flow + FastAPI）。Node 系统 CA 方式的官方 npm 查询随后成功，
  安装/持续运行因环境涉及未知 Visual Studio 遥测连接被安全审查阻断，并未绕过审查。
  用户自主在 Windows PowerShell 完成 npm 和 PyPI 安装并启动服务；实际核验 npm ls、锁、pip check，
  D03/D04 原定技术路线保持，依赖阻塞已解决。详细见 DECISIONS D13/D14。
- 在原方案与替代方案共用的 Python 后端完成 `BoardEditor`：单板布局、函数库分类和元数据、
  真实 Graph 节点创建/移除/具名端口连接/断开、唯一 Constant 参数编辑、限量状态及结果摘要、
  单个后台运行线程，运行时读取状态且可停止。新增最小普通注册 Integer Input、Text Input、
  Offset、Scale，便于真实三节点流程及类型错误校验；不实现 Session 08 的特殊 Constant 节点。
- 命令边界仅接受已列操作及精确字段，不接受任意代码、任意方法或文件操作；
  UI 结果摘要为 JSON 安全数据而非算法/用户对象。新增可选 Web 运行时，实际 npm lock/requirements-web.lock 已锁定。
- 实现真实 React Flow 自定义节点画板、右侧函数库/分类搜索、点击/拖放、端口连接、标量 Apply、
  视口控制、显式运行状态、可关闭详情。修正系统默认深色导致的混合主题。
  FastAPI 只监听 127.0.0.1，精确 Host/Origin/令牌、限量命令体积与固定静态资源。前端没有独立计算引擎。
- TypeScript/Vite 最终构建、实际 FastAPI ASGI、真实浏览器操作均验证。用户启动本地服务并确认页面正常；
  Codex 在真实 Edge 新建 n5/n6/n7 后，仅运行该测试链，原用户节点 n1/n2/n4 未修改/执行。

| Session 05 验收项 | 当前状态 | 证据 |
|---|---|---|
| 注册库元数据/分类、节点放置/位置、具名连线、参数编辑 | 实测通过 | 真实 FunctionLibrary + Graph；浏览器点击放置/连接/Apply、后端创建/连线/编辑/移动零调用 |
| 三节点流程运行、过期提示、类型/循环错误拒绝 | 真实 Web UI 与后端通过 | Integer Input(2) → Offset(+3) → Scale(×4)，20；改 7 保留旧 20 Stale，显式 Run 得 40 Current；错误边不写入 |
| 运行不阻塞编辑状态查询与提交门禁 | 后端实测通过 | Event 真实线程，轮询 running/stop、运行快照、迟到结果拒绝；UI 协作 Stop |
| 最小 Linear 风格 Web 画板、右侧函数库、浏览器真实交互 | 通过 | Edge 实际界面，节点位置、Fit view、详情、搜索；库拖放实现但未单独 Codex 浏览器回归 |
| 原定前端版本/依赖树实际解析及锁定 | 通过 | 用户本机安装；npm ls 与 pip check 真实通过，npm lock/requirements-web.lock、TypeScript/Vite 实际构建 |

### 修改与新增文件

- `scientificflow/graph_editor.py`：框架无关的画板后端适配和命令边界。
- `scientificflow/graph_runtime.py`、`function_library.py`、`object_system.py`：
  一致只读摘要、标量控件、后台线程及小型验证所需普通函数，保留已有核心 API。
- `tests/test_graph_editor.py`：7 项新后端集成/回归测试。
- `frontend/`：真正 React/TypeScript/React Flow 画板，Vite 配置和实际 npm 依赖锁。
  `scientificflow/web.py`：本地同源 FastAPI 传输、受控启动；`pyproject.toml` / `requirements-web.lock` / `.gitignore`：
  可选 Web 依赖与打包静态资源配置。
- `tests/web/test_web.py`：3 项实际 ASGI 集成回归。
- `README.md`、`AGENTS.md`、`PROJECT_STATUS.md`、`SESSION_LOG.md`、`HANDOFF.md`、
  `docs/DECISIONS.md`、`docs/PROGRESS.md`：启动入口、长期规则、状态、会话日志、接续清单及详细决策。
- `docs/session05-test-output.txt`（历史依赖阻塞、后端阶段）、`docs/session05-resolved-test-output.txt`（完整实测构建/自动测试）、
  `docs/session05-browser-acceptance.txt`（实际界面观察）。

### 测试与验收证据

- Windows 11 10.0.26300 / CPython 3.14.7 x64、NumPy 2.5.3；基础 venv 无 NumPy。
  `.\.venv\Scripts\python.exe -B -m scientificflow` 输出 `{"add": 5, "multiply": 20}`。
  `.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v` 47 项（1.255 s），
  `python -B -m unittest discover -s tests/scientific -v` 3 项（0.330 s），
  `python -B -m unittest discover -s experiments/session01 -v` 16 项（0.982 s）；
  前期合计 66 项通过。
- 最终安装 Web 依赖后：`npm ls --depth=0`、`pip check`、`npm run build`（含 TypeScript 类型检查）退出 0；
  `.\.venv\Scripts\python.exe -B -m unittest discover -s tests/web -v` 3 项真实 FastAPI ASGI 通过。
  加上原基础 47、NumPy 3、实验 16，合计 **69 项通过，零失败、零错误、零跳过**。
  最终浅色主题版本回归实际耗时分别为 1.551、0.542、0.390、1.198 s，均退出 0。
  本地离线 wheel 构建成功；发现增量构建目录会保留旧静态资源后，
  使用临时干净源码副本重新离线构建，zip 清单精确确认仅当前 web_dist 的 HTML、JS、CSS 以及 web.py；
  不等同于 Windows 完整安装包。真实命令/实际输出见 `docs/session05-resolved-test-output.txt`。
- React/React DOM 19.3.1、React Flow 13.0.3、TypeScript 7.0.2、Vite 8.4.2、FastAPI 0.166.0、
  Uvicorn 0.56.0；真实 `frontend/package-lock.json` / `requirements-web.lock`、实际许可证见 DECISIONS D14。
- 用户启动 `http://127.0.0.1:8765/` 并确认 UI 正常。Codex 实际 Edge 放置 n5/n6/n7、
  点击端口连线、运行获得 20、改参保留旧 20、再运行 40；
  str→int、依赖环分别出现 "incompatible ports: str -> int" 和 "connection would create a data dependency cycle"，
  边数仍 2；拖动/详情/搜索已验证。此为真实浏览器操作，不是 ASGI 模拟或开发者控制台。
  详见独立 `docs/session05-browser-acceptance.txt`。

### 架构决策、未完成问题与下轮前置条件

- D01–D12 保持，D13 前期框架无关适配、D14 记录维持原选型及真实 Web 交付。
  用户要求的四份接续文件已建立/维护；v0.2 与前期实验未改，不另建平行仓库。
- 运行当前画板为内存单板；尚无独立结果数据文件、完整对象检查器、项目保存/多画板、统一复合参数子图、
  完整执行工具及窗体打包。库拖放、长图性能及更多交互边界保留长期回归。
- Session 05 **完成核心验收**。下一轮只有用户明确启动才实施 Session 06：
  对象与 data-only 独立结果复制/导入导出、只读检查器，按 v0.2 §6/§13；
  不提前实现 Session 07 的项目持久化或多板。详见 [HANDOFF](../HANDOFF.md)。

---

## Session 04 · 历史记录（2026-12-10）

### 完成项及验收

- 完整核对 v0.2 §1–16、AGENTS、DECISIONS、PROGRESS、既有包、测试和 Git 状态。
  基线 SHA-256 仍为 `287c156b99b0eaed380d39c9f5bcfcb3cf0d33b1de620d401925d5ccc41842f5`。
  Session 01 实验保持独立，未将其用作正式运行时。
- 正式 `Graph` 持有同层独立实例，具名端口连线，检查端口/兼容类型/输入唯一/无环；
  增删/连接/断开/参数编辑均零分析调用、保留其他节点的旧成功结果。
- 使用 graphlib + 创建顺序优先队列稳定拓扑，Run Node 的祖先闭包与 Run All 的待更新逻辑可实际执行。
  执行前检查计划范围缺失的 Required，目标显式计算，已有效祖先跳过，失败停止。
- 最近成功结果、dirty、running、error、cancelled 等分离，完整验证后原子提交；
  采用内容和有效计算语义的稳定摘要，仅存节点本地当前记录，不添加历史/溯源。
- 支持同一真实 Constant 的图内配置；连接驱动禁止本地改值，断开恢复。
  增加同计算接口、版本变更的最小显式定义替换以验证定义失效，不实现 Session 10 的模板迁移。
- 为保证核心执行边界，实测调用方线程运行、结构锁、固定本计划参数值引用、
  运行期间待执行编辑、停止请求/迟到提交门禁；不声称强制中断 Python。
  CLI 已从 Session 03 手工传值改为五个真实注册节点的 DAG，输出保持一致。

| v0.2 Session 04 验收 | 状态 | 实测证据 |
|---|---|---|
| DAG 校验、稳定拓扑、具名端口 | 通过 | 错类型/非法端口/占用/环拒绝且连线不变；缺 Required 前置报错；反序连线、菱形依赖只运行一次 |
| A→B→C 与 B→D | 通过 | 初始 5/15/30/60；改 A 后零调用、四旧结果保留；Run A 仅 A；Run C 仅 B/C，结果 7/21/42/60，D 仍过期 |
| Run C 自动准备必要上游，Run All 跳过有效节点 | 通过 | 直接运行 C 执行 A/B/C，不执行 D；只改 C 不触及上游；空更新计划零调用 |
| 同内容同语义、同内容不同语义 | 通过 | 2+3→1+4 仍输出 5，但下游过期；相同重复执行不失效；恢复原待执行值/等价改连不重算；版本及 Fixed 改变同值仍过期 |
| 原子提交、失败旧结果、真实 None | 通过 | B 第二输出类型错误/抛异常均保留两个旧端口，C 不运行，已提交 A 保留；成功重试恢复；None 与未运行明确区分 |
| 数据指纹与隔离 | 通过 | 两个进程不同 PYTHONHASHSEED 相同指纹；数组 dtype/shape/内容、结构化字段名变化正确失效；分支写不污染源值，结果读取副本 |
| 最小运行快照与停止门禁 | 通过 | Event 控制真实线程；运行中参数编辑只影响下次，结构/并发运行拒绝；Stop 后线程仍活着，释放后禁止迟到提交，不运行下游 |
| 前端依赖版本解析/锁定 | 环境阻塞 | npm 官方 registry 重试域名 ENOTFOUND，未生成虚假锁；不影响本轮 Python 功能验收 |

### 修改和新增文件

| 文件 | 用途 |
|---|---|
| `scientificflow/graph_runtime.py` | 单画板 DAG、Connection、ExecutionPlan、NodeState、RunReport、按需调度及提交门禁 |
| `scientificflow/object_system.py` | 稳定类型内容指纹、NumPy 数据指纹、可信自定义适配器 |
| `scientificflow/function_library.py` | Constant 内容摘要及运行值快照，不增加第二套配置 |
| `scientificflow/demo.py`、`scientificflow/__init__.py`、`pyproject.toml` | 正式 DAG CLI 示例及说明 |
| `tests/test_graph_runtime.py` | 新增 20 项基础 DAG/状态/指纹回归 |
| `tests/scientific/test_numpy_protocol.py` | 保留原数组测试，新增 2 项真实 NumPy DAG/结构化 dtype 验证 |
| `tests/test_smoke.py` | 原 smoke 按真实 DAG 调用路径验证 |
| `README.md`、`docs/DECISIONS.md`、`docs/PROGRESS.md`、`docs/session04-test-output.txt` | 启动/注册/Graph API、决策 D11/D12、进度及真实日志 |

### 实测命令及结果

Windows 11 10.0.26300、CPython 3.14.7 x64、本机 NumPy 2.5.3、setuptools 84.0.0。
基础 `.venv` 确认无 NumPy，Node v24.18.0、npm 11.16.0。未增加第三方运行时依赖。

```powershell
.\.venv\Scripts\python.exe -B -m scientificflow
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
python -B -m unittest discover -s tests/scientific -v
python -B -m unittest discover -s experiments/session01 -v
python -m pip wheel --no-deps --no-build-isolation --no-index --wheel-dir <temp> .
npm.cmd view '@xyflow/react@13.0.3' version --registry=https://registry.npmjs.org --fetch-retries=0 --fetch-timeout=8000 --cache <temp>
```

- 真实 DAG CLI 输出 `{"add": 5, "multiply": 20}`；基础 40 项（1.400 s）、
  NumPy 3 项（0.334 s）、Session 01 实验 16 项（1.023 s），合计 **59 项全部通过**，零失败、零错误、零跳过。
- 最终 wheel 离线构建成功，元数据仅可选 scientific extra 的 NumPy==2.5.3；
  新建干净 venv，`pip install --no-deps --no-index <wheel>` 成功，从非源码目录 site-packages
  实跑同一 DAG 输出，无 NumPy。全部核心测试/构建/安装退出码 0。
- npm 官方包源探测退出码 1：`getaddrinfo ENOTFOUND registry.npmjs.org`；
  不能验证候选前端版本/兼容依赖树，不说明包不存在或不兼容，未替换核心架构/镜像配置。
- 真实命令及输出见 `docs/session04-test-output.txt`。

### 架构决策、未解决问题及下一轮前置条件

- 保持 D01–D10；D11 为正式单画板 DAG 和执行状态接口，D12 为稳定语义/内容摘要、原子提交与最小线程停止边界。
  未引入另一个计算引擎、服务、资产或历史记录。定义版本依赖注册者准确声明；大图状态整图遍历，
  未来按性能实测优化；复杂自定义值与特殊 dtype 需可靠内容适配器。
- 本轮运行原语可由调用方后台线程运行，但尚未实现前端、UI worker 生命周期或通信接口。
  Session 09 再完成 Step、Run Selected、Pause、完整执行工具及副作用授权；
  Session 06/07 完成正式数据-only 格式/检查器和项目恢复；Session 08/11 完成统一复合参数子图。
- §16.1 前端锁的外部前置条件仍未满足。下一轮首先检查可信包源或离线缓存，实际解析并锁定
  React/TypeScript/React Flow 等必要依赖，验证 FastAPI 本地通信；不得用 mockup 代替真正可执行 UI。
  若依赖获取仍失败，记录证据和可实施最小替代方案，由用户决定。

**下一轮仅在用户要求 Session 05 后开始**：按 §13 实现最小 Linear 风格 Web 画板、右侧函数库、节点放置与连接、
参数编辑、执行状态。通过 UI 真实搭建并运行三节点流程、拒绝类型错/环。不得提前进入 Session 06。

---

## Session 03 · 历史记录（2026-12-10）

### 完成项及验收

- 已阅读 v0.2 全文、AGENTS、DECISIONS、上一轮 PROGRESS，检查已有代码、Git 状态（main，尚无提交）、
  测试入口及环境；基线 SHA-256 未变，Session 01 实验未改，原 5 项 smoke 回归保留。
- 引入正式装饰器和类型注册；普通函数依旧可以正常 Python 调用；同库重复注册、非法签名/注解拒绝。
- 原函数 Required/Configurable 有稳定命名端口，Fixed 不暴露；默认规则及显式声明可校验。
  实例绑定定义并拥有独立的唯一 Constant 值记录，编辑/创建不调用函数。
- 单节点显式调用按端口名绑定，所有输入合法后才调用一次；完整验证输出后返回完整映射，失败抛出。
  区分实际 None 返回和没有调用。真实 Add → Multiply 示例通过正式注册及实例协议执行。
- 基本类型与数据协议支持严格标量、可空类型、文件引用、有类型列表和固定 tuple、Group 类型/数据载体、
  注册自定义对象和显式 NumPy 数组。值边界隔离复制，常见数组原地写拒绝，数据不附带执行信息。

| v0.2 Session 03 验收 | 状态 | 实测证据 |
|---|---|---|
| 装饰器、类型注册、定义/实例分离 | 通过 | 两实例共享定义、值独立；未注册函数不入库；重复声明拒绝 |
| Required/Configurable/Fixed 校验 | 通过 | 显式/推断/非法默认值、Fixed 不暴露不覆盖、改单一 Constant 零调用 |
| 固定多输入、命名多输出 | 通过 | 反序输入得到 23；tuple 正确拆分，错误类型/数量不返回部分结果 |
| 结构化输出自动注册端口 | 通过 | 固定 tuple 默认单输出；已注册 Measurement 单输出；Group、FileObject、list 真实调用 |
| 非法签名明确报错 | 通过 | 缺注解、不支持类型、位置专用、可变实参、协程/生成器等拒绝 |
| NumPy 基本值协议 | 通过 | dtype/shape 保持、只读、源数据隔离、object dtype 拒绝、真实函数恰好一次 |

### 修改和新增文件

| 文件 | 用途 |
|---|---|
| `scientificflow/function_library.py` | 注册器、定义/实例、端口、三类参数、Constant 记录 |
| `scientificflow/object_system.py` | 类型注册、兼容性/校验/复制、FileObject、最小 Group 数据载体 |
| `scientificflow/graph_runtime.py` | 单节点具名调用、完整输入输出验证 |
| `scientificflow/demo.py`、`scientificflow/__init__.py` | 正式注册示例入口及说明 |
| `tests/test_registration.py`、`tests/scientific/test_numpy_protocol.py` | 新增 16 项正式契约测试 |
| `tests/test_smoke.py` | 原 5 项 smoke 改为正式调用路径的真实计数 |
| `pyproject.toml`、`README.md` | 可选 NumPy 精确版本、注册 API 与运行/测试说明 |
| `docs/DECISIONS.md`、`docs/PROGRESS.md`、`docs/session03-test-output.txt` | D09/D10、当前进度、实际测试输出 |

### 实测命令及结果

Windows 11 10.0.26300，CPython 3.14.7 x64；本机 NumPy 2.5.3、setuptools 84.0.0。
已有 `.venv` 确认无 NumPy，基础运行和测试不需要新安装依赖。

```powershell
.\.venv\Scripts\python.exe -B -m scientificflow
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
python -B -m unittest discover -s tests/scientific -v
python -B -m unittest discover -s experiments/session01 -v
python -m pip wheel --no-deps --no-build-isolation --no-index --wheel-dir <temp> .
```

- CLI 输出 `{"add": 5, "multiply": 20}`；基础 20 项通过（0.503 s），科学 1 项通过（0.313 s），
  Session 01 实验 16 项通过（0.923 s）。合计 **37 项，0 失败、0 错误、0 跳过**，退出码均 0。
- 本地离线构建最终 wheel 成功，元数据仅 `scientific` extra 声明 NumPy==2.5.3，
  包含正式新模块，无实验代码。另创建干净 venv，用 `pip install --no-deps --no-index <wheel>`
  安装，从源码目录之外执行，成功从 site-packages 导入并返回相同 CLI 结果（无 NumPy）。
  未宣称新环境在线安装前端或科学依赖。
- 实际日志：`docs/session03-test-output.txt`。

### 架构决策、剩余问题、下一轮前置条件

- D01–D08 保持；D09 固定注册及端口/参数语义；D10 固定最小类型/值边界，NumPy 可选。
  不引入历史、溯源、全局对象、额外架构。
- 当前 Constant 记录是未来共享子图的单一真实值来源；没有第二参数表，但尚无完整子图、
  实际 Constant 连线、展开折叠、外部驱动后的控件切换。按 Session 08/11 完成，不提前实现。
- 本轮只返回完整验证的结果映射，没有实现运行状态、存储旧结果、失效传播、图连接校验、
  拓扑计划或执行取消。定义版本须明确维护；后续签名应按 v0.2 §5.1 比较有效语义而非对象 ID。
- D07 的前端版本解析/锁文件曾因包源访问失败而阻塞，未静默替换选型；核心接口冻结前继续处理。
  大数据不可变性、对象序列化与预览、持久化、UI、Windows 打包及科研算法仍在之后的 Session。

**下一轮仅在用户要求继续 Session 04 后开始**：重新核对基线和本轮接口，实现稳定 DAG、类型/环/缺失输入校验、
拓扑计划、显式运行、原子结果提交和过期判断；验收 A→B→C/B→D、相同语义/不同语义、失败留旧结果。
不得自行进入 Session 05。

---

## Session 02 · 历史记录（2026-12-10）

### 完成项及验收

- 再次完整阅读基线 §1–16、AGENTS、DECISIONS 和上一轮 PROGRESS，检查既有文件和实验；基线 SHA-256 仍为 `287c156b99b0eaed380d39c9f5bcfcb3cf0d33b1de620d401925d5ccc41842f5`。
- 初始化本地 Git 仓库（main），新增 ignore 规则与保障基线原始字节不随 Git 文本转换变化的属性规则。无远程发布。
- 建立正式 Python 包、README 启动及测试说明、版本与依赖声明。模块职责及边界清晰，不创建不必要的空服务。不把 Session 01 实验移植为生产运行时。
- 最小真实调用链：Function Library 的 Add(2,3) → Graph Runtime 显式调用 → Multiply(5,4) → 20。两次真实函数调用并且导入零计算。无 UI、无调度器、无正式注册契约；这些仍待对应 Session。
- 依赖：开发 CPython 3.14.7，支持 3.14 系列；核心运行时没有第三方依赖，构建 setuptools 84.0.0、实验 NumPy 2.5.3 精确固定。未引入尚未使用的前端、科学算法、通信、桌面依赖。

| v0.2 Session 02 验收 | 状态 | 凭据 |
|---|---|---|
| 仓库初始化 | 通过 | Git main，正式包、README、代码/测试目录 |
| 当前依赖锁定 | 通过（当前实际依赖） | `.python-version`、`pyproject.toml`、`requirements-experiments.lock` |
| 新环境按 README 启动/测试 | 实测通过 | 新建不含 NumPy 的纯 venv，直接源码启动与 5 项测试 |
| 正式 Python 包安装及启动 | 实测通过 | 本机固定 setuptools 离线构建 wheel、安装干净 venv，从源码目录之外调用 |
| 保留已有实验回归 | 实测通过 | 16 项，已有 NumPy 2.5.3 环境 |
| 模块边界、全局开发约束 | 完成 | README 五模块职责，AGENTS 更新；无新增无需求服务 |
| 前端版本/完整依赖树解析 | 环境阻塞/未实施 | npm 两个 registry ENOTFOUND；接口冻结前补齐版本锁，Session 05 再实现真实 UI |

### 修改和新增文件

| 文件 | 用途 |
|---|---|
| `.gitignore`、`.gitattributes`、`.python-version` | 本地开发/产物忽略、保留基线原始字节、精确开发 Python 版本 |
| `README.md` | 环境、启动、安装、双测试入口、五模块边界 |
| `pyproject.toml` | 项目版本 0.0.1、Python 支持范围、准确 build-system 和运行时依赖 |
| `requirements-experiments.lock` | NumPy 2.5.3 |
| `scientificflow/__init__.py`、`__main__.py` | 正式 Python 包、CLI 启动入口 |
| `scientificflow/function_library.py`、`graph_runtime.py`、`demo.py` | 两个普通示例函数、一次显式调用边界、最小调用链 |
| `tests/test_smoke.py` | 5 项正式 smoke 测试 |
| `AGENTS.md`、`docs/DECISIONS.md`、`docs/PROGRESS.md` | 工程约束、依赖及模块决策、进度 |
| `docs/session02-test-output.txt` | 最新真实验收输出 |

### 实测命令及结果

Windows 11 10.0.26300、CPython 3.14.7 x64；Node 24.18.0、npm 11.16.0 可执行。本机 Python build backend setuptools 84.0.0；NumPy 2.5.3 用于 Session 01 回归。先按 README 新建 `.venv` 并实跑，另建立独立临时干净 venv，生成完整日志：

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -B -m scientificflow
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
python -m pip wheel --no-deps --no-build-isolation --no-index --wheel-dir <temp> .
# 在新 venv 安装生成的本地 wheel（实际使用本地绝对路径），再从非源码目录启动
.\.venv\Scripts\python.exe -m pip install --no-index --no-deps <wheel>
python -B -m unittest discover -s experiments/session01 -v
```

- 新 venv 无 NumPy，源码入口输出 `{"add": 5, "multiply": 20}`；5 项正式测试全部通过（0.371 s，退出 0）。被保护的实际函数在 import 时未调用，显式入口真实调用两次；命名实参、失败不重试、命令行入口断言通过。
- 本机固定版本构建 wheel（`scientificflow-0.0.1-py3-none-any.whl`），pip --no-index --no-deps 安装到新 venv，出源码目录后验证版本 0.0.1、Requires-Dist None、真实 site-packages 导入及同一输出。
- Session 01 原文件及测试未改动，16 项全部通过（0.820 s，退出 0）。
- 完整验收日志 `docs/session02-test-output.txt`，共 21 项测试通过、零失败/错误/跳过。安装新第三方依赖的验收未通过：PyPI 下载 NumPy/setuptools/wheel 返回无候选，npm 配置/官方 registry 域名无法解析，uv 离线探测缓存写入失败；见 DECISIONS D07。没有伪称新 venv 可在线安装 NumPy/前端。

### 架构决策、剩余问题、下一轮前置条件

- D01–D06 不变；新增 D07（当前实际依赖/版本锁）和 D08（最小包与模块边界）。不引入其他运行时、额外服务、历史/资产/溯源设施。
- 正式注册器、函数定义与实例、类型/端口协议、多输出、三类参数的正式实现仍属 **Session 03**；Session 01 的实验仅作设计和回归证据。
- 前端版本解析与完整锁文件待可获取包源时完成（核心接口冻结前 Session 02–04）；当前无需 Node 安装即可运行 core，未因此扩大范围到 UI。后续验证 FastAPI、科学库及 Windows 互操作包；若 Python 3.14 兼容性证实阻塞，记录后降至受支持稳定版。
- 项目保存、真实 Graph Runtime、完整 UI、复合/循环、打包及专业算法均按 v0.2 后续会话处理。

**下一步仅在用户明确要求 Session 03 后开始**：读取四份基线/记录文档及既有代码，按 v0.2 §4.2–4.3 实现正式装饰器注册、类型与定义/实例、命名端口、Required/Configurable/Fixed、明确多输出及基本对象协议。不能自行进入 Session 04。

---

## Session 01 · 历史记录

## 1. 基线与当前工程状态

- 已完整读取用户指定的桌面文件《ScientificFlow_开发需求与Codex实施规范_v0.2.md》全部 489 行、§1–16，并原样复制至项目根目录以便以后每轮读取。SHA-256 与原文件一致：`287c156b99b0eaed380d39c9f5bcfcb3cf0d33b1de620d401925d5ccc41842f5`，未改动需求。
- 开始时项目目录为空；`git status` 返回不是 Git 仓库。按 §13，本轮不初始化 Git、不建立正式包结构、不安装/锁定正式依赖、不开发完整 UI/API、项目管理、节点目录、专业算法或安装包；这些仍属后续 Sessions。
- 建立隔离的最小验证实验以证明核心契约，而非生产实现（`experiments/session01/`）。不开发溯源、历史库、资产管理、全局变量/跨画板依赖等额外基础设施。

## 2. 本轮任务验收

| 要求（v0.2 §2.1、§13、§16.1） | 状态 | 凭据 |
|---|---|---|
| 对比 marimo、FuncNodes、轻量 Python DAG | 完成（第三方文档级） | DECISIONS §2；官方文档/版本/许可及下载失败证据，不伪称运行 |
| 注册两个带类型注解的函数，参数声明及类型端口 | 实测通过 | Add、Multiply；Required/Configurable/Fixed；拒绝非法注册、错误连接、环、缺失 Required |
| 显式按需 DAG、修改参数不调用、运行目标只更新必要祖先 | 实测通过 | A→B→C/B→D；真实调用计数、执行 ID、状态和值断言 |
| 保留旧结果并判断过期 | 实测通过 | 重复同语义不失效；同输出但参数/上游/版本改变失效；异常保留旧结果；None 与未运行区分 |
| 独立数据导入恢复不调用原函数 | 实测通过 | Wave NPZ data-only；新进程不注册原生产函数，导入 Source 直接执行新 mean |
| 参数封装与复合共享机制 | 实测通过 | 同一个 Subgraph；内部 Constant 单一来源、折叠/展开、外连切换、实例独立、嵌套 |
| 停止及循环子图适配 | 实测通过（基本可行性） | 线程停止请求与禁止迟到提交；For Each 有序收集、零次、失败/停止原子整体结果；Wave 集合 |
| React Flow、Linear 风格、Windows 本地方案 | 完成（文档级） | DECISIONS §4；无 UI 实现、无安装包，未宣称端到端前端可用 |
| AGENTS、DECISIONS、PROGRESS | 完成 | 三文件创建并记录验收与风险 |

**结论：核心技术验证通过，未发现必须修改产品需求的关键冲突。** 未安装的候选框架不影响已验证的轻量 DAG 可行性；其适配能力仍属文档判断。

## 3. 新增文件

| 文件 | 用途 |
|---|---|
| `ScientificFlow_开发需求与Codex实施规范_v0.2.md` | 用户基线原样复制，后续必须阅读 |
| `AGENTS.md` | 全局不可违反工程约束、Session 范围、回归规则 |
| `docs/DECISIONS.md` | 框架和技术栈选型、实测映射、版本/许可、风险、参考资料 |
| `docs/PROGRESS.md` | 本进度文件 |
| `experiments/session01/probe.py` | 最小验证图、注册、状态、子图/循环、数据-only Wave 与取消 |
| `experiments/session01/test_probe.py` | 16 个可复现实验测试，无私有数据 |
| `docs/session01-test-output.txt` | 实际测试输出原文 |

## 4. 实测命令与结果

本机 Windows 11 10.0.26300；CPython 3.14.7 x64；NumPy 2.5.3。只需现有 NumPy 和 Python 标准库、无需 pytest 或新框架。项目根目录运行：

```powershell
python -B -m unittest discover -s experiments/session01 -v
```

末次实测 16 个全部通过（0 failures、0 errors、0 skipped、返回码 0，1.001 s）。原始输出见 `docs/session01-test-output.txt`；DECISIONS §6 逐项记录数值与调用证据。测试包括反序连线按命名端口绑定、再次暴露参数、跨进程数据恢复、同输出不同参数、取消正在运行的线程和中途取消循环。

候选 pip 下载尝试：默认镜像 marimo 无候选，官方 index 分别探测 marimo/funcnodes-core 都返回 `No matching distribution found`（各退出 1）。未污染现有环境，未把文档示例标为测试。React Flow、FastAPI、pywebview 等本轮未集成或运行；仅做选型评估。

## 5. 已形成架构决策

- 单一轻量 Python DAG + `graphlib.TopologicalSorter`；显式端口与手动按需调度，节点局部最近成功语义/结果比较，不引入历史或溯源。
- 自动参数包装和普通用户 Compound 共用子图模型；循环使用相同局部 DAG 及边界，不引入图内任意循环。
- React/TypeScript + React Flow；Linear 视觉语言、右侧节点库；后台 Python 权威图模型。优先本地 FastAPI + Web 前端，Windows pywebview/Edge WebView2 壳；版本和打包后续核查。
- 数据-only 独立对象，JSON + NPY/NPZ 优先；正式 schema 待对象阶段确定。初期串行后台 worker，停止门禁，不宣称任意函数可强制取消。

决策及具体风险见 DECISIONS；后续不得静默替换核心架构。

## 6. 未解决事项 / 后续前置条件

- 当前实验仅覆盖有限类型和单输出，不是生产 API；正式注册的元数据、固定多输出、Group 泛型、定义版本、类型兼容、连接边界和输入不可变约束尚待实现/测试。
- 完整项目序列化、跨画板隔离、旧状态恢复、无损组合/解组、递归拒绝、运行中参数快照、完整执行工具、循环/条件完整类型契约都未做；保留 v0.2 的原计划。
- 候选依赖下载安装受限；Session 02 在可取得依赖的环境确认 Python/前端兼容性并锁定正式依赖，先验证最小 Python 端到端调用。必要时选择可用、受支持的版本，不擅自改需求。
- Windows 本机已有 Python/NumPy，但并非部署目标机；桌面 shell、DLL、离线分发、用户函数依赖、FastAPI/React Flow 本地集成与图形交互后续按 Session 05、15 验证。
- 严格区分独立数据和节点状态，大数据/并发/信任边界与文件安全、科研算法验证、MATLAB FIG 留到指定会话验收；未声称已实现。

**下一轮仅在用户明确发出 Session 02 指令后开始**：先读取上述四份项目文档、检查现有实验/测试与仓库状态、建立正式仓库和依赖/测试入口。保持 Session 01 实验可复现，不将它误当正式生产代码。




