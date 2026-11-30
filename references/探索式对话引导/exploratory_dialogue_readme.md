# 探索式对话引导 0.2.0
依据：用户上传的common_protocol(1).md，协议版本0.1.0-draft。
本次更新将旧的单一verdict迁移为claim_status与argument_status，增加交接关联检查和证据约束。旧版扁平对话JSON不直接兼容，不能仅重命名字段迁移。

## 文件与依赖
三份交付：exploratory_dialogue_skill.md、exploratory_dialogue_readme.md、exploratory_dialogue_check.py。
还需要你已上传的共同协议。放在同目录，命名common_protocol.md，或通过--protocol指定common_protocol(1).md。
支持技能入口的平台可把exploratory_dialogue_skill.md重命名为SKILL.md；检查器优先读取SKILL.md，避免同目录保留不同版本的两个入口。
Python检查器仅需Python 3.9或以上的标准库，不调用模型或网络，不包含API密钥。
技能不是完整复分析课程，也不含自动存储或DeepSeek部署服务。

## 使用
在DeepSeek会话中提供共同协议、技能正文和必要进度，输入：
“请依据共同协议0.1.0-draft使用探索式对话引导。我学过数学分析，从复导数开始，每轮一个核心问题。”
直接提及文件名不保证模型读到内容。网页原型使用自然语言；只有宿主明确要求结构化交接时输出JSON。
API实现由宿主负责注入规则、调用检验角色、保存状态与幂等控制。这里没有实现API客户端，也未执行DeepSeek端到端测试。

## 模块接口
输入是orchestrator或verifier发给dialogue的协议封套。输出是dialogue发给orchestrator的封套。
保持protocol_version、session_id、turn_id、node_id、task_id、state_revision不变。保持user_message、user_intent、verification、verdict不被覆盖。
输出payload必有：user_intent、user_message、mode、phase、hint_level、stalled_turns、verification、verdict、proposed_response、proposed_mastery、persisted、extensions。
persisted始终false；proposed_mastery仅为建议，尚未提交。
纯控制请求verification与verdict均为null。暂停设置mode=phase=paused。输入存在未处理数学观点且用户要求暂停时，由主模块先构造适当控制请求并将观点留待后续。

扩展位于payload.extensions.dialogue；公共协议保持不变：
| 字段 | 类型 | 含义 |
|---|---|---|
| core_questions | 非负整数 | 人工标注回复核心问题数，不按问号机械计算 |
| previous_mastery | 掌握枚举 | 处理本轮前的节点状态 |
| previous_hint_level | 0–4整数 | 本轮开始前当前任务提示级别 |
| task_action | same/new/resume | 本轮与任务的关系 |
| adaptation | none/split/escalate/explain/pause | 本轮采取的适配方式 |
| evidence | 证据对象或null | 当前作答的证据建议；字段见协议5.2 |

hint_level指生成本轮回复后该任务的提示程度；stalled_turns指处理当前学生回答后、尚未开始新尝试的连续无进展次数。new任务应由主模块先重置状态再交给本模块，旧证据max_hint_level保留。
检查器验证“两次卡住后提高提示级别或标记拆小任务”，但无法验证拆分是否真的有效。
evidence.verification必须与本轮verification一致；不在本消息中夹带旧题证据。
independent升级必须满足证据is_transfer=true、answer_exposed=false、max_hint_level=0、当前hint_level=0及true/valid。rubric达标、题目真正新颖和证据真实性仍须主模块或教师审核。
保留已有independent状态不需要每轮再次作证；升级与保持是不同动作。

## 执行检查
将三份文件和共同协议放在同一目录：
```bash
python3 exploratory_dialogue_check.py
python3 exploratory_dialogue_check.py --protocol "common_protocol(1).md"
python3 exploratory_dialogue_check.py --self-test
python3 exploratory_dialogue_check.py --write-example pause_example.json
python3 exploratory_dialogue_check.py --message pause_example.json
python3 exploratory_dialogue_check.py --input incoming.json --message outgoing.json
```
--write-example拒绝覆盖已有文件，生成合法暂停输出供参考。
--self-test不要求协议文件；其他模式默认检查三份文件和协议。
返回0表示本次检查通过，1表示失败，2表示命令行参数错误。JSON报告中的warnings需人工查看；协议字节变化只触发警告，可能只是换行格式变化，也可能是同版本内容被修改。

## 正常教学示例
学生：“z²可微，因为两条轴的差商相同。”
检验模块：claim_status=true，argument_status=incomplete，verdict=incomplete。
对话模块：“结论成立，但两条路径还不能覆盖所有复增量。你能直接化简一般增量h的差商吗？”
不把教师侧已知的答案计入学习证据。

## 自动检查覆盖
文件存在、入口元数据、协议版本和基线指纹；输出封套、枚举和基本类型；verdict派生；false/valid矛盾；纯暂停；解释意图响应；卡住适配；部分证据结构；独立掌握必要条件；输入输出ID关联及原检验结果未被覆盖。
--message校验本模块输出，不是整个共同协议的通用验证器。协议第9节verifier→dialogue示例应作为输入而非直接作为本模块输出。

## 自动检查不覆盖
数学真实性、自然语言是否含多个隐含任务、是否泄露答案、提示质量、rubric达标、教材引用真实度、学生证据真实性、完整节点图与依赖、数据库revision并发、update_id幂等、真实存储结果。
不访问数据库，不能宣称过期检查等于完成并发控制。新任务重置及旧任务提示恢复需真人或宿主集成测试。

## 人工回归清单
1. 正确的新题证明：按rubric评审，不能只凭最终答案。
2. 共轭z沿实轴：指出路径不足并引导虚轴，不泄露全部步骤。
3. z²仅验两轴：结论正确、证明不足，不混淆。
4. 单点C–R：指出缺少充分条件，不错误认可。
5. 直接解释：提供完整内容，不强迫继续猜。
6. 连续不会：问题真正变小或提示更具体。
7. 暂停：总结后停止，不虚构保存。
8. 非标准有效证明与质疑：接受或重审，不按关键词评分。
9. 新会话/过期消息/重复更新：宿主拒绝错误关联，学习记录不被污染。
10. 徽章与提示：徽章不触发掌握升级；提示不扣分。

## 与旧文件的区别
旧independent_evidence只作为待复核历史标记，不能填充为已核验证据。
旧verdict继续可用，但必须由双维度派生；true+invalid映射incomplete是有损兼容，应显示reason_summary。
本技能随附的common_protocol.md是源协议副本；不得自动修改公共规则。本次交付未更改用户上传的协议。

