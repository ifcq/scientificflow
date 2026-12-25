# ScientificFlow 0.0.1 版本审查

> 以下为修复前的历史记录。后续修复与复测见[进度](./PROGRESS.md)和[测试输出](./session09-review-test-output.txt)，真实浏览器验收仍待补。

2026-12-13，Windows，CPython 3.14.7、NumPy 2.5.3、Node 24.18.0。审查范围为 Session 01–09 的当前实现。只使用合成数据、临时文件和进程内 ASGI。未改产品代码，以下发现均未修复，未进入 Session 10。

## 阶段判断

通用画板已能搭建、显式运行、保存和恢复基础流程。Session 09 已实现高级执行控制，仍缺真实浏览器验收。Session 06/07 的浏览器原生文件往返也未确认。按 v0.2 §9.2、§12–13，Select File、Read CSV 和面向用户的函数加载等还未齐备，不能算完整 P0 验收通过。当前已实现的 Python 装饰器可以用来测试自定义节点。

建议保留单一 Python 调度器、语义指纹、最新成功结果与执行状态分离、统一对象编解码和全项目运行锁。下列修正均可在现有架构内完成。

## 已复现的缺陷

### 1. 自定义节点可能生成打不开的项目文件，优先处理

在独立 FunctionLibrary 用 @lib.node(id="demo", name="Mean\nAmplitude") 注册无参、返回 int 7 的函数，BoardEditor 放置并执行成功。用 ProjectManager.save_file 写入临时目录，得到 948 字节的 .sfproject。用原函数库和空函数库分别 open_file，均得到 **ProjectFormatError invalid project text field**。未改动任何原有项目。复现条件涉及自定义定义元数据，未发现普通内置三节点项目存在同样问题。

