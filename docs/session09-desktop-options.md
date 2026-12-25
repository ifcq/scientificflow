# Windows 客户端可行性评估

> 历史评估。用户随后批准桌面改造。实际方案、验证和限制见 [D21](./DECISIONS.md) 与[桌面实测](./session095-desktop-acceptance.md)。

2026-12-13 · Session 09 范围内的文档和源码评估。未安装桌面依赖，未改 D03/D04，未开始桌面打包或 Session 10。

## 结论

建议把免启动服务、免打开浏览器、支持本机文件对话框的 Windows 客户端作为交付目标。React Flow 依赖 DOM，需要渲染网页的内核。可以使用嵌入式 WebView2，用户直接双击应用，无需打开 Edge 标签或输入地址。Python 仍负责 DAG、NumPy、对象和文件。可取消 FastAPI 路由、Uvicorn 和本机监听端口，保留现有 Python 逻辑。WebView2 有自己的运行时和进程，不能据此承诺整个程序只有一个系统进程。

## 现有代码的迁移成本

- [Workspace](../frontend/src/workspace.tsx) 和节点组件主要通过 [api.ts](../frontend/src/api.ts) 请求操作。保留 React Flow、主题、控件、画布和 TypeScript 类型，替换传输入口。另需适配文件选择、下载链接、关闭及未保存提示。
- [web.py](../scientificflow/web.py) 负责请求解析、来源校验和静态资源。业务调用集中在 [ProjectManager](../scientificflow/project_manager.py)、BoardEditor 和 Graph。桌面消息可以直接调用同一组受控方法，无需再向 localhost 发请求。不能把整个 Python 对象或任意路径读写暴露给页面。
- [项目文件接口](../scientificflow/project_manager.py) 已有 open_file 和 save_file，支持临时写入和显式覆盖。桌面文件对话框可选定路径再交给 Python，沿用现有版本、大小限制和失败保护。大数组、项目及独立对象留在 Python 端，桥上只传命令、有界预览和状态。避免把整个项目转成 Base64 往返。
- 执行和取消仍复用原后台 worker、全项目锁、一次性授权、成功结果提交门禁。界面主线程不等待长计算或文件写入。先复用条件轮询，推送只作为后续有测量依据的优化。

## 方案比较

| 方案 | 用户体验 | 实现成本和风险 | 适用判断 |
|---|---|---|---|
| 保持当前开发版 | 需启动 Python 并打开浏览器 | 调试和接口测试成本最低，原生保存绕行下载 | 保留为当前开发入口 |
| WebView2 窗口内自动启动现有 HTTP 服务 | 用户只开一个窗口 | 改动小，仍需处理监听端口、服务退出与来源校验 | 仅满足免手动启动 |
| WebView2 本地资源映射和消息桥 | 一个窗口，无 HTTP 监听，原生打开与保存 | 需验证宿主与 Python 协作、消息校验、运行时部署和窗口退出 | 推荐先做小型验证 |
| 全原生控件重写 | 可完全移除网页内核 | React Flow 及现有交互组件需要重写，回归面大 | 当前不建议 |

微软文档提供[本地目录映射](https://learn.microsoft.com/en-us/microsoft-edge/webview2/concepts/working-with-local-content)和[页面与宿主消息](https://learn.microsoft.com/en-us/microsoft-edge/webview2/how-to/communicate-btwn-web-native)两套所需能力。可只映射只读 web_dist，使用固定虚拟来源加载入口和 /assets。按[官方安全建议](https://learn.microsoft.com/en-us/microsoft-edge/webview2/concepts/security)限制导航、校验消息来源和字段，保留命令白名单、项目与画板标识、请求关联和过期拒绝。禁止动态执行传入的 Python 或 JS。自定义 Python 函数仍属于受信任代码。

D04 的 pywebview 候选可通过 [JS API](https://pywebview.flowrl.com/guide/architecture.html) 调 Python。但[官方 API 文档](https://pywebview.flowrl.com/api/)指出相对路径会自动启动静态 HTTP 服务。只去掉 FastAPI 不能证明没有监听端口。先验证 pywebview 内联资源与消息桥，若不能可靠承载当前 Vite 资源和策略，再评估直接控制 WebView2 的 Windows 宿主及 Python 互操作。原生 WebView2 的功能不等于 pywebview 已封装对应接口。

## 是否值得现在切换

面向日常科研使用，桌面版能减少启动步骤和端口冲突，并改善项目保存体验。它不会自动加速 NumPy、解决大图渲染或强制中止任意 Python。现阶段保留已测试的 Web 入口；先做一份隔离验证，再决定是否切换发布入口。无需维护两套调度器，也无需同时发布两个通信通道。

### 建议的验证标准（尚未实施）

1. 干净 Windows 离线双击启动，确认未打开外部浏览器，无新增应用 HTTP 监听，React Flow 的 JS、CSS、光标及主题均正常。按[运行时分发文档](https://learn.microsoft.com/en-us/microsoft-edge/webview2/concepts/distribution)检测 WebView2，评估 Evergreen 离线安装器、固定版本的更新成本及发行条款。
2. 用同一套 Python 注册库跑通 2 → 5 → 20，覆盖单步、切板、暂停、拒绝副作用和慢调用停止。关闭窗口时提示未保存内容，等待无法立即中断的调用退出，确认无残留进程。
3. 用中文路径和大数组验证原生保存、取消、覆盖保护、重启零调用恢复及缺依赖查看。比较启动耗时、峰值内存、画板响应与打包体积。
4. 记录实际 Windows、Python 3.14、宿主、桥接库和 WebView2 版本、许可证及安装证据。以上通过后再决定是否更新 D04。
