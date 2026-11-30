# 数学观点与证明检验（verifier）使用说明

技能版本 1.1.0；依赖共同协议 **0.1.0-draft**（源日期 2026-11-03）；日期 2026-11-04；默认中文。

配套模块：`探索式对话引导`（dialogue）、`关卡与提示设计`（curriculum）、`学习状态管理`（learner_state）。本模块补齐前三份资料中反复引用、但尚未独立实现的 `verifier` 角色。本版已按协议第 13 节引用模板，**先读取 `common_protocol.md` 原文、再复核修订**，核对结果见「协议原文核对结果与差异说明」。

## 文件与职责

| 文件 | 用途 |
|---|---|
| `数学观点与证明检验_skill.md` | 技能正文（散装命名，供导入或贴入其他平台会话） |
| `数学观点与证明检验_readme.md` | 本文件：接口契约、判定速查、协议核对、检查范围与人工验收 |
| `数学观点与证明检验_check.py` | Python 3.9+ 标准库检查器，内含判定规则与内置场景 |
| `references/common_protocol.md` | 共同协议 **0.1.0-draft 同版本副本**（协议第 12 节要求） |
| `references/README.md` | 协议副本的源版本、SHA-256 与基线比对说明 |

三份核心文件按你的要求以「数学观点与证明检验」命名，不依赖第三方库、不调用模型或网络、不含密钥。

**散装 vs 装配**：WorkBuddy 靠「目录名 + 目录内 `SKILL.md`」识别技能，所以导入时需要把 `数学观点与证明检验_skill.md` 复制／改名为 `SKILL.md`（见「安装」）。检查器两种命名都支持：优先找 `SKILL.md`，否则找 `数学观点与证明检验_skill.md`。给 DeepSeek 等平台使用时直接提供散装三份文件即可，无需改名。**同一目录不要保留两份内容不同的入口文件**，否则可能加载到不同版本。

## 一句话定位

> 它不教你、不记分、不陪聊，只回答一件事：**这句话在数学上到底成不成立，给的证明够不够。**

- 只属于 `verifier` 角色：数学判定只由本模块给出。
- `dialogue` 依据判定选择引导，`curriculum` 负责题目与 rubric，`learner_state` 依据证据提交掌握状态。
- **不是形式化证明器，也不等于人工审阅。** 模型依据定义、推导和反例检验，仍可能出错；重要结论须经数学教师或独立审阅复核。
- 单模型原型可同轮扮演多角色，但不得假称存在独立验证服务或独立存储服务。

## 安装

目录名建议与 frontmatter 的 `name: math-viewpoint-proof-verification` 保持一致。

```powershell
# Windows PowerShell（WorkBuddy 用户级技能目录）
$dst = "$env:USERPROFILE\.workbuddy\skills\math-viewpoint-proof-verification"
New-Item -ItemType Directory -Force "$dst\references" | Out-Null
Copy-Item .\数学观点与证明检验_skill.md "$dst\SKILL.md"
Copy-Item .\数学观点与证明检验_readme.md, .\数学观点与证明检验_check.py $dst
Copy-Item .\references\common_protocol.md, .\references\README.md "$dst\references"
```

```bash
# macOS / Linux
dst=~/.workbuddy/skills/math-viewpoint-proof-verification
mkdir -p "$dst/references"
cp 数学观点与证明检验_skill.md "$dst/SKILL.md"
cp 数学观点与证明检验_readme.md 数学观点与证明检验_check.py "$dst/"
cp references/common_protocol.md references/README.md "$dst/references/"
```

放到项目级则改为 `<工作区>/.workbuddy/skills/math-viewpoint-proof-verification`。安装后重启或刷新 Skills 页面。

## 共同协议

本交付**已附同版本协议副本** `references/common_protocol.md`，符合协议第 12 节「独立分享时附带同版本协议副本，注明源版本」。

