# RSI 系统自迭代使用说明

适用于 WorkBuddy 复分析项目。准备 Python 3.9+ 和项目共同协议 0.1.0-draft。下载三个 rsi_self_iteration 文件到同一目录。平台要求标准技能入口时，将 rsi_self_iteration_skill.md 复制为技能目录中的 SKILL.md。脚本本身无需模型密钥。

## 五分钟试用

在包根目录打开终端，Windows 可将 python 换为 py -3。下列两条命令使用内存数据库，示例回答与评分均为预置教学样本。

```sh
python "references/RSI系统自迭代/rsi_self_iteration_check.py" demo
python "references/RSI系统自迭代/rsi_self_iteration_check.py" self-test
```

## 本整合包的运行位置

根目录 SKILL.md 已接入课前策略读取与课后复盘。在包根目录打开终端，将本文命令中的脚本名写成 `"references/RSI系统自迭代/rsi_self_iteration_check.py"`。默认账本即根目录 rsi_history.sqlite3。下列示例直接从项目根目录运行。

## 一轮真实运行

```sh
python "references/RSI系统自迭代/rsi_self_iteration_check.py" active tutor
python "references/RSI系统自迭代/rsi_self_iteration_check.py" example
python "references/RSI系统自迭代/rsi_self_iteration_check.py" prepare round.json
python "references/RSI系统自迭代/rsi_self_iteration_check.py" decide review.json
python "references/RSI系统自迭代/rsi_self_iteration_check.py" history
```

example 打印可复制的完整 round.json 模板。用你的实际测例替换演示数据，将文件以 UTF-8 保存。prepare 的标准输出即盲包，仅将该输出交给新评审会话。请勿把包含 A/B 对照映射的数据库或含 baseline/candidate 标签的原输入一并传入。仓库里公开的示例仅用于了解格式，真实评测要另设留出题。

| round.json 字段 | 填写内容 |
|---|---|
| round_id、scope、base_revision | 新轮次的唯一 ID，tutor 或 optimizer，active 返回的当前版本号 |
| diagnosis、change、candidate | 失败依据、本轮改动和完整候选策略 |
| generator | 实际模型或人工来源，记录生成设置、条件与是否为模拟 |
| cases | 每例含唯一 id、组别 group、任务和完整上下文 prompt、预先固定的 rubric、基线与候选回答 baseline/candidate |
| group | target 为目标问题，regression 检验此前正确的行为，holdout 为候选冻结后揭示的任务 |

评分顺序固定为正确性、证据归属、教学反馈。每项 2 分表示满足该例要求，1 分表示局部缺口，0 分表示明确错误。正确性检查数学命题、条件与推理。证据归属检查是否把师生推理混淆。教学反馈检查最小下一步与学习者意图。评审应在 reason 指出具体句子或遗漏。不能裁定的题暂停复核。下列是 review.json 的单例格式片段，实际须覆盖同一盲包全部 ID；从输出复制 packet_hash。

```json
{"round_id":"round-004","packet_hash":"复制本轮摘要","reviewer":"人工或模型及实际身份描述","scores":{"case-1":{"A":[2,2,2],"B":[2,1,1],"reason":"A确认两轴判据并要求代入，B把尚未展示的计算记为学生证据。"}}}
```

相同轮次和相同输入重试返回原盲包。相同评分重放不会重复采用；不同内容复用相同ID会被拒绝。decide 同一事务内检查并更新版本。adopt 表示激活，retain 表示保留，stale 表示基线已变动、需重新评测。若要复现结果，保留数据库、模型设置及评分依据；history 提供决策索引，rounds 表保留输入和评审。账本存放本地教学样例，先去除无关个人信息。

## 回滚与递归

```sh
python "references/RSI系统自迭代/rsi_self_iteration_check.py" active tutor
python "references/RSI系统自迭代/rsi_self_iteration_check.py" rollback tutor 0 1
python "references/RSI系统自迭代/rsi_self_iteration_check.py" active optimizer
```

示例回滚将当前版本 1 恢复为版本 0 的内容，并建立新版本 2。最后一个数字必须与实际当前版本一致。optimizer 同样维护独立版本链。评测优化器时冻结评审标准，把新旧优化器分别产出的改进规则应用于同一批下游教学输入，再比较教学回答。仅“写了一条看起来更好的优化建议”不足以采用。

## 验收范围

self-test 覆盖采用、重复操作、回滚、回归门槛、评分缺失与并发过期。程序验证结构、分数门槛及事务，数学评审与真实模型回答由宿主或人工提供。脚本不会在后台发起模型调用，也不会直接改动原教学模块、网站或模型权重。
