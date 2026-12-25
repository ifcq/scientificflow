# ScientificFlow 光纤钙信号分析扩展开发需求 v0.1

2026-12-19 · 需求草案 · 未实施。适用 Windows 本地 ScientificFlow。遵循 [v0.2](../ScientificFlow_开发需求与Codex实施规范_v0.2.md) §11、13、14 和 [D30–D33](DECISIONS.md)。本文件不改变原 Session 20 的交付内容。每次只做用户指定的一轮。

更新：用户已授权优先开发 FP01–13，主线 Session 20 延后。FP01 预检后的缺失数据冲突已按批准的方案 A 解决，新增统一 Wave 掩码、缺失导入与 Q01–10。自动测试和真实样例数值验证通过，真实桌面人工验收待补。见 [FP01 实现文档](photometry-fp01.md)。

FP02 C01–03、N01 已实现并通过自动测试，三个拟合节点暂要求完整数据；ΔF 传播逐点缺失。已核查 GuPPy、RegressionSim、statsmodels、pyPhotometry、SciPy、NumPy 实际源码及缺失处理。见 [FP02 实现及参考](photometry-fp02.md)。

FP03 N02–07 已实现并通过自动测试，新增 5 个节点，N07 复用已有 Delta F/F (%) 并补充逐点缺失传播。其余未适配算法保持现状。见 [FP03 实现、源码与验证](photometry-fp03.md)。

FP04 D01–04、M01–10 已实现，三个方向可选检测节点和三个指标节点，以普通固定列数 Array/Events 表达事件。GuPPy 原始两阶段阈值函数和真实记录数值对照、合成正负峰测试通过。[FP04 实现及参考](photometry-fp04.md)。

FP05 T01–03 已实现，新增 4 个节点（T03 逐试次与个体曲线分别提供有类型节点），标准 tuple/Array records 保留动物、事件、试次和有效性。真实 GuPPy 原函数对应窗 AUC 及峰值误差 0，非网格及正负面积分割核查通过。见 [FP05 实现及参考](photometry-fp05.md)。

## 1. 范围和排期

制定本需求时，[注册清单](../scientificflow/Builtin/Photometry/nodes.json) 共 22 项，4 项文件与导入、1 项热图、17 项计算。TDMS 专项增加 2 项，FP01 增加 1 项导入与 10 项 QC，FP02 增加 4 项，FP03 增加 5 项，FP04 增加 6 项，FP05 增加 4 项，目前共 54 项。保留 [现有数值定义](photometry.md) 和旧项目结果。以下按可验收功能计数，参数变体可共享节点，不能把每一行直接当成独立算法或新增节点数。P0 解决信号可信度、常规量化与基础推断，P1 处理复杂实验，P2 需要专项验证或附加硬件。FP 为独立规划编号。

|Session|优先级与功能|前置|本轮交付与退出条件|
|---|---|---|---|
|FP01|P0 数据质量|19|Q01–10。含掉线和饱和的记录生成可复核标记，用户选择后才修复或剔除|
|FP02|P0 参考与漂白|01|C01–03、N01。与现有 OLS、单指数并排对照并报告残差|
|FP03|P0 归一化|01、02|N02–07。比较漂移、慢信号和短瞬变的保留量|
|FP04|P0 自发活动|01、03|D01–04、M01–10。连续记录到事件表、单峰指标及频率|
|FP05|P0 试次量化|01、03|T01–03。各试次到各动物，核对缺失及等权|
|FP06|P0 事件推断|05|S01–03。给出置信带、置换结果与连续区间|
|FP07|P1 时间簇及响应|06|S04–07。区分簇水平推断与描述性时刻|
|FP08|P1 多通道|01、03|R01–05。同步通道、滞后及保留自相关的零模型|
|FP09|P1 行为回归|05、08|R06–07。重叠事件的设计矩阵、核与留出误差|
|FP10|P1 重复测量|05、06|R08–09。先标量后曲线，分别与独立实现对照|
|FP11|P1 备选基线|02、03|C04–06、N08。统一基准比较各拟合方法|
|FP12|P2 探索性检测与降维|04、08|D05–06、R10。不同峰宽、重叠峰和多通道盲测|
|FP13|P2 光谱校正|01、02、校准数据|C07。原作者数据复算后才开放，缺数据时保留为研究项|

建议先验收 FP01–06。前置数字指 FP 编号，19 指已完成的主线 Session 19。分支可独立排期。每轮交付节点、参数说明、最小示例、自动测试、真实桌面验收记录和数值对照报告。任何研究项未通过时单列阻塞，不以模拟图代替。

## 2. 统一计算与接口约定