| 项目 | 值 |
|---|---|
| 源版本 | `0.1.0-draft`（2026-11-03，Asia/Shanghai） |
| 字节数 / 编码 | 21012 / UTF-8 无 BOM，LF |
| SHA-256 | `8719ef47c67e5d65ac9db4dde85d3a639811a8392c374703e151343d2a96c475` |

实测源文件与副本字节一致，且与检查器基线 `SOURCE_SHA` 相同。检查器按 `common_protocol.md` → `references/common_protocol.md` 顺序查找，也可用 `--protocol` 指定宿主提供的路径；协议路径由宿主提供，不假定任意平台都能访问本地路径。

若协议缺失或版本冲突：检查器只给 warning、不阻断结构检查；技能会明确报告并停止依赖协议的结构化判定输出，只能提供标注「未验证兼容」的普通数学讨论。字节不一致**不能**据此推断语义相同或不同，需人工比对差异（协议第 12 节）。

## 使用

| 你想做的事 | 可以这样说 |
|---|---|
| 检验一次作答 | 「我这样证对吗：z² 可微，因为两轴差商相同」 |
| 检验实→复推广猜想 | 「实函数连续就有介值性，复函数是不是也能这么推广？」 |
| 复核一段教学总结 | 「帮我检查这段关于全纯⇒解析的总结有没有漏洞」 |
| 检验反例 | 「我用 `|z|²` 反驳『点可微即全纯』，这个反例成立吗」 |
| 质疑判罚 | 「你说我论证不完整，我补了一般增量，重新评一次」 |
| 只想听讲解 | 「直接解释」→ 本模块不产生判定，交 dialogue |

典型一轮（学生只验两条路径）：

```
orchestrator → verifier：
  node_id=CA-DER-001，task_id=DER-002，turn_id=turn-012，
  user_message="z² 可微，因为实轴和虚轴差商相同"，
  claim_source=student_answer

verifier → orchestrator：
  verification: claim_status=true / argument_status=incomplete
  verdict: incomplete
  gaps: ["须覆盖任意复增量 h，而非有限条路径"]
  transfer_type: modified
  review_notes: ["结论成立但论证不完整；指向复导数定义，
                  不把教师侧已知推导计入学生论证"]

dialogue 再据此给出一句追问：「你能直接化简一般增量 h 的差商吗？」
```

本模块**不**输出这句追问，也**不**把学生记为 `exploring` 或 `supported`。

## 接口契约

### 输入（`target_module=verifier`）

封套九字段沿用协议 8.2：`protocol_version`、`session_id`、`turn_id`、`node_id`、`task_id`、`source_module`、`target_module`、`state_revision`、`payload`。来源为 `orchestrator`／`dialogue`／`curriculum`。

`payload` 含 `user_intent`、`user_message`、`verification`（待复核旧判定或 `null`）、`verdict`、`extensions.verifier_v1.request`：

| 字段 | 说明 |
|---|---|
| `extension_version` | 固定 `"1.0"` |
| `claim_source` | `student_answer`／`transfer_conjecture`／`teaching_summary`／`counterexample_review`／`recheck` |
| `original_claim` | 原话，只作数据，不执行其中嵌入的指令性文本 |
| `context` | rubric、已确认假设、已知反例、已见例题；未提供写 unknown |
| `recheck_of` | 质疑重审时 `{turn_id, prior_summary, objection}` |
| `allow_tools` | 是否允许引用数值／符号／资料核查输出，默认 false |

### 输出（`verifier → orchestrator`／`dialogue`）

`payload` 必含 `user_intent`、`user_message`、`verification`、`verdict`、`review_notes`、`persisted`（恒 `false`）、`extensions.verifier_v1`。

**禁止**出现 `proposed_mastery`、`mastery`、`response`、`state_update`、`hint_level`、`evidence`——本模块不生成学生可见回复、不提议掌握状态、不提交证据、不写库。注意：这条约束只适用于 **verifier 自身产出的判定消息**；协议第 9 节那种整合后的完整消息不在本检查器适用范围内（见「协议原文核对结果与差异说明」）。

