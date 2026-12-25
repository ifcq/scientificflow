# Fiber Photometry 专业节点库

缺失数据 Wave 与 FP01 质量控制节点（共 10 个）见 [完整节点说明](photometry-fp01.md)，包括输入输出、参数、公式和实际参考源码。

FP02 新增 Tukey/Huber IRLS 参考拟合、双指数光漂白及 ΔF，见 [节点文档和开源项目缺失值处理核查](photometry-fp02.md)。

FP03 新增滚动 Z/MAD Z、百分位及中位数基线、逐试次基线 Z，并使已有 Delta F/F (%) 支持逐点有效性传播。[计算公式、源码与示例](photometry-fp03.md)。

FP04 新增自发正负瞬变的 MAD、突出度、SD 阈值检测及频率、峰间隔、形态指标。完整峰表为可保存的固定列数组，输出事件可直接接入 Align events。见 [FP04 节点文档与源码核查](photometry-fp04.md)。

FP05 新增逐试次 AUC、峰值及正负积分、个体 PETH 正负面积。完整 records 保留动物、事件及原试次身份，支持独立数据导出。见 [FP05 算法与实际源码文档](photometry-fp05.md)。

## 当前版本（Session 19）

专业模块位于 `scientificflow/photometry.py`（导入）、`scientificflow/photometry_processing.py`（信号处理）、`scientificflow/photometry_events.py`（事件分析）。通过标准节点注册器进入桌面右侧 **Builtin → Photometry**，复用通用 Wave、FileObject、EventSeries、Group、运行控制和结果检查器。Session 16 完成通道和事件导入；Session 17 完成信号预处理、校正与归一化；Session 18 完成 TTL 事件提取、试次矩阵、PETH、热图及单动物 MeanSEM。Session 19 在 photometry_statistics.py 实现多动物等权 Group MeanSEM、AUC、峰值与动物水平描述统计。

## GuPPy 参考版本与许可