- X、Y、R、B 表示同采样时钟的 Wave（目标、第二信号、参考、基线），单位 U。检查动物、时间原点、长度、采样率及单位兼容性，拒绝静默截短或重采样。t 为秒，f 为 Hz。E 为 EventSeries，T 为 PeriEventTrials，G 为带 subject_ids 和 individual_data 的组 MeanSEM。统计用原始个体行，不能从汇总均值反推个体。
- 以下表格为逻辑端口。K 为与信号等长的布尔掩码（真为排除），L 为带起止、峰时、方向、基线与有效标志的事件列组，A 为带动物、条件和可选试次键的数值列组。优先复用 Array、Group 和独立命名输出，表格预览不作下游数据。首个使用轮先验证实际类型注册和编解码，若需新对象另记决策。数据只带解释所需字段，方法配置留在节点。空事件由零行列组表达，不强造空 Wave。
- 仅显式运行。所有可调项用 Configurable 单一 Constant，必需信号为 Required，方法枚举、整数范围、有限值、窗口顺序均在调用前校验。多输出整体提交，失败、停止保留旧结果。固定种子是显式参数。各算法需测试保存重开零调用、独立对象往返、输入只读、缺依赖查看、编辑不执行、停止无迟交及参数变更失效。
- 统计窗口沿用闭区间并插值积分端点。样本覆盖时间按有效样本数/f，屏蔽区间按左闭右开。时长阈值向上取整，居中滚窗取最近奇数点（并列向上），默认只用完整窗。除指定修复外，缺失不补零，运算按连续有效段进行。无效位置输出 K 和原因，不能构造合法对象时明确失败。禁止跨缺口连峰、求导、累积时长或插值。
- m 为中位数，d=median(abs(x−m))，s=1.4826d。标准化用总体标准差，组间推断用样本标准差。分母为零或低于指定下限拒绝或标为无效，禁止偷偷加常数。参数栏数字均为建议初值，不代表文献最优值；“指定”需由用户结合实验给出。每行末列为该项的最低自动验收，另须通过第 5 节。
- 依据列前半为文献编号，后半为源码索引及函数，见第 4 节。直＝光纤论文有直接方法依据，借＝通用或跨领域方法，设＝项目提出的具体规则，仅借鉴所列文献的研究场景。代码引用用于阅读和数值对照，不表示逐行复刻。

## 3. 功能规格

### FP01 · 质量控制与可逆处理

|ID / 功能|依据 / 代码|输入 → 输出与公式|参数|最低验收|
|---|---|---|---|---|
|Q01 饱和|设 F1 / NP greater_equal|X → K、比例。连续 x≥高轨或 x≤低轨达 n 点|指定 ADC 上下限，n=3|三点贴轨全标，两点不标；未知量程不猜测|
|Q02 掉线|设 F1 / NP diff|X → K、区间。非有限值或连续窗极差≤ε|窗 1 s，ε=0，平段可关闭|恒定 2 s 标可疑，单个缺失精确定位；平段不自动删除|
|Q03 运动候选|设 F2 / G artifact_removal|X,R → K、两路分数。对一阶差分取 abs(Δx−m)/s，双路超阈且相距≤δ|k=6，δ=0.1 s，扩边 0.2 s|双路同步阶跃标记，单路钙峰不标；零 MAD 报不可判定|
|Q04 区间屏蔽|设 F3 / G artifact_removal|X、K 列组、手工区间 → 合并 K、有效时长。逐点逻辑或|选择启用的来源，扩边 0 s|重叠区间仅计一次，撤销后原数据逐点相同|
|Q05 短缺口插值|设 F1 / NP interp|X,K → 新 X、修复 K、剩余 K。两端线性插值 x₀+(x₁−x₀)u|最大缺口 0.1 s，指定允许区间|[1,缺,3] 得 2；端点、超长和未授权区间保持无效|
|Q06 信噪比|设 F1 / NP std|X、信号与噪声窗 → 比值和 dB。a=abs(信号均值−噪声均值)/σ噪，20log₁₀a|指定两窗，最少 3 点|a=2 得 6.0206 dB；零噪声拒绝，零幅度 dB 标缺失|
|Q07 参考拟合 R²|借 F2 / NP sum|X,B → 1−Σ(x−b)²/Σ(x−均值)²、n|评价窗默认全段|完全拟合为 1，差拟合可负，常量拒绝；不据此自动选方法|
|Q08 残差诊断|设 F2 / NP mean|X,B → e=X−B、偏差、RMSE=√mean(e²)、相邻残差相关|窗全段，滞后 1 点|残差 ±2 交替，偏差 0、RMSE 2、相关 −1|
|Q09 漂白速率|设 F1 / SP curve_fit|B → 100(B起−B末)/(B起·分钟数)、可选各 1/τ|指定起止，起值>0，τ 用秒|2 分钟 100→80 得 10%/min；增长保留负值|
|Q10 试次排除|设 F4 / G compute_psth|T、逐试次 K → 保留 T、原行号、原因。无效占比>q 或中心无效|q=0.1，检查窗默认全部，显式应用|10 点中 1 点坏保留、2 点坏排除；全排除仍可查看原因表，中心无效在构造 T 前拦截|

### FP02 · 参考拟合、漂白与差值