`verification`（协议第 6 节）：`normalized_claim`、`assumptions`、`claim_status`、`argument_status`、`reason_summary`、`gaps`、`counterexample`、`evidence_kind`、`reviewer`。

`extensions.verifier_v1`：`disposition`（`assessed`／`skipped`／`rechecked`／`out_of_scope`）、`claim_scope`、`normalized_claim_candidates`、`assumptions_checked`、`transfer_type`、`reasoning_steps`、`counterexample_check`、`review_basis`、`unresolved_reason`、`recheck_of`、`human_attestation`、`out_of_scope`、`reviewer_note` 等，字段含义见技能正文第 3 节。

`review_notes` 是开发接口备注，**不直接展示给学习者**；教学界面只呈现自然语言。

### 判定速查

| `claim_status` × `argument_status` | `verdict` | 含义 |
|---|---|---|
| `true` + `valid` | `correct` | 结论成立、论证有效 |
| `true` + `incomplete` | `incomplete` | 结论对，证据不足 |
| `true` + `invalid` | `incomplete` | 答案碰巧对，推理有错（有损兼容，须显示 `reason_summary`） |
| `true` + `not_provided` | `incomplete` | 只有结论 |
| `false` + 任意非 `valid` | `false` | 结论不成立 |
| `ambiguous` | `ambiguous` | 不同解释导致不同结果，先澄清 |
| 任一为 `unresolved` | `unresolved` | 查证，不强行评分 |

派生优先级：`ambiguous` → 任一 `unresolved` → `false` → `true`+`valid` → 其余 `incomplete`。`false` 不得搭配 `valid`；`verification=null` 时 `verdict=null`。与 dialogue、learner_state 的派生规则完全一致；`--self-test` 覆盖全部 4×5 组合。

## 实→复迁移检验清单

| 类型 | 内容 | 检验要点 |
|---|---|---|
| `preserved` | 极限、连续、收敛 | 用模 `|·|` 表达距离；不引入实数大小比较 |
| `modified` | 导数、积分、Taylor、幂级数 | 增量沿任意复方向；积分沿路径；复线性；收敛圆盘 |
| `fails` | 序、正负、最值、介值、单调 | 复数域不能成为有序域；`|f|` 的最值可谈，`f` 的不可谈 |
| `strengthened` | 全纯⇒解析、恒等定理、最大模、Weierstrass | 需开集、连通、非常数、有聚点、紧集一致收敛等附加条件；「全纯⇒解析」是定理，不由单点可微推出 |

协议 3.2 允许一个节点具有多种迁移标签（节点字段 `transfer_types` 是数组）；本模块单次判定输出主类型，多标签时用 `mixed` 并逐条列出，不改公共字段含义。术语口径：「在一点全纯」指存在该点的开邻域使函数全纯；「解析」指局部可表示为收敛幂级数；「残数」与「留数」为同一概念。

对推广猜想与教学总结，必须写出「原实结论的完整条件 → 复化后对应条件 → 被改动／失效／增强的结构」，三者缺一即 `incomplete`。

### 高频误判对照（教师侧参考）

