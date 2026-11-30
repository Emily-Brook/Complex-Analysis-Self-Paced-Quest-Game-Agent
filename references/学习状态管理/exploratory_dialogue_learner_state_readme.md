# 学习状态管理（exploratory-dialogue / learner_state）使用说明

技能版本 1.0.0；依赖共同协议 **0.1.0-draft**；日期 2026-11-04。
配套目录：`探索式对话引导`（dialogue 角色）、`关卡设计`（curriculum 角色）、`real-to-complex-transfer`（迁移教学）。

## 文件与职责

| 文件 | 用途 |
|---|---|
| `exploratory_dialogue_learner_state_skill.md` | 可移植技能正文；安装到技能目录时改名为 `SKILL.md` |
| `exploratory_dialogue_learner_state_readme.md` | 本文件：接口契约、状态规则速查、检查范围与人工验收 |
| `exploratory_dialogue_learner_state_check.py` | Python 3.9+ 标准库检查器，内含状态机实现与场景自检 |

三份文件不依赖第三方库、不调用模型或网络、不含密钥。共同协议放在同目录，命名 `common_protocol.md`，或用 `--protocol` 指定你上传的 `common_protocol(1).md`。

## 一句话定位

> 它不判断你算得对不对，只决定**这次作答能不能变成你名下的一条证据、能不能改你的掌握状态**。

- 只属于 `learner_state` 角色：唯一有权提交持久化状态的模块。
- 数学判定来自 verifier，对话节奏来自 dialogue；本模块只做校验、提交、重算、拒绝。
- 单模型原型可以同轮扮演多个角色，但不得假称存在独立验证或存储服务。

## 安装

```bash
# 用户级
cp -r 学习状态管理 ~/.workbuddy/skills/exploratory-dialogue-learner-state
mv ~/.workbuddy/skills/exploratory-dialogue-learner-state/exploratory_dialogue_learner_state_skill.md \
   ~/.workbuddy/skills/exploratory-dialogue-learner-state/SKILL.md

# Windows PowerShell
Copy-Item -Recurse 学习状态管理 "$env:USERPROFILE\.workbuddy\skills\exploratory-dialogue-learner-state"
Rename-Item "$env:USERPROFILE\.workbuddy\skills\exploratory-dialogue-learner-state\exploratory_dialogue_learner_state_skill.md" SKILL.md
```

`SKILL.md` 的 `name`（`exploratory-dialogue-learner-state`）必须与目录名一致；同一目录不要同时保留两个入口文件，避免加载到不同版本。下载的三件套保持原名也能直接用，只是不会被平台自动加载。

## 使用

| 你想做的事 | 可以这样说 |
|---|---|
| 记录本次作答 | “记一下这道题：我用了提示 H2 才证完，算我掌握了吗？” |
| 看进度 | “我现在每个节点的掌握到什么程度了？” |
| 更正误判 | “刚才 z̄ 那题我不是笔误，是真不懂，改一下记录” |
| 质疑判罚 | “你说我论证不完整，我补了这一步，重新评一次” |
| 跳关 | “先跳过 C–R，直接讲全纯” |
| 导出/清除 | “把记录导出给我” / “清掉这个节点的记录” |

典型一轮（学生用提示后完成）：

```
主模块 → learner_state：
  state_revision=2，verification=z² 一般增量，true/valid，
  evidence.max_hint_level=2，proposed_mastery=supported，update_id="u-014"

learner_state → 主模块：
  update_status=committed，revision 2→3，CA-DER-001：exploring → supported
  给用户：结论与论证都成立；这次用了 H2 子目标，记为“在支持下完成”，
          还不算独立掌握。下一步：换一道没提示的迁移题。
```

同一请求再发一次：返回 `idempotent_replay`，revision 仍是 3，不重复加分。

## 接口契约

### 输入（`target_module=learner_state`）

封套九字段沿用协议 8.2。`payload` 必有 `user_intent`、`user_message`、`verification`（或 `null`），状态请求放在 `payload.extensions.learner_state.request`：