|ID / 功能|依据 / 代码|输入 → 输出与公式|参数|最低验收|
|---|---|---|---|---|
|C01 Tukey IRLS|直 F2 / IR、SM TukeyBiweight|X,R → B=a+bR、a,b、权重、收敛标志。OLS 初值，u=e/(cs)，w=max(0,1−u²)²，迭代最小化 Σwe²|c=4.685，容差 1e−8，最多 100 轮，指定拟合窗可选|R 非常量，X=2R+3 加稀疏大峰和小噪声，斜率误差小于 OLS；无噪完美拟合直接返回；秩亏、未收敛拒绝|
|C02 Huber IRLS|借 F2、L1 / SM HuberT|X,R → 同 C01。w=min(1,c/abs(e/s))，零残差权重 1|c=1.345，其余同 C01|标准残差 2c 得 0.5；相同尺度迭代与参考实现一致|
|C03 双指数|直 F1 / IR double_exp_decay、SP curve_fit|X → B=C+A₁exp(−t/τ₁)+A₂exp(−t/τ₂)、参数、残差；最小二乘，t 从窗起算|A≥0，0<τ₁<τ₂，初值窗长的 0.05、0.5 倍，最大 5000 次求值|300 s、10 Hz、C=5、A=(2,1)、τ=(5,60) 无噪恢复两 τ 相对误差<1%；退化单指数提示不可辨识|
|N01 ΔF|直 F2 / IR、NP subtract|X,B → X−B，保留 U|可选 K，默认全段|12−10=2，负值不截断，不除基线|

C01、C02 共享求解器。迭代按系数变化的二范数≤容差×(1+旧系数范数)停止，尺度按有效残差重算。非完美拟合遇零尺度报错。与 MATLAB 对照时记录杠杆校正和尺度差异，不能声称默认参数等价。

### FP03 · 时变基线与归一化

|ID / 功能|依据 / 代码|输入 → 输出与公式|参数|最低验收|
|---|---|---|---|---|
|N02 Rolling Z|设 F3 / NP sliding_window_view、std|X → Z、均值、σ。每窗中心 (x−μ)/σ|窗 30 s，最少 3 点|[1,2,3] 中心为 0；常量窗无效|
|N03 Rolling MAD Z|设 F3 / NP median|X → Z、m、d。0.6745(x−m)/d|窗 30 s|[1,2,4,3,100] 中心 0.6745，零 MAD 无效|
|N04 百分位基线|设 F1 / NP percentile|X → B=窗内 Qp，排序后位置 (n−1)p/100 线性插值|窗 60 s，p=10，范围 0–100|0 到 10 等间隔整数的第 10 百分位为 1|
|N05 中位基线|设 F3 / NP median|X → B=m(窗)|窗 30 s|[1,1,99,1,1] 得 1，与 N04 p=50 相同|
|N06 逐试次 Z|借 F4 / G compute_psth、NP std|T → 标准化 T、每行 μ、σ、有效行号。zᵢ=(xᵢ−μᵢ)/σᵢ|基线 [−2,−0.1] s，最少 3 点，缺失行排除|每行基线均值 0、总体 SD 1；两行不同尺度独立；不覆盖原 T|
|N07 稳健 ΔF/F|设 F2 / IR、现有 delta_f_over_f|X、C01/C02/N04/N05 的 B → 100(X−B)/B，单位 %|最低基线≥0，要求 B 严格大于下限|110、100 得 10%；非正基线不输出伪值；复用现有节点，必要时仅加模板|

### FP04 · 自发钙瞬变与形态

检测输入 X、可选 K，输出按峰时排序的 L 和可用于对齐的 E。默认最小峰距 0.2 s，冲突留分数较大者，同分取早；平台取中点向下取整。对方向 h=±1 定义 y=h(X−B)，B 可用检测基线或外接曲线。边界为峰两侧最近 y≤指定边界值的交点，默认 0，线性插值。相邻峰共享未回落区时按谷底分割并标记，未闭合峰只计检测与峰时，不估完整形态。保留原始有符号峰值。