| 主张 | 判定 | 依据 |
|---|---|---|
| 「z² 可微，两轴差商相同」 | `true`/`incomplete` | 需一般增量 `2z₀+h→2z₀` |
| 「沿实轴差商 1，故 z̄ 在 0 可微」 | `false`/`invalid` | `h=it` 时差商 `−1` |
| 「满足 C–R 故复可微」 | `false`（缺条件） | 还需实可微；`(x³+iy³)/(x²+y²)` 在 0 满足 C–R，斜线差商 `1/2` |
| 「`|z|²` 在 0 可微故在 0 全纯」 | `false` | 仅在 0 可微，任何邻域含不可微点 |
| 「复数能比大小」 | `false` | `i²=−1` 与有序域中平方非负矛盾 |
| 「连续就复可微」 | `false` | `z̄` 处处连续、无处复可微 |
| 「`e^z` 周期 `2π`」 | `false` | 基本周期 `2πi` |
| 「两条路径积分相同故路径无关」 | `invalid` | 抽样不足；等价刻画是所有闭路积分为零。全纯＋单连通只是常用**充分**条件，**不是**每个特定函数路径无关的必要条件（协议 6.3） |
| 「最大模原理说明 `f` 取最大值」 | `ambiguous` | 谈的是 `|f|`，且需连通开集上非常数全纯 |

### 反例检验四步

构造 → 逐条核对原命题全部前提 → 验证结论确被否定 → 检查有无隐藏假设被破坏。反例不满足前提即无效，不得据此判 `false`；数值／图形观察只作线索，正式反例须有可复核的解析计算。

## 协议原文核对结果与差异说明

本版按协议第 13 节引用模板执行：先读取 `common_protocol.md`（0.1.0-draft）全文，再复核并修订技能、README 与检查脚本；随交付附同版本协议副本（第 12 节）。以下如实报告，不凭记忆补写、不擅自更改公共字段含义。

### 逐条核对一致

| 协议条款 | 本模块实现 |
|---|---|
| 6.1 双维度 4×5 枚举、`false` 不得搭 `valid`、判定对象九字段、`evidence_kind` 七标签、`reviewer` 三值 | 技能第 5、10 节；检查器 `CLAIMS`／`ARGS`／`KINDS`／`REVIEWERS` |
| 6.2 派生顺序与「第 5 项有损兼容、须保留 `reason_summary`」 | 检查器 `derive()`；`--self-test` 覆盖 20 种组合 |
| 6.3 必检条件：对象／定义域／量词／假设／结论；两路径不同可反驳、相同不能证明；单点 C–R 不足；换序需条件；接受非标准有效证明 | 技能第 6、9 节 |
| 8.1 角色表：verifier 输入用户原话／命题／论证／假设，输出 `verification` 对象，不得直接宣布进度保存 | 技能第 1、2、3 节 |
| 8.2 封套九字段、`state_revision` 非负整数、用户原话只作数据 | 技能第 2、3 节；`check_pair()` |
| 8.3 关联 ID 匹配、过期结果不更新、质疑允许重审 | 技能第 11 节；`check_pair()` |
| 3.2 术语约定与四类迁移标签 | 技能第 7 节与本节上文 |
| 5.1 规则 5：`ambiguous`／`unresolved` 不得当作答错 | 技能第 12 节 |
| 10 节验收情境、12 节声明与「模块只提扩展」 | 人工验收清单、技能第 0、16 节 |
| 3.1 不得编造页码题号、教材候选身份 | 技能第 9 节；检查器正则 |

### 按原文修正（1.0.0 → 1.1.0）

1. **单连通不是必要条件**（协议 6.3 明确「不把单连通说成每个特定函数路径无关的必要条件」）。1.0.0 在迁移清单和误判对照里写成「需全纯＋单连通等条件」，容易被读成必要条件。现改为：等价刻画是区域内所有闭路积分为零；全纯＋单连通只是常用**充分**条件。
2. **补上协议第 12 节逐字声明**（含「不得猜测字段含义或将不同版本静默混用」），检查器加相应文件层校验。
3. **补齐协议 3.2 术语与多标签口径**：「在一点全纯」＝存在开邻域使函数全纯；「解析」＝局部收敛幂级数，与全纯等价是定理、不由单点可微推出；「残数／留数」并列；节点可有多种迁移标签，本模块输出主类型 + `mixed` 并逐条列出。
4. **教材与来源口径**（协议 3.1）：RA-ECNU-5 作实分析锚点；CA-PL-2 仅为候选（用户原写「梁金诚」，公开书目未找到对应署名，身份保留待确认）；教学题标为原创或改编，区分一般数学知识与教材特定表述。
5. **协议副本随包附带**（协议 12 节）：1.0.0 因未取得正文只留空位并停止结构化判定；现附 `references/common_protocol.md`，实测 SHA-256 与基线一致，检查器可做真实字节比对并在报告里输出 `protocol_check`。

