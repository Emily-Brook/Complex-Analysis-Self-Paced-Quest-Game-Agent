#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
check_real_to_complex_transfer.py
「实分析 → 复分析：概念迁移」技能自检脚本（纯标准库，无第三方依赖）

用法:
    python check_real_to_complex_transfer.py                  # 检查技能包结构
    python check_real_to_complex_transfer.py --demo           # 结构 + 内置示例记录自检
    python check_real_to_complex_transfer.py --turn t.json    # 检查一条实际交接记录
    python check_real_to_complex_transfer.py --verbose        # 连通过项一起打印

自动检查: 结构、枚举、字段契约、双维度判定合法性、旧 verdict 派生、
          迁移标签与独立掌握条件、暂停/控制指令一致性。
不检查:   数学真伪、迁移标签是否贴切、提问质量、教材页码真伪、教学效果。

退出码: 0 全部通过; 1 有 ERROR; 2 仅 WARN
"""
import argparse
import json
import os
import re
import sys

PROTOCOL_VERSION = "0.1.0-draft"

ENUMS = {
    "user_intent": ["explore", "hint", "explain", "example", "visualize",
                    "change_task", "skip", "pause", "progress", "challenge", "resume"],
    "mode": ["explore", "explain", "paused"],
    "phase": ["diagnose", "conjecture", "test", "revise", "prove",
              "transfer", "reflect", "paused"],
    "claim_status": ["true", "false", "ambiguous", "unresolved"],
    "argument_status": ["valid", "incomplete", "invalid", "not_provided", "unresolved"],
    "mastery": ["unknown", "exploring", "supported", "independent", "needs-review"],
    "transfer_types": ["preserved", "modified", "fails", "strengthened"],
    "evidence_kind": ["definition_argument", "counterexample", "symbolic_computation",
                      "numerical_experiment", "visual_observation", "source_checked",
                      "formal_check"],
    "reviewer": ["model", "human", "formal_tool"],
}
CONTROL_INTENTS = {"pause", "progress", "change_task", "skip", "resume"}

ENVELOPE_KEYS = ["protocol_version", "session_id", "turn_id", "node_id", "task_id",
                 "source_module", "target_module", "state_revision", "payload"]
PAYLOAD_KEYS = ["user_intent", "mode", "phase", "hint_level", "stalled_turns",
                "verification", "proposed_response"]
VERIFY_KEYS = ["normalized_claim", "assumptions", "claim_status", "argument_status",
               "reason_summary", "gaps", "counterexample", "evidence_kind", "reviewer"]

REQUIRED_SECTIONS = [
    ("协议声明", ["common_protocol.md", PROTOCOL_VERSION]),
    ("四类迁移标签", ["preserved", "modified", "fails", "strengthened"]),
    ("节点映射表", ["real_anchor", "CA-DER-001", "CA-CR-001", "CA-HOL-001"]),
    ("迁移任务设计", ["is_transfer", "content_origin", "rubric"]),
    ("数学判定", ["claim_status", "argument_status", "verdict"]),
    ("掌握状态", ["unknown", "independent"]),
    ("对话规则", ["user_intent", "hint_level", "stalled_turns"]),
    ("消息封套", ["state_revision", "update_id"]),
    ("硬约束", ["硬约束"]),
    ("自检清单", ["自检清单"]),
]

SUSPICIOUS = [
    (r"已逐页(阅读|核对|核验)", "声称逐页核对教材，须有实据"),
    (r"已核验全书", "声称核验全书，须有实据"),
    (r"该书第\s*\d+\s*页(明确)?(写道|指出)", "疑似编造页码引用"),
]

# ---------------- 内置示例：一条合规、一条故意违规 ----------------
DEMO_VALID = {
    "protocol_version": PROTOCOL_VERSION,
    "session_id": "demo-session",
    "turn_id": "turn-008",
    "node_id": "CA-DER-001",
    "task_id": "DER-TRANSFER-002",
    "source_module": "verifier",
    "target_module": "dialogue",
    "state_revision": 3,
    "payload": {
        "user_intent": "explore",
        "mode": "explore",
        "phase": "prove",
        "hint_level": 0,
        "stalled_turns": 0,
        "transfer_types": ["modified"],
        "is_transfer": True,
        "answer_exposed": False,
        "verification": {
            "normalized_claim": "f(z)=z^2 在复平面每一点复可微",
            "assumptions": ["z0 为任意复数", "h 为趋于 0 的非零复增量"],
            "claim_status": "true",
            "argument_status": "incomplete",
            "reason_summary": "命题成立，但只检查了两条路径，尚未提供一般增量论证。",
            "gaps": ["需证明差商对任意复增量趋零具有相同极限"],
            "counterexample": None,
            "evidence_kind": ["definition_argument"],
            "reviewer": "model",
        },
        "verdict": "incomplete",
        "proposed_response": "两条坐标轴上的计算可以作为线索，但不足以覆盖所有趋近方式。能直接化简任意复增量 h 对应的差商吗？",
        "proposed_mastery": "exploring",
        "persisted": False,
    },
}

DEMO_INVALID = {
    "protocol_version": "0.2.0",              # 版本不匹配
    "session_id": "demo-session",
    "turn_id": "turn-009",
    "node_id": None,                          # 有判定却无节点
    "task_id": "DER-TRANSFER-003",
    "source_module": "verifier",
    "target_module": "dialogue",
    "state_revision": -1,                     # 负数
    "payload": {
        "user_intent": "explore",
        "mode": "paused",                     # paused 却带判定
        "phase": "prove",
        "hint_level": 7,                      # 越界
        "stalled_turns": 3,                   # 应升级提示
        "transfer_types": ["fails", "stronger"],   # 非法标签
        "is_transfer": True,
        "answer_exposed": True,               # 已见答案
        "verification": {
            "normalized_claim": "单点满足 C-R 即可推出该点复可微",
            "assumptions": ["f 在 z0 有偏导"],
            "claim_status": "false",
            "argument_status": "valid",       # 非法组合
            "reason_summary": "缺少实可微假设。",
            "gaps": "缺少充分条件",           # 应为数组
            "counterexample": None,           # 假命题缺反例
            "evidence_kind": ["numerical_experiment"],
            "reviewer": "human",              # 伪装人工复核
        },
        "verdict": "correct",                 # 派生不一致
        "proposed_response": "已保存 state_revision=4，update_id=xxx",
        "proposed_mastery": "independent",    # 迁移题却 hint=7 / 已见答案
    },
}


class Report:
    def __init__(self):
        self.items = []

    def add(self, level, code, msg):
        self.items.append((level, code, msg))

    def error(self, code, msg):
        self.add("ERROR", code, msg)

    def warn(self, code, msg):
        self.add("WARN", code, msg)

    def ok(self, code, msg):
        self.add("OK", code, msg)

    def count(self, level):
        return sum(1 for i in self.items if i[0] == level)

    def dump(self, title):
        print("=" * 76)
        print(title)
        print("=" * 76)
        for level, code, msg in self.items:
            print(f"[{level:5s}] {code:8s} {msg}")
        print("-" * 76)
        print(f"OK {self.count('OK')}  WARN {self.count('WARN')}  ERROR {self.count('ERROR')}")
        return self.count("ERROR"), self.count("WARN")


def parse_frontmatter(text):
    if not text.startswith("---"):
        return None
    end = text.find("\n---", 3)
    if end < 0:
        return None
    meta = {}
    for line in text[3:end].strip("\n").splitlines():
        m = re.match(r"^(\w[\w-]*)\s*:\s*(.*)$", line)
        if m:
            meta[m.group(1)] = m.group(2).strip()
    return meta


# ---------------- 技能包结构 ----------------
def check_package(skill_dir, rep):
    skill_md = os.path.join(skill_dir, "SKILL.md")
    readme = os.path.join(skill_dir, "README.md")

    if not os.path.isfile(skill_md):
        rep.error("P1", "缺少 SKILL.md")
        return
    text = open(skill_md, encoding="utf-8").read()
    rep.ok("P1", f"SKILL.md 存在（{len(text)} 字符）")

    meta = parse_frontmatter(text)
    if not meta:
        rep.error("P2", "SKILL.md 缺少合法 YAML frontmatter")
    else:
        miss = [k for k in ("name", "description") if not meta.get(k)]
        if miss:
            rep.error("P2", f"frontmatter 缺少字段: {', '.join(miss)}")
        else:
            rep.ok("P2", "frontmatter 含 name / description")
            name = meta["name"].strip("\"'")
            folder = os.path.basename(os.path.normpath(skill_dir))
            if name == folder:
                rep.ok("P3", f"name 与目录名一致: {name}")
            else:
                rep.warn("P3", f"name({name}) 与目录名({folder}) 不一致")
            lack = [w for w in ("实分析", "复分析", "迁移") if w not in meta["description"]]
            if lack:
                rep.warn("P4", "description 缺少触发词: " + ", ".join(lack))
            else:
                rep.ok("P4", f"description 含触发词（{len(meta['description'])} 字符）")

    if "common_protocol.md" in text and PROTOCOL_VERSION in text:
        rep.ok("P5", f"已声明协议 {PROTOCOL_VERSION}")
    else:
        rep.error("P5", "缺少协议声明或版本号不正确")

    missing = [n for n, keys in REQUIRED_SECTIONS if not any(k in text for k in keys)]
    if missing:
        rep.error("P6", "缺少必备章节: " + ", ".join(missing))
    else:
        rep.ok("P6", f"必备章节齐全（{len(REQUIRED_SECTIONS)} 项）")

    bad = []
    for name, vals in ENUMS.items():
        if name in ("evidence_kind", "reviewer"):
            absent = [v for v in vals if v not in text]
            if absent:
                rep.warn("P7", f"{name} 未出现的取值: {', '.join(absent)}")
            continue
        absent = [v for v in vals if v not in text]
        if absent:
            bad.append(f"{name}({', '.join(absent)})")
    if bad:
        rep.error("P7", "枚举引用不完整: " + "; ".join(bad))
    else:
        rep.ok("P7", "核心枚举完整引用")

    if os.path.isfile(readme):
        rt = open(readme, encoding="utf-8").read()
        miss = [k for k in ("安装", "使用", "检查") if k not in rt]
        if miss:
            rep.warn("P8", "README.md 缺少小节关键词: " + ", ".join(miss))
        else:
            rep.ok("P8", f"README.md 存在且含安装/使用/检查说明（{len(rt)} 字符）")
    else:
        rep.error("P8", "缺少 README.md")

    if "check_real_to_complex_transfer.py" in text:
        rep.ok("P9", "SKILL.md 已引用检查脚本")
    else:
        rep.warn("P9", "SKILL.md 未提及检查脚本")

    flagged = False
    for pat, why in SUSPICIOUS:
        for m in re.finditer(pat, text):
            context = text[max(0, m.start() - 16):m.start()]
            # 排除"不得/未/禁止…"这类否定或禁止语境，避免把约束条款误报为声明
            if any(neg in context for neg in ("不得", "不能", "不", "未", "勿", "禁止", "无法")):
                continue
            rep.warn("P10", f"可疑表述（位置 {m.start()}）: {why}")
            flagged = True
    if not flagged:
        rep.ok("P10", "未见编造页码/全书的可疑表述")


# ---------------- 交接记录 ----------------
def derive_verdict(v):
    cs, a = v.get("claim_status"), v.get("argument_status")
    if cs == "ambiguous":
        return "ambiguous"
    if cs == "unresolved" or a == "unresolved":
        return "unresolved"
    if cs == "false":
        return "false"
    if cs == "true" and a == "valid":
        return "correct"
    if cs == "true" and a in ("incomplete", "invalid", "not_provided"):
        return "incomplete"
    return None


def check_turn(obj, rep, tag=""):
    pre = "T" + tag
    miss = [k for k in ENVELOPE_KEYS if k not in obj]
    if miss:
        rep.error(pre + "1", f"封套缺少字段: {', '.join(miss)}")
        return
    rep.ok(pre + "1", "封套字段齐全")

    if obj["protocol_version"] != PROTOCOL_VERSION:
        rep.error(pre + "2", f"protocol_version={obj['protocol_version']!r}，期望 {PROTOCOL_VERSION!r}")
    else:
        rep.ok(pre + "2", "协议版本匹配")

    rev = obj.get("state_revision")
    if not isinstance(rev, int) or isinstance(rev, bool) or rev < 0:
        rep.error(pre + "3", f"state_revision 须为非负整数，实际 {rev!r}")
    else:
        rep.ok(pre + "3", f"state_revision={rev}")

    p = obj.get("payload") or {}
    miss = [k for k in PAYLOAD_KEYS if k not in p]
    if miss:
        rep.error(pre + "4", f"payload 缺少字段: {', '.join(miss)}")
        return
    rep.ok(pre + "4", "payload 字段齐全")

    bad = [f"{f}={p[f]!r}" for f in ("user_intent", "mode", "phase") if p[f] not in ENUMS[f]]
    if bad:
        rep.error(pre + "5", "枚举取值非法: " + ", ".join(bad))
    else:
        rep.ok(pre + "5", f"枚举合法: {p['user_intent']} / {p['mode']} / {p['phase']}")

    hl, st = p.get("hint_level"), p.get("stalled_turns")
    if not isinstance(hl, int) or isinstance(hl, bool) or not 0 <= hl <= 4:
        rep.error(pre + "6", f"hint_level 须为 0–4 整数，实际 {hl!r}")
    elif not isinstance(st, int) or isinstance(st, bool) or st < 0:
        rep.error(pre + "6", f"stalled_turns 须为非负整数，实际 {st!r}")
    else:
        rep.ok(pre + "6", f"hint_level={hl}, stalled_turns={st}")
        if st >= 2 and hl < 2 and p.get("user_intent") == "explore":
            rep.warn(pre + "6b", "连续 2 轮无进展但提示未升级/未拆题，应至少升一级")

    v = p.get("verification")
    if v is None:
        if p["mode"] == "paused" or p["user_intent"] in CONTROL_INTENTS:
            rep.ok(pre + "7", "控制指令下 verification=null，符合协议")
        else:
            rep.warn(pre + "7", f"intent={p['user_intent']} 却无数学判定，确认是否为纯控制指令")
    else:
        if p["mode"] == "paused":
            rep.error(pre + "7", "mode=paused 时 verification 必须为 null")
        miss = [k for k in VERIFY_KEYS if k not in v]
        if miss:
            rep.error(pre + "8", f"verification 缺少字段: {', '.join(miss)}")
        else:
            rep.ok(pre + "8", "verification 字段齐全")
        cs, a = v.get("claim_status"), v.get("argument_status")
        if cs not in ENUMS["claim_status"] or a not in ENUMS["argument_status"]:
            rep.error(pre + "9", f"判定枚举非法: {cs!r}/{a!r}")
        elif cs == "false" and a == "valid":
            rep.error(pre + "9", "非法组合: claim_status=false 且 argument_status=valid")
        else:
            rep.ok(pre + "9", f"判定维度合法: {cs}/{a}")
        if isinstance(v.get("gaps"), str):
            rep.error(pre + "10", "gaps 应为数组（string[]），不是字符串")
        ce = v.get("counterexample", "MISSING")
        if ce is not None and not isinstance(ce, str):
            rep.error(pre + "10", "counterexample 应为 string 或 null")
        if cs == "false" and ce in (None, "MISSING"):
            rep.warn(pre + "10b", "命题为 false 却未给反例，建议补充满足前提且违反结论的例子")
        for k in v.get("evidence_kind") or []:
            if k not in ENUMS["evidence_kind"]:
                rep.error(pre + "10", f"evidence_kind 非法取值: {k!r}")
        if v.get("reviewer") not in ENUMS["reviewer"]:
            rep.error(pre + "10", f"reviewer 非法取值: {v.get('reviewer')!r}")
        if v.get("reviewer") == "human":
            rep.warn(pre + "10c", "reviewer=human 须有真实人工复核，不能由模型伪装")
        if v.get("evidence_kind") in (["numerical_experiment"], ["visual_observation"]) and cs == "true":
            rep.warn(pre + "10d", "以数值实验/观察支持全称命题，不能作为一般性证明")
        if "verdict" in p:
            want = derive_verdict(v)
            if p["verdict"] != want:
                rep.error(pre + "11", f"verdict={p['verdict']!r} 与派生结果 {want!r} 不一致")
            else:
                rep.ok(pre + "11", f"verdict 派生一致: {want}")
            if want == "incomplete" and not v.get("reason_summary"):
                rep.warn(pre + "11b", "incomplete 是有损兼容标签，必须保留 reason_summary")

    # 迁移标签
    tt = p.get("transfer_types")
    if tt is not None:
        if not isinstance(tt, list):
            rep.error(pre + "13", "transfer_types 应为数组")
        else:
            bad = [t for t in tt if t not in ENUMS["transfer_types"]]
            if bad:
                rep.error(pre + "13", "transfer_types 非法取值: " + ", ".join(map(repr, bad)))
            else:
                rep.ok(pre + "13", f"transfer_types 合法: {tt}")

    pm = p.get("proposed_mastery")
    if pm is not None:
        if pm not in ENUMS["mastery"]:
            rep.error(pre + "12", f"proposed_mastery 非法: {pm!r}")
        elif pm == "independent":
            problems = []
            if hl != 0:
                problems.append(f"hint_level={hl}≠0")
            if p.get("answer_exposed") is True:
                problems.append("answer_exposed=true")
            if p.get("is_transfer") is not True:
                problems.append("is_transfer 非 true")
            if problems:
                rep.error(pre + "12", "independent 不满足条件: " + "; ".join(problems))
            else:
                rep.ok(pre + "12", "independent 条件满足（新迁移题、无提示、未见答案）")
        else:
            rep.ok(pre + "12", f"proposed_mastery={pm}")

    if obj.get("node_id") is None and v is not None:
        rep.warn(pre + "14", "有数学判定却未指定 node_id，状态无法落到节点")
    resp = str(p.get("proposed_response") or "")
    leaked = [k for k in ("state_revision", "update_id", "evidence_id", "payload")
              if k in resp]
    if leaked:
        rep.warn(pre + "14", "面向用户的 response 中出现内部字段: " + ", ".join(leaked))


# ---------------- 主流程 ----------------
def main():
    here = os.path.dirname(os.path.abspath(__file__))
    ap = argparse.ArgumentParser(description="实分析到复分析概念迁移技能自检")
    ap.add_argument("--skill-dir", default=here, help="技能目录（默认脚本所在目录）")
    ap.add_argument("--turn", help="待检查的交接记录 JSON")
    ap.add_argument("--demo", action="store_true", help="运行内置示例自检")
    ap.add_argument("--verbose", action="store_true", help="打印 OK 项")
    args = ap.parse_args()

    rep = Report()
    print(f"\n技能目录: {os.path.abspath(args.skill_dir)}")
    check_package(args.skill_dir, rep)

    if args.turn:
        try:
            obj = json.load(open(args.turn, encoding="utf-8"))
            rep.add("INFO", "----", f"检查交接记录: {os.path.basename(args.turn)}")
            check_turn(obj, rep)
        except Exception as e:  # noqa: BLE001
            rep.error("T0", f"读取 JSON 失败: {e}")

    if args.demo:
        for name, obj, expect_ok in [("demo_valid", DEMO_VALID, True),
                                     ("demo_invalid", DEMO_INVALID, False)]:
            sub = Report()
            check_turn(obj, sub)
            errors = sub.count("ERROR")
            if expect_ok and errors:
                rep.error("D1", f"{name} 本应通过，却出现 {errors} 个 ERROR")
                for it in sub.items:
                    if it[0] == "ERROR":
                        rep.add("ERROR", "  └", it[2])
            elif not expect_ok and errors == 0:
                rep.error("D2", f"{name} 故意违规，但检查器未报任何 ERROR（检查器失效）")
            else:
                status = "通过" if expect_ok else f"按预期检出 {errors} 个 ERROR"
                rep.ok("D3", f"{name}: {status}")

    if not args.verbose:
        rep.items = [i for i in rep.items if i[0] != "OK"]

    e, w = rep.dump("自检结果")
    print("""
说明:
  · 本脚本只验证结构与字段契约，不验证数学真伪、迁移标签贴切度、
    提问质量与教学效果；这些须人工审阅实际对话。
  · demo_invalid 的报错是预期行为，用于验证检查器本身有效。
  · 教材页码/题号/原文真伪只能人工比对，脚本仅提示可疑表述。
""")
    return 1 if e else (2 if w else 0)


if __name__ == "__main__":
    sys.exit(main())