|ID / 功能|依据 / 代码|输入 → 输出与公式|参数|最低验收|
|---|---|---|---|---|
|D01 两阶段 MAD|直 F3 / GT|X → L、两级阈值。对 hX 每窗剔除 >m+ad 的点，余样重算 m′、d′，在原窗找 >m′+bd′ 的局部极大|窗 15 s，a=2，b=3，步长默认窗长，基线 h·m′|逐窗对照 GT 中间量；跨窗用全段邻点判峰、归属峰所在窗，不重复；d′=0 标无效|
|D02 突出度|借 F3 / SP find_peaks、peak_prominences|y → L、突出度 p=y峰−max(左谷,右谷)，搜索至更高峰或边界|最小 p 指定，搜索长度默认整段|[0,3,1,2,0] 得 3、1，阈值 2 仅留首峰|
|D03 SD 阈值|借 F4 / NP std、SP find_peaks|hX → L、阈值 μ+kσ，严格超过才计入|基线窗指定，k=3|μ=0、σ=1 时 3 不入，3.1 入|
|D04 负向检测|设 F3 / SP find_peaks|X → 对 −X 调用选定检测器，映回原符号，输出方向列|正、负、双向，默认正；峰距按方向独立|镜像信号峰时一致、幅度反号，双向保留相邻异号峰|
|M01 频率|直 F3 / GT|L、K → 60N/有效秒数，次/min|统计窗、方向|120 s 屏蔽 60 s，余 3 峰得 3；无峰得 0|
|M02 幅度|直 F3 / GT|X,L → X峰−B峰|基线来源同检测器|背景 2、峰 5 得 3，负峰保留符号|
|M03 突出度|借 F3 / SP peak_prominences|X,L → D02 的 p，每峰一值|左右搜索范围同 D02|对 D01 的峰重算与 SP 一致|
|M04 半峰全宽|借 F3 / SP peak_widths 作几何参考|y,L → 右半高时刻−左半高时刻，半高=y峰/2|交点线性插值，最近包峰交点|对称底宽 2 s 三角峰得 1 s；不以半突出度替换半幅|
|M05 上升时间|设 F3 / G transients、NP interp|y,L → 峰前 t高−t低|低、高比例 0.1、0.9|线性上升 1 s 得 0.8 s|
|M06 衰减时间|设 F3 / G transients、NP interp|y,L → 峰后 t低−t高|比例同 M05|线性下降 2 s 得 1.6 s|
|M07 衰减 τ|借 F1 / SP curve_fit|y,L → τ、残差。峰后拟合 A exp(−Δt/τ)+C|τ>0，拟合至右界，最少 6 点，C 默认固定 0|无噪 e^(−2t) 得 0.5 s，截断或上升段报不可拟合|
|M08 峰间隔|借 F3 / NP diff|L → 相邻峰时差|是否按方向分开，默认分开|1、3、6 s 得 2、3；跨屏蔽区无效|
|M09 单峰 AUC|借 F4 / SP trapezoid|X,L → ∫(X−B)dt，U·s|边界同 L，默认有符号|底宽 2、高 −3 三角形得 −3|
|M10 持续时间|设 F3 / NP interp|L → t止−t起|边界值同 L|起止 1.1、2.6 得 1.5 s；未闭合标缺失|

### FP05 · 逐试次响应

|ID / 功能|依据 / 代码|输入 → 输出与公式|参数|最低验收|
|---|---|---|---|---|
|T01 逐试次 AUC|直 F4 / G psth_peak_and_area、SP trapezoid|T → A，逐行 ΣΔt·(xⱼ+xⱼ₊₁)/2|窗 [0,3] s，默认已校正输入，可指定基线窗|非网格边界线性插值；常量 2 积 1.5 s 得 3；缺口行缺失|
|T02 逐试次峰|直 F4 / G psth_peak_and_area、NP argmax|T → A，逐行极值与相对事件时刻|窗同 T01，max/min/absolute|等高取早，absolute 保留符号；错峰两行的平均峰值与均值曲线峰值分开验证|
|T03 正负面积|设 F4 / SP trapezoid|T 或个体曲线 → A⁺=∫max(x,0)dt、A⁻=∫min(x,0)dt|同 T01，过零线性分割|1 s 内 −1→1 得 −0.25、+0.25；两者之和等于有符号面积|

### FP06–07 · 推断、时间簇与响应分类

输入 G 或按动物 ID 匹配的两组 G。单组对 0、成对差和独立组分别使用单样本 t、差值 t、Welch t。每组至少 2 只，固定分析窗内完整动物集，列出剔除 ID；配对缺 ID、重复 ID 或独立组 ID 相交拒绝。默认双侧 α=0.05，B=5000 次，seed=42。成对交换条件或对称零假设下翻转动物整条差值曲线，独立组仅在可交换时置换动物标签，保持组大小。精确枚举 p=极端数/总数，否则 p=(1+极端数)/(1+B)。零方差不可检验的点打断时间簇。逐点未校正结果显式标记。