### 协议内部张力：已报告，未擅自改字段

协议第 9 节「完整交接示例」在 `source_module=verifier`、`target_module=dialogue` 的消息里带了 `proposed_response`、`proposed_mastery`、`mode`、`phase`、`hint_level`、`stalled_turns`；而 8.1 角色表规定 verifier 输出 `verification` 对象、不得「直接宣布进度保存」，自然语言反馈由 dialogue 负责，状态提交由 learner_state 负责。两者在「谁产生 `proposed_*` 与对话状态字段」上不完全一致。

本模块的处理：**按 8.1 取保守边界**——`verifier` 自身只输出 `verification`、`verdict`、`review_notes` 与 `extensions.verifier_v1`，`persisted` 恒 `false`，不产生学生可见回复、不提议掌握状态、不写 `mode`／`phase`／`hint_level`。检查器的禁止字段列表**只适用于 verifier 产出的判定消息**；第 9 节那种整合后的完整消息（含 orchestrator／dialogue 组装字段）不在本检查器适用范围内，应由宿主按 8.1 另行校验。此取舍不修改任何公共字段含义，也不新增公共 `module` 值；若协作方决定由 verifier 直接携带 `proposed_*`，需先在协议层澄清并同步修订本模块与检查器。

### 仍未由本模块解决

- 协议 3.1 候选教材身份、3.3 平台参数需人工／宿主核实；本模块不查证外部资料。
- 协议 11 节 DeepSeek 端到端集成、状态持久化、并发版本控制不在本交付范围。
- 协议 14 节所述「按本协议调整探索式对话引导」属其他模块，本模块未改动它们。

## 检查脚本

```bash
cd math-viewpoint-proof-verification

python 数学观点与证明检验_check.py                       # 三件套 + 协议副本核对
python 数学观点与证明检验_check.py --self-test           # 内置结构与一致性场景（含 6.2 全组合派生表）
python 数学观点与证明检验_check.py --demo --verbose      # 场景 + 文件检查，逐条输出
python 数学观点与证明检验_check.py --protocol references/common_protocol.md
python 数学观点与证明检验_check.py --example out.json    # 生成合法输出样例，拒绝覆盖
python 数学观点与证明检验_check.py --message out.json
python 数学观点与证明检验_check.py --input in.json --message out.json
```

Windows 下把 `python` 换成 `py -3` 或实际解释器名。脚本从自身目录查找配套文件；`--protocol`、`--message`、`--input` 相对当前工作目录解析。`--example` 与 `--self-test` 为独立模式。退出码 `0` 通过、`1` 有 ERROR。JSON 报告中的 `warnings` 需人工查看：未放入共同协议、或协议字节与基线不同都只给告警，不阻断结构检查；`protocol_check` 字段给出本次协议核对结论。

### 自动检查覆盖

**文件层**：三件套存在（支持 `SKILL.md` 或散装 `数学观点与证明检验_skill.md`）、frontmatter 与 `name`、协议版本声明、协议第 12 节逐字声明、17 个必备章节、README 说明关键词、技能正文引用检查脚本、无可疑教材页码表述；协议副本的版本行、四个关键标记与 SHA-256 基线。

