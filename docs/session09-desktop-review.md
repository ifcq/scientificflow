# ScientificFlow 桌面验收与客户端审查

> 后续状态更新：下列四项交互问题均已在 Python 节点回归中处理，见 [修复进度](./PROGRESS.md) 和 [桌面复测](./session09-python-test-output.txt)。本文保留修复前的复现记录。

2026-12-14，Session 09 补验。慢函数暂停、恢复、停止和副作用一次性授权在 Windows 桌面上通过。另发现两项交互缺陷及两项容易误操作的地方。这次保留产品行为，只增加验收入口、测试及审查记录。未进入 Session 10。

## 如何复验

在已安装项目开发依赖的 Windows 环境中，从项目根目录执行。使用已有前端构建时可加 `-SkipFrontend`。

```powershell
.\desktop\Build.ps1 -Acceptance
.\build\desktop-acceptance\ScientificFlowAcceptance.exe
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -p test_desktop_execution.py -v
```

验收版使用独立 EXE、WebView2 用户目录和空白测试项目，预置 Step、Slow call、Approval 三板。测试函数只等待或返回内存凭证。由编译开关选择 [测试入口](../tests/session09_desktop.py)，共用[合成节点](../tests/web/session09_acceptance.py)、正式桌面消息管道与计算引擎。正常构建不加载测试节点，验收构建不改启动快捷方式。未执行真实外部写入节点。

## 桌面实测

通过 Windows 原生窗口的鼠标、键盘、截图和可访问性树操作。下列时间为观察时刻，按北京时间记录至秒，不能当作精确性能计时。

| 操作 | 关键观察 | 结论 |
|---|---|---|
| Slow call，输入 2，等待 10 秒，下游加 3 | 01:49:10 启动，01:49:17 显示 Pause requested，01:49:22 已暂停在 n2 前，n1 为 2，n2 未运行，编辑仍锁定。Resume 后 01:49:28 得到 5，共执行两次 | 暂停尊重调用边界，恢复同一计划 |
| 输入改成 7，尝试 Stop | 非最大化窗口宽 1132 像素，Stop 在可见区域外，未命中。该轮正常结束，结果 7 和 10 | 本轮没有成功发出停止请求，作为下一轮旧值 |
| 最大化后输入改回 2，Apply 后 Run all，再 Stop | 01:50:29 Running。01:50:33 和 01:50:38 仍为 Stop requested，保存、参数和库放置均不可用。01:50:41 Plan stopped，恢复编辑，n1 为 Stopped，n2 为 Stale，旧值仍为 7 和 10 | 停止请求期间未提前解锁，迟到的 2 未发布，下游未产生 5 |
| Approval 浅色，运行后拒绝 | 弹窗列出节点、无外部变更说明、冻结的 int 输入 2 和一次性提示。Stop without approving 后 Not run、No result | 拒绝不执行 |
| 深色，View canvas 后切到 Slow call，再返回 | 另一板显示 Another board has an active plan，参数、运行和保存禁用。返回仍须 Review approval。Authorize once 后只执行一个节点并返回 synthetic receipt: 2 | 收起和切板不会授权，批准只执行一次 |
| 强制重跑同一节点并拒绝 | 重新出现授权框。拒绝后原凭证保留，未产生新凭证 | 授权未复用 |
| 再次等待授权，关闭独立验收版 | Alt+F4 出现停止计划和未保存提示，确认后窗口消失，验收宿主和对应 Python 进程数为 0 | 待授权关闭未卡死 |

[165 项自动回归、构建、验证探针和二次实测摘录](./session09-desktop-review-test-output.txt)均可复核。新增[真实子进程测试](../tests/test_desktop_execution.py)将等待时间缩至一秒，另验证跨板拒绝启动、停止后零提交、旧授权 ID 拒绝、等待授权时关闭管道可退出。界面显示无法单独证明函数调用次数，拒绝路径也由[函数调用计数测试](../tests/test_execution_controls.py)覆盖。尚未测试进程级崩溃、无法返回的 Python 调用、干净机器安装和实际外部副作用。

## 客户端问题与优先级

**1. 优先修复窄窗口隐藏停止按钮。** 1132 × 741 的窗口中，Stop 点击中心在 x=1176，超出窗口。顶部有横向滚动条，缩小后还会挤压 Pause。见 [styles.css](../frontend/src/styles.css#L113) 和 [运行按钮](../frontend/src/execution-panel.tsx)。建议将停止、暂停与继续固定在可见区，先折叠次要文件操作。用最小窗口、上述尺寸及最大化窗口检查亮暗主题，要求能直接点到 Stop。当前可先最大化窗口。

**2. 优先修复授权弹窗的键盘焦点。** 弹窗显示时按 Ctrl+K 再按 w，背景 Search functions 变成 w。两次实测均复现，授权仍在等待，未绕过确认。见 [全局快捷键](../frontend/src/workspace.tsx#L451) 和 [EffectDialog](../frontend/src/execution-panel.tsx)。建议将背景设为不可交互，焦点先落到安全选项或标题，Tab 只在弹窗内移动，收起后还原焦点。回归须确认 Ctrl+K、Ctrl+A 和 Delete 不操作背景，Enter 不会默认批准。

**3. 运行控制可被导出框遮挡。** 有旧凭证时再次运行并收起授权，Copy to canvas 禁用，但 Export .sfobj 可打开 Windows 另存为，主窗口随之禁用，必须先关闭文件框才能 Stop。本次用 Esc 取消，没有写出文件。独立结果导出本身不修改图，不能据此判定有越权执行。见 [结果检查器](../frontend/src/result-inspector.tsx) 和 [宿主串行处理](../desktop/ScientificFlow.cs)。建议活跃计划结束后再允许启动桌面文件导出，持锁时保留只读预览。

**4. 保存草稿容易让用户误判。** 代码审查发现 [参数草稿](../frontend/src/analysis-node.tsx#L46) 只在界面内，Ctrl+S 保存已提交值，宿主脏标记也只跟随成功命令。仅修改文本未 Apply 时，文件不能反映可见草稿，退出可能不提示。这符合当前计算约定，交互仍可改进。建议保存和关闭前提示有几个未应用参数，允许返回检查，禁止静默提交或执行。此项未做真实丢稿测试。

另见 [GraphNotebook 需求逐条对照](./session09-graphnotebook-gap.md)。缓存和调度差异需要产品决策，不应通过改变单个按钮或测试期望解决。