|ID / 功能|依据 / 代码|输入 → 输出与公式|参数|最低验收|
|---|---|---|---|---|
|S01 Bootstrap CI|直 F5 / SP bootstrap、G psth_significance|G → 均值或差值、上下带。按动物整行有放回抽样，取 α/2、1−α/2 分位|B、seed、α，百分位法，配对共用索引|常量曲线区间退化为自身；同种子复现；标为逐点带|
|S02 置换检验|直 F5 / SP permutation_test|G → t、逐点 p、最大绝对 t 校正 p。每次取全窗 max abs(t*)|设计、尾侧、B、seed、α|小样本穷举与手算一致；校正 p≥逐点 p，匹配 ID 后换行不改变结果|
|S03 连续阈值|直 F5 / IR consec_idx、NP diff|p 或置信带 → 同号连续显著段，长度≥ceil(f·d)|d=0.2 s，α，来源指定|10 Hz 下孤点剔除，连续 2 点保留；不宣称自动控制多重比较|
|S04 时间簇置换|借 L2 / MN permutation_cluster_1samp_test|G → 同号超阈簇，质量 Σabs(t)，用置换最大簇质量求校正 p|成簇阈值指定为正 t，B、seed、α|无簇最大值 0；相邻异号不合并；同置换表与独立枚举一致|
|S05 响应潜伏期|设 F5 / IR first_after|显著段 → 首个合格起点减事件零点|搜索窗 [0,3] s，指定方向|首段始于 0.4 得 0.4 s，无响应缺失；左截断标记|
|S06 响应持续时间|设 F5 / IR consec_idx|显著段 → 各段点数/f、总持续时间|首段或全部，默认全部|10 Hz 的 3、5 点两段合计 0.8 s，不含间隙|
|S07 响应分类|设 F5 / G psth_significance|有符号效应、校正 p → 正、负、双向、未检出、不可判定|α、最小幅度 0、最短持续时间同 S03|正负均达标为双向；无有效检验为不可判定；组结果不得分配给单只动物|

S05–07 均报告所用判定级别。簇显著仅支持簇水平推断，边界为描述量。单动物仅允许另有可交换试次设计并单独验证后做试次层检验，首版默认只做组或条件差。

### FP08 · 多通道及时间序列

|ID / 功能|依据 / 代码|输入 → 输出与公式|参数|最低验收|
|---|---|---|---|---|
|R01 Pearson|借 L3 / SP pearsonr|X,Y → r=Σ(x−μx)(y−μy)/√(Σ(x−μx)²Σ(y−μy)²)、有效 n|窗默认全段，最少 3 对|Y=−2X+1 得 −1，常量拒绝；不按独立采样点报告显著性|
|R02 Spearman|借 L3 / SP spearmanr|X,Y → 平均秩后 R01、n|同 R01，并列取平均秩|正数严格递增平方映射得 1；并列秩与 SP 一致|
|R03 互相关|借 F1 / G cross_correlation、SP correlate|X,Y → r(k)=corr(Xᵢ,Yᵢ₊ₖ)、重叠数、最大绝对相关及滞后 k/f|最大滞后 5 s，重叠≥全段 50% 且≥3|非周期序列 Y 滞后 X 3 点，峰在 +3；每个滞后重算均值和方差|
|R04 自相关|借 L4 / SP correlate|X → R03(X,X) 的非负滞后部分|同 R03|非恒定序列零滞后为 1，交替序列一阶为 −1|
|R05 Shuffle 校正|借 L4 / NP roll、G cross_correlation|X,Y → 循环移位 Y 的零分布、r−零均值、最大绝对相关校正 p|B=2000，seed=42，最小循环距离>最大检验滞后|固定移位表可复算，排除近零移位；有缺口、强非平稳或可选移位不足时提示限制并拒绝不合适设计|

### FP09–10 · 行为回归与重复测量

|ID / 功能|依据 / 代码|输入 → 输出与公式|参数|最低验收|
|---|---|---|---|---|
|R06 行为 GLM|借 F1 / SM GLM|X、同步行为列 A → β、预测、残差、留出 R²。首版高斯恒等链接 E[X]=Dβ，最小化残差平方和|截距开，标准化关，末段留出 20%，行为列指定|独立设计 x=1+2a−3b 恢复 (1,2,−3)，共线拒绝；标准化仅拟合训练段|
|R07 事件核回归|借 F1 / NP lstsq、SP convolve|X、多类 E → 核 h、分量、预测。D 为各事件计数脉冲的延迟列，min Σ(x−b−Σₖeₖ∗hₖ)²+λΣ‖hₖ‖²|滞后 [−1,3] s，λ=0，截距不惩罚，分块验证|两类部分重叠、满秩无噪事件在 λ=0 时核相对误差<1e−5；训练测试间隔至少一核长|
|R08 线性混合模型|借 F6 / SM MixedLM|试次 A → 固定效应、标准误、动物方差、残差方差。yᵢⱼ=Dᵢⱼβ+bᵢ+εᵢⱼ，独立高斯随机截距|条件和协变量指定，REML 默认开，最多 500 轮|不均衡重复测量对照 MixedLM 同设计，固定效应差<1e−4；奇异或不收敛不得发布推断|
|R09 FLMM|直 F6 / FF fui|按动物分组 T、试次协变量 A → β(t)、SE(t)、同时置信带。yᵢⱼ(t)=Dᵢⱼβ(t)+bᵢ(t)+εᵢⱼ(t)，逐点混合拟合后样条平滑，按动物重抽整组试次重拟合|随机截距，样条基数 10，α=.05，B=2000，seed=42|同基函数与设计对照 fastFMM 固定效应曲线，相对 L2 误差≤5%；独立模拟核查同时覆盖率；逐点区间不得冒充同时带|

