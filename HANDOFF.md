# ScientificFlow · 下一会话接续

更新：2026-12-25（Asia/Shanghai）

当前可信状态：**Photometry FP01–05 已实现并通过自动验收，人工桌面验收待补。**

公开仓库 [ifcq/scientificflow](https://github.com/ifcq/scientificflow) 默认分支为 main，首个源码预览版为 v0.1.0-alpha.1。FP06 与人工桌面验收安排见下文。

2026-12-19 用户授权优先分批开发[光纤钙信号扩展需求](docs/photometry-extension-requirements.md)（FP01–13），主线 Session 20 延后。FP01–05 已实现，54 个 Photometry 节点。FP05 逐试次与个体曲线指标采用标准 ResponseRecords 元组、原试次索引与有效性，保留动物事件身份；真实 GuPPy 同窗峰/AUC 误差0。359 项回归、八份项目零调用恢复通过。用户仍暂缓全面 NaN 适配。[FP05 文档](docs/photometry-fp05.md) / [实测记录](docs/photometry-fp05-test-output.txt)。

千奥星科 TDMS 导入专项已完成并注册到 Builtin/Photometry，使用 File reference 连接输入；单色默认 50 Hz 可调，三色固定 40 Hz，按 Cal470/Cal405/Cal580 文件后缀定位三路。`npTDMS==1.14.0` 已安装并加入科学环境锁，见 [D34](./docs/DECISIONS.md)。已启动的旧桌面窗口需重新打开应用以加载新节点。

## 1. 工作区与规则

- 在检出的 ScientificFlow 工程根目录先读 AGENTS、PROJECT_STATUS、SESSION_LOG、v0.2、docs/PROGRESS、DECISIONS。v0.2 SHA256 287c156b99b0eaed380d39c9f5bcfcb3cf0d33b1de620d401925d5ccc41842f5。
- **用户 Session09 已明确变更：运行期间节点不能改参数及连线，相当于锁住的状态。** D19/AGENTS #7 记录高于 v0.2 §5.2 允许待执行编辑建议。所有活跃阶段及项目所有板锁定，实际结束才解锁；不恢复旧的运行中可改参数行为。

## 2. 当前实现与复核

- 按 README 构建 Windows 客户端。构建后可通过根目录快捷方式启动。若需保留旧窗口，用 .\desktop\Build.ps1 -SideBySide 构建至单独目录。
- [D21–D25](./docs/DECISIONS.md) 延续 WinForms + WebView2、React Flow、Python 子进程与显式加载可信 .py。用户明确不要权限沙箱。保留脚本加载确认、执行锁和声明副作用的单次授权。R 暂缓。
- [控制流示例](./examples/Control-frames.sfproject)含 For Range → For Each 和独立 If/Else。桌面已实测创建、运行和重开，输出依次为 [3,4,5]、[6,7,8] 和 0。将 condition 改为 true 并 Apply 后显式运行，结果变为 2。完整命令与 [236 项回归](./docs/session12-test-output.txt)已记录。无当前阻塞。
- 新文件按内容写 v4/v5/v6，项目可读 v1–v6，流程文件可读 v4–v6。局部 DAG 与输入映射见 [structure.py](./scientificflow/structure.py)、[graph_runtime.py](./scientificflow/graph_runtime.py) 和 [D25](./docs/DECISIONS.md)。继续保持旧结果、逐次授权和零隐式调用。

- 按 [D26](./docs/DECISIONS.md) 在 Session 12 后增加外部 Codex 专项。已生成此工程独有的 `.codex/config.toml`，未修改全局配置。新机按[接入指南](./docs/codex-board.md)重建。正式入口为新版快捷方式 → Codex → Share board，在同一项目新开 Codex 对话。未在 ScientificFlow 内嵌模型。上轮 [250 项回归和联调记录](./docs/session-codex-test-output.txt)。

- [D27](./docs/DECISIONS.md) 与[节点库使用指南](./docs/node-library.md)。右侧 Open 打开当前用户 Nodes 目录。文件管理必须勾选 Manage node library，旧对话可能需新开让工具列表更新。不要把测试树放进用户长期目录。最新 [266 项回归](./docs/session-library-test-output.txt)。

- [D28](./docs/DECISIONS.md) 支持标准 DisplayData 和可信 HTML/JS 前端组件注册。详见[接口指南](./docs/result-renderers.md)，[展示示例](./examples/Display-demo.sfproject)可直接打开。最新 [274 项回归](./docs/session-renderers-test-output.txt)。

- [D29](./docs/DECISIONS.md) 使用 array_storage.py 管理临时磁盘映射；数组达到 8 MiB 使用磁盘后备，独立输入以写时复制提供。通过 write_object/read_object、ProjectManager.write_project/save_file 等流接口保存和打开。已有 bytes API 保留用于小数据。节点定义缓存、子进程传输及桌面导入导出均已连通。格式版本不变，支持 ZIP64；继续校验内容签名、CRC、结构和元数据。详见[测试记录](./docs/session-large-data-test-output.txt)。

- [D30](./docs/DECISIONS.md) 和 [Photometry 指南](./docs/photometry.md) 记录 GuPPy v1.3.0 的源码、GPL-3.0 许可和论文，2.0 beta 的 BSD-3-Clause 与默认拟合差异，以及拟采用的算法和数值基准。新增 [合成导入示例](./examples/photometry/Photometry-import.sfproject)，直接通过 Open 读取。用户可显式配置 CSV 列、采样率、时间单位及标签。通用 Wave 与新的 EventSeries 数据-only 类型复用 D29 磁盘映射。

- [D31](./docs/DECISIONS.md) 新增 photometry_processing.py、规则时间轴导入、SciPy 1.18.1 锁。参考校正和无参考漂白 [双画板示例](./examples/photometry/Photometry-processing.sfproject) 可直接打开。新依赖改变外部脚本环境摘要，已有文件库中需重新审阅注册的脚本按 D22/D27 操作。算法参数参见 [Photometry 指南](./docs/photometry.md)。

- [D32](./docs/DECISIONS.md) 与 [Photometry 指南](./docs/photometry.md)。photometry_events.py 实现 TTL、对齐、基线、个体 PETH、热图，peth.py 标准 PeriEventTrials（完整矩阵及原事件/最近中心）、MeanSEM（mean、sem、n、trial_count、level=individual 和单位/动物/通道/事件/基线语义）。均为 data-only 标准对象，可 Group、复制、流式持久化和外部 Python。已在 Session 19 复用个体 MeanSEM。可从 [PETH 双画板项目](./examples/photometry/Photometry-PETH.sfproject)复查 drop/pad。

## 3. 验证边界

- [D33](./docs/DECISIONS.md) 新增 3 个 Photometry/Statistics 节点：Group PETH (Mean SEM)、PETH AUC and peak、Animal AUC and peak。MeanSEM 扩展 level=group、逐点有效动物 n、subject_ids 和完整个体均值矩阵；保持 Session 18 个体格式、指纹和项目恢复兼容。具有组均值 ± SEM 曲线、动物级 AUC/峰值点图及统计表。可打开 [组统计项目](./examples/photometry/Photometry-group.sfproject)，三份独立 .sfobj 为合成动物结果。
- **FP05 当前 359 项通过**（179 核心及桌面、99 科学、12 Web、16 实验、53 前端），四个节点、三项需求，真实4试次数值对照、标准记录与新 [逐试次示例](examples/photometry/Photometry-trials.sfproject) 两板11节点、八份工程零执行恢复通过。[FP05 测试记录](docs/photometry-fp05-test-output.txt)。
- **FP04 352 项通过**（179 核心及桌面、93 科学、12 Web、16 实验、52 前端），六个节点、十四条需求，真实及合成数值验证、新 [瞬变示例](examples/photometry/Photometry-transients.sfproject) 两画板 15 节点，与旧项目零执行恢复通过。[FP04 测试记录](docs/photometry-fp04-test-output.txt)。
- **FP03 344 项通过**（179 核心及桌面、86 科学、12 Web、16 实验、51 前端）。新 [动态归一化示例](examples/photometry/Photometry-normalization.sfproject) 13 节点、旧项目均重开零执行；真实 GuPPy 降采样后 20,905 点及 4 个试次数值核查通过。[FP03 测试记录](docs/photometry-fp03-test-output.txt)。
- **FP02 338 项通过**（179 核心及桌面、80 科学、12 Web、16 实验、51 前端）。四项新增节点，独立数值和旧项目兼容验证通过。两板 [对照示例](examples/photometry/Photometry-robust.sfproject) 21 节点，重开零执行。真实 GuPPy 回归已执行，双指数提示不可辨识。[FP02 测试记录](docs/photometry-fp02-test-output.txt)。
- **FP01 333 项通过**（179 核心及桌面、75 科学、12 Web、16 实验、51 前端）。完整 Wave 的序列化和指纹兼容，4 个旧 Photometry 项目零重新运行，真实单动物数据注入坏段修复误差 0；真实桌面窗口人工点击待补。[FP01 测试记录](docs/photometry-fp01-test-output.txt)。
- **TDMS 专项 322 项通过**（179 核心及桌面、65 科学、12 Web、16 实验、50 前端）。TDMS 新增 3 项科学回归；单色 39,297 点和三色各 432,684 点均与原文件逐点一致，任一三色路径、修改通道与单色采样率、独立 Wave 导出和真实项目零执行恢复均通过。分组索引已验证。未重复 WinForms 窗口点击或桌面构建，见 [TDMS 测试记录](./docs/session-tdms-test-output.txt)。
- Session 19 的 319 项回归、六工具 Codex RPC、桌面 Python 管道和前端/桌面构建通过。GuPPy 真实公开单动物记录的 0–2.000486 s 窗口 AUC 1.0874587840284713、峰值 3.4077977833069024、峰值时刻 0.4836556703268866 s，与独立梯形求和和峰搜索完全一致。合成 3 动物（3/8/15 个试次）独立对象导入后仅运行组统计及指标节点，保存重开零额外调用。GuPPy 应用本体未运行，真实多动物数据留待用户实验验证。详见 [Session 19 测试记录](./docs/session19-test-output.txt)。
- 上一轮 308 项回归、6 工具 Codex RPC、桌面 Python 管道预览/保存/恢复/显式运行、TypeScript 和桌面构建通过。真实公开样例 5 个事件、5×5088、逐点 n=4–5，最大最近样本误差 0.485 ms，完整窗口选择保留 4 个。实际基线/均值/SEM 误差 8.88e-16/1.33e-15/2.22e-16，17 节点实际 DAG 保存重开 60,799,757 字节、零分析。未重复 WinForms 图形窗口点击，未执行 GuPPy 应用本体；前端组件自动渲染测试通过。详见 [Session 18 记录](./docs/session18-test-output.txt)。

- 上一轮 295 项自动化回归、六工具 Codex RPC、原生 Python 桌面管道保存/打开/预览/显式重跑、桌面构建均通过。实际 GuPPy CSV 418,091 点/路：显式时间网格最大偏差 0.008450241 样本，去除 1 秒启动瞬态后 417,073 点/路，ΔF/F 与独立公式最大误差 3.73e-14，三个 Z-score 误差均约 1e-14。真实 11 节点流程保存重开零额外执行。无参考模型对这条几乎无可辨识衰减的信号明确失败。未运行 GuPPy 应用本体、未重复 WinForms 人工点击。见 [测试记录](./docs/session17-test-output.txt)。

- Session 16 共 284 项自动回归通过，原生 Python 桌面进程通过文件打开、两个 Wave 预览、事件表、显式重跑和库目录验证；外部 Python 事件输入输出、项目与独立对象恢复均通过。实际 WinForms 窗口未重新点击，GuPPy 未执行、真实实验文件未验证。见 [测试记录](./docs/session16-test-output.txt)。

- 上一轮 277 项自动化回归及六工具 Codex RPC 通过，验证 80 MiB 数组真实 Python 节点、160 MiB 项目和快照、80 MiB Wave、1 GiB 项目额外实测、损坏文件、输入隔离、原子覆盖及零执行打开。内存指标为 tracemalloc 分配峰值，不含 Windows 映射页和算法工作区。大项目打开需完整扫描并校验，保存需临时磁盘空间。此轮没有重复原生窗口交互。

- 本轮原生窗口验证三种 DisplayData 独立结果恢复显示，外部 Python 脚本生成和项目往返由自动测试覆盖。自定义前端组件需重建，任意 Python 类的标准磁盘编解码仍是单独扩展点。

- 本轮桌面实测自动发现、折叠、搜索、放置 .sfnode 和运行，临时文件移走后旧实例仍为 Current 5。六工具通过临时线程与隔离库联调。信任测试使用合成响应，生产授权留给用户。未验证极大目录或外部并发写入。

- Codex 专项实测临时线程通过真实四工具和生产 Python 子进程搭建 3 节点、2 条线并显式运行。真实窗口验到共享确认与取消。未确认 Codex 桌面新对话对工具的自动选择、生产窗口实时更新、撤销点击、生成脚本的保存及原生信任流程。异常退出可能遗留本地会话文件。不要把工具 RPC 测试等同于自然语言对话验收。
- Session 12 实际桌面创建三种边框，连线、切换分支、检查成员、保存后重开均通过。多路收集、失败、Step、停止、授权、动态条件和脚本循环为自动测试。拖放至 Else 的分支选择做了前端渲染测试，未重复原生拖放。
- Run all 全跳过仍可能使标题出现未保存星号。每分支最多 128 个普通步骤和 128 个输出，当前只保留整体结果。未验证大规模资源占用及干净机器发布。Vite 有包体和模块指令警告。生产窗口的脚本信任确认仍留给用户。
- 上版 Compound 相关测试及限制见 [Session 11](./docs/session11-test-output.txt)。旧客户端打不开 v6，需新开根目录快捷方式。

## 4. 下一步（等待用户指定）

按用户最新指令优先接续 FP01–13，Session 20 延后。FP01–05 实现与自动验证完成，人工桌面验收待补。下一批 FP06：S01–03 动物水平 Bootstrap CI、置换检验、连续阈值。先核对 Jean-Richard-dit-Bressel、GuPPy psth_significance、SciPy bootstrap/permutation_test 的实际实现，核查完整个体 MeanSEM/ID 配对与动物层重抽样契约，不把同一动物多个试次当独立动物。发现框架不兼容依用户要求暂停；暂不全面改造既有 NaN 策略。

## 5. 回归入口

    .\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
    .\.venv\Scripts\python.exe -B -m unittest discover -s tests/scientific -v
    .\.venv\Scripts\python.exe -B -m unittest discover -s tests/web -v
    .\.venv\Scripts\python.exe -B -m unittest discover -s experiments/session01 -v
    Push-Location frontend; npm.cmd test; npm.cmd run build; Pop-Location
    .\.venv\Scripts\python.exe -m pip check
    .\.venv\Scripts\python.exe -B -m tests.codex_smoke

详见 README。真实测试日志与状态保持一致，只有用户授权才继续下一 Session。
