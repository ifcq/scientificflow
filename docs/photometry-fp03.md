# FP03 · 动态基线、滑动标准化与逐试次 Z-score

2026-12-19。实现 [扩展需求](photometry-extension-requirements.md) N02–07。新增五个普通节点，复用并局部扩展既有 Delta F/F (%) 完成 N07。代码见 [photometry_normalization.py](../scientificflow/photometry_normalization.py) 及 [photometry_processing.py](../scientificflow/photometry_processing.py)。

## 1. 参考项目实际源码与算法选择

|项目 / 源码|实际方法及本项目使用方式|
|---|---|
|[GuPPy v1.3.0 preprocess.py](https://github.com/LernerLab/GuPPy/blob/7b79b947c3b63014aa4958b44295df3cf9c0fee0/GuPPy/preprocess.py#L862-L888)|全记录 Z-score 和 modified Z-score（0.6745 × 中位数去中心后的荧光 / MAD）。N02、N03 将该公式按 FP03 需求扩展为完整居中滑窗。稳定版本 GPL-3.0，仅阅读公式和方法。|
|[GuPPy compute_psth.py](https://github.com/LernerLab/GuPPy/blob/05e9c24e13d2d4dafaf5a8cbb80cbc7652189b47/src/guppy/analysis/compute_psth.py#L130-L143) 与 [baselineCorrection](https://github.com/LernerLab/GuPPy/blob/05e9c24e13d2d4dafaf5a8cbb80cbc7652189b47/src/guppy/analysis/compute_psth.py#L261-L289)|前者对试次使用 nanmean、nanstd；后者对指定基线窗求均值。N06 按需求组合为指定基线窗的普通 Z-score。该提交 BSD-3-Clause。|
|[Najafi Lab fiber_photometry DffTraces.py](https://github.com/najafi-laboratory/fiber_photometry/blob/c24ed2a650cead080ade66daa6da0d709981d882/fiber_photometry_processing_pipeline_202605/modules/DffTraces.py#L10-L48)|roll_pct_baseline 用 60 s、10% 的 SciPy percentile_filter，采用反射边缘、全局中位数补 NaN；postprocess 做参考回归和基线归一化，并给分母加下限。与本需求的窗口、百分位、稳健参考与相对荧光计算直接相关。该仓库根目录 LICENSE 与 LICENSE.md 未找到，许可待核，方法阅读，无源码复制。|
|[SciPy 1.18.1 ndimage/_filters.py](https://github.com/scipy/scipy/blob/v1.18.1/scipy/ndimage/_filters.py)|rank_filter 在一维输入使用 _rank_filter_1d 计算有序位置值；其 percentile_filter 按窗口大小取整数秩，不能直接代替 NumPy 线性插值百分位。N04 用相邻两个 rank_filter 的值线性插值，N05 用中间秩。边缘过滤结果不对外标有效。|
|[NumPy 2.5.3 sliding_window_view](https://github.com/numpy/numpy/blob/v2.5.3/numpy/lib/_stride_tricks_impl.py)、[median / quantile](https://github.com/numpy/numpy/blob/v2.5.3/numpy/lib/_function_base_impl.py)|实际滑窗视图、median/quantile 源码核对。N02/N03 用有界分块和标准均值/总体标准差/中位数计算。N04 明确复现 method="linear" 分位。|
|[pandas v2.3.3 aggregations.pyx](https://github.com/pandas-dev/pandas/blob/v2.3.3/pandas/_libs/window/aggregations.pyx)|roll_var 用 Welford 方法，roll_quantile 用 skiplist。已核查源码；现有 SciPy 一维秩过滤可直接复用，NumPy 有界窗口计算无需新增 pandas 依赖。|

文献：[GuPPy 2021](https://pmc.ncbi.nlm.nih.gov/articles/PMC8688475/)、[Lights, fiber, action!](https://pmc.ncbi.nlm.nih.gov/articles/PMC10939905/)、[pMAT](https://pmc.ncbi.nlm.nih.gov/articles/PMC7853640/)、[Keevers 等 2025](https://pubmed.ncbi.nlm.nih.gov/40166421/)。pMAT 论文的 trial baseline robust Z 使用基线中位数和 MAD，当前 N06 实现基线均值与总体标准差的普通 Z。pMAT 仓库部分克隆未能在当前网络环境完成，论文方法用于对照，实际 trial 标准化源码依据为 GuPPy。无新增运行依赖或直接移植外部源码。

## 2. N02–05 共用规则

输入 Wave 必须完整有效。窗口时长 W（秒）换算为最接近的奇数采样点数 n=2 floor(W·f/2)+1（偶数个采样点的并列情况向上），f 为采样率 Hz。Z / MAD Z 至少 3 点，百分位 / 中位数允许 1 点；不能超过原记录长度。每个完整窗的输出对应其中心时刻。

保留原时间轴、采样率和解释标签。两端各 floor(n/2) 点因没有完整窗，输出 NaN 且 valid_mask=False，用户可通过结果预览看到缺失边界。零标准差或零 MAD 的中心 Z-score 标为无效，其诊断均值、中位数和离散度仍提供真实数值。无隐式边缘扩展、插值修复或分母加常数。

## 3. 新增节点与复用节点

|ID / 屏幕名称|作用及计算公式|输入|可调参数|输出|
|---|---|---|---|---|
|N02 Rolling Z-score|局部普通 Z，z=(x中心−μ)/σ，μ=Σx/n，σ=√(Σ(x−μ)²/n)；先减窗口首值计算局部矩以减小大偏置误差|Wave wave|window_s=30|zscore Wave (z-score)，mean Wave、std Wave（原单位）|
|N03 Rolling MAD Z-score|局部稳健 Z，m=median(x窗)，d=median(abs(x窗−m))，z=0.6745(x中心−m)/d。MAD 必须针对当前窗口中位数计算，不能对各点的局部偏差再次滚动取中位数|Wave wave|window_s=30|zscore Wave (z-score)，median Wave、mad Wave（原单位）|
|N04 Rolling percentile baseline|窗口排序值 x_(0)…x_(n−1)，r=(n−1)p/100，k=floor(r)，h=r−k；F₀=(1−h)x_(k)+h x_(k+1)，若 h=0 则直接取 x_(k)|Wave wave|window_s=60，percentile=10（0–100）|result 基线 Wave，原单位|
|N05 Rolling median baseline|F₀=窗口中位数。奇数窗等价于 N04 p=50|Wave wave|window_s=30|result 基线 Wave，原单位|
|N06 Trial baseline Z-score|每试次选闭区间基线 [start_s,end_s]，μᵢ=mean(xᵢ,base)，σᵢ=std(xᵢ,base,ddof=0)，zᵢ(t)=(xᵢ(t)−μᵢ)/σᵢ|PeriEventTrials trials，未做过基线校正|start_s=−2，end_s=−0.1；≥3 个基线点|trials（z-score、baseline_corrected=True），means/stds（原试次行顺序的 float64 Array），indices（保留试次原行号 int64 Array）|
|N07 Delta F/F (%)（原节点）|ΔF/F₀=100(X−F₀)/F₀，配合 FP02 稳健拟合、N04 或 N05 基线。两输入的有效位置交集才参与计算|Wave signal，Wave baseline，时间、单位与动物兼容|min_baseline=0，必须非负；有效分母须严格大于该值和原有数值下限|result Wave (%)，保留原时间轴与解释标签|

N06 初版明确排除含任意 NaN 的试次，以及常量或非有限基线统计的试次；means/stds 在被排除原行标 NaN，indices 给出接受的原行号。全排除仍产生合法零试次对象。保留事件时刻与实际中心时刻，下游 Individual PETH 能直接使用。为避免重复基线校正，baseline_corrected=True 的输入拒绝。

N07 只对有效点执行分母检查和比例计算；输入某点无效则结果相应位置无效。分母为零、过小或负值且有效时整个节点明确失败，仍保留上次成功结果。没有有效对的结果为全无效 Wave。完整输入的原公式、端口、计算顺序和数值下限不变。由于滚动基线天然会产生无效边缘，这是接通 N07 所需的局部适配。其他未适配的全局拟合、滤波与标准化节点仍拒绝不完整 Wave。

## 4. 数值及性能验收

- N02 [1,2,3] 的中心 Z=0，σ=√(2/3)；常量窗口 Z 无效。N03 [1,2,4,3,100] 的中心=0.6745，MAD=1。N04 0 到 10 的整数组线性 10% 分位为 1，N05 中位数与 p=50 完全一致。随机及重复数值的各个窗口秩结果与 NumPy 直接 percentile/median 对照。大偏置信号采用逐窗独立计算核对。
- N06 两个不同基线幅度试次标准化后基线均值=0、总体标准差=1，常量及任意缺失行剔除。N07 110/100 得到 10%，部分或完全缺失传播，非正有效分母报错。注册 DAG 独立对象导出、项目重开零调用、失败留旧成功结果通过。
- 真实 GuPPy 418,091 点记录经显式抗混叠降采样 20 倍（20,905 点，50.862631 Hz）。30 s 窗转为 1525 点；60 s 窗转为 3051 点。四个滑窗方法中心样本与直接 NumPy 窗口计算误差分别 5.33e−15、0、0、0；N07 全部有效位置独立公式最大误差 3.55e−15。真实 5 个 TTL 事件对齐保留 4×408，N06 与独立计算误差 4.09e−14，PETH 每点 n=4。
- 600 s、50 Hz 已知缓慢基线和 10 单位高合成脉冲：60 s 中位数和 10% 百分位基线相对已知漂移 RMSE 分别为 0.1121 与 1.2413，扣除无脉冲对照后中心峰差分别为 9.9674 与 10.0。百分位基线会系统性偏低，不能据此自动判定优于中位数。滑动标准化也可能减弱真实慢钙活动。
- N04/N05 使用已锁定 SciPy 高效一维秩过滤。N02/N03 使用滑窗视图和约 1,048,576 个 float64 元素的分块；N03 必须依据各窗口自己的中位数计算偏差。计算量随采样点数和窗宽增长，极长高采样率记录可能耗时较久，用户可显式抗混叠降采样或选择区段。未自动重采样。

详见 [实际测试记录](photometry-fp03-test-output.txt)。真实数据无神经成分或慢漂移真值标签，算法准确性报告基于独立数学计算和已知合成波形。

## 5. 示例项目

打开 [Photometry-normalization.sfproject](../examples/photometry/Photometry-normalization.sfproject)，含两个执行完成的画板，共 13 节点。第一画板为普通 / 稳健滚动 Z-score 及中位数 / 百分位基线 → Delta F/F (%)；第二画板为 Event Alignment → Trial baseline Z-score → Individual PETH 及热图。输入是内置合成数据，无需外部文件。运行 `python -m examples.photometry.build_normalization_demo` 可重新生成。
