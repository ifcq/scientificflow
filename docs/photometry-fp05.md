# FP05 · 逐试次响应指标

2026-12-19。实现 [扩展需求](photometry-extension-requirements.md) T01–03，新增四个普通节点，类别 Photometry/Trial response。T03 的逐试次和单只动物平均曲线采用两个独立的有类型输入节点。实现见 [photometry_trials.py](../scientificflow/photometry_trials.py)。

## 1. 参考成熟项目实际源码

|源码及文献|核查的计算方法|
|---|---|
|[GuPPy 新版 psth_peak_and_area.py](https://github.com/LernerLab/GuPPy/blob/05e9c24e13d2d4dafaf5a8cbb80cbc7652189b47/src/guppy/analysis/psth_peak_and_area.py#L49-L81)|compute_psth_peak_and_area 接收 time×channels/trials 矩阵，以采样索引切出半开区间，使用 argmax/argmin 和 np.trapezoid；auc_units 可选 samples/seconds。本项目实际运行原函数连同原 validate_peak_windows 做数值对照，只使用真实秒轴。源提交 BSD-3-Clause。|
|[GuPPy v1.3.0 computePsth.py](https://github.com/LernerLab/GuPPy/blob/7b79b947c3b63014aa4958b44295df3cf9c0fee0/GuPPy/computePsth.py#L401-L437)|helperPSTHPeakAndArea 使用半开采样索引、argmax/argmin 及默认单位间隔 trapz；findPSTHPeakAndArea 的部分调用以已平均 PSTH 为输入。其版本 GPL-3.0。论文为 [GuPPy 2021](https://pmc.ncbi.nlm.nih.gov/articles/PMC8688475/)。|
|[GuPPy compute_psth.baselineCorrection](https://github.com/LernerLab/GuPPy/blob/05e9c24e13d2d4dafaf5a8cbb80cbc7652189b47/src/guppy/analysis/compute_psth.py#L261-L291)|针对单试次的半开基线窗取 nanmean 后扣除。本项目保持既有 ScientificFlow 半开基线窗口和完整基线要求，缺失行保留为无效而非重新编排。|
|[Pyfiber analysis.py](https://github.com/matias-ceau/pyfiber/blob/589d97a690c8fdfb38929da13eddd0fb71d210dc/src/pyfiber/analysis.py#L206-L248)|实际源代码对单事件提取 pre/post 信号及时间轴，计算普通、稳健 Z 并使用 scipy.integrate.simpson(y,x=time) 进行真实时间积分。该提交 GPL-3.0。当前采用与项目既有 AUC 定义一致的梯形积分。论文为 [Pyfiber 2023](https://pmc.ncbi.nlm.nih.gov/articles/PMC10545777/)。|
|[SciPy 1.18.1 _quadrature.py](https://github.com/scipy/scipy/blob/v1.18.1/scipy/integrate/_quadrature.py)|核查 trapezoid 的复合梯形计算，以及 [NumPy](https://github.com/numpy/numpy/tree/v2.5.3/numpy) 梯形积分和索引极值公开函数。T03 的过零分割是对线性插值定义的精确面积分解。|

[pMAT 论文](https://pmc.ncbi.nlm.nih.gov/articles/PMC7853640/) 也讨论试次峰值与 AUC，作为科研场景补充。未移植 GPL 项目代码，无新运行依赖。GuPPy 参考函数使用半开采样窗口；ScientificFlow 沿用此前 Session 19 闭合时间区间、非网格边界线性插值、绝对峰保留符号及并列取最早的明确约定。

## 2. 数据类型与身份契约

- 输入 PeriEventTrials（一次记录的一只动物与一种事件条件）或 T03 的 MeanSEM(level=individual)。使用既有类型、对象格式和 DAG。
- 每个逐试次结果数组长度等于输入试次行数，顺序完全一致。缺失行保持原索引，数值为 NaN。禁止把多只动物汇总为一个试次列表后直接当作独立动物统计。
- 完整可独立保存的 records 端口类型为 `tuple[str, str, list[str], list[str], numpy.ndarray]`，五项按顺序为 subject_id、event_name（事件条件标签）、列名、单位、完整 float64 数值矩阵。前 3 个数值列为 trial_index（当前输入零基行号）、event_time_s（真实事件时间）、center_time_s（实际对齐采样时刻）。随后每项指标一列，最后 valid（1 有效、0 缺失）。重复事件时刻仍可凭行序号区分。未提供 ID 时保留空字符串，不伪造动物或事件身份。单动物平均曲线的 records 为一行指标和 valid，不包含试次键。
- peak_time_s 位于输入 PeriEventTrials 的相对时间轴（零点是最近的实际采样中心）。如需以原标记事件为绝对参照，相对原事件的时间 = peak_time_s + center_time_s − event_time_s。
- 所有记录数据和数值数组都可作为下游输入或独立导出。前端 table 是带动物 ID、事件、时间窗、单位和列标题的最多 64 行只读预览；不对外承诺由预览传递完整数据。
- 固定元组及 Group[records] 标准编解码已实测，支持空行、NaN 和恢复只读。没有采用 codec 不支持的结构化 dtype，也未增加通用数据类型。

## 3. 共用时间窗口及基线政策

|Configurable 参数|默认|规则|
|---|---|---|
|start_s / end_s|0 / 3|响应闭合窗口，秒；须满足 time[0]≤start_s<end_s≤time[-1]|
|baseline_mode|already_corrected|要求输入已完成基线校正（baseline_corrected=True）。subtract_mean 显式选择窗口内基线均值扣除，要求输入尚未校正；as_is 明确计算输入曲线本身的原数值|
|baseline_start_s / baseline_end_s|−2 / 0|仅 subtract_mean 使用，半开基线窗 [start,end)，与原 Baseline-correct trials 及 GuPPy 约定一致，至少一个采样点|

响应计算取区间内原时间点及精确两个端点，非网格端点用相邻采样点线性插值，不重新采样整个试次。选择 subtract_mean 时每行基线有限样本完整才求均值，然后从响应值扣除此均值，不修改原 T。任意基线要求点或响应窗内（含插值所需）的样本缺失则该行所有指标为 NaN；范围外无关缺失不影响计算。全无效或空试次仍返回合法记录，非法窗口及数值溢出明确失败并保留旧结果。其他旧算法的 NaN 政策保持。

## 4. 节点规格

|ID / 节点|输入|功能及公式|额外参数|命名输出|
|---|---|---|---|---|
|T01 Trial AUC|PeriEventTrials trials|每行 A=ΣΔtᵢ(yᵢ+yᵢ₊₁)/2，带符号，信号单位·s|无|auc（一维数组），records，table|
|T02 Trial peak|PeriEventTrials trials|计算窗口内最大值、最小值或绝对值最大的有符号原响应。并列选择最早时间，端点插值也参加极值|peak_mode=max，可选 min、absolute|peak、peak_time_s（一维数组），records，table|
|T03 Trial positive and negative AUC|PeriEventTrials trials|A⁺=∫max(y,0)dt，A⁻=∫min(y,0)dt。A⁺≥0，A⁻≤0，A⁺+A⁻=T01 有符号 AUC|无|positive_auc、negative_auc（一维数组），records，table|
|T03 Individual PETH positive and negative AUC|MeanSEM summary（level 必须为 individual）|同一正负面积定义，先有平均曲线再积分；结果代表这一条动物平均曲线|无|positive_auc、negative_auc（float），records，table|

T03 遇到端点异号的单个采样区间，先根据线性插值在零点分割。设左值 a、右值 b、时长 Δt、f=|a|/(|a|+|b|)，左侧三角面积 a·Δt·f/2 与右侧三角面积 b·Δt·(1−f)/2，按符号分别累积。直接对采样点 clip 后积分会在过零区间引入误差，本实现先分割积分区间。

例如 1 秒内 −1→1 的 AUC 为 0，正面积 +0.25，负面积 −0.25；0.25 s 至 1.75 s 内信号常量 2，AUC=3。曲线平均与单试次极值/正负分解通常不可交换。例如两行错峰、高度各为 4，单试次峰平均=4，平均曲线峰=2；相反方向的同幅试次可能平均为零，逐试次正负面积仍各自存在。跨动物要求仍沿用既有动物等权统计。

## 5. 数值验收

- 6 项专项自动测试：
  - 常量及非整点边界 AUC；max/min/absolute 和并列最早。
  - 正负跨零精确分割，多个交点及非网格边界，与高密度独立插值积分对照。
  - 有/无有效基线、缺失响应或插值点、重复时间事件身份及范围外缺失。
  - 错峰与异号曲线的逐试次/平均曲线区别，组曲线输入明确拒绝。
  - 空试次、全无效记录、records 和 Group[records] 独立往返。
  - 四项新节点在实际 DAG 运行、原项目保存恢复、非法新参数保留完整旧结果。
- 真实 GuPPy 单记录采用原有预处理链（裁剪启动 1 s、移动平均 100、抗混叠降采样 20 倍、OLS/ΔF/F/Z），共 20,854 点、50.862631 Hz；5 个 TTL 事件对齐保留 4×408 试次。以 0 – 2.9884415402311695 s 闭区间与 GuPPy 原代码 [0,3.0081023398379534)（同一组采样点）对照，四试次 AUC、最大峰、最小峰误差均 0。
- 真实非网格响应窗 0.07 – 2.87 s，独立插值/梯形 AUC 最大误差 0；正负面积和对 AUC 差最大 4.44e−16；在线基线扣除与先经已有 Baseline-correct trials 的结果差 0。真实试次的正负响应值、事件时间见 [测试输出](photometry-fp05-test-output.txt)。
- 新增只读试次表显示真实列名、单位、试次个数及动物/事件身份。完整记录不截断。示例及老项目恢复验证通过，未人工操作 WinForms 窗口。

## 6. 使用示例

打开 [Photometry-trials.sfproject](../examples/photometry/Photometry-trials.sfproject)，其中第一画板（7节点）并排显示逐试次指标与平均曲线指标；第二画板（4节点）用显式 subtract_mean 和非网格窗口演示保持缺失试次行。输入是保存的合成独立对象，无需外部文件。运行 `python -m examples.photometry.build_trial_response_demo` 可以重新生成。
