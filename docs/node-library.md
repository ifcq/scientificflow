# 本地节点库

使用项目根目录的 **ScientificFlow.lnk** 新开窗口。右侧 **Open** 打开当前用户的库目录 `%LOCALAPPDATA%\ScientificFlow\Nodes`，两个可写根目录供所有项目共用。

```text
Nodes/
  UserNodes/
    日常分析/
      汇总.py
      标准预处理.sfnode
  Libraries/
    Signal/
      Filters/
        Smooth.py
```

**UserNodes** 适合存放自己的节点，**Libraries** 适合整目录复制的专题库。把文件放进其中任一目录或子目录。右侧按实际目录显示，搜索会展开匹配的路径，清空搜索恢复折叠状态。**Builtin** 是随程序分发的只读目录，来自 [Builtin](../scientificflow/Builtin) 下的分类索引和已注册函数，不能通过管理工具改动。旧 `Compounds/compound-*.sftemplate` 继续显示在 **My compounds**，新保存的复合卡片使用 .sfnode。

## 常用操作

| 目标 | 操作 |
|---|---|
| 新建分类 | **＋ Folder** 在 UserNodes 下新建。右键文件夹或点 **··· → New folder** 创建更深层分类 |
| 加入 Python 节点 | **Import .py** 复制到 UserNodes。也可在目标目录选择 **Import Python here…**。原始文件不动，后续编辑库内副本 |
| 注册 | 点击待审阅 .py，检查完整代码，选择 **Trust & register…** 并在原生窗口确认。一个文件可贡献多个函数 |
| 临时加载 | **Load Python script · session only** 仅对该窗口有效，按 Session 和装饰器分类。不要与库内同 ID 文件重复加载 |
| 保存复合节点 | 选中已组合的卡片，点 **Save to library**，选择目录并填写不带扩展名的名称。点击或拖入 .sfnode 生成独立副本 |
| 移动或改名 | 右键文件或文件夹 → **Move or rename…**。填写包含文件名的完整库内路径，如 `Libraries/Signal/Filters/Smooth.py`。父目录需已存在，不覆盖同名项 |
| 移除 | **Archive…** 将内容移出库，放到 Nodes 同级的 `ArchivedNodes\随机目录` 中。要恢复请从资源管理器移回。包含非库文件的目录须在资源管理器中处理 |
| 刷新 | 客户端空闲时约每 2.5 秒检查变动。运行中、拖动中或打开对话框时会延后。点击 **↻** 可强制重新扫描 |

库路径用斜线分隔，最长 210 个字符。忽略点开头的隐藏项及 __pycache__，不跟随链接或目录联接。脚本使用 UTF-8，最大 2 MiB。目录不会改变 Python 导入路径，每个脚本应能独立运行。普通 .sftemplate 是选区模板，仍使用 Import flow 导入。

## Python 节点和已有项目

- 推荐在每个函数上显式设置稳定的 `@node(id=..., version=...)`，完整例子见 [Python 指南](./python-nodes.md)。修改实现时提升版本号。一个脚本包含多个节点时，移动或归档作用于整个文件。
- 新脚本在扫描时只显示文件名。首次注册会执行模块代码，每次运行也会在独立进程中执行模块代码。只注册可信来源，脚本拥有当前用户权限。
- 注册后本机把定义契约存到 Nodes 旁的 NodeContracts，按完整脚本字节和 Python 环境摘要匹配。重启、移动或重命名后复用相同内容的契约，扫描和恢复不执行用户代码。脚本或环境改变后，未确认过的新组合需重新审阅。缓存只留在本机，不要随库分发。运行期仍检查实际环境。
- 重复定义会在目录树中提示，移除冲突文件后刷新。改动或移走库文件不改变已放置实例持有的代码快照、连线和旧结果。重开项目缺少匹配定义时可以查看标准结果。要切换版本，使用节点详情中的 **Update instance…**。
- .sfnode 保存复合子图的结构、参数和接口，不带运行结果和 Python 源码。复制给其他电脑时请一并提供依赖的 .py，目标电脑自行审阅。运行、保存项目和批准副作用仍由用户控制。

## 在 Codex 中管理目录

打开 **Codex**，勾选 **Manage node library**，再点 **Share board**。仅共享画板时不能通过库工具读取目录或管理文件。目录名称和相对文件路径会进入工具返回内容，文件正文不通过列举接口提供。授权期间库变更对所有项目生效。停止共享或切板后授权结束。已落盘的操作不受 Undo Codex 控制。

在此工程的 Codex 新对话中可以直接输入：

> 请用 ScientificFlow 工具读取画板和节点库，在 UserNodes 下创建「数据处理/统计」两级目录，提交一个 mean.py 草稿，接收 list[float] 并返回均值，使用稳定 ID mylab.mean。等我确认安装后再放置节点，不运行。

新脚本会显示目标路径和完整代码。选 **Install & load Python…** 并确认信任后，程序才注册并写入新文件。拒绝不会写入脚本。Codex 不能直接批准或覆盖已有脚本。未指定库内路径的提案仍使用原生另存对话框，本次窗口加载。

> 把 UserNodes/数据处理/统计/mean.py 移到 Libraries/Statistics/Mean.py。先检查目标，没有 Statistics 目录就创建，不要覆盖文件。

工具参数、连接和排错见 [Codex 接入](./codex-board.md)。
