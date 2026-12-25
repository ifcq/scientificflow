# 在 Codex 对话中编辑 ScientificFlow

## 本机试用

1. 双击根目录 **ScientificFlow.lnk** 打开新版客户端。已有窗口请先自行保存。选一块空画板，点击标签栏的 **Codex**，阅读共享范围后选择 **Share board**。按钮显示 **Codex on · Stop** 才表示已开放这块画板。
2. 在本机 Codex 客户端打开 **ScientificFlow 工程目录** 并新建对话。本机已配置该项目专用的 `scientificflow` 工具，无需在 ScientificFlow 填 API Key。实际模型请求由 Codex 客户端发起，仍需可用的 Codex 登录和额度。若客户端要求确认工具调用，先核对工具名和参数。
3. 把下面的请求发给 Codex，观察画板。编辑完成应看到三个节点、两条线和未运行状态。此时可点 **Undo Codex** 撤销最近一批，或点 **Run all** 得到 2、7、28。

> 请用 scientificflow 的 read_board 和 list_functions 检查当前画板和函数库。在空板上用一次 edit_board 横向放置 Integer Input、Offset、Scale，依次连接 result 到 value，把 Offset 的 amount 设为 5。只编辑，不运行，不改项目文件。

继续试一次局部编辑。

> 把刚才的 amount 改为 8，其他节点、连线和布局保持原样。

旧输出 7、28 应仍可看并提示过期。再次手动运行才会更新为 10、40。停用时点 **Codex on · Stop**。新建或切换画板、打开另一个项目、关闭窗口都会结束共享。多个窗口同时共享时，按画板栏的 Session 编号指定目标，窄窗口可悬停 Stop 查看编号。

## 让 Codex 写 Python

> 用 scientificflow 的 propose_python 提交一个“整数平方”节点供我审阅。用 from scientificflow.function_library import node，定义 ID 为 custom.square，版本为 1，参数 value: int，返回 int。等我加载后再放置节点。

审阅窗口只展示代码。**Reject** 丢弃，**Save & load Python…** 选择一个新的 .py 文件并确认信任。新文件不能覆盖旧文件。保存成功但注册失败时保留文件并显示错误。仅加载信任的脚本，模块顶层代码在注册时和每次节点调用时都有当前 Windows 用户权限。项目不会嵌入脚本，重开时可用 **Load Python script** 加载保存的文件。完整契约见 [Python 节点](./python-nodes.md)。

> 我已加载脚本。重新读取画板和函数库，找到 custom.square，放到 Scale 右侧，把 Scale 的 result 接到它的 value。

## 管理本地节点库

选择 **Codex → Manage node library → Share board**，即可让 Codex 查询、创建和整理本地目录，提交待审阅的 Python 节点或保存并放置复合节点。默认不勾选。目录名、文件名和定义 ID 会随查询返回。勾选后磁盘管理操作立即生效，移除使用可恢复的归档。示例见[文件库指南](./node-library.md)。

## 工具边界

| 工具 | 范围 |
|---|---|
| read_board | 当前共享板名称、节点及布局、端口、参数类别及可编辑状态、数值和布尔控件值、状态、复合成员及连线。每页 20 个叶节点，按目标节点返回连线，next_offset 为空时结束 |
| list_functions | 已注册的函数名称、ID、版本、输入输出类型、可配参数名和副作用标志。支持 query 和分页 |
| edit_board | 一次 1–40 条 place、parameter、connect、disconnect、move、remove。place 要提供本批唯一别名如 $a。整批验证成功才提交，失败保持原画板 |
| propose_python | 最多 64 KiB 的 UTF-8 源码。只允许一个待审草稿。用户决定是否保存和加载。可指定已共享目录下的新 .py 路径 |
| list_library | 仅额外开启库管理后可用。每页 20 项，返回目录、文件、注册状态和 version |
| manage_library | 凭最新 revision 和 version 使用 mkdir、move、archive、save_compound 或 place。禁止覆盖，归档和其他磁盘变更不支持画板撤销 |

只允许操作用户主动共享的窗口及画板。未提供读取结果内容、文本和列表参数值、日志、文件授权、任意执行、代批副作用、保存或打开项目的工具。现有复合成员按板内叶节点展示，未提供创建复合或编排循环体的专用工具。撤销只保留共享期间最近一批外部编辑，下一次本地编辑、运行、加载脚本或停止共享后失效。项目盘上保存的内容由用户的 Save 操作决定。

使用这些工具时，工具返回内容可能进入 Codex 模型上下文。勿在板名、函数名或数值设置里包含不想共享的内容。Codex 自身的工作区文件权限独立于这些工具。通信使用当前用户配置目录下的临时 JSON 文件。同一 Windows 账号下的其他本地程序也可访问共享入口。正常关闭会清理，进程异常退出可能留下临时文件。没有开放 HTTP 或局域网端口。

## 常见问题

- **找不到工具**。本机采用[项目级 MCP 配置](https://developers.openai.com/codex/mcp/)，仅对信任该目录的本地 Codex 宿主生效。确认已在此项目新建对话，必要时重启 Codex。在项目根目录执行 `codex mcp get scientificflow --json` 可核对配置。
- **换机器或移动项目**。按 README 重建 .venv 和桌面版后，在项目根运行 `.\desktop\Connect-Codex.ps1`。它生成本机绝对路径的 `.codex/config.toml`，不覆盖不同的既有配置，不写全局配置。若已有其他设置，按脚本提示合并 scientificflow 一段。停用此项目集成可移除该段并新开对话。
- **画板未连接、请求超时或版本冲突**。请保持新版窗口打开并处于共享状态，结束文件对话框、运行或参数编辑，再让 Codex 重新 read_board。请求超时不能说明编辑一定未提交，先核对当前状态，避免重复放置。
- **开发复验**。可运行 `.\.venv\Scripts\python.exe -B -m tests.codex_smoke`。该脚本使用当前安装的 Codex CLI 实验性本地 RPC，创建临时线程并指定合成画板，在临时节点库中调用六个工具，不发起模型对话。常规使用不需要另启 App Server。
