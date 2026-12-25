# ScientificFlow

ScientificFlow 是一个在 Windows 本地运行的科研工作流编辑器。把 Python 分析函数放到画板上，连接带类型的输入和输出，按需执行节点，再查看和保存结果。

**v0.1.0-alpha.1** 是首个公开源码预览版。提供 Windows 源码构建步骤，独立安装包仍待验证。

## 能做什么

- **搭建和运行分析流程。** 从函数库拖放节点，用复合节点、For Each、For Range 和 If / Else 组织分析。运行单个节点、选区或整张画板，也可以单步执行。参数修改只标记过期，最近一次成功结果仍可查看。
- **保存项目和重用数据。** `.sfproject` 保存多张画板及其结果，打开时直接恢复。用 `.sfobj` 单独导出结果，用模板或快照复用一段流程。
- **用 Python 扩展函数库。** 通过装饰器和类型注解注册自己的分析函数，在桌面端显式加载可信脚本。支持 NumPy 数组、Wave、Group 和自定义结果展示。
- **分析光纤光度记录。** 支持 CSV 和千奥星科 TDMS 导入、信号质量控制、参考通道与漂白校正、ΔF/F、Z-score、瞬变检测、事件对齐、PETH、逐试次响应指标及动物等权组统计。[Photometry 方法与使用指南](docs/photometry.md)

## 从源码启动

使用 Windows x64、CPython 3.14、Node.js 24、.NET Framework 4.8 和 Microsoft Edge WebView2 Runtime。运行以下 PowerShell 命令。

```powershell
git clone https://github.com/ifcq/scientificflow.git
cd scientificflow
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-scientific.lock
npm.cmd --prefix frontend ci --ignore-scripts --no-audit --no-fund
.\desktop\Build.ps1
.\build\desktop\ScientificFlow.exe
```

构建脚本会编译前端和 WinForms 桌面程序，并校验锁定的 WebView2 SDK。构建后的客户端从当前目录读取 Python 环境和界面资源。

只体验 Python 执行引擎时，可以从源码目录运行 `python -B -m scientificflow`。内置示例的两项结果为 `{"add": 5, "multiply": 20}`。

## 打开一个示例

在桌面端点击 **Open**，选择 `examples` 中的项目。打开后即可检查已保存结果，点击 **Run node** 或 **Run all** 才会执行分析。

| 项目 | 可以查看 |
| --- | --- |
| [Python 示例](examples/Python-workflows.sfproject) | 分支执行、Group、Wave、失败后重试 |
| [循环与条件](examples/Control-frames.sfproject) | For Range、For Each 和 If / Else |
| [光纤信号处理](examples/photometry/Photometry-processing.sfproject) | 参考通道校正和无参考漂白拟合 |
| [逐试次响应](examples/photometry/Photometry-trials.sfproject) | AUC、峰值和缺失试次 |
| [多动物组统计](examples/photometry/Photometry-group.sfproject) | 动物等权均值、SEM 及窗口指标 |

## 文档与验证

- [桌面与 Python API 使用手册](docs/usage.md)
- [编写 Python 节点](docs/python-nodes.md) · [管理本地节点库](docs/node-library.md) · [扩展结果展示](docs/result-renderers.md)
- [Photometry 算法、示例和验证记录](docs/photometry.md)
- [项目状态](PROJECT_STATUS.md) · [设计决策](docs/DECISIONS.md)

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -B -m unittest discover -s tests/scientific -v
npm.cmd --prefix frontend test
```

## 许可

本预览版公开源码，项目尚未授予额外的开源许可。第三方依赖适用各自的许可。