R08–09 先交付试次层模型，报告动物数、各动物试次数、设计矩阵和收敛诊断。模型权重与等权描述均值分开，另交付等权动物汇总作敏感性对照。R09 同时带采用 bootstrap 曲线最大标准化偏差的 1−α 分位乘逐点 SE；零 SE 点不可检验。若参考实现平滑或区间构造不同，先对齐未平滑系数，再单独验证平滑及覆盖率。R 只作离线对照，未决定引入运行依赖。

### FP11–12 · 备选基线、检测与降维

|ID / 功能|依据 / 代码|输入 → 输出与公式|参数|最低验收|
|---|---|---|---|---|
|C04 滑窗回归|设 F2 / NP lstsq|X,R → 局部 a(t)、b(t)、B=a+bR。各窗 OLS，窗中心系数线性插值|窗 60 s，步长 5 s，步长≤窗，边缘最近值|固定系数与全局 OLS 一致；分段斜率 1→2 内部恢复，常量参考窗无效|
|C05 多项式漂移|借 F1 / NP polynomial.polyfit|X → B=Σaⱼuʲ、系数、X−B，时间缩放至 [−1,1]|阶数 2，可选 0–5，拟合窗、K|精确二次信号恢复，样本不足或病态拒绝；不得外推窗外|
|C06 LOWESS|借 L5 / SM lowess|X → B、X−B。邻域局部线性最小二乘，距离权重 (1−abs(u)³)³，u 为归一化距离，范围外 0|邻域比例 0.2，稳健重加权 3 次|直线内外端均复原；固定离群点数据对照 SM|
|N08 AsLS|借 L6 / PB asls|X → B、X−B。min Σwᵢ(xᵢ−bᵢ)²+λ‖Δ²b‖²，x>b 时 w=p，否则 1−p|λ=1e5，0<p<1 默认 .01，50 轮，相对权重变化<1e−3|斜线加正高斯峰对照 PB 同一终止规则；不收敛提示，改变采样率须重评 λ|
|D05 小波峰检测|借 L7 / SP find_peaks_cwt|y → L、尺度。W(a,b)=Σyᵢψ((i−b)/a)/√a，Ricker 小波跨尺度追踪极大脊|宽 0.1–2 s 转正整数去重，最短脊 3 层，min_snr=2|孤立窄宽两峰均命中，峰时误差≤2 点；边缘影响区标注，不将尺度直接当 FWHM|
|D06 模板匹配|借 L8 / SP correlate、NP lstsq|y、模板 Wave → L、尺度 a、分数。各窗拟合 y=a模板+b，分数 a/残差标准差，峰时按模板锚点还原|锚点默认模板峰，最小分数 4，模板归一到单位峰幅，最小峰距同 D01|带小噪声已知平移恢复至 1 点，恒定模板拒绝；精确匹配单独标记不除零|
|R10 PCA|借 L9 / NP linalg.svd|同步多通道 → 得分 UΣ、载荷 V、解释率 σⱼ²/Σσ²。中心化矩阵 X=UΣVᵀ|主成分数 2，≤min(通道数,n−1)，可选按列标准化|成比例通道第一成分解释率≈1；全秩重建误差<1e−8；符号翻转或重根比较投影矩阵|

### FP13 · 光谱与血流动力学校正

|ID / 功能|依据 / 代码|输入 → 输出与公式|参数|最低验收|
|---|---|---|---|---|
|C07 血红蛋白吸收校正|直 F7 / HB HemoCalcGreen163、GreenSignalsCorrectedbyHb|校准参考光谱 I(t,λ)、基准 I₀、目标 X、消光系数及光程 → ΔHbO、ΔHbR、校正 X、残差。简化模型 d=−ln(I/I₀)，Δc=argmin‖AΔc−d‖²，X校=X·exp(a目标ᵀΔc)|指定基准窗、波长、激发和发射光程、浓度单位、消光系数对数底、条件数上限|无吸收变化时恒等；满秩合成数据浓度误差<1e−5；缺校准、非正强度、秩亏均拒绝；作者样例校正曲线相对 L2 误差≤1%|

A 每列为对应 Hb 物种在激发和发射路径的消光系数与有效光程乘积之和，十进制系数转换为自然对数须乘 ln(10)。上述为起始验算模型，须逐项核对原作者波长响应、背景扣除、参考稳定性及散射假设；差异未解决不得对外宣称复现。仅有常规 405/465 两路 Wave 时禁用此方法。

## 4. 文献与源码索引

### 4.1 光纤记录方法与应用

