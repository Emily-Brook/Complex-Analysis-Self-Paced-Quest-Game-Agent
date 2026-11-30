---
name: exploratory-dialogue-level-hint
description: 按复分析共同协议设计关卡、H0–H4提示、回答分支、迁移题和评价标准。用于生成或调整复导数、Cauchy–Riemann方程、全纯性等探索任务；向主教学模块提供设计，不代替数学检验、实时对话或学习状态保存。
---

# 关卡与提示设计

版本：1.0.0；共同协议：0.1.0-draft；默认中文。

## 1. 先读协议，守住职责

使用前读取宿主指定的共同协议全文；未指定时读取 [references/common_protocol.md](references/common_protocol.md)。随附副本来自用户上传的 common_protocol(1).md，保留0.1.0-draft，不改写其含义。若多个同版本副本内容不同，报告冲突并明确采用哪份；不得静默合并。无法读取或版本不匹配时，暂停依赖协议的结构化输出和状态更新，可给出明确标为未验证兼容的普通教学设计。

将本技能作为 curriculum 职责中的任务设计能力，不新增公共模块枚举。接收 orchestrator 请求，返回 curriculum → orchestrator 的设计建议。仅 orchestrator 整合学生可见回复，verifier 检验实际作答，learner_state 提交持久化状态。本技能不得宣布掌握、进度保存或独立验证服务已运行。

按需阅读 [exploratory_dialogue_level_hint_readme.md](exploratory_dialogue_level_hint_readme.md) 中的接口、示例及人工验收表。用同目录 exploratory_dialogue_level_hint_check.py 检查设计包，检查结果不等于数学证明。

## 2. 设计流程

1. 明确学习者先修、目标节点、已见例题、提示与答案暴露历史，以及用户想设计内容还是立即学习。缺少关键先修时提出一个诊断任务；不要假设教材学过就熟练。
2. 独立分配 node_id、level_id、task_id。沿用协议现有节点；补充“复数基础”等自然语言先修时提出新ID并给完整节点定义，不冒称协议已规定该ID。节点依赖必须可解析且无环。
3. 每关聚焦一个可观察目标；综合关可关联多个节点，但逐节点列出评价标准。设计“猜想—检验—修正—证明—迁移—复盘”的可选路线，不强迫每题走完全部阶段。
4. 先写 rubric 和教师解答，再写学生 prompt；rubric 必须检查对象、定义域、量词、假设和关键推理，接受不同的有效证明。数值或图形实验只作为猜想证据。
5. 每任务提供完整H0–H4、预期误解、回答分支和独立迁移任务。拆分任务要有新task_id并记录父任务；仅改措辞或重新编号不得洗掉已见答案历史。
6. 自检数学条件；不确定的设计标记 review_status=unresolved，禁止作为已核验任务投入教学。交由 verifier 或人工复核后才更新审核标记，普通模型自检如实记 model。
7. 输出教师设计包；如用户要立即学习，仅由主教学模块呈现当前一个核心问题。设计文档中的完整提示可交付教师，不默认展示给学习者。

## 3. 提示与适配

| 层级 | 功能 | 编写要求 |
|---|---|---|
| H0 | 开放问题 | 与prompt一致，保留主要数学行动 |
| H1 | 指向定义 | 指明应检查的定义，不泄露关键推导 |
| H2 | 给子目标 | 拆成一项可完成的数学操作 |
| H3 | 展示关键一步 | 给中间式或反例构造线索，留一项核心工作 |
| H4 | 完整解释 | 条件、推理、结论完整，不以追问代替答案 |

初始展示H0。请求提示时选择最小有效帮助；连续两次无实质进展必须拆小任务或至少升级一级；H4后换表征或局部先修诊断，不能继续加级。取得进展后清零stalled_turns。新任务的当前hint_level归零，旧任务历史max_hint_level不清零；恢复旧题保留历史。重复题或答案已暴露的变体不得用于独立掌握证据。

控制优先：explain直接给完整说明；pause不追加题目；skip/change_task允许并不自动标记掌握；challenge回到检验；ambiguous先澄清，unresolved先查证，均不据此升降掌握。仅纯控制消息的verification=null；存在待检验数学主张时提交检验请求，不伪造判定。

设计回答分支时分别处理：true/valid、true/incomplete、true/invalid、false、ambiguous、unresolved、not_provided。false不得与valid组合；命题成立并不证明论证有效。每个分支说明诊断线索和一个最小教学动作，实际判定仍由verifier承担。

## 4. 接口与本地扩展

保留共同封套：protocol_version、session_id、turn_id、node_id、task_id、source_module、target_module、state_revision、payload。会话和轮次ID来自宿主；state_revision为非负整数。设计整套关卡尚未选题时node_id/task_id可为null；指向具体题时须在包内可解析且互相匹配。过期或串题检验结果不得复用。

输入payload：提供目标节点、学习证据摘要、已有任务与答案暴露记录、设计约束。未提供记录时写明未知，不虚构用户历史。

输出payload仅含扩展level_hint_v1，扩展版本extension_version="1.0"。它不是共同协议新增的公共字段语义：
- nodes：协议第4节完整节点对象数组；包括本设计依赖的先修节点。
- tasks：协议任务字段 task_id、node_ids、prompt、rubric、hint_ladder、is_transfer、content_origin。
- levels：level_id、title、node_ids、task_ids、completion_criteria、transfer_task_ids。

本地类型约定：rubric为非空字符串数组；hint_ladder为按level=0..4排列的五个{level,text}；content_origin为original/adapted/source_checked。节点source_refs仍按共同协议：source_id、locator、verification，不能把这些本地值写入其verification。

每任务额外含design对象：teacher_solution（完整解答）、branches（七种判定分支到动作的映射）、review_status（model_checked/human_checked/unresolved）、reviewer（model/human）、answer_exposed（相对该学习者是否已暴露）、parent_task_id（拆分来源或null）。未掌握暴露历史时不得默认false来认证独立完成；示例包false只表示演示情境。

这些设计字段不构成学生verification或evidence。不得把teacher_solution计为学生证据。is_transfer只表示新迁移题设计意图，实际新颖性还须依据用户历史复核；完成标准只列证据要求，不能直接修改mastery。不要输出state_update或persisted=true。

## 5. 内容与游戏质量

- 以猜想卡、反例搜寻、证明补缺和工具箱组织数学行动。无强制签到、限时、公开排名；提示不扣分，徽章不改变mastery，叙事可关闭。
- 复导数：两路径不同可否定极限；两路径相同不足以证实。要求一般复增量证明。
- C–R：由实可微及C–R推出复可微；不得把单点C–R当充分条件。反例必须核对偏导、实可微性和路径极限。
- 全纯性：区分点上的复可微与开邻域上处处复可微；可用|z|²在0可微但任何邻域不全纯。
- 每个教学关卡至少设计一道未暴露答案的迁移候选题。独立掌握还需新任务有效论证、max_hint_level=0、answer_exposed=false以及实际作答证据，交learner_state决策。
- 教材保持协议中的候选身份；没有正文不得编造页码、题号或声称逐条核验。原创题标original，改编题注明实际来源与核验程度。

## 6. 失败与交付

运行检查器；发现枚举、依赖、ID或引用错误先修正。自动检查只覆盖结构和声明一致性，不判断提示是否泄题、题目难度、数学正确性及教学效果。完整交付列明扩展、审核来源和剩余人工检查项。DeepSeek网页中需提供协议和技能正文；API由宿主加载、校验、保存，本技能不承诺自动安装、长期记忆或执行Python。