以 Sherathiya VN, Schaid MD, Seiler JL, Lopez GC, Lerner TN. *GuPPy, a Python toolbox for the analysis of fiber photometry data*. Scientific Reports 11, 24212 (2021) 为主要方法来源。[论文 DOI](https://doi.org/10.1038/s41598-021-03626-9)。

2026-12-18 实际克隆 [LernerLab/GuPPy](https://github.com/LernerLab/GuPPy) 的 v1.3.0 tag，commit `7b79b947c3b63014aa4958b44295df3cf9c0fee0`。该版本的 [LICENSE](https://github.com/LernerLab/GuPPy/blob/7b79b947c3b63014aa4958b44295df3cf9c0fee0/LICENSE) 是 GPL-3.0。研究当前 main 时，远端 commit 为 `05e9c24e13d2d4dafaf5a8cbb80cbc7652189b47`，其 [LICENSE](https://github.com/LernerLab/GuPPy/blob/05e9c24e13d2d4dafaf5a8cbb80cbc7652189b47/LICENSE) 是 BSD-3-Clause，2.0 文档仍标记为 beta。稳定版和 beta 的默认算法有所区别。本项目依据论文、数学公式和接口数据格式独立编写代码，没有导入 GuPPy 包或复制其源码。未来如复用源码，须重新核对相应 commit 的许可及署名要求。

## 源码核查与算法选择

Session 16–19 的导入、信号处理、事件对齐、个体及多动物统计已实现并验证。

| 功能 | GuPPy v1.3.0 核查 | ScientificFlow 选择 |
|---|---|---|
| 通道 CSV | [readTevTsq.py · import_csv](https://github.com/LernerLab/GuPPy/blob/7b79b947c3b63014aa4958b44295df3cf9c0fee0/GuPPy/readTevTsq.py#L163-L207)，信号/控制为 timestamps、data、sampling_rate，事件为单列 timestamps。按列删除 NaN。 | 允许用户选列和时间单位，多通道以独立 Wave 表示。严格校验数据行及采样栅格，仅允许采样率元数据列留空。新增显式规则时间轴导入以处理已验证的小量时钟量化误差。 |
| 平滑 | [preprocess.py · filterSignal](https://github.com/LernerLab/GuPPy/blob/7b79b947c3b63014aa4958b44295df3cf9c0fee0/GuPPy/preprocess.py#L835-L845)，等权移动平均、前后向滤波。 | 已实现 GuPPy 式双向移动平均、Butterworth 低通及抗混叠降采样节点。 |
| 漂白控制 | [preprocess.py · helper_create_control_channel](https://github.com/LernerLab/GuPPy/blob/7b79b947c3b63014aa4958b44295df3cf9c0fee0/GuPPy/preprocess.py#L66-L103)，无参考通道时先进行 Savitzky–Golay 平滑，再拟合指数衰减。 | 独立单指数漂白拟合，Savitzky–Golay 平滑可选，非负振幅/偏置、正衰减时间常数约束。无可辨识衰减时拒绝输出。 |
| 参考拟合及 ΔF/F | [preprocess.py · controlFit / deltaFF](https://github.com/LernerLab/GuPPy/blob/7b79b947c3b63014aa4958b44295df3cf9c0fee0/GuPPy/preprocess.py#L817-L860)，OLS 线性拟合后计算百分比变化。 | 采用 OLS 作为稳定版复现路径，校验时间轴和物理单位，拟合参考和 ΔF/F 可分开查看。2.0 beta 的默认稳健回归见[新版方法说明](https://github.com/LernerLab/GuPPy/blob/05e9c24e13d2d4dafaf5a8cbb80cbc7652189b47/docs/explanation/isosbestic_correction.md)，后续可作为显式可选算法。 |
| Z-score | [preprocess.py · z_score_computation](https://github.com/LernerLab/GuPPy/blob/7b79b947c3b63014aa4958b44295df3cf9c0fee0/GuPPy/preprocess.py#L862-L888)，全段、基线窗口及 MAD 三种标准化。 | 已实现三个独立节点，基线窗口明确，零标准差/MAD 及不合理分母明确报错。 |
| 事件/PETH | [computePsth.py](https://github.com/LernerLab/GuPPy/blob/7b79b947c3b63014aa4958b44295df3cf9c0fee0/GuPPy/computePsth.py#L220-L346)，根据事件时间、采样率和预/后窗口构建试次，支持基线处理与间隔筛选。 | 已实现实际时间原点的最近采样点对齐、排除/NaN 填充边界策略、独立基线处理、保留完整试次矩阵及个体 sample SEM。 |
| 组统计与 AUC/峰 | [computePsth.py](https://github.com/LernerLab/GuPPy/blob/7b79b947c3b63014aa4958b44295df3cf9c0fee0/GuPPy/computePsth.py#L401-L582)。 | 遵循 v0.2 §11.3，以动物均值等权求组均值及样本 SEM（ddof=1）；n=1 明确不可估计，保留个体曲线。窗口 AUC 使用真实时间秒轴及两端线性插值；峰值支持最大、最小及绝对极值。 |

已验证的核心公式（S 为信号，C 为参考）：

- 拟合参考 F₀ = aC + b，OLS 最小化 Σ(S − F₀)²。
- ΔF/F (%) = 100 × (S − F₀) / F₀。需要检测过小或不合理的分母。
- 全段 Z = (x − mean(x)) / std(x, ddof=0)，基线 Z 使用指定基线的均值和总体标准差，稳健 Z = 0.6745 × (x − median(x)) / MAD(x)。
- 漂白参考可拟合 b + a·exp(−t/τ)，τ > 0。

已通过的数值基准示例（独立构造，并非真实钙活动记录）：C=[1,2,3,4]、S=[13,13,15,19]，OLS 应得 a=2、b=10、F₀=[12,14,16,18]，ΔF/F (%)≈[8.333333, −7.142857, −6.25, 5.555556]，全段 Z≈[1.190101, −1.053473, −0.924036, 0.787408]。这个预期值由解析残差 [1,−1,−1,1] 正交于常量和参考通道得到。自动测试实际运行并验证每个数值及元数据。参考波长取决于传感器及装置，不自动认定某一波长总能移除伪影。

## 千奥星科 TDMS 记录导入

在 **Builtin → Photometry** 放置 File reference（path 填原始 TDMS 文件路径），将 result 连到下列节点的 file 输入，再显式运行。两种导入都使用 `signal_channel` 指定 TDMS 内部的通道名，默认 `未命名 1`（第二通道）。例如可改为 `未命名 2`。节点使用相对秒时间轴（首点 0，第 i 点 i/Fs），保存完整原始采样值，信号单位未知时留空。

| 节点 | 参数与文件选择 | 输出 |
|---|---|---|
| 从千奥星科单色记录数据创建wave | sampling_rate 默认 50 Hz，可改为正有限 Hz；signal_channel 可编辑 | result（Wave） |
| 从千奥星科三色记录数据创建wave | 选择任意以 Cal470.tdms、Cal405.tdms 或 Cal580.tdms 结尾的文件；在同目录按相同文件名前缀定位三路数据，signal_channel 可编辑；固定 40 Hz | Cal470、Cal405、Cal580（三个 Wave，name/channel 均为对应名称） |

三色文件缺任一路、所选 TDMS 通道缺失或重名时，本次运行报告错误并保留此前的完整结果。各路按各自数据长度创建 Wave。显式的仪器采样率优先于 TDMS 内的时间增量属性。依赖 [npTDMS 1.14.0](https://pypi.org/project/npTDMS/1.14.0/)（LGPL-3.0-only），已加入科学环境锁文件。

## Session 17 节点与参数

安装 [requirements-scientific.lock](../requirements-scientific.lock) 中的 NumPy 2.5.3、SciPy 1.18.1（Windows CPython 3.14 x64 已验证）。SciPy 主许可为 BSD-3-Clause，发行包包含其他组件许可，后续 Windows 分发保留相应 notices。使用其 [filtfilt](https://docs.scipy.org/doc/scipy/reference/generated/scipy.signal.filtfilt.html)、[resample_poly](https://docs.scipy.org/doc/scipy/reference/generated/scipy.signal.resample_poly.html)、[savgol_filter](https://docs.scipy.org/doc/scipy/reference/generated/scipy.signal.savgol_filter.html) 与 curve_fit。

| 节点 | 默认参数与边界 | 输出 |
|---|---|---|
| CSV to regular-grid Wave | time_column 必填；从显式或推导的 Hz 保留首个时间，生成均匀网格。max_error_samples=0.01，范围 [0,0.5)，按所有原时间戳与网格的最大差值（样本单位）校验，拒绝乱序、重复与超容差。数值样本保持不变。 | wave、max_error_samples |
| Trim warm-up | seconds=1.0，从该 Wave 的首个时间起计算持续时间，保留第一处达到阈值的样本及其原采集时间；0 不裁剪。拒绝裁掉全部样本。 | Wave |
| Moving average | window_samples=0 不滤波，≥2 时使用等权 FIR 前后向滤波、odd 扩展、padlen=3×窗口。要求样本数严格大于 padlen。 | Wave，时间/单位不变 |
| Low-pass filter | cutoff_hz=2.0、order=4，Butterworth SOS 前后向、odd 扩展、padlen=3×(order+1)。截止频率须在 (0, Fs/2)。双向滤波后实际传递函数幅度为单向的平方。 | Wave |
| Downsample | factor=2 正整数，1 原样返回；polyphase FIR、Kaiser(5.0)、line 边界，至少两个输出样本。输出时间为原时间索引 [::factor]，采样率 Fs/factor。 | Wave |
| Fit reference (OLS) | 整段一元线性最小二乘，含截距；参考数据须非恒定。两路样本数、采样率、单位一致，已知 subject_id 不冲突；时间网格比较采用采样间隔的 1e-6 容差，允许有限的浮点 ULP（最大 0.001 样本）。中心化、缩放并分块累积协方差。 | fitted、slope、intercept |
| Fit bleaching | savgol_window=0 关闭预平滑，开启时窗口为 ≥3 的奇数且 ≤样本数、savgol_order=3 小于窗口；tau_guess_s=0 自动。以首时刻为零的 elapsed 拟合 offset+amplitude·exp(-t/tau)，offset、amplitude 非负，tau>0；至少 4 个样本。拟合失败、非有限协方差或近乎平坦（归一化拟合首尾变化≤sqrt(float64 eps)）拒绝输出。 | baseline、offset、amplitude、tau_s |
| Delta F/F (%) | min_baseline=0.0；基线与信号通过同一时间/单位检查。基线必须大于 max(用户阈值,32×float64 eps×max(abs(baseline)))。输出百分比。 | Wave（%） |
| Z-score | 整段总体标准差 ddof=0，恒定值及零或非有限离散度拒绝。 | Wave（z-score） |
| Baseline Z-score | start_s=0.0、end_s=1.0，使用采集时间轴的开区间 (start,end)，两端在记录内且区间内至少两点非恒定值。 | Wave（z-score） |
| Modified Z-score | 0.6745×(x−median)/MAD；MAD 必须正且有限。 | Wave（z-score） |

规则网格导入是显式节点，严格 CSV to Wave 保持 Session 16 的原接口与拒绝策略。Trim warm-up 保留采集时钟以供之后事件对齐使用。参考拟合和 ΔF/F 分离，便于查看拟合曲线及按需选择单指数漂白或参考通道。GuPPy 2.0 beta 的 IRWLS 默认尚未实现；本版以稳定 v1.3.0 OLS 为算法对照。

## 实际数值验证（Session 17）

- 合成数值基准的 OLS、ΔF/F 和 Z-score 已通过，独立测试覆盖奇偶移动平均窗口和三角冲激响应、Butterworth 低通幅相、抗混叠降采样、已知指数参数、时间原点与不匹配、零分母和离散度、Graph 多输出失败保留及独立文件恢复。
- 使用 GuPPy 官方公开教程的 [sample_data_csv_1](https://github.com/LernerLab/GuPPy/tree/05e9c24e13d2d4dafaf5a8cbb80cbc7652189b47/stubbed_testing_data/csv/sample_data_csv_1)（[数据说明](https://github.com/LernerLab/GuPPy/blob/05e9c24e13d2d4dafaf5a8cbb80cbc7652189b47/stubbed_testing_data/README.md)）实际下载两路原始 CSV，LFS 数据 418,091 点/路、1017.2526245117188 Hz、约 411 s。两路时钟网格误差最大 0.008450241 样本，严格导入拒绝，显式 regular-grid 的 0.01 样本容差通过；采样数和原始数值保持。数据仅用于本机验证，未放入本仓库。
- 未去掉启动瞬态时拟合参考存在 160 个非正分母，ΔF/F 如期拒绝。选择 GuPPy 文档的 [1 秒启动裁剪及 100 样本平滑](https://guppy.readthedocs.io/reference/parameters.html) 后每路保留 417,073 样本，起始时间为 1.000734699985306 s。实际独立 SciPy filtfilt、numpy.polyfit 和论文公式逐点对照：信号/参考滤波误差 0，拟合最大绝对误差 5.68e-14，ΔF/F 3.73e-14，全段 Z 1.15e-14、基线 Z (10,20) 1.42e-14、MAD Z 1.33e-14。一致性断言 rtol=atol=1e-9。OLS slope≈1.4008028241、intercept≈−110.8704370664。ΔF/F 范围约 −4.60% 至 12.62%。
- 真实数据 11 节点 DAG 运行完成（9.16 秒），60,118,762 字节的项目保存重开后数值完全相同，Run All 执行 0 个节点。额外实际运行低通及 10 倍降采样；同一记录的单指数无参考模型呈近乎平坦的衰减并被明确拒绝，保留用户选择参考通道和检查模型的空间。
- [实际命令、输出与复现步骤](./session17-test-output.txt)。上述为数据与实现的数值一致性验证，GuPPy 应用程序本体未运行。

## Session 18 事件与 PETH

参考 GuPPy v1.3.0 固定版本源码：[TTL 读取](https://github.com/LernerLab/GuPPy/blob/7b79b947c3b63014aa4958b44295df3cf9c0fee0/GuPPy/readTevTsq.py#L378-L390)、[试次截取和基线校正](https://github.com/LernerLab/GuPPy/blob/7b79b947c3b63014aa4958b44295df3cf9c0fee0/GuPPy/computePsth.py#L173-L215)、[事件间隔和 PSTH](https://github.com/LernerLab/GuPPy/blob/7b79b947c3b63014aa4958b44295df3cf9c0fee0/GuPPy/computePsth.py#L218-L294)、[旧版统计](https://github.com/LernerLab/GuPPy/blob/7b79b947c3b63014aa4958b44295df3cf9c0fee0/GuPPy/computePsth.py#L131-L143)。论文的逐试次基线减均值与完整试次均值采用独立实现，继续沿用前述开源许可决定。

| 节点 | 默认参数及行为 | 输出 |
|---|---|---|
| Extract TTL events | 输入 TTL Wave。threshold=0.5；hysteresis=0 表示无滞回，正值时两阈值为 threshold±hysteresis/2。edge=rising 或 falling。include_initial_high=false，只提取观测到的边沿；可显式加入开头高电平事件。保留原采集时间。 | EventSeries |
| Align events | before_s=5、after_s=10 为非负持续秒数，各自乘 Fs 后四舍五入到最近整数样本，半样本时向上取整。min_interval_s=0 保留重复时间事件，正值时抑制距离上次接受事件过近的事件。使用实际 Wave.time 最近样本，正好等距取较早样本；时窗包含零和两个样本端点。任意记录外事件均排除。boundary_policy=drop 排除不完整试次，pad 则保留中心并在窗口外填 NaN。已知动物 ID 冲突明确拒绝。 | trials（PeriEventTrials）、excluded（EventSeries） |
| Baseline-correct trials | start_s=-2、end_s=0，相对于事件的半开区间 [start,end)，必须落在试次范围内并含至少一个样本；每个试次单独减去其基线均值。缺基线样本的整条试次排除并返回 excluded。已有 baseline_corrected=true 时拒绝重复处理。需要不校正时直接连接原 trials。 | trials、excluded |
| Individual PETH (Mean SEM) | 按时间点对有效试次等权求均值与样本 SEM，n 逐点记录，n=0 时 mean=SEM=NaN；n=1 时 SEM=NaN。 | MeanSEM（individual） |
| PETH heatmap | 从完整试次矩阵创建只读、有界 DisplayData。数据支持自动热图预览，专用节点可独立保存展示结果。 | DisplayData |

本版时间轴采用严格样本栅格 t = k/Fs，k 从负的前窗口样本数到正的后窗口样本数。逐事件选择实际时间戳最近点，并保存 event time 和实际 center time。GuPPy v1.3.0 的 rowFormation 切片及 linspace 时间轴存在一处样本/端点偏移；本版按零时刻对应最近采样点的确定性规则验证。旧版 GuPPy 使用总体标准差和总试次数求误差；本版遵循 v0.2 §11.3，以每个时间点的有效 n 计算样本 SEM = std(ddof=1)/sqrt(n)，明确 n<2 不可估计。

### 独立数据对象与可视化

- PeriEventTrials 保存 time（秒）、trials（n_events × n_timepoints，允许 NaN 边界填充）、events、center_times、sampling_rate、单位/动物/通道/事件名称及 baseline_corrected 数据语义。相同试次可重新做个体统计。最近中心误差须满足半样本及浮点时间栅格容差。
- MeanSEM 保存 time、mean、sem、n（逐点有效试次数）、trial_count、sampling_rate、level=individual 与相同解释标签。独立导出后无需原始 CSV 或处理函数即可恢复观察，Group[MeanSEM] 用于 Session 19 等权动物统计。
- 试次矩阵检查器自动显示热图，按时间从左到右、事件顺序从上到下，零时刻标线、颜色范围和单位明确；灰色缺失，单元格提示实际事件时间和最近样本中心偏差。预览至多 64 行、128 列，必保留零点和两个端点；超过时均匀取样并明确标记。PETH 检查器显示均值曲线、有效 n 与 n≥2 时的 SEM 阴影，预览至多 256 点且保留零点。完整数值矩阵和曲线由标准对象保存；展示节点输出为有界 JSON。前端只负责绘制。
- 大数组复用已有 D29 映射与流式编解码；单动物统计用分列块求有效 n、均值及样本方差。新类型与已有项目文件共用格式，需要本版解码器。

### Session 18 数值验证

合成已知 TTL 上升/下降、滞回、跨块边缘、非零记录起点、半样本取整、事件间隔、窗口末端、基线、空事件及 n=1 全部通过。手工已知试次矩阵 `[[NaN,0,1],[1,2,3],[3,4,NaN]]` 应得均值 [2,2,2]、n=[2,3,2]、SEM=[1,2/sqrt(3),1]；校正窗口 [-1,0) 后第一行缺基线而排除，n=[2,2,1]，末点 SEM 未定义。

再次使用 Session 17 GuPPy 公开教程双通道与 [Sample_TTL.csv](https://github.com/LernerLab/GuPPy/blob/05e9c24e13d2d4dafaf5a8cbb80cbc7652189b47/stubbed_testing_data/csv/sample_data_csv_1/Sample_TTL.csv)。实际 5 个事件，保留原采集起点；首秒裁剪、100 样本平滑、OLS、ΔF/F、全段 Z-score 后，以 [-2,+3] 秒（按样本取整）对齐，最小间隔 2 秒。最近样本中心最大误差 0.0004848761245170863 s，小于半样本。pad 策略得到 5×5088 矩阵，2912 个 NaN（末事件尾窗缺失），有效 n 范围 4–5；drop 策略排除最后一个事件 410.86189556121826 s，保留 4 个完整试次。基线 [-1.5,-0.5) 与独立 NumPy 计算逐点比较：基线校正最大绝对误差 8.88e-16，均值 1.33e-15，样本 SEM 2.22e-16。实际完整 17 节点 DAG 保存重开并零额外执行。GuPPy 应用本体未执行，未声称其旧版逐点时偏/SEM 规则等同。

## Session 19 多动物统计

| 节点 | 参数与输出 |
|---|---|
| Group PETH (Mean SEM) | 输入 Group[MeanSEM]，其中每个成员为一只动物的个体结果；confirm_independent=false，缺 ID 时由用户确认后设 true。输出 level=group 的 MeanSEM。 |
| PETH AUC and peak | summary 为个体或组 MeanSEM，start_s=0、end_s=3、peak_mode=max；输出 auc（信号单位·s）、peak（信号单位）、peak_time_s（秒）。 |
| Animal AUC and peak | 参数同上；计算每只动物的指标，输出 subjects、auc_values、peak_values、peak_times_s 四个有序 Group，以及点图与统计表 table。 |

同一时点以有限的动物均值计算 mean 和样本 SEM = SD(ddof=1)/sqrt(n)。n=0 时 mean、SEM 均为 NaN、n=1 时 SEM 为 NaN。输入检查采样率相对容差 1e-6、时间轴匹配（绝对容差为 1e-6 个样本）、单位、名称、通道、事件名和是否逐试次基线校正。实验分析时保持同样的归一化和基线窗口设置。ID 首尾空白去除，已知重复 ID 或嵌套 group 结果拒绝；缺失 ID 需显式确认输入一只动物一条曲线。每个 Group MeanSEM 保留 有序 subject_ids 及 individual_data（动物 × 时间点），trial_count=None，逐点 n 为有效动物数。旧个体结果仍可直接载入。

AUC 为实际时间秒轴有符号梯形积分，闭区间 [start_s,end_s] 必须在曲线覆盖范围内。非采样点边界作线性插值；max/min 取最大/最小信号，absolute 取绝对值最大处的带符号幅度，并列取最早峰时刻。GuPPy v1.3.0 原实现基于半开索引窗口的默认样本间隔 1，故面积的时间单位和端点政策不同。窗口内部或插值所需数据存在 NaN 时，曲线节点报错，动物指标节点保留该动物为缺失、描述统计按有效动物计算。AUC/peak 的点图使用实际动物值及动物均值、样本 SEM，表和点图最多显示 64 只动物，完整数值输出可供下一节点使用。组曲线峰值与平均个体峰值各有独立定义。

数值核查：合成动物均值 2/4/6、事件数 2/4/12，事件零点得到 mean=4，SEM=2/sqrt(3)，逐点缺失产生 n=0、1、2 和 3。GuPPy 真实公开单动物数据复用 Session 18 处理流程，从 0 到 2.0004863599902727 s（2036 采样点）AUC=1.0874587840284713 z-score·s、峰值=3.4077977833069024、峰时间=0.4836556703268866 s，独立梯形求和、最大值及时刻完全一致。

## 桌面使用

打开 [Photometry-group.sfproject](../examples/photometry/Photometry-group.sfproject)，包含 3/8/15 个试次的三个合成动物。或新建画板，分别导入 [M01](../examples/photometry/M01-PETH.sfobj)、[M02](../examples/photometry/M02-PETH.sfobj)、[M03](../examples/photometry/M03-PETH.sfobj) 的独立对象；放置 Create Group，选择 mean_sem 类型和 3 个输入，连接到 Group PETH (Mean SEM)，再接 PETH AUC and peak 与 Animal AUC and peak，显式运行即可。输入来自已经独立保存的动物结果，无需预处理源节点。点击 Group PETH 节点的 result 输出 查看动物等权曲线及 SEM，点击 Animal AUC and peak 节点的 table 输出 查看散点与数值统计，四组完整数值可接入 Python 自定义节点。脚本 [build_group_demo.py](../examples/photometry/build_group_demo.py) 可复现该项目和独立对象。

可直接打开 [Photometry-PETH.sfproject](../examples/photometry/Photometry-PETH.sfproject)。第一个画板从合成原始双通道及 TTL 信号经信号处理、事件提取、完整试次及基线校正得到 PETH 和热图。第二个画板复用独立已处理 Wave 与事件源，展示 NaN 填充和有效 n 变化。脚本 [build_peth_demo.py](../examples/photometry/build_peth_demo.py) 可重建示例。事件与 PETH 结果可分别导出 .sfobj，跨画板重用。



直接打开 [Photometry-processing.sfproject](../examples/photometry/Photometry-processing.sfproject) 可查看参考校正和无参考漂白两个画板。使用合成的 [processing.csv](../examples/photometry/processing.csv)，生成脚本为 [build_processing_demo.py](../examples/photometry/build_processing_demo.py)。右侧输出可分别查看拟合参考、系数、ΔF/F 与三种 Z-score，节点参数修改后显式运行。

也可打开 [Photometry-import.sfproject](../examples/photometry/Photometry-import.sfproject)，有两个已保存的 Wave 和一个 Reward 事件序列。合成 [recording.csv](../examples/photometry/recording.csv) 为 10 Hz 的 11 个双通道样本，[events.csv](../examples/photometry/events.csv) 为 0.3 s 和 0.7 s 两个事件。示例文件路径相对于工程根目录；本地桌面开发版以工程根目录为工作目录。

手动搭建：

1. 在 Photometry 文件夹放置 **File reference**，为 path 输入 CSV 路径，Apply。
2. 放置 **CSV to Wave** 并连接 File reference 的 result → file。选择表中真实列名。对于示例，signal_column 可分别填 signal、control，time_column 填 timestamps，sampling_rate_column 填 sampling_rate。
3. 为不同通道设置 subject_id=M01、channel=470nm 或 405nm、unit=mV。实际实验请填写真实标签。
4. 为事件文件另建 File reference → **CSV to Events**，设置 time_column、name 和 subject_id。
5. 显式 Run all 或 Run node，点击输出查看曲线、时间戳表或另存独立对象。

### 参数与数据政策

| 参数 | 行为 |
|---|---|
| signal_column / time_column | 取表头的精确名称（区分大小写）。默认 data / timestamps；无时间列时将 time_column 留空。 |
| time_unit | s、ms、us；统一保存 float64 秒。保留时间原点，不自动重置为零。 |
| sampling_rate | 正数 Hz；0 表示从时间跨度推导或使用选定元数据列。以整条 Wave 的时间间隔校验，推导至少需两个样本。 |
| sampling_rate_column | 可选列；允许空单元格或 NaN 占位，至少一个有效正采样率且非空值一致（相对容差 1e-6）。如果同时声明采样率须一致。 |
| start_time_s | 无时间列时生成均匀时间轴，默认 0 秒；有时间列时保留文件起点。 |
| subject_id / channel / unit / name | 数据解释标签，保留在结果中。 |
| CSV 格式 | 逗号分隔、UTF-8 或 UTF-8 BOM。唯一非空表头、所选数据单元格有限数值、每行列数一致。无效波形或不均匀时间戳明确失败。 |

EventSeries 保存一维有限的 float64 秒时间戳、名称、动物 ID；时间非递减，可空，可保留重复同时间事件。原始顺序保留，乱序报错。两类数据应使用实验中的共同时间轴，事件导入本身不进行对齐。支持 Group[EventSeries]、独立对象及项目保存、复制，用户 Python 也可注解 `scientificflow.events.EventSeries`。

CSV 逐行读入紧凑数值缓冲区，复用 D29 的大数组磁盘映射和快照保存。关闭或打开项目不读取原始 CSV；如果外部文件已更新，显式重新运行对应 CSV 导入节点。旧版本可恢复以前的标准对象；包含 EventSeries 的文件需本版及以上读取。

本轮验证了 GuPPy 公开教程的真实 CSV 记录以及合成数据。TDT/Doric/NPM 原始二进制及设备交错采样适配仍待独立开发。Session 18 已实现事件提取与事件对齐，保留原始采集时钟。