|编号|原文与用途|
|---|---|
|F1|[Simpson 等，Lights, fiber, action!](https://pmc.ncbi.nlm.nih.gov/articles/PMC10939905/) · 光漂白、运动、回归及处理限制。QC 阈值为项目建议。|
|F2|[Keevers 等，2025，伪影校正比较](https://pubmed.ncbi.nlm.nih.gov/40166421/) · OLS、IRLS、ΔF 与 ΔF/F。|
|F3|[Sherathiya 等，2021，GuPPy](https://pmc.ncbi.nlm.nih.gov/articles/PMC8688475/) · 双阈值 MAD、幅度与频率。|
|F4|[Bruno 等，pMAT](https://pmc.ncbi.nlm.nih.gov/articles/PMC7853640/) 与 [Pyfiber](https://pmc.ncbi.nlm.nih.gov/articles/PMC10545777/) · 事件对齐、窗口量化和标准化。N06 采用普通 Z，不能与稳健 Z 混称。|
|F5|[Jean-Richard-dit-Bressel 等，2020](https://www.frontiersin.org/journals/molecular-neuroscience/articles/10.3389/fnmol.2020.00014/full) · 置信区间、置换和连续阈值。|
|F6|[A statistical framework for analysis of trial-level temporal dynamics in fiber photometry experiments](https://elifesciences.org/articles/95802) · 试次层 FLMM 与联合推断。|
|F7|[Zhang 等，2022，光谱血红蛋白校正](https://pmc.ncbi.nlm.nih.gov/articles/PMC9308135/) · 仅限匹配的采集模型。|

### 4.2 通用方法依据

|编号|文献与迁移边界|
|---|---|
|L1|[Huber，1964](https://doi.org/10.1214/aoms/1177703732) · 稳健位置估计，回归形式见 SM。|
|L2|[Maris & Oostenveld，2007](https://pubmed.ncbi.nlm.nih.gov/17517438/) · EEG/MEG 非参数检验，取一维时间邻接。|
|L3|[Schober 等，2018](https://pubmed.ncbi.nlm.nih.gov/29481436/) · 相关系数及解释，相关不代表因果。|
|L4|[Theiler 等，1992](https://www.sciencedirect.com/science/article/pii/016727899290102S) · 替代时间序列思想，循环移位为本项目选择。|
|L5|[Cleveland，1979](https://sites.stat.washington.edu/courses/stat527/s13/readings/Cleveland_JASA_1979.pdf) · 稳健局部加权回归。|
|L6|[Eilers & Boelens，Baseline Correction with Asymmetric Least Squares Smoothing](https://prod-dcd-datasets-public-files-eu-west-1.s3.eu-west-1.amazonaws.com/dd7c1919-302c-4ba0-8f88-8aa61e86bb9d) · 非对称平滑，需检查慢钙信号损失。|
|L7|[Du 等，2006](https://pubmed.ncbi.nlm.nih.gov/16820428/) · 质谱小波检测，需重新验证峰宽尺度。|
|L8|[Clements & Bekkers，1997](https://pmc.ncbi.nlm.nih.gov/articles/PMC1180923/) · 突触事件模板检测，需采用实测钙信号模板。|
|L9|[Jolliffe & Cadima，2016](https://pmc.ncbi.nlm.nih.gov/articles/PMC4792409/) · PCA 综述，成分不自动对应细胞或脑区。|

### 4.3 参考实现

每条规格的代码缩写与函数或文件名组合定位实现。专用仓库用于理解参考流程，通用库用于计算或交叉验证。候选版本不改变 [当前依赖](../pyproject.toml)。公开可读不代表可复制，未明确授权的脚本仅作方法阅读；实施轮须核查具体提交的许可证、数据使用条款、署名及分发兼容性，在 DECISIONS 留证。不得直接移植 GPL 代码或将 MATLAB、R 静默加入运行环境。

|代号|项目与入口|用途或限制|
|---|---|---|
|GT|[GuPPy v1.3.0 · findTransientsFreqAndAmp.py](https://github.com/LernerLab/GuPPy/blob/7b79b947c3b63014aa4958b44295df3cf9c0fee0/GuPPy/findTransientsFreqAndAmp.py)|GPL-3.0。核对两次中位数与 MAD，另测分窗边界。|
|G|[GuPPy · analysis](https://github.com/LernerLab/GuPPy/tree/05e9c24e13d2d4dafaf5a8cbb80cbc7652189b47/src/guppy/analysis)|该提交 BSD-3-Clause，表中模块名加 .py。新版与稳定版分开对照。|
|IR|[RegressionSim · IRLS_dFF.m](https://github.com/philjrdb/RegressionSim/blob/7a570895b0c5ae526e0ed0cf5bfb8950f242224d/IRLS_dFF.m) 与[同目录脚本](https://github.com/philjrdb/RegressionSim/tree/7a570895b0c5ae526e0ed0cf5bfb8950f242224d)|作者调用 robustfit 的 bisquare 选项。另查 double_exp_decay.m、consec_idx.m、first_after.m。许可待核。|
|FF|[fastFMM · fui.R](https://github.com/gloewing/fastFMM/blob/9ee17ad1e068e4cad0c021d311f66669248decaa/R/fui.R)、[论文分析脚本](https://github.com/gloewing/photometry_FLMM)|fastFMM DESCRIPTION 标注 GPL ≥3。|
|HB|[HemoCorrection v1.0.0](https://github.com/CAMRIatUNC/HemoCorrection/tree/v1.0.0) 与 [Zenodo 归档](https://doi.org/10.5281/zenodo.6599234)|绿色通道见 C07 两个 .m 文件，蓝色另查 HemoCalcBlue400.m。许可待核。|
|NP|[NumPy 源码](https://github.com/numpy/numpy/tree/v2.5.3/numpy) · _core、lib、linalg、polynomial|项目锁定 2.5.3，滚窗位于 lib.stride_tricks，线性求解位于 linalg。|
|SP|[SciPy 信号与峰值](https://github.com/scipy/scipy/blob/v1.18.1/scipy/signal/_peak_finding.py)、[相关与卷积](https://github.com/scipy/scipy/blob/v1.18.1/scipy/signal/_signaltools.py)、[拟合](https://github.com/scipy/scipy/blob/v1.18.1/scipy/optimize/_minpack_py.py)、[积分](https://github.com/scipy/scipy/blob/v1.18.1/scipy/integrate/_quadrature.py)、[相关统计](https://github.com/scipy/scipy/blob/v1.18.1/scipy/stats/_stats_py.py)、[重抽样](https://github.com/scipy/scipy/blob/v1.18.1/scipy/stats/_resampling.py)|项目锁定 1.18.1。内部文件供阅读，生产仅用公开 API。|
|SM|statsmodels [稳健权重](https://github.com/statsmodels/statsmodels/blob/v0.14.4/statsmodels/robust/norms.py)、[LOWESS](https://github.com/statsmodels/statsmodels/blob/v0.14.4/statsmodels/nonparametric/smoothers_lowess.py)、[GLM](https://github.com/statsmodels/statsmodels/blob/v0.14.4/statsmodels/genmod/generalized_linear_model.py)、[MixedLM](https://github.com/statsmodels/statsmodels/blob/v0.14.4/statsmodels/regression/mixed_linear_model.py)|v0.14.4 仅作对照，未评估本机兼容性。|
|MN|[MNE-Python · cluster_level.py](https://github.com/mne-tools/mne-python/blob/v1.9.0/mne/stats/cluster_level.py)|单样本与配对差簇检验参考。|
|PB|[pybaselines · whittaker.py](https://github.com/derb12/pybaselines/blob/v1.2.0/pybaselines/whittaker.py)|对照 asls，不能用 airPLS 替代。|

## 5. 每轮验收与交接

1. **冻结基准。** 新增 tests/scientific/test_photometry_fpNN_*.py。固定随机种子 42，保存采样率、时间轴、单位、预期数组或独立生成公式。线性、积分和逐点输出默认 float64，绝对误差≤1e−8 或相对误差≤1e−6；优化、时间定位和模拟按各行另定。整数、方向、行号、掩码精确匹配。不得用被测函数生成预期值。
2. **验证信号保真。** FP01–04、11–12 使用 50 Hz、600 s 波形，含双指数背景、慢正弦、参考运动、双向已知峰、截断和坏段。分量分别开关。记录漂移 RMSE、慢分量幅度比、峰保持率及误报。干净孤立峰以 ±2 点一对一匹配，检测器在预先固定参数的适配形态集（阈值法使用固定非零背景噪声，峰高≥背景标准差的 10 倍，其余使用无噪样例）上精确率及召回率均≥0.95；另报噪声分层结果，不能据此声称真实数据准确率。拟合时另测纯背景，漂移基线相对误差≤1% 仅要求模型与真值一致的无噪样例。
3. **验证统计单位。** 用 3 只动物分别 3、8、15 个试次，动物均值 2、4、6，描述性组均值必须为 4。重复单只动物全部试次不改变该均值或动物级重抽样结果。FP06–07、10 离线跑至少 1000 组独立零效应模拟，记录随机种子、样本数和置信区间。名义 5% 的全窗校正检验经验误报≤7%，名义 95% 的同时带覆盖率≥93%；小样本离散性另报。禁止用逐点带验证全窗覆盖。
4. **独立数据对照。** 每轮至少一个来源许可明确、输入匹配的真实样例，记录下载地址、校验和、版本、参数及差异。可优先复用 [Session 19 记录](session19-test-output.txt) 中的 GuPPy 数据。无合适实测数据时仅标模拟通过。算法不适用时给出具体原因，不能用错配通道或合成动物冒充真实验证。
5. **执行和存档。** 运行下列专项及主线回归。新增渲染或桌面交互时还需按 [HANDOFF](../HANDOFF.md) 做前端、桌面和保存恢复测试。记录 Python、依赖、操作系统、耗时、峰值内存、取消行为和实际输出到 docs/photometry-fpNN-test-output.txt，并同步四份接续文件。未实测不得标完成。

~~~powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests/scientific -p "test_photometry*.py" -v
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -B -m unittest discover -s tests/scientific -v
~~~

本轮仅编制需求。论文与源码索引用于下一轮核查，不构成算法已复现、依赖已安装或可分发的声明。
