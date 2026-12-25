# Session 09 补充 · Windows 桌面实测

在当前 Windows 11 x64 开发机上，通过原生窗口的可访问性树和截图执行鼠标、键盘及 Windows 文件对话框操作。使用专门建立的合成项目。下列记录来自本轮多个构建，最后一次重建后再次验证了快捷方式启动、自动适配、项目重开和独立对象往返。

1. 启动 EXE，窗口显示 Desktop 和 Local Python。添加 Integer Input → Offset → Scale，通过输出和输入端口连接。Step 只得到 2，下一节点 n2，显示 Editing locked，编辑和连线控件禁用。再 Step 得到 5，下一节点 n3。Resume 得到 20，报告执行 3、跳过 0，解锁。
2. 空白左键拖框命中前两个节点，显示 2 个节点和一条内部线，通往 Scale 的线未被复制。右键 Copy，单独框中第二条连线时显示 0 节点和 1 连线，可 Disconnect。空白处右键 Paste here 产生 n4 → n5，已保存的结果为 2 和 5。
3. Windows 保存窗口写入本机 build/desktop/session09-demo.sfproject。关窗后首轮宿主及对应 Python、WebView2 主进程退出。Python 重读和桌面 Open 确认恢复 5 个节点、3 条线和 2、5、20、2、5，均 Current，无运行报告。重建后首次打开自动适配所有卡片。
4. 复现并修复快速拖动后原地不动的问题。重新框选 n1、n2，拖标题后两卡同时向左上移动，连线跟随，结果保留。Ctrl+X 后 n3 显示 Stale · missing，旧值 20 仍在。Ctrl+V 产生 n6 → n7，两者 Current。Delete 移除这两个副本，保留 n3 和 n4 → n5。关闭时出现未保存警告，丢弃这轮临时修改，原演示文件未覆盖。
5. 最终构建打开演示项目，Inspect result 查看 n3 的 20，点击 Export .sfobj。Windows 保存窗口写入 build/desktop/Result.sfobj。Import object 选择该文件产生独立 Data source n6，预览为 int 20，6 个节点、3 条线，未执行。重新打开原项目，恢复 5 个节点。
6. [日志](./session095-test-output.txt)含最终构建与全部测试输出，以及启动后宿主与其子进程的 TCP 监听快照（0）。这次检查只针对客户端进程树，未操作此前的 Web 服务。

批量断线一致性、剪切失败保留剪贴板、中文文件名、拒绝未授权覆盖、旧项目请求失效有自动测试。慢调用实际停止、等待授权界面、批量断线的最终点击、双主题全流程和大项目性能未在桌面完整复验。未测干净 Windows、安装升级、签名或独立分发。Vite 提示主 JS 大于 500 kB 及依赖模块级指令警告，构建成功。