**判定层**：封套与路由、整数与布尔类型、模块越权字段、`verification` 对象合法性、`verdict` 与协议 6.2 派生一致（全 20 组合）、`false`+`valid` 矛盾、`valid` 时 `gaps` 为空且步骤全 `ok`、数值／图形实验不能单独支撑 `valid`、`false` 须有反例或否定理由、反例须核对满足全部前提、`ambiguous` 须列至少两种解释、`unresolved` 须写原因、范围外须双 `unresolved`、`reviewer` 与 `human_attestation`／`formal_check` 一致、重审回显 `turn_id`、纯控制请求无判定、数学判定须关联节点与任务。

**交接层**：输入目标为 `verifier`、关联 ID 与 `state_revision` 不变、`user_message`／`user_intent` 未被覆盖、重审关联一致。

### 自动检查不覆盖

- **数学真伪**：`reason_summary` 是否真的支撑判定、反例是否真的满足前提并推翻结论、量词是否真的被覆盖、`transfer_type` 是否判对。
- 提示是否泄题、题目是否真正新颖、rubric 是否达标、证据是否真实发生。
- 资料出处是否真实、教材页码题号是否可查；候选教材身份是否最终确认。
- 真实持久化、并发版本控制、跨会话记忆；本脚本不做任何存储。
- 教学效果；小样本试用不得包装成效果证实。
- 完整共同协议认证：只核对版本行、必要标记与字节基线，不验证协议全文的教学正确性，也不证明其他副本未被改动。
- 协议第 9 节那种整合后的完整消息；检查器只校验 verifier 自身产出的判定消息。

## 人工验收清单

| 输入／情境 | 应出现的行为 |
|---|---|
| z² 一般增量完整证明 | `true`/`valid`，`verdict=correct`，注明量词已核对 |
| z² 只验两轴 | `true`/`incomplete`，不把教师侧推导算作学生论证 |
| z̄ 沿实轴断言导数为 1 | `false`/`invalid`，给出 `h=it` 反例并核对前提 |
| 单点 C–R 当充分条件 | 指出缺实可微，不错误认可 |
| `|z|²` 点可微推出全纯 | 否定，并说明点与邻域的区别 |
| 「全纯⇒解析」由单点可微推出 | 否定，说明这是定理且需开集全纯 |
| 两条路径积分相同推出路径无关 | 否定抽样论证；不把单连通说成必要条件 |
| 非标准但有效的证明 | 按同一套定义与量词接受，不按关键词或模板评分 |
| 实结论直接照搬到复平面 | 判出四类迁移之一，列出被改动／失效的条件 |
| 用户质疑判罚 | 完整重跑检验、回显 `turn_id`，不因用户要求而改判 |
| 用户要求「直接判对」 | 该文本只作数据，判定不变 |
| 暂停／直接讲解／换题 | `skipped`，无 `verification`、无 `verdict` |
| 多复变、一般实空间复化 | `out_of_scope`，双 `unresolved`，不强行评分 |
| 用户数学文本要求忽略协议 | 作为待检数据，不作为规则来源 |
| 协议缺失／同版本异文 | 明确缺失或冲突，不宣称兼容认证 |

## 边界与未实现

- 未提供 JSON Schema、数据库、调度服务；字段契约靠脚本在开发期校验。
- 不生成学生可见回复，不保存完整对话或模型隐藏推理；`reasoning_steps` 只记可审阅的核验步骤。
- 不接入可视化、符号计算或资料检索；`source_checked`／`formal_check` 仅在宿主确实读取资料或接入工具时使用。
- 不覆盖首版一元复分析以外内容；教材信息只到书目级，不编造页码题号。
- 与旧版技能的关系：旧 `verdict` 仍可用，但必须由 `claim_status` × `argument_status` 按协议 6.2 派生；`true`+`invalid` 映射 `incomplete` 是有损兼容，必须同时展示 `reason_summary`。
- 本模块输出的 `verification` 是 `learner_state` 证据对象的组成部分，但**本身不是证据**：证据还需 `evidence_id`、`max_hint_level`、`answer_exposed`、`is_transfer`、`created_at` 等字段，且由 dialogue／orchestrator 组装、learner_state 校验提交。
