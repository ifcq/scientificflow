# FP01 · 通用 Wave 缺失处理与光纤记录质量控制

2026-12-19。依据用户批准方案 A 与 [FP01 需求](photometry-extension-requirements.md)。所有节点可通过内置函数库搜索并显式运行。下述缺失输入限制为 FP01 实现时状态，FP03 已仅为接通动态基线扩展 Delta F/F (%) 的逐点掩码支持，详见 [FP03](photometry-fp03.md)。

## Wave 数据约定

- 仍使用同一类型 ID `wave`。完整 Wave 的结构、类型、旧文件序列化及指纹保持一致。新增可选只读布尔 `valid_mask`，True 表示有效，False 表示缺失。全部有效时存为 None。时间轴必须处处有限、严格递增且均匀。
- 明确提供有效性掩码时，False 位置在新 Wave 的信号中表示为 NaN（包括被屏蔽的有限原值及采集的 Inf）。原 Wave 与文件保留。缺失整数信号转换至浮点，若有效整数超出 float64 可保证精确表示的范围则拒绝。空 Wave 仍禁止，全缺失的非空 Wave 合法。旧构造调用仍要求有限信号。
- 独立对象通过可选第三个 NPY 保存掩码。只接受与信号形状一致的布尔掩码及匹配的有效样本。无掩码时仍保存两数组旧布局。项目恢复与独立对象导入均不调用分析函数。预览显示无效计数并断开曲线，不跨坏段连接。
- Scientific 的 Create Wave (preserve missing) 从 Array 和采样率、起时、单位、名称创建 Wave，按 isfinite 定义掩码。Photometry 的 CSV to Wave (preserve missing) 允许信号列空格、空值、NaN/Inf，保留时间轴并严格检查时间及采样率，参数与原 CSV to Wave 一致。原 CSV to Wave 保持严格拒绝。千奥星科 TDMS 节点仅对非有限信号新增缺失表示，原有采样率、列选择及端口不变。
- Trim/Slice 保留掩码，禁用的滤波或不降采样仍原样复制。现有实际执行的滤波、降采样、参考拟合、漂白拟合、ΔF/F、标准化及 TTL 在缺失输入时拒绝，后续 Session 可分别扩展为掩码感知。Align events 在中心无效时排除试次，drop 策略也排除窗口内有缺失的试次，pad 保留外围 NaN；原边界规则和输出端口保持。PETH 现有逐点 n/SEM 支持 NaN。

