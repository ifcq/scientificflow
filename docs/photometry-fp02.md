# FP02 · 稳健参考通道拟合、双指数漂白及 ΔF

2026-12-19。对应 [扩展需求](photometry-extension-requirements.md) C01–C03、N01。新增四个普通节点，类别为 Photometry/Robust fitting，位于 [photometry_robust.py](../scientificflow/photometry_robust.py)。既有 OLS、单指数及 Delta F/F (%) 节点仍可按原流程使用。

## 1. C01 / C02 · Fit reference (Tukey IRLS) / Fit reference (Huber IRLS)

**功能。** 用同采样率、同采集时钟且单位相容的信号和参考通道拟合基线。IRLS 反复降低大残差点的影响，以减轻真实荧光瞬变对伪影参考拟合的干扰。稳健回归无法自动判定何种变化来自神经活动。

**输入输出**

|端口|类型|含义|
|---|---|---|
|signal, reference|Wave（Required）|实验通道、参考通道。两条 Wave 须完整有效且至少有三对样本|
|fitted|Wave|预测基线，保留 signal 时钟、动物、通道、单位|
|slope, intercept|float|原始单位中的 b、a|
|weights|Array(float64)|每个采样点最终稳健权重；拟合窗外为 0（未参与拟合）|
|converged|bool|成功收敛时为 True；秩亏、零尺度、未收敛采用节点错误状态并保留旧成功结果|

|参数|Tukey 默认|Huber 默认|说明|
|---|---:|---:|---|
|tuning|4.685|1.345|正数。Keevers 源码另建议 Tukey 1.4，实验可显式调整|
|tolerance|1e−8|1e−8|无量纲系数相对变化容差，正数|
|max_iterations|100|100|正整数，最大加权拟合迭代次数|
|full_recording|True|True|全段拟合。False 时使用指定闭区间|
|start_s / end_s|0 / 1|0 / 1|仅在 full_recording=False 时生效，秒、原采集时间坐标|

**计算。** 设参考 R，信号 X，拟合 F₀=a+bR。初值由 OLS 得到。每次计算 e=X−F₀，m=median(e)，s=1.4826 median(|e−m|)，u=|e|/(c s)。

- Tukey 权重 w=(1−u²)²（u<1），否则 0。
- Huber 权重 w=1（u≤1），否则 1/u。
- 求使 Σwᵢ(Xᵢ−a−bRᵢ)² 最小的系数，通过加权均值和中心化加权矩计算，避免构造重复的 2 列设计矩阵。每轮更新残差尺度。
- 参考与实验数据各自中心化和缩放，系数 β 在无量纲空间满足 ‖β新−β旧‖₂≤tol(1+‖β旧‖₂) 停止。返回原单位系数及最终权重。精确拟合在机器精度范围内返回单位权重。非完美拟合的 MAD 为零时明确失败。
- 指定窗口只选择拟合样本，模型应用于整段记录。权重用于诊断回归过程；不能直接视为运动伪影标签，也不等同于 QC 掩码。

**实际源码依据**

