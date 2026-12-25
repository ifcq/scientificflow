# FP01 · 数据契约兼容性预检（2026-12-19）

历史状态：FP01 预检时按用户指令在发现不兼容后暂停。用户随后批准方案 A，当前已实现并验证兼容性，详见 [FP01 节点与 Wave 接口文档](photometry-fp01.md) 与 [测试记录](photometry-fp01-test-output.txt)。以下保留预检证据。

## 证据

1. [Wave.validate](../scientificflow/wave.py) 要求非空、等长、均匀时间栅格及全部有限的数值样本。[CSV 导入](../scientificflow/photometry.py) 的 _numeric 直接拒绝非有限数值，TDMS 导入通过 Wave.uniform 执行同一约束。现有 [Wave 回归](../tests/scientific/test_wave.py) 明确要求拒绝 NaN。Q02 要检测非有限样本，Q05 要在修复后保留未解决的缺失，均与当前 Wave 约定冲突。
2. 已直接读取参考项目 GuPPy 的提交 05e9c24e13d2d4dafaf5a8cbb80cbc7652189b47，核实 [LICENSE](https://github.com/LernerLab/GuPPy/blob/05e9c24e13d2d4dafaf5a8cbb80cbc7652189b47/LICENSE) 为 BSD-3-Clause。[artifact_removal.py](https://github.com/LernerLab/GuPPy/blob/05e9c24e13d2d4dafaf5a8cbb80cbc7652189b47/src/guppy/analysis/artifact_removal.py#L330-L362) 的 addingNaNValues 在原时间轴中将坏段设为 NaN，retained_chunk_indices 则提供逐段保留索引。[compute_psth.py](https://github.com/LernerLab/GuPPy/blob/05e9c24e13d2d4dafaf5a8cbb80cbc7652189b47/src/guppy/analysis/compute_psth.py#L130-L144) 使用 NaN 矩阵及 nanmean/nanstd。此处只核查实际源码，未移植或运行 GuPPy。
3. [现有低通、参考拟合、Z-score](../scientificflow/photometry_processing.py) 与 [事件对齐](../scientificflow/photometry_events.py) 无掩码输入。单独输出布尔 Array 可以存储坏段，却无法保证旧节点识别并忽略这些采样。直接放宽 Wave 有限值校验也会使现有滤波、拟合、均值运算产生不符合预期的结果。[PeriEventTrials](../scientificflow/peth.py) 允许非中心位置 NaN 及空试次矩阵，拒绝中心样本缺失，故 Q10 的中心排除需要在试次构造之前实施。

## 本机复现

环境为 Windows、项目 .venv、Python 3.14.7、NumPy 2.5.3。用临时 CSV 及项目实际类/函数执行下列探测，无项目文件或生产代码变更。

|操作|实际输出|
|---|---|
|Wave.uniform([1, NaN, 3], 1)|ValueError: Wave requires equal-length nonempty finite 1-D signal/time arrays|
|Wave.uniform([1, Inf, 3], 1)|同上|
|csv_to_wave，CSV 第二条数据为 NaN|ValueError: CSV row 3, column 'data': expected a finite number|
|PeriEventTrials，中心 NaN|ValueError: Each aligned trial needs a finite event-center sample and no infinities|
|PeriEventTrials，0×3 矩阵|构造成功|
|TypeRegistry.register_numpy，布尔掩码及含 NaN 的数组分别 dumps_object → loads_object|均以 numpy.ndarray 恢复原值，恢复结果只读|

当前节点清单共有 24 个 Photometry 节点（原 22 个及 TDMS 专项新增 2 个）。上述为接口探测，未执行 FP01 节点科研验收或完整回归。没有发现 DAG 表达能力或 Python 编译器层面的阻塞证据。

## 待用户决策的最小方案

- **方案 A（建议）**：先扩展统一 Wave 的缺失/有效性语义。保留原采集时钟和坏段信息，增加明确的有效性掩码，并设计非有限原始值的安全表示。继续兼容旧 Wave 数据和独立对象格式。旧算法遇到含无效样本的 Wave 时应明确拒绝，逐个升级为有效段或掩码感知处理后才接受。同步覆盖指纹、保存/恢复、预览、导入和事件对齐的验收。
- **方案 B**：保持现有有限 Wave 契约，新增专门的原始记录/QC 数据表示（原始数值数组、时钟及有效性），仅在显式修复或选择完整有效区段后转换为 Wave。须核对后续需要保留完整时间轴的分析与跨段策略。该表示需遵循 v0.2 不重复定义专业 Wave 的约定。

两种方案都可利用现有 NumPy、普通节点和串行 DAG。确认后先完成缺失数据接口的设计与兼容回归，再继续 FP01；需要用户明确选择处理策略。其他仅使用有限值的 QC 算法本身可实现。
