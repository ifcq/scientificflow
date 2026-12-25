# 结果展示扩展接口

ScientificFlow 的正式结果保存在 Python 图运行时，节点卡片显示简短摘要。点击 **Inspect result** 时，客户端请求最近成功结果的 JSON 预览，再由 React 组件绘制。数值、字符串、布尔和 None 使用文本，数组使用有界表格，Wave 使用曲线，Group、列表和元组支持逐层分页查看。旧结果也能查看及导出。

[Display-demo.sfproject](../examples/Display-demo.sfproject) 包含三个独立数据源。直接在新版桌面应用里 Open 并逐个点击 Inspect result，可查看统计卡片、JSON 和一张 PNG 图片。也可加载 [display_nodes.py](../examples/display_nodes.py) 并显式运行对应 Python 节点。

## Python 数据接口

对于需要自由组织 JSON、图片或自定义界面的结果，可以返回标准数据类型 `DisplayData`。

```python
from scientificflow.display_data import DisplayData
from scientificflow.function_library import node

@node(id="lab.report", version="1", name="Report", category="Custom")
def report() -> DisplayData:
    return DisplayData(
        {"Count": 3, "Mean": 4.0},
        renderer="example.summary",
    )
```

`data` 是 JSON 数据，`renderer` 是前端已经注册的 ID。默认 ID 为 `json`，显示格式化的 JSON。图片可传入 PNG 或 JPEG 的字节：

```python
view = DisplayData.image(png_bytes)
view = DisplayData.image(jpeg_bytes, mime="image/jpeg")
```

DisplayData 的 `data` 属性返回独立的 JSON 值，可作为其他 Python 节点的输入。保留原始分析输出时，可增加一个独立的展示节点，或者通过具名多输出同时返回计算数据和 DisplayData。

该类型支持现有项目保存、.sfobj 导出导入、Group[DisplayData] 及独立数据源。编码只含 renderer ID 与 JSON 数据。使用内置 `json` 或 `image` 渲染器时，项目恢复后无需加载原 Python 函数。

JSON 值允许字典（字符串键）、列表、字符串、布尔、有限浮点数、JavaScript 可精确表示的整数及 None。为了让检查器保持轻量，当前限制为 512 KiB 的紧凑 ASCII JSON、20 层、20,000 个值。图片限制为 256 KiB 原始 PNG/JPEG 字节，转换为 Base64 保存。完整科学数据仍可用 ndarray、Wave 等原始结果类型保存。图片的实际解码由浏览器完成。

## 前端渲染接口

接口位于 [registry.ts](../frontend/src/result-renderers/registry.ts)，自定义入口为 [custom.tsx](../frontend/src/result-renderers/custom.tsx)。前端注册后按 renderer ID 查找组件。用户或 Codex 可以在此目录新增可信的 HTML/JavaScript（React JSX）组件，并在 custom.tsx 中导入注册。

```tsx
import { registerResultRenderer, type RendererProps } from "./registry";

function MyCard({ data }: RendererProps) {
  return <div>
    <h4>Analysis report</h4>
    <pre>{JSON.stringify(data.data, null, 2)}</pre>
  </div>;
}

registerResultRenderer("lab.card", MyCard);
```

然后 Python 使用 `DisplayData(payload, renderer="lab.card")`。组件接收完整的 `ResultPreview`，包括 type、kind、summary、data 等数据字段。可以用普通 JSX、HTML DOM、JavaScript、CSS、Canvas 或前端已安装的图表组件绘制。需要直接操作 DOM 的库可在 React 组件的 useEffect 中将其挂载到 ref，组件卸载时清理资源。

对普通结果也可按精确类型 ID 注册展示组件，例如 `registerResultRenderer("lab.wave", MyWave, "wave")`。这时收到的是 Wave 的现有预览 JSON（points、sampling_rate 等），保留下游可计算的 Wave 值。对 display 类型优先使用对象中的 renderer ID。

渲染器找不到时，DisplayData 会显示 JSON，其他类型继续使用其标准预览。自定义组件渲染异常时，检查器显示原来的数据预览。渲染组件属于应用的可信前端代码，结果中的字符串和文件内容始终作为数据传递。注册 ID 不接受路径或 URL。

新增渲染器后，通过现有构建入口更新本地应用：

```powershell
.\desktop\Build.ps1 -SideBySide
```

重新打开 ScientificFlow 即可使用。当前扩展入口采用构建时注册，用户编写的 Python 文件可以按现有节点库方式独立安装，新的 HTML/JS 渲染器需随前端重新构建。

## 自定义 Python 数据类的可选预览

核心 Python API 的自定义类型也支持可信预览适配器。例如：

```python
types.register(
    Measurement,
    "lab.measurement",
    preview=lambda value: DisplayData(
        {"values": value.values},
        renderer="lab.card",
    ),
)
```

其中 `types` 为该函数库的 TypeRegistry。适配器接收独立的类型快照，返回 DisplayData，仅在检查器请求预览时运行。它需要是只读且轻量的转换。异常会降级为类型摘要。任意自定义类的独立存储仍需对应编解码能力。外部 Python 节点和项目保存推荐使用当前已支持的数据类型及 DisplayData。

预览展示的代码、JSON 和分析计算各自拥有明确的接口。修改前端组件不会调用分析函数或改变已保存的结果值。