- [Keevers 等，2025](https://pubmed.ncbi.nlm.nih.gov/40166421/) ，[RegressionSim/IRLS_dFF.m](https://github.com/philjrdb/RegressionSim/blob/7a570895b0c5ae526e0ed0cf5bfb8950f242224d/IRLS_dFF.m#L25-L35)。源代码调用 MATLAB robustfit 的 bisquare 回归（建议 tuning=1.4）并计算 ΔF/F。MATLAB 实现可能含杠杆调整，本项目按明确 MAD 与收敛规范独立计算，未复现其全部默认行为。
- [GuPPy control_fit.py](https://github.com/LernerLab/GuPPy/blob/05e9c24e13d2d4dafaf5a8cbb80cbc7652189b47/src/guppy/analysis/control_fit.py#L107-L124)，实际 _fit_without_bleaching 使用 statsmodels.RLM(..., M=TukeyBiweight()).fit()。该 GuPPy 提交为 BSD-3-Clause。
- [statsmodels norms.py](https://github.com/statsmodels/statsmodels/blob/v0.14.4/statsmodels/robust/norms.py) 的 TukeyBiweight.weights（默认 c=4.685）、HuberT.weights（默认 t=1.345），及 [robust_linear_model.py](https://github.com/statsmodels/statsmodels/blob/v0.14.4/statsmodels/robust/robust_linear_model.py#L180-L188) 的 _estimate_scale。RLM 默认对残差用中心 0 的 MAD；本项目依 C01/C02 使用残差中位数中心的 MAD。权重公式一致，算法完整输出可能因尺度与停止准则不同而异。statsmodels 作为源码参考，无新增运行依赖。

## 2. C03 · Fit bleaching (double exponential)

**功能。** 用两个不同衰减时间常数描述快、慢光漂白过程，输出基线和残差。适合数据确有可辨识的双时间尺度衰减时使用。

**模型。**

F₀(t) = C + A_fast exp(−t/τ_fast) + A_slow exp(−t/τ_slow)

其中 t 是距 Wave 第一采样点的秒数，C、A_fast、A_slow 非负，0<τ_fast<τ_slow。时间与幅度缩放后，以 SciPy trust-region reflective 非线性最小二乘拟合，在优化中使用 τ_slow=τ_fast+正间隔保证排序。默认使用全部采样点。若希望仅拟合一段，先通过 Slice Wave 显式选择该段。

|端口 / 参数|类型|说明|
|---|---|---|
|wave|Wave|Required，完整、变化且包含正荧光，至少六点|
|tau_fast_guess_s|float|0 自动取记录跨度的 5%，正值为秒|
|tau_slow_guess_s|float|0 自动取跨度的 50%，必须大于快分量初值|
|max_evaluations|int|5000，正整数|
|baseline, residual|Wave|F₀ 与 X−F₀，保留原时间轴、单位及解释标签|
|offset, amplitude_fast, amplitude_slow|float|C、A_fast、A_slow，原荧光单位|
|tau_fast_s, tau_slow_s|float|两时间常数，秒|

退化判据：较小振幅≤较大振幅的 1e−4，两个时间常数间隔≤慢时间常数的 1e−3，或归一化拟合 Jacobian 最小奇异值≤最大奇异值的 1e−8，均拒绝发布双分量结果。这些是工程可辨识性阈值，尚未通过所有实验条件验证。

**参考实现。** [Neuron 方法学 primer](https://pmc.ncbi.nlm.nih.gov/articles/PMC10939905/) 讨论双指数模型；已读取 [pyPhotometry _fit_exponential / _double_exponential](https://github.com/pyPhotometry/code/blob/ba908a6447477b2cbabf3f2096c881d5035227d8/tools/data_import.py#L255-L285) 的 GPL-3.0 源码。该项目将信号降至约 1 Hz，并采用长时程先验范围对 curve_fit 施加边界。本实现通过 [SciPy least_squares](https://github.com/scipy/scipy/blob/v1.18.1/scipy/optimize/_lsq/least_squares.py) 独立求解、保留原采样点及用户可设初值，避免把该项目的固定时间范围用于所有实验。[RegressionSim double_exp_decay.m](https://github.com/philjrdb/RegressionSim/blob/7a570895b0c5ae526e0ed0cf5bfb8950f242224d/double_exp_decay.m) 为两衰减率等权模拟生成器，提供衰减研究上下文；实际拟合算法参考 pyPhotometry 与 SciPy。未移植 GPL 源码。

## 3. N01 · Delta F

两路配对 Wave signal、baseline 输入，单 Wave result 输出。

ΔFᵢ = Xᵢ − F₀ᵢ

保持荧光单位；允许负值与零基线。无额外可调参数。与 [RegressionSim IRLS_dFF.m](https://github.com/philjrdb/RegressionSim/blob/7a570895b0c5ae526e0ed0cf5bfb8950f242224d/IRLS_dFF.m) 的分子和 [NumPy subtract](https://github.com/numpy/numpy/tree/v2.5.3/numpy/_core) 对照。两路任一位置无效时该输出位置为无效 NaN，其余位置正常相减，继承掩码。同一时钟及单位验证沿用既有配对接口。需要手工屏蔽时可先接 FP01 的 Combine QC masks。FP02 时原 Delta F/F (%) 的完整值要求及分母校验保持原状，FP03 为接通动态基线补充其逐点缺失支持，见 [FP03](photometry-fp03.md)。

## 4. 开源项目的实际缺失值处理代码

本批依据用户要求暂缓为所有拟合、滤波、归一化算法统一添加 NaN 支持。下面的源码已实际读取，后续随具体算法取用。

|项目 / 版本|源码行为|对 ScientificFlow 的启发|
|---|---|---|
|GuPPy 05e9c24...|[artifact_removal.py](https://github.com/LernerLab/GuPPy/blob/05e9c24e13d2d4dafaf5a8cbb80cbc7652189b47/src/guppy/analysis/artifact_removal.py) 提供 concatenate 与 replace with NaN 两种坏段处理；[control_fit.py](https://github.com/LernerLab/GuPPy/blob/05e9c24e13d2d4dafaf5a8cbb80cbc7652189b47/src/guppy/analysis/control_fit.py#L315-L338) 初始化全 NaN 基线，按有效 chunk 索引拟合、预测及回填；支持冻结拟合窗口；[compute_psth.py](https://github.com/LernerLab/GuPPy/blob/05e9c24e13d2d4dafaf5a8cbb80cbc7652189b47/src/guppy/analysis/compute_psth.py) 调用 nanmean / nanstd|保留采集时间轴与掩码，在条件允许时按有效段计算。当前项目已有 PETH 逐点有效 n 与 NaN 感知统计，之后可扩展分段拟合；GuPPy 的某些 SEM 分母为试次数，不能直接代替逐点有效 n|
|statsmodels v0.14.4|[base/data.py](https://github.com/statsmodels/statsmodels/blob/v0.14.4/statsmodels/base/data.py#L266-L313) missing='raise' 拒绝、missing='drop' 统一筛除含 NaN 的 endog/exog 同一行并保存行号；[RLM](https://github.com/statsmodels/statsmodels/blob/v0.14.4/statsmodels/robust/robust_linear_model.py) 默认 missing='none'|回归可将目标和参考的有效性取交集，估计后在原网格重建预测|
|SciPy 1.18.1|本机 optimize/_minpack_py.py 中 curve_fit 的 nan_policy='omit' 分支按配对索引删除 NaN，'raise' 明确拒绝；omit 并非 Inf 清理|非线性拟合可采用有效样本对 (t,X)，需另验证有效样本覆盖时间、模型可辨识性及预测位置|
|NumPy 2.5.3|[ma/core.py masked_invalid](https://github.com/numpy/numpy/blob/v2.5.3/numpy/ma/core.py) 通过 ~isfinite 构建布尔掩码，保留形状；np.nanmean 等函数忽略 NaN|已在统一 Wave 中区分有效性和数值缺失，按具体数学操作决定屏蔽策略|
|pyPhotometry ba908a...|[tools/data_import.py](https://github.com/pyPhotometry/code/blob/ba908a6447477b2cbabf3f2096c881d5035227d8/tools/data_import.py#L255-L285) 先滤波/降采样，再调用 curve_fit，所读预处理源码无独立 NaN/有效段处理分支|完整数据路径可直接对照；有坏段时避免跨缺口滤波或无提示填充|

本 batch 的 Tukey/Huber/双指数拟合对含缺失 Wave 使用 require_complete 明确报错。ΔF 是逐点操作，天然可安全保留缺失。

## 5. 运行示例与数值验证

打开 [Photometry-robust.sfproject](../examples/photometry/Photometry-robust.sfproject)，含两个画板，共 21 个节点（导入对象及既有对照节点在内）。第一画板同时比较 OLS、Tukey、Huber，输出 ΔF、ΔF/F 和残差诊断；第二画板比较单/双指数基线及残差。原始波形为明确标注的合成独立 Wave，无需外部 CSV。可运行 `python -m examples.photometry.build_robust_demo` 重新生成。

固定 seed=42 合成数据 X=3+2R+轻微噪声及稀疏大峰，OLS slope=1.993606，Tukey=2.000422，Huber=2.000364；独立设计矩阵加权最小二乘对照系数误差≤1e−8。精确双指数 C=5，A=(2,1)，τ=(5,60) 秒恢复误差远低于 1%，单指数退化明确拒绝。

利用 GuPPy 418,091 点真实信号和参考数据执行四种参数设置。各 ΔF 与独立减法误差=0；稳健回归整体 RMSE 可高于 OLS（OLS 最小化平方误差），该数据无真实神经活动/运动成分标签。将两真实通道显式降采至约 1 Hz 后，双指数均报告不可辨识，符合可辨识性约束。数据、实际参数和回归输出见 [测试记录](photometry-fp02-test-output.txt)。