[注册](../scientificflow/function_library.py#L223)只要求名称等为非空字符串。[写入](../scientificflow/project_manager.py#L135)直接保存定义，[读取](../scientificflow/project_manager.py#L241)才拒绝控制字符或超长字段。注册、写入、读取应共用元数据校验，覆盖 ID、版本、名称、分类、端口和单位。优先保证错误在发布文件前暴露，尤其要验证显式覆盖失败时保留原可读文件。

### 2. 自定义函数退出后旧值仍显示有效，优先处理

注册无参函数，首次返回 100，第二次抛出 SystemExit(1)，通过 BoardEditor.run 对同一节点显式两次运行并分别 wait。第二次返回空闲，report=None、error=None、dirty=False，旧值 100 仍为 Current。随后 Run All 跳过该节点，函数累计仅调用两次。常规 Exception 失败已有处理，本例针对 sys.exit() 等退出路径。

[后台入口](../scientificflow/graph_runtime.py#L718)只有在 _execute 正常返回后才调用完成回调。[异常处理](../scientificflow/graph_runtime.py#L816)未覆盖 SystemExit，finally 仍解除锁。建议在后台用户调用边界明确处理退出，保留旧输出、标记失败和待重试，保证报告只发布一次。回归应验证下游停止、旧值可查、Run All 会重试，保留主线程自身的退出语义。

### 3. 合法浮点列表提交后无法再从面板修改

新建 Float list，以 Python 表达式 "[" + ",".join(["1e10"] * 400) + "]" 生成 2001 字符，提交给 parameter 命令。命令成功，标准化后的 JSON 长 5601 字符，响应为 value=None、editable=False。保存重开后相同。数据仍在，前端走只读分支。

[解析](../scientificflow/graph_editor.py#L37)限制原始文本，[回显](../scientificflow/function_library.py#L139)限制重新格式化后的文本，[控件](../frontend/src/analysis-node.tsx#L65)不再提供输入框。建议保证接受的输入都可以重新编辑，若暂时无法显示则在提交前明确说明并保留原值。已存的大列表也应允许显式替换。

## 设计风险与可验证的优化

| 优先顺序 | 证据及影响 | 最小改动与验收 |
|---|---|---|
| 结果与导出一致性 | [检查器](../frontend/src/result-inspector.tsx#L25)按需刷新，旧预览、已准备下载和重新导出可能属于不同次计算。后端实测从 2 改到 7 并重跑，原预览及已准备文件仍为 2，新导出为 7。README 已说明快照规则，但标题仍称最新结果。未在浏览器复现显示过程。 | 结果更换时标明预览已过期并撤销旧下载链接，刷新后再允许按预览复制或导出。用同形不同值数组验证，不能只比较摘要。 |
| 单步命令的目标范围 | [前端](../frontend/src/execution-panel.tsx#L22)继续单步发送空目标，[后端](../scientificflow/graph_editor.py#L305)在空闲时把它解释为新建全板计划。进程内 ASGI 测试中，n1→n2 另有无关 n3，Step 选 n2 再继续至结束。重复发送同一空目标 Step，实际执行了 n3。按现有语义，主动从空闲状态无选择单步全板是预期行为。未证明单窗口会重复发包。 | 区分开始与继续单步，继续命令绑定当前计划，过期请求拒绝。测试两个窗口操作同一项目时，旧的继续命令不能另起计划。 |
| 波形预览漏峰 | [取点](../scientificflow/result_objects.py#L113)对 1024 个零样本，仅索引 512 设为 10，100 Hz。原始峰值 10，256 点预览峰值 0，独立文件重开峰值 10。影响观察，不改变计算或文件。 | 保持点数上限，采用分段最小值和最大值，按时间顺序输出并保留首尾点。验证正负窄峰、平线和短序列。 |
| 较大时间起点 | [Wave.uniform](../scientificflow/wave.py#L68)对相同 1024 点、100 Hz，起点 0 秒成功，起点 1700000000 秒时生成的轴未通过自身均匀性检查。 | 明确相对秒约定，优先将绝对时间与相对采样轴分开。测试大起点、真实非均匀时间和重复时间，不宜直接放宽所有容差。 |
| 编辑体验 | [画板](../frontend/src/workspace.tsx#L569)多选后禁用拖动，[删除](../frontend/src/workspace.tsx#L374)只处理单节点或单边。[点击放置](../frontend/src/workspace.tsx#L423)按全板节点数不断向下排，删除再添加可能重叠。授权弹窗遮挡画板时还需实测只读查看与切板。 | 优先在当前可见区域找空位，增加批量移动、删除，并在编辑锁下统一禁用。检查未 Apply 草稿在切板和展开时的提示。 |

## 小型性能测量

Integer Input 后串接 Offset，末端运行完成，export_project 后用 open_project 从内存恢复同一份字节三次，取中位数。状态大小为一次 ProjectManager.view 的紧凑 UTF-8 JSON，不含 HTTP、浏览器渲染和网络耗时。

| 节点数 | 项目字节 | 重开中位秒 | 状态字节 | 末端值 |
|---:|---:|---:|---:|---:|
| 100 | 125365 | 0.133 | 130411 | 299 |
| 300 | 377565 | 0.517 | 391811 | 899 |
| 600 | 756465 | 1.735 | 784178 | 1799 |

[恢复连接](../scientificflow/graph_runtime.py#L368)逐条调用 connect，每次都对整图进行拓扑检查。可在临时图中校验端口与唯一性后一次验环再提交，交互连线继续即时验环。[轮询](../frontend/src/workspace.tsx#L266)活跃期间每 180 ms 尝试取全板状态，有请求在途会跳过。可先优化暂停时的重复响应，保持后端权威状态和单一调度器。以上为本机合成测量，未测真实浏览器帧率。

## 本轮复核命令与结果

~~~powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests
.\.venv\Scripts\python.exe -B -m unittest discover -s tests/scientific
.\.venv\Scripts\python.exe -B -m unittest discover -s tests/web
.\.venv\Scripts\python.exe -B -m unittest discover -s experiments/session01
.\.venv\Scripts\python.exe -B -m pip check
Push-Location frontend
npm.cmd test
npm.cmd run typecheck
Pop-Location
~~~

依次得到 80、13、10、16 项 OK，pip 输出 No broken requirements found.，前端 16 项通过，tsc --noEmit 通过。共 135 项，均退出 0，无跳过。上面的额外探针不计入测试总数。本轮未重新构建 Vite 或操作真实浏览器。Git main 仍无提交，建议建立可回退的源码基线，继续排除本地环境、构建产物与实验数据。