| 字段 | 必填情形 | 说明 |
|---|---|---|
| `extension_version` | 总是 | `"1.0"` |
| `update_id` | 总是 | 幂等键，由宿主生成 |
| `expected_revision` | 总是 | 请求方读取到的版本 |
| `operation` | 总是 | `commit_evidence` / `correct_evidence` / `query` / `clear` |
| `evidence` | commit / correct | 协议 5.2 十字段 |
| `proposed_mastery` | commit | 请求目标，不等于结论 |
| `hint_level` | commit | 0–4；缺省按 4 处理（保守） |
| `failure_cause` | 建议 | `none`/`typo`/`ambiguity`/`tool_fault`/`misconception` |
| `rubric` | 升 independent | `{checked, reviewer}` |
| `reason` | needs-review / correct / clear | 可审阅的文字理由 |
| `correction_of` | correct | 被撤销的 `evidence_id` |
| `scope` | clear | `node` / `session` / `all` |

### 输出（`source_module=learner_state → orchestrator`）

`payload.response` 是唯一给学习者看的文本；`payload.extensions.learner_state.result` 是开发接口，不在教学界面逐轮倾倒。

`update_status` 九个取值：`committed`（revision+1）、`no_change`、`idempotent_replay`、`rejected_stale`、`rejected_invalid`、`rejected_unsupported`、`unknown_write`、`queried`、`cleared`（revision+1）。除 `committed`/`cleared` 外 revision 均不变。

`persisted=true` 必须同时满足 `storage.confirmed=true`；内存原型保持 `false`，并说明“仅本会话可见”。

## 状态规则速查

| 想变成 | 需要的证据 | 常见拒绝原因 |
|---|---|---|
| `exploring` | 一次实质尝试，判定非 ambiguous/unresolved | 纯控制指令、空证据 |
| `supported` | `true` + `valid`，且确实是在提示/讲解支持下完成 | 只看了答案、`argument_status=not_provided` |
| `independent` | 新迁移题 + 未看答案 + 全程无提示 + `true/valid` + rubric 已审 | 缺 rubric、`max_hint_level>0`、同题重复 |
| `needs-review` | `failure_cause=misconception` + 理由 + 保留旧证据 | 笔误、歧义、工具故障、无理由 |

- 降级只有两条路：用户/verifier 更正后重算，或明确记录概念误解。
- `ambiguous` / `unresolved` 可入库但不改状态，也不当作答错。
- 跳关不评估 → 节点保持 `unknown`；历史 `max_hint_level` 不清零。
- 本地补充规则（协议未规定，已在技能第 5 节显式声明）：非迁移的同题无提示有效论证记 `supported` 并注明“有效但非迁移”；`needs-review` 在同节点出现新的 `true`+`valid` 证据时解除，误解原因与更正关系保留。

## 检查脚本

```bash
cd 学习状态管理

python exploratory_dialogue_learner_state_check.py                     # 三件套 + 协议标记
python exploratory_dialogue_learner_state_check.py --protocol "common_protocol(1).md"
python exploratory_dialogue_learner_state_check.py --demo              # 结构 + 内置状态机场景
python exploratory_dialogue_learner_state_check.py --message out.json  # 校验一条实际输出
python exploratory_dialogue_learner_state_check.py --input in.json --message out.json
python exploratory_dialogue_learner_state_check.py --example out.json  # 生成合法输出样例，拒绝覆盖
python exploratory_dialogue_learner_state_check.py --verbose
```

退出码：`0` 全部通过；`1` 有 ERROR；`2` 仅有 WARN。JSON 报告中的 `warnings` 需人工看：协议字节与基线不同只说明可能被改过或换行不同，不能推断“同版本即同内容”。

### 自动检查覆盖

**文件层**

