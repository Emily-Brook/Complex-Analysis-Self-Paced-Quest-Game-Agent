# real-to-complex-transfer（实分析 → 复分析的概念迁移）

一个面向 **WorkBuddy / 类 Claude 技能机制** 的教学技能包。它把实分析里学过的结论逐条搬到复数域，判定属于 **保留 / 变形 / 失效 / 增强** 中的哪一类，并用「猜想 → 反例 → 修正 → 证明 → 迁移」组织练习。

- 技能名：`real-to-complex-transfer`
- 协议：遵守 `common_protocol.md`，版本 **0.1.0-draft**
- 语言：中文，默认每轮一个核心问题
- 对象：学过数学分析（华东师大《数学分析》第五版量级）、未系统学复分析的学习者
- 首版范围：复导数、Cauchy–Riemann 方程、全纯性；复数基础按需补充

## 目录结构

```
real-to-complex-transfer/
├── SKILL.md                          # 技能主文件：迁移标签、节点映射表、判定规则、硬约束
├── README.md                         # 本文件：安装、使用、检查范围与人工验收
└── check_real_to_complex_transfer.py # 自检脚本（纯标准库，无第三方依赖）
```

只有三个文件，示例交接记录以内置常量形式放在检查脚本里，`--demo` 即可运行，不额外依赖 JSON 文件。

## 安装

**用户级（推荐，所有项目可用）**

```bash
# macOS / Linux
cp -r real-to-complex-transfer ~/.workbuddy/skills/

# Windows PowerShell
Copy-Item -Recurse real-to-complex-transfer "$env:USERPROFILE\.workbuddy\skills\"
```

**项目级（仅当前项目生效）**

```bash
cp -r real-to-complex-transfer <项目目录>/.workbuddy/skills/
```

安装后应为 `<skills根>/real-to-complex-transfer/SKILL.md`。`SKILL.md` 的 `name` 必须与目录名一致，否则部分宿主拒绝加载（检查脚本 P3 会验证）。重启会话或刷新技能列表后生效。

## 使用

技能由 `description` 中的触发词自动激活，也可以直接召唤：

| 你想做的事 | 可以这样说 |
|---|---|
| 开始迁移 | "实分析里的结论到复数还成立吗？带我逐条过一遍" |
| 判定迁移类型 | "偏导存在 ⇒ 可微，这个结论搬过去是保留、变形还是失效？" |
| 要反例 | "给我一个满足前提却违反结论的复数反例" |
| 做迁移题 | "出一道迁移题考我，别给答案" |
| 检验论证 | "我这样判定对不对：z² 沿实轴虚轴差商相同所以处处可导" |
| 要解释 | "直接讲清楚 C–R 和复线性的关系" |
| 看进度/暂停 | "我学到哪了" / "先停一下" |

典型一轮：

```
你：z² 沿实轴和虚轴算出的差商极限都是 2z₀，所以它处处复可微。

技能：【锚点】实分析：一元实导数只需 h 沿实轴趋 0；复数版要求 h 取遍 ℂ\{0}
      【判定】命题 true；论证 incomplete（只覆盖两条路径）
      【标签】modified（增量从实数变为复数）
      【下一步】能直接化简任意复增量 h 的差商 (f(z₀+h)−f(z₀))/h 吗？
```

技能**不会**因为结论对就判"证完了"，也不会因为一道题标了 `is_transfer=true` 就认定你已独立掌握。

## 迁移标签速查

| 标签 | 含义 | 例子 |
|---|---|---|
| `preserved` | 条件与结论基本保留 | ε–δ 极限定义、连续性四则运算 |
| `modified` | 条件或形式改变后成立 | 一元实导数 → 复导数，增量变成复数 |
| `fails` | 原表述失效 | 偏导存在 ⇒ 可微；单点 C–R ⇒ 复可微 |
| `strengthened` | 得到更强结论 | 开集全纯 ⇒ 解析 ⇒ 无穷次可微 |

一个节点可有多个标签；标签是**教学组织标签**，不替代数学判定。

## 检查脚本

```bash
cd real-to-complex-transfer

python check_real_to_complex_transfer.py                 # 只检查技能包结构
python check_real_to_complex_transfer.py --demo          # 结构 + 内置示例记录自检
python check_real_to_complex_transfer.py --turn t.json   # 检查一条实际交接记录
python check_real_to_complex_transfer.py --verbose       # 连通过项一起打印
```