参考实现：[NumPy 2.5.3 numpy/ma/core.py 的 masked_invalid](https://github.com/numpy/numpy/blob/v2.5.3/numpy/ma/core.py)（本机源码实际使用 ~isfinite 屏蔽），以及 [GuPPy artifact_removal.py](https://github.com/LernerLab/GuPPy/blob/05e9c24e13d2d4dafaf5a8cbb80cbc7652189b47/src/guppy/analysis/artifact_removal.py#L330-L362)、[compute_psth.py](https://github.com/LernerLab/GuPPy/blob/05e9c24e13d2d4dafaf5a8cbb80cbc7652189b47/src/guppy/analysis/compute_psth.py#L130-L144)。GuPPy 采用 NaN 标记坏段并进行 NaN 感知聚合。本项目使用独立不可变数据对象与 NumPy 计算，不复制 GuPPy 源码。NumPy 和本项目已锁定的 SciPy 为 BSD-3-Clause，所核查 GuPPy 提交为 BSD-3-Clause。

## 质量控制节点

类别 Photometry/Quality。输入的 QC mask 为 ndarray(bool)，True 表示排除，与 Wave 内部 valid_mask 的极性相反。所有 mask 按同一时间轴的样本序号对齐，形状严格检查。Array 自身无采集时钟字段，因此使用者应把同一 Wave 分支生成的掩码连接回该 Wave。手工区间用 List[float] 依次填写起止秒，左闭右开。默认不进行插值修复，须指定允许修复区间。参考文献 [Lights, fiber, action!](https://pmc.ncbi.nlm.nih.gov/articles/PMC10939905/) 和 [Keevers 等 2025](https://pubmed.ncbi.nlm.nih.gov/40166421/)。Q01–Q06、Q08–Q10 的具体阈值规则为本项目需求定义。

|编号/节点|作用、输入 → 输出|计算公式及参数|参考源码|
|---|---|---|---|
|Q01 Detect saturation|Wave → mask, fraction|实际 ADC 下轨 low_rail、上轨 high_rail 默认同为 0（须填写且下轨<上轨），连续同一轨 ≥min_samples=3 点全标，比例=标记点数/总点数|[NumPy 比较与索引](https://github.com/numpy/numpy/tree/v2.5.3/numpy/_core)|
|Q02 Detect dropout|Wave → mask、N×2 区间数组（秒）|原缺失并集、连续满窗极差≤epsilon=0 的样本。window_s=1、detect_flat=True；可关闭平段检测。窗向上取整|[SciPy minimum_filter1d/maximum_filter1d](https://github.com/scipy/scipy/blob/v1.18.1/scipy/ndimage/_filters.py) 的滑窗极值；NumPy masked_invalid|
|Q03 Detect motion candidates|同步 Wave、reference → mask、两路分数（首点和无有效前一采样为 NaN）|一阶差分 d，分数 abs(d−median(d))/(1.4826 MAD(d))。threshold=6，两路超阈且相距≤coincidence_s=.1，扩边 padding_s=.2。零 MAD 拒绝，分数不用于证明运动伪影|GuPPy artifact_removal 的坏段表示、[NumPy median](https://github.com/numpy/numpy/blob/v2.5.3/numpy/lib/_function_base_impl.py)。此双路判据为项目建议|
|Q04 Combine QC masks|Wave、Group[Array] → mask、valid_seconds、屏蔽后的 Wave|所有选定掩码与手工 intervals 逐点 OR，padding_s=0，已有无效位保留；有效点数/f。原 Wave 可重复连接撤销|[GuPPy retained_chunk_indices 与 addingNaNValues](https://github.com/LernerLab/GuPPy/blob/05e9c24e13d2d4dafaf5a8cbb80cbc7652189b47/src/guppy/analysis/artifact_removal.py)|
|Q05 Repair short gaps|Wave、mask → wave、repaired、remaining|仅完整落入 allowed_intervals（默认空）的内部坏段、长度≤max_gap_s=.1，左右端有效时 x(t)=x₀+(x₁−x₀)(t−t₀)/(t₁−t₀)。其余缺失保留|[NumPy interp](https://github.com/numpy/numpy/blob/v2.5.3/numpy/lib/_function_base_impl.py)|
|Q06 Signal to noise ratio|Wave → ratio, db|两闭区间 signal_start_s/end_s、noise_start_s/end_s（各默认 0/1 s，须指定合适窗口），各≥3 个有限点。a=abs(μsignal−μnoise)/σnoise，dB=20log₁₀(a)。零噪声拒绝，零幅 dB=NaN|[NumPy mean/std](https://github.com/numpy/numpy/tree/v2.5.3/numpy/_core)|
|Q07 Reference fit R squared|Wave、baseline → r2、n|同步有效配对，R²=1−Σ(x−b)²/Σ(x−μ)²，full_recording=True，否则 start_s/end_s（0/1）；至少两对，常量拒绝|[NumPy sum](https://github.com/numpy/numpy/tree/v2.5.3/numpy/_core)；Keevers 等回归拟合|
|Q08 Residual diagnostics|Wave、baseline → residual Wave、bias、rmse、correlation|e=x−b，bias=mean(e)，RMSE=√mean(e²)，lag=1 点，连续有效段内配对计算 Pearson；无法计算相关输出 NaN。full_recording=True 或 start_s/end_s；残差 Wave 始终保留全记录|[NumPy corrcoef](https://github.com/numpy/numpy/blob/v2.5.3/numpy/lib/_function_base_impl.py)|
|Q09 Bleaching rate|拟合 baseline Wave → percent_per_minute、decay_rates_hz 数组|100(B起−B末)/(B起·时长分钟)。start_s/end_s=0/1 s，端点插值，起值>0；可选 tau_s 列表，以秒提供各 τ，输出各 1/τ。增长保留负值|[RegressionSim double_exp_decay.m](https://github.com/philjrdb/RegressionSim/blob/7a570895b0c5ae526e0ed0cf5bfb8950f242224d/double_exp_decay.m)；NumPy interp|
|Q10 Reject low-quality trials|PeriEventTrials、布尔二维 mask → trials、indices、reasons（每原行）|无效占比>max_bad_fraction=.1 或中心无效排除。full_window=True，否则 start_s/end_s=−1/1。保留试次的被屏蔽位置置 NaN；原因 retained/bad fraction/center invalid；全排除返回零行矩阵|[GuPPy compute_psth.py](https://github.com/LernerLab/GuPPy/blob/05e9c24e13d2d4dafaf5a8cbb80cbc7652189b47/src/guppy/analysis/compute_psth.py)|

参数默认值为开发验算初值，需按设备和实验设置。Q03–Q05 的掩码可预览和独立保存，执行节点前不会自动修复或删除。上述指标为 QC 提示，自发钙瞬变和显著性分析留待后续 Session。

## 示例流程

1. 准备 CSV（时间和荧光列，例如 `timestamps,data` 后依次为 `0,1`、`1,`、`2,3`、`3,4`）。
2. File reference → CSV to Wave (preserve missing) → Detect dropout。将 detect_flat 设为 False 仅检查原缺失。
3. 同一 Wave 与 dropout.mask 接入 Repair short gaps，设 allowed_intervals=[1,2]、max_gap_s=1，显式运行。应得到 [1,2,3,4]、修复掩码 [False,True,False,False]、剩余掩码全 False。
4. 通过输出 Wave 可进入已有预处理节点，保存独立对象或整个项目。打开项目后无需重新导入 CSV。

自动测试覆盖上述实际注册 DAG、掩码恢复和数值公式，详见 [测试证据](photometry-fp01-test-output.txt)。真实 GuPPy 公共单动物样例用于缺失处理数值验证，人工注入坏段用于检验，并无已标注真实运动伪影的准确率数据。
