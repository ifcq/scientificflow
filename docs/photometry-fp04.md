# FP04 · 自发钙瞬变检测、频率与形态指标

2026-12-19。实现 [扩展需求](photometry-extension-requirements.md) D01–04、M01–10，共六个普通节点，类别 Photometry/Transients。D04 为三个检测节点共用的方向参数；M02–07、M09–10 在 Transient morphology 中以命名输出集中计算。代码见 [photometry_transients.py](../scientificflow/photometry_transients.py)。

## 1. 开源项目源码依据

|源码|核查结果及实现选择|
|---|---|
|[GuPPy v1.3.0 findTransientsFreqAndAmp.py](https://github.com/LernerLab/GuPPy/blob/7b79b947c3b63014aa4958b44295df3cf9c0fee0/GuPPy/findTransientsFreqAndAmp.py#L66-L155)|processChunks 调用两次中位数/MAD，剔除高值后设二级阈值，并对阈值化片段调用 argrelextrema；calculate_freq_amp 用峰值减滤除后中位数，以及峰数/记录时间分钟。createChunks 默认按 ceil(f·窗口) 个采样点分块。参考 [GuPPy 2021 论文](https://pmc.ncbi.nlm.nih.gov/articles/PMC8688475/)。GPL-3.0，独立按数学公式实现，没有将该源码移植到生产代码。实际数值验证仅运行已核查的纯 processChunks 函数。|
|[GuPPy 新版 transients.py](https://github.com/LernerLab/GuPPy/blob/05e9c24e13d2d4dafaf5a8cbb80cbc7652189b47/src/guppy/analysis/transients.py#L74-L131)|两阶段阈值仍采用相同公式。[detect_transients_by_rise](https://github.com/LernerLab/GuPPy/blob/05e9c24e13d2d4dafaf5a8cbb80cbc7652189b47/src/guppy/analysis/transients.py#L229-L286) 将有效采样分连续区间，利用 find_peaks 及前一局部最小值判定上升幅度，避免跨 NaN 缺口。它是独立上升量检测法，供边界/形态策略参考。该提交 BSD-3-Clause。|
|[SciPy 1.18.1 _peak_finding.py](https://github.com/scipy/scipy/blob/v1.18.1/scipy/signal/_peak_finding.py)|核查 find_peaks、peak_prominences、peak_widths 定义和调用一维局部极大值函数的源码，直接使用前两项公开 API。peak_widths 的 rel_height 基于突出度，本需求的 FWHM 是相对检测基线的半幅，因此独立计算线性交点。|
|[SciPy curve_fit](https://github.com/scipy/scipy/blob/v1.18.1/scipy/optimize/_minpack_py.py)、[trapezoid](https://github.com/scipy/scipy/blob/v1.18.1/scipy/integrate/_quadrature.py)|核查本机锁定版本公开函数源码，分别用于单指数衰减拟合及真实秒轴上的梯形积分。FWHM、10–90% 上升/下降、持续时间及相邻峰边界按 FP04 的明确定义；不是 GuPPy 稳定版本的默认输出。|

GuPPy 稳定源码在片段内删 NaN 后以原片段起点加局部索引，且将低于阈值的采样置零后找严格局部极大值。FP04 按需求保留原采集时钟、分段有效性、跨有效分窗判峰，同分优先早峰，平台取中点向下。频率分母采用有效采样数/f。未引入额外依赖。

## 2. 数据类型与通用规则

仍使用统一 Wave、EventSeries、标准 NumPy Array、DisplayData。没有使用结构化 dtype（现有标准 NPY codec 明确排除这种布局）。实际验证普通 0×15 数值矩阵、NaN 数组和空 EventSeries 均可独立对象导出恢复，因此按原需求采用固定列数的数值矩阵。

- 检测输入 Wave。若需要附加 QC 掩码，先用 FP01 的 Combine QC masks 得到同一时钟的带掩码 Wave。FP04 自身按有效连续段检测，峰、边界、积分、衰减和间隔均不能跨缺口。其余既有算法未全面适配 NaN。
- 三个检测器共同支持 direction（positive / negative / both，默认 positive），min_distance_s（0.2 s，向上取整到样点），boundary_level（0，方向变换后的信号单位）。正负峰独立决定峰距；同分优先早峰，输出按原采样时间排序。相邻峰距等于最低要求时保留。计算峰距在连续有效段内进行。
- 各方法定义峰基线 B，并令 y=h(X−B)，h=+1 或 −1。自定义外部时变基线可先接 Delta F，之后用突出度检测的 baseline=0；下游形态输入须连接同一个经减基线的 Wave。原始有符号幅度为 X峰−B。
- 峰两侧的边界是朝外第一个 y≤boundary_level 的交点，按真实秒轴在线性样本间插值。对相邻同方向峰无法完全回落或边界重叠的情况，以两峰间最低谷分割并标记 split。单峰未获得完整边界时，保留峰检测、原幅值及突出度，完整形态指标标为缺失。若某个百分比阈值没有被跨过，只该指标缺失。
- 阈值数组及 excluded 均为 N×2，0列正向，1列负向；True 表示该方向该采样点未参与检测。阈值输出映回原始信号的有符号单位，未检测位置为 NaN；负向阈值比较为 X 小于该值。零 MAD 等无效窗可能保留计算出的诊断阈值，但 excluded 为 True。

每个检测器输出 peaks（N_peak×15 float64，空结果 0×15）、events（EventSeries）、excluded（N×2 bool）和 table（DisplayData 预览）；MAD 与 SD 另有阈值输出。peaks 的固定列顺序如下。样本索引为零基整数，以无损可表示的 float64 存储。

|列|名称|含义|
|---:|---|---|
|0|sample_index|原采样点序号|
|1|peak_time_s|当前峰采集时刻 s|
|2|direction|正 +1，负 −1|
|3|baseline|峰局部基线 B，信号单位|
|4|peak_value|原峰值 X，带符号|
|5|score|检测优先分数，MAD/SD 为无量纲，突出度为信号单位|
|6–7|start_s, stop_s|边界秒，缺失为 NaN|
|8–9|complete, split|1 是、0 否；是否边界完整，是否谷底分割|
|10–11|segment_start, segment_stop|有效连续段的采样索引 [start,stop)|
|12|prominence|方向归一峰的突出度|
|13|search_samples|SciPy prominence 搜索长度 0 或奇数样点|
|14|boundary_level|相对基线的边界值|

指标节点验证矩阵类型、列、时间与峰值及连续有效段，需将检测原 Wave 同时接入。前端提供带列标题的 64 行预览，完整数据输出和独立对象不截断。结果表中的 NaN 显示为 —。

## 3. D01–04 检测节点

|ID / 节点|公式与作用|参数（除共用项外）|命名输出|
|---|---|---|---|
|D01 Detect transients (two-stage MAD)|对 hX 每个窗口计算 m、MAD d，T₁=m+a d，剔除 hX>T₁ 后重算 m′、d′；T₂=m′+b d′，在原始连续有效片段确认局部极大值且严格 hX>T₂。B=h m′，优先分数 (hX−m′)/d′|window_s=15，first_multiplier=2，second_multiplier=3，step_s=0 表示等于窗长。步长不得大于窗长。窗口向上取整，连续段尾部允许至少 3 点的短窗；有重叠时每次只给该窗从开始到步长长度的采样点分配阈值。d′≤0 则排除该窗所属采样点|peaks, events, excluded, threshold_first, threshold_second, table|
|D02 Detect transients (prominence)|在 hX 中找局部极大值，p=peak−max(左谷,右谷)，p≥min_prominence 才保留。B 为显式给定的常量基线；峰形与幅度相对于 B，突出度与常量偏置无关|min_prominence=0 为未配置状态，必须提供正值；baseline=0；search_s=0 表示整个连续段，否则向上取整至至少3个的奇数点搜索长度|peaks, events, excluded, table|
|D03 Detect transients (SD threshold)|指定原时钟闭区间内均值 μ、总体标准差 σ，严格 hX>hμ+kσ；B=μ，优先分数 h(X−μ)/σ|baseline_start_s=0，baseline_end_s=1，k=3；要求至少 3 个完整且有变化的基线样本|peaks, events, excluded, threshold, table|
|D04 负向及双向|对 h=−1 使用相同检测器，签回原信号的时间、基线、峰值和幅度；双向独立峰距，事件矩阵按时间合并|direction=positive，negative 或 both|与对应检测器一致|

## 4. M01–10 指标节点

### Transient frequency（M01）

输入 wave、peaks、excluded（同一检测器的输出）；direction=positive，full_recording=True，若 False 则填写 start_s/end_s=0/1（闭区间）。对所选方向和时间窗的有效样本，时长 T=n_valid/f，频率=60 N/T。双向合并使用正负方向均有效的采样时段，仅统计其中事件。无峰但存在有效时长时为 0；无有效时间则明确报错。输出 per_min（次/min）、count（int）、valid_seconds（秒）。

### Transient intervals（M08）

输入 wave、peaks；separate_directions=True。输出一维浮点数组，按同一方向前一峰时刻差 tᵢ−t前；False 比较任意方向前一个峰。每个序列首次峰及分属不同有效段的峰间隔为 NaN。双向比较时需要两峰的有效段共同覆盖整个峰间区间。

### Transient morphology（M02–07、M09–10）

输入 wave、peaks。可调 low_fraction=.1、high_fraction=.9（0<low<high<1），fit_offset=False，minimum_decay_samples=6（整数、至少 6 点）。输出以下每峰等长 Array，另有带列标题的 table。

|ID / 输出|公式与说明|
|---|---|
|M02 amplitude|X峰−B，原始有符号信号单位。基线合适时负向峰为负值；D02 的局部极值方向与基线相对幅度分别由 direction 和 amplitude 表达。未中心化信号需设置合适的 baseline|
|M03 prominence|SciPy 按检测时有效连续段及指定搜索长度重新计算，方向归一，原信号单位|
|M04 fwhm_s|以基线为零，峰相对半幅 y峰/2 左/右最近交点的时间差，秒|
|M05 rise_s|峰前 y峰·high_fraction 交点 − y峰·low_fraction 交点，秒|
|M06 decay_s|峰后低比例交点 − 高比例交点，秒|
|M07 tau_s, decay_rmse|峰至右界的原采样点，归一化后 bounded least squares 拟合 A exp(−Δt/τ)+C，A≥0、τ>0，fit_offset=False 固定 C=0。fit_offset=True 允许自由 C。返回 τ（秒）及实际单位的拟合 RMSE；样本不足、非下降、参数不辨识、求解失败标缺失。人工几何端点用于积分/宽度，但不作为伪采样点加入指数拟合|
|M09 auc|在起止边界内用真实秒时间轴、插值端点做 signed trapezoid ∫(X−B)dt，信号单位·s|
|M10 duration_s|stop_s−start_s，秒|

## 5. 运行与验收

打开 [Photometry-transients.sfproject](../examples/photometry/Photometry-transients.sfproject)，两个画板共 15 个节点。第一画板用合成有符号自发事件比较三个检测器，显示频率、峰间距与形态；第二画板展示已知三角峰、指数衰减。输入为已保存的合成 Wave，可直接重开查看，或运行 `python -m examples.photometry.build_transient_demo` 重新生成。

- 实际运行 GuPPy v1.3.0 的已核查纯 processChunks 函数对照真实公开数据（先明确裁剪起始 1 s、移动平均 100 点、抗混叠降采样 20 倍、OLS/ΔF/F/Z）。20,854 点，50.862631 Hz。一级阈值与二级阈值误差均 0，GuPPy 160 峰，本实现 161 峰且包含全部旧峰，额外峰位于第 12 个分窗的末采样点。默认 0.2 s 峰距后仍为 161 峰，频率 23.5606127 次/分钟，160 峰边界完整。SciPy 突出度独立重算误差 0；按各指标有效值数量单独报告。未标注真实钙活动真值。
- 600 s / 50 Hz 固定 seed=42 合成基线，12 个幅度 5、不同宽度的正负三角峰；MAD b=8、突出度阈值=2、SD k=8 三方法均检出 12/12，±2 点与方向匹配的精确率/召回率均 1。此为特定合成形态和参数的准确率，不能外推真实数据。
- 合成三角峰负幅 −3，底宽 2 s，FWHM=1、上升与衰减时间=0.8、带符号 AUC=−3、持续时间=2。独立无噪声指数 τ=0.5 s（正边界使其闭合）数值验证通过。常量 MAD、严格阈值边界、平台、同分峰距、相邻谷分割、缺口、空结果、频率有效时长均有自动测试。
- 实际注册的三个检测器、三个指标节点及现有 Event Alignment 组成 DAG，独立对象导出、项目恢复零调用和失败留旧成功结果均通过。完整旧项目无需改变存储类型。详见 [测试记录](photometry-fp04-test-output.txt)。