退出码：`0` 全部通过，`1` 有 ERROR，`2` 只有 WARN。

### 自动检查范围

**技能包层（P 系列）**

| 编号 | 检查内容 |
|---|---|
| P1–P2 | `SKILL.md` 存在；frontmatter 含 `name`、`description` |
| P3 | `name` 与目录名一致 |
| P4 | `description` 含"实分析""复分析""迁移"等触发词 |
| P5 | 声明 `common_protocol.md` 与版本 `0.1.0-draft` |
| P6 | 必备章节齐全：协议声明 / 四类迁移标签 / 节点映射表 / 迁移任务设计 / 数学判定 / 掌握状态 / 对话规则 / 消息封套 / 硬约束 / 自检清单 |
| P7 | 协议核心枚举被完整、无错字引用 |
| P8 | `README.md` 存在且含安装、使用、检查说明 |
| P9 | `SKILL.md` 引用了检查脚本 |
| P10 | 文档中无"已逐页核对""某书第 N 页写道"等可疑表述 |

**交接记录层（T 系列）**

| 编号 | 检查内容 |
|---|---|
| T1–T3 | 封套 9 字段齐全、协议版本匹配、`state_revision` 为非负整数 |
| T4–T5 | `payload` 字段齐全；`user_intent`/`mode`/`phase` 枚举合法 |
| T6 | `hint_level` ∈ 0–4；`stalled_turns≥2` 而提示未升级时告警 |
| T7 | `mode=paused` 时 `verification=null`；控制指令可为 null |
| T8–T10 | 判定对象字段齐全、枚举合法、`false+valid` 非法组合、`gaps` 为数组 |
| T11 | 旧 `verdict` 是否与协议 6.2 派生顺序一致 |
| T12 | `independent` 需 `hint_level=0`；迁移题需 `is_transfer=true` 且未看过答案 |
| T13 | `transfer_types` 取值合法；`false` 命题缺反例时告警 |
| T14 | 有判定却缺 `node_id` 时告警；用户可见文本泄露内部字段时告警 |

### 不能自动检查（需人工验收）

脚本只保证结构不违规，**不能**代替教学审阅：

- 数学命题真假、证明有效性（例如误判"C–R 成立 ⇒ 可微"为真）
- 迁移标签是否贴切、`reason_summary` 是否真的支撑标签
- 提问质量（是否只问一个核心问题、是否机械重复同题）
- 教材信息真实性：页码、题号、原文只能人工比对
- 教育效果：小样本试用不能包装成效果证实

人工验收建议照协议第 10 节的十种情境走一遍：z² 完整论证、共轭函数误判、只验两轴、要求直接解释、暂停、单点 C–R、质疑 agent、未确定/歧义、重复更新、更换会话。结构检查与 JSON 解析只能验证部分约束。

## 协议兼容与版本

- 技能第 0 节显式声明协议版本；新增字段只放在明确声明的扩展中，不修改公共枚举。
- 无法取得 `common_protocol.md` 时：说明缺失、暂停结构化状态更新，退化为普通教学回复，且不声称兼容。
- 旧 `verdict` 按协议 6.2 派生，属有损兼容：`incomplete` 无法区分"证明缺失"与"推理错误"，界面必须保留 `reason_summary`。
- 版本策略：字段删除或语义变更 → 主版本；向后兼容新增 → 次版本；不改语义的纠错 → 修订号。

## 边界与未实现

- 未提供 JSON Schema、数据库、运行时调度程序；字段契约靠本脚本在开发期校验。
- 不持久化完整对话；进度靠可复制的进度卡恢复，**不承诺自动长期记忆**。
- 不宣称多 agent 部署：单模型模拟 dialogue / verifier / learner_state 职责，但不假称存在独立验证服务。
- 首版不覆盖 Cauchy 理论、幂级数、奇点、留数；多复变与一般实空间复化不在范围内。
- 教材信息为书目级，候选主教材身份待核对，不得写成已逐页核验。

## 参考（书目级，未逐页核验）

- 华东师范大学数学科学学院编《数学分析》第五版：上册 ISBN 9787040506945，下册 ISBN 9787040513233
- 庞学诚、梁金荣《复变函数》第二版，科学出版社，2019，ISBN 9787030609199（候选主教材，待确认）
- Karl M. Kapp, *The Gamification of Learning and Instruction*（游戏化设计参考）

引用时不得编造页码、题号或原文。