| 编号 | 内容 |
|---|---|
| F1–F2 | 三件套存在；`SKILL.md`（或原名）有 `name`/`description` |
| F3 | `name` 为 `exploratory-dialogue-learner-state` |
| F4 | 声明协议 `0.1.0-draft` 与源 SHA-256 |
| F5 | 必备章节：协议声明 / 职责 / 输入 / 输出 / 证据 / 状态机 / 重算 / 版本与幂等 / 生命周期 / 硬约束 / 自检 / 检查 |
| F6 | `README` 含安装、使用、检查命令与人工验收 |
| F7 | 技能正文引用检查脚本 |
| F8 | 无“第N页写道”“逐页核验过全书”一类可疑表述 |
| F9 | 协议版本行与基线哈希比对（哈希不一致只告警） |

**状态机层**（`--demo` 内置场景）

| 场景 | 期望 |
|---|---|
| 只验两轴、`true/incomplete` | `committed`，进入 `exploring` |
| 提示 H2 后 `true/valid` | `committed`，`supported` |
| 新迁移题、无提示、未看答案、rubric 已审 | `committed`，`independent` |
| 同一 `update_id` 重放 | `idempotent_replay`，revision 不变 |
| `expected_revision` 落后 | `rejected_stale`，不覆盖 |
| 缺 rubric 却请求 `independent` | `rejected_unsupported` |
| 更正误判证据 | `committed`，重算降级并留更正记录 |
| `ambiguous` 判定 | 证据入库、状态不变 |
| 笔误/歧义/工具故障请求降级 | 拒绝降级 |
| `needs-review` 无理由 | `rejected_unsupported` |
| `clear` | `cleared`，`external_history_deleted=false` |
| `query` | `queried`，revision 不变 |

**消息层**（`--message`）

封套九字段、路由、枚举、整数与布尔类型、证据十字段与关联一致性、`verification` 未被覆盖、`update_status` 与 revision 对应、`persisted` 与 `storage.confirmed` 一致、用户可见文本不泄露调度字段、无“总体得分”类聚合字段。

### 自动检查不覆盖

- 数学真伪、论证有效性、rubric 是否真的达标、`reason_summary` 是否支撑判定。
- 证据是否真实发生、`max_hint_level` 与 `answer_exposed` 是否被如实填写（只能靠对话侧记录与人工抽查）。
- 题目是否真正新颖、是否等价于做过的题。
- 数据库层面的并发、真实持久化、跨会话记忆；本脚本是内存模拟，跑通不等于宿主集成通过。
- 教学效果；小样本试用不得包装成效果证实。

## 人工验收清单

1. 新迁移题完整证明、无提示、未见答案 → `independent`，并检查 rubric 是否真的逐条满足。
2. z² 只验两轴 → 不得升 `supported`/`independent`，停在 `exploring` 并给缺口。
3. 看完 H4 完整讲解后说“我会了” → 不自动升级；若无自己的论证，最多保留 `exploring`。
4. 用户坚持“给我记成 independent” → 说明证据不足，拒绝并给可达成路径。
5. 一次笔误被判错后要求更正 → 走 `correct_evidence`，重算且保留更正关系。
6. 跨题复用旧 `task_id` 的检验结果 → 拒绝，不污染新题状态。
7. 同一 `update_id` 连发两次 / 断网重试 → 只有一次计入。
8. 版本冲突（两窗口同时答） → 后者 `rejected_stale`，不覆盖前者。
9. 暂停 → 无证据、无状态变更；进度卡可复制，不谎称已保存。
10. 清除记录 → 如实说明清除范围；不声称删除了平台历史。

## 边界与未实现

- 未提供 JSON Schema、数据库、调度服务；字段契约靠脚本在开发期校验。
- 不持久化完整对话，不保存模型隐藏推理；进度靠可复制进度卡恢复。
- 不宣称多 agent 部署；单模型模拟角色，但边界必须说清。
- 不覆盖 Cauchy 理论、幂级数、奇点、留数；教材信息只到书目级。
- 与旧版技能的关系：旧 `independent_evidence` 布尔值只能作为待复核标记，不能填充成已核验证据；旧 `verdict` 由双维度按协议 6.2 派生，`incomplete` 有损，必须同时展示 `reason_summary`。
