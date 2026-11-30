#!/usr/bin/env python3
"""数学观点与证明检验（verifier）1.1：协议交接的结构/一致性检查，不验证数学真伪。

检查范围：封套与路由、verification 对象、verdict 派生（协议 6.2 全组合）、
反例前提约束、证据类型与审阅来源、重审关联、模块越权字段；
文件层另核对同版本协议副本的版本行、关键标记与 SHA-256 基线。
不检查：数学真伪、reason_summary 是否真的支撑判定、反例是否真实有效、
资料出处真实性、rubric 达标、教学效果、协议全文的教学正确性。
"""
import argparse
import copy
import hashlib
import json
import re
import sys
from pathlib import Path

VERSION = '0.1.0-draft'
# 实测 common_protocol.md：21012 字节，UTF-8 无 BOM，LF；与参考基线一致
SOURCE_SHA = '8719ef47c67e5d65ac9db4dde85d3a639811a8392c374703e151343d2a96c475'
NAME = 'math-viewpoint-proof-verification'
SKILL = '数学观点与证明检验_skill.md'
README = '数学观点与证明检验_readme.md'
CHECK = '数学观点与证明检验_check.py'

# 用 tuple 而非 set：字段可能是不可哈希的错误类型，in 判断不应抛异常
CLAIMS = ('true', 'false', 'ambiguous', 'unresolved')
ARGS = ('valid', 'incomplete', 'invalid', 'not_provided', 'unresolved')
VERDICTS = ('correct', 'incomplete', 'false', 'ambiguous', 'unresolved')
INTENTS = ('explore', 'hint', 'explain', 'example', 'visualize', 'change_task',
           'skip', 'pause', 'progress', 'challenge', 'resume')
KINDS = ('definition_argument', 'counterexample', 'symbolic_computation',
         'numerical_experiment', 'visual_observation', 'source_checked', 'formal_check')
REVIEWERS = ('model', 'human', 'formal_tool')
TRANSFER = ('preserved', 'modified', 'fails', 'strengthened', 'mixed', 'unknown')
STEP_STATUS = ('ok', 'gap', 'invalid', 'unchecked')
COND_STATUS = ('satisfied', 'missing', 'violated', 'unknown')
DISPOSITIONS = ('assessed', 'skipped', 'rechecked', 'out_of_scope')
SOFT_EVIDENCE = ('numerical_experiment', 'visual_observation')
CONTROL = ('hint', 'explain', 'example', 'visualize', 'change_task',
           'skip', 'pause', 'progress', 'resume')
SECTIONS = ('协议声明', '职责与边界', '输入', '输出', '命题规范化', '双维度判定',
            '量词与极限检验', '实到复迁移检验', '反例检验', '假设与条件核对',
            '证据与审阅来源', '质疑与重审', '不判定与范围外', '硬约束', '自检清单',
            '自动检查', '协议原文核对')
EXT_FIELDS = ('extension_version', 'disposition', 'skip_reason', 'claim_scope',
              'normalized_claim_candidates', 'assumptions_checked', 'transfer_type',
              'reasoning_steps', 'counterexample_check', 'review_basis',
              'unresolved_reason', 'recheck_of', 'human_attestation',
              'out_of_scope', 'reviewer_note')
SCOPE_KEYS = ('objects', 'domain', 'quantifiers', 'parameters')


def derive(v):
    """协议 6.2：双维度判定派生 verdict，与 dialogue / learner_state 保持一致。"""
    if v is None:
        return None
    c, a = v.get('claim_status'), v.get('argument_status')
    if c == 'ambiguous':
        return 'ambiguous'
    if c == 'unresolved' or a == 'unresolved':
        return 'unresolved'
    if c == 'false':
        return 'false'
    return 'correct' if a == 'valid' else 'incomplete'


def is_int(x, low=0, high=None):
    return type(x) is int and x >= low and (high is None or x <= high)


def is_str(x):
    return isinstance(x, str) and bool(x.strip())


def strs(x, nonempty=False):
    return (isinstance(x, list) and all(is_str(t) for t in x)
            and (not nonempty or bool(x)))


def text_or_none(x):
    return x is None or is_str(x)


# ---------- verification 对象（协议第 6 节） ----------

def _verification_errors(v):
    if v is None:
        return []
    if not isinstance(v, dict):
        return ['verification应为对象或null']
    e = []
    for k in ('normalized_claim', 'reason_summary'):
        if not is_str(v.get(k)):
            e.append(k + '必须为非空文本')
    for k in ('assumptions', 'gaps', 'evidence_kind'):
        if not strs(v.get(k)):
            e.append(k + '必须为字符串数组')
    if v.get('claim_status') not in CLAIMS:
        e.append('claim_status无效')
    if v.get('argument_status') not in ARGS:
        e.append('argument_status无效')
    if v.get('claim_status') == 'false' and v.get('argument_status') == 'valid':
        e.append('false不得搭配valid')
    if 'counterexample' not in v or not text_or_none(v.get('counterexample')):
        e.append('counterexample应为文本或null')
    if isinstance(v.get('evidence_kind'), list) and any(k not in KINDS for k in v['evidence_kind']):
        e.append('evidence_kind无效')
    if v.get('reviewer') not in REVIEWERS:
        e.append('reviewer无效')
    return e


def verification_errors(v):
    try:
        return _verification_errors(v)
    except (TypeError, KeyError, AttributeError):
        return ['verification含错误字段类型']


# ---------- 扩展对象 ----------

def _ext_errors(x, v, p, m):
    e = []
    for k in EXT_FIELDS:
        if k not in x:
            e.append('缺少verifier_v1.' + k)
    if x.get('extension_version') != '1.0':
        e.append('extension_version应为1.0')
    disp = x.get('disposition')
    if disp not in DISPOSITIONS:
        e.append('disposition无效')

    sc = x.get('claim_scope')
    if not isinstance(sc, dict) or set(sc) != set(SCOPE_KEYS) \
            or any(not strs(sc.get(k)) for k in SCOPE_KEYS):
        e.append('claim_scope应为{objects,domain,quantifiers,parameters}四个字符串数组')
    if not strs(x.get('normalized_claim_candidates')):
        e.append('normalized_claim_candidates应为字符串数组')
    if x.get('transfer_type') not in TRANSFER:
        e.append('transfer_type无效')

    ac = x.get('assumptions_checked')
    if not isinstance(ac, list):
        e.append('assumptions_checked应为数组')
    else:
        for i, row in enumerate(ac):
            if not isinstance(row, dict) or not is_str(row.get('condition')) \
                    or row.get('status') not in COND_STATUS \
                    or not isinstance(row.get('note'), str):
                e.append('assumptions_checked[%d]格式或状态无效' % i)
    rs = x.get('reasoning_steps')
    if not isinstance(rs, list):
        e.append('reasoning_steps应为数组')
    else:
        for i, row in enumerate(rs):
            if not isinstance(row, dict) or not is_str(row.get('step')) \
                    or row.get('status') not in STEP_STATUS \
                    or not isinstance(row.get('note'), str):
                e.append('reasoning_steps[%d]格式或状态无效' % i)

    cc = x.get('counterexample_check')
    if cc is not None:
        if not isinstance(cc, dict) or set(cc) != {'constructed', 'satisfies_premises',
                                                   'refutes_conclusion', 'note'}:
            e.append('counterexample_check字段不匹配')
        else:
            if type(cc.get('constructed')) is not bool:
                e.append('counterexample_check.constructed应为布尔值')
            for k in ('satisfies_premises', 'refutes_conclusion'):
                if type(cc.get(k)) is not bool and cc.get(k) != 'unknown':
                    e.append('counterexample_check.' + k + '应为布尔值或unknown')
            if not isinstance(cc.get('note'), str):
                e.append('counterexample_check.note应为文本')
    if not strs(x.get('review_basis')):
        e.append('review_basis应为字符串数组')
    if not text_or_none(x.get('unresolved_reason')):
        e.append('unresolved_reason应为文本或null')
    if not text_or_none(x.get('skip_reason')):
        e.append('skip_reason应为文本或null')
    rc = x.get('recheck_of')
    if rc is not None and (not isinstance(rc, dict) or set(rc) != {'turn_id', 'summary'}
                           or not is_str(rc.get('turn_id')) or not is_str(rc.get('summary'))):
        e.append('recheck_of应为{turn_id,summary}或null')
    ha = x.get('human_attestation')
    if ha is not None and (not isinstance(ha, dict) or set(ha) != {'source', 'reviewer_id'}
                           or not is_str(ha.get('source')) or not is_str(ha.get('reviewer_id'))):
        e.append('human_attestation应为{source,reviewer_id}或null')
    if type(x.get('out_of_scope')) is not bool:
        e.append('out_of_scope应为布尔值')
    if not is_str(x.get('reviewer_note')):
        e.append('reviewer_note须写明审阅者身份与局限')

    # ---- 处置与判定的一致性 ----
    if disp == 'skipped':
        if v is not None or p.get('verdict') is not None:
            e.append('skipped必须无verification、无verdict')
        if not is_str(x.get('skip_reason')):
            e.append('skipped须填写skip_reason')
    else:
        if v is None:
            e.append('非skipped须给出verification')
        if x.get('skip_reason') is not None:
            e.append('非skipped时skip_reason应为null')
    if disp == 'rechecked':
        if not isinstance(rc, dict):
            e.append('重审须回显recheck_of')
    elif rc is not None:
        e.append('非重审时recheck_of应为null')
    if x.get('out_of_scope') is True and disp != 'out_of_scope':
        e.append('范围外须使用out_of_scope处置')
    if disp == 'out_of_scope' and x.get('out_of_scope') is not True:
        e.append('out_of_scope处置须置out_of_scope=true')
    if x.get('out_of_scope') is True and isinstance(v, dict):
        if v.get('claim_status') != 'unresolved' or v.get('argument_status') != 'unresolved':
            e.append('范围外内容须双unresolved，不强行评分')

    # ---- 数学检验规则的结构约束 ----
    if isinstance(v, dict):
        c, a = v.get('claim_status'), v.get('argument_status')
        if c == 'false':
            if not is_str(v.get('counterexample')) and not (isinstance(v.get('gaps'), list) and v['gaps']):
                e.append('claim_status=false须给出反例或写明否定理由')
            if isinstance(cc, dict) and cc.get('constructed') is True \
                    and cc.get('satisfies_premises') is not True:
                e.append('反例未核对满足全部前提，不得据此判false')
        if isinstance(cc, dict) and cc.get('constructed') is True \
                and not is_str(v.get('counterexample')):
            e.append('已构造反例时counterexample不得为空')
        if a == 'valid':
            if c != 'true':
                e.append('valid只能搭配true')
            if isinstance(v.get('gaps'), list) and v['gaps']:
                e.append('valid时gaps须为空')
            if not isinstance(rs, list) or not rs \
                    or any(not isinstance(s, dict) or s.get('status') != 'ok' for s in rs):
                e.append('valid时所有核验步骤须为ok且至少一步')
            kinds = v.get('evidence_kind')
            if isinstance(kinds, list) and not [k for k in kinds if k not in SOFT_EVIDENCE]:
                e.append('数值或图形实验不能单独支撑valid')
        if c == 'ambiguous':
            if not isinstance(x.get('normalized_claim_candidates'), list) \
                    or len(x['normalized_claim_candidates']) < 2:
                e.append('ambiguous须列出至少两种解释')
            if a == 'valid':
                e.append('ambiguous不得搭配valid')
        if c == 'unresolved' or a == 'unresolved':
            if not is_str(x.get('unresolved_reason')):
                e.append('unresolved须填写unresolved_reason与查证路径')
        elif x.get('unresolved_reason') is not None:
            e.append('非unresolved时unresolved_reason应为null')
        if disp in ('assessed', 'rechecked'):
            if not isinstance(x.get('review_basis'), list) or not x['review_basis']:
                e.append('已判定须给出review_basis')
            if isinstance(sc, dict) and not (sc.get('objects') or sc.get('domain')):
                e.append('已判定须写出对象或定义域')
            if not isinstance(x.get('normalized_claim_candidates'), list) \
                    or not x['normalized_claim_candidates']:
                e.append('已判定须给出规范化命题')
        rev = v.get('reviewer')
        kinds = v.get('evidence_kind') if isinstance(v.get('evidence_kind'), list) else []
        if rev == 'human' and not isinstance(ha, dict):
            e.append('reviewer=human须附human_attestation')
        if rev != 'human' and ha is not None:
            e.append('非人工审阅不得附human_attestation')
        if 'formal_check' in kinds and rev != 'formal_tool':
            e.append('evidence_kind含formal_check时reviewer须为formal_tool')
        if rev == 'formal_tool' and 'formal_check' not in kinds:
            e.append('reviewer=formal_tool时evidence_kind须含formal_check')
    return e


# ---------- 输出消息校验 ----------

def _validate(m):
    if not isinstance(m, dict):
        return ['消息必须为对象']
    e = []
    if m.get('protocol_version') != VERSION:
        e.append('协议版本不匹配')
    for k in ('session_id', 'turn_id'):
        if not is_str(m.get(k)):
            e.append(k + '缺失或为空')
    for k in ('node_id', 'task_id'):
        if k not in m or (m[k] is not None and not is_str(m[k])):
            e.append(k + '应为文本或null')
    if not is_int(m.get('state_revision')):
        e.append('state_revision应为非负整数')
    if m.get('source_module') != 'verifier':
        e.append('输出source_module必须为verifier')
    if m.get('target_module') not in ('orchestrator', 'dialogue'):
        e.append('输出target_module应为orchestrator或dialogue')
    p = m.get('payload')
    if not isinstance(p, dict):
        return e + ['payload必须为对象']
    for k in ('user_intent', 'user_message', 'verification', 'verdict',
              'review_notes', 'persisted', 'extensions'):
        if k not in p:
            e.append('缺少payload.' + k)
    for bad in ('proposed_mastery', 'mastery', 'response', 'state_update',
                'hint_level', 'evidence'):
        if bad in p:
            e.append('检验模块不得输出' + bad)
    if p.get('user_intent') not in INTENTS:
        e.append('user_intent无效')
    if not is_str(p.get('user_message')):
        e.append('user_message不得为空')
    if not strs(p.get('review_notes')):
        e.append('review_notes应为字符串数组')
    if p.get('persisted') is not False:
        e.append('检验模块不得声称持久化')
    v = p.get('verification')
    ve = verification_errors(v)
    e.extend(ve)
    if not ve and p.get('verdict') != derive(v):
        e.append('verdict与双维度判定不一致（须按协议6.2派生）')
    if v is not None and (m.get('node_id') is None or m.get('task_id') is None):
        e.append('数学判定必须关联节点与任务')
    ext = p.get('extensions')
    x = (ext or {}).get('verifier_v1') if isinstance(ext, dict) else None
    if not isinstance(x, dict):
        return e + ['缺少extensions.verifier_v1']
    e.extend(_ext_errors(x, v, p, m))
    return e


def validate(m):
    try:
        return _validate(m)
    except (TypeError, KeyError, AttributeError):
        return ['消息含错误字段类型']


def check_pair(i, o):
    e = validate(o)
    if not isinstance(i, dict) or not isinstance(o, dict):
        return e + ['输入输出均须为对象']
    if i.get('target_module') != 'verifier':
        e.append('输入目标不是verifier')
    if i.get('source_module') not in ('orchestrator', 'dialogue', 'curriculum'):
        e.append('输入来源应为orchestrator/dialogue/curriculum')
    for k in ('protocol_version', 'session_id', 'turn_id', 'node_id', 'task_id', 'state_revision'):
        if k not in i or i.get(k) != o.get(k):
            e.append('过期或不匹配字段：' + k)
    ip, op = i.get('payload'), o.get('payload')
    if not isinstance(ip, dict) or not isinstance(op, dict):
        return e + ['输入payload无效']
    for k in ('user_message', 'user_intent'):
        if k not in ip or ip.get(k) != op.get(k):
            e.append('检验输出覆盖了输入：' + k)
    try:
        req = ((ip.get('extensions') or {}).get('verifier_v1') or {}).get('request')
        res = (op.get('extensions') or {}).get('verifier_v1') or {}
        if isinstance(req, dict) and isinstance(req.get('recheck_of'), dict):
            if not isinstance(res.get('recheck_of'), dict) \
                    or res['recheck_of'].get('turn_id') != req['recheck_of'].get('turn_id'):
                e.append('重审未回显原turn_id')
    except (AttributeError, TypeError):
        e.append('输入输出扩展字段类型错误')
    return e


# ---------- 示例构造 ----------

NOTE = '由模型按定义与推导独立检验；非形式化证明器，重要结论需数学教师复核。'


def make_env(node='CA-DER-001', task='DER-002', turn='turn-012',
             intent='explore', message='（示例学生作答）', session='demo-session', rev=0):
    return {'protocol_version': VERSION, 'session_id': session, 'turn_id': turn,
            'node_id': node, 'task_id': task, 'source_module': 'orchestrator',
            'target_module': 'verifier', 'state_revision': rev,
            'payload': {'user_intent': intent, 'user_message': message,
                        'verification': None, 'verdict': None,
                        'extensions': {'verifier_v1': {
                            'extension_version': '1.0',
                            'request': {'claim_source': 'student_answer',
                                        'original_claim': message,
                                        'context': {'rubric': [], 'confirmed_assumptions': [],
                                                    'known_counterexamples': [], 'seen_examples': []},
                                        'recheck_of': None, 'allow_tools': False}}}}}


def make_verification(norm, reason, claim='true', arg='valid', assumptions=None,
                      gaps=None, ce=None, kinds=None, reviewer='model'):
    return {'normalized_claim': norm, 'assumptions': assumptions or [],
            'claim_status': claim, 'argument_status': arg, 'reason_summary': reason,
            'gaps': gaps or [], 'counterexample': ce,
            'evidence_kind': kinds if kinds is not None else ['definition_argument'],
            'reviewer': reviewer}


def step(text, status='ok', note=''):
    return {'step': text, 'status': status, 'note': note}


def cond(text, status='satisfied', note=''):
    return {'condition': text, 'status': status, 'note': note}


def base_output(env, disp='assessed'):
    return {
        'protocol_version': VERSION, 'session_id': env['session_id'],
        'turn_id': env['turn_id'], 'node_id': env['node_id'], 'task_id': env['task_id'],
        'source_module': 'verifier', 'target_module': 'orchestrator',
        'state_revision': env['state_revision'],
        'payload': {
            'user_intent': env['payload']['user_intent'],
            'user_message': env['payload']['user_message'],
            'verification': None, 'verdict': None, 'review_notes': [], 'persisted': False,
            'extensions': {'verifier_v1': {
                'extension_version': '1.0', 'disposition': disp, 'skip_reason': None,
                'claim_scope': {'objects': [], 'domain': [], 'quantifiers': [], 'parameters': []},
                'normalized_claim_candidates': [], 'assumptions_checked': [],
                'transfer_type': 'unknown', 'reasoning_steps': [],
                'counterexample_check': None, 'review_basis': [], 'unresolved_reason': None,
                'recheck_of': None, 'human_attestation': None, 'out_of_scope': False,
                'reviewer_note': NOTE}}}}


def sample(kind='correct'):
    """人工标注的期望判定示例，不是模型真实判定结果。"""
    env = make_env()
    m = base_output(env, 'assessed')
    p, x = m['payload'], m['payload']['extensions']['verifier_v1']
    x['claim_scope'] = {'objects': ['f(z)=z^2', 'z0', 'h'],
                        'domain': ['z0∈C', 'h∈C且h≠0'],
                        'quantifiers': ['任取z0', '任取非零复增量h'],
                        'parameters': ['|h|→0']}
    x['review_basis'] = ['复导数定义（差商沿所有复增量趋于同一极限）', '按定义核对，未查证外部出处']
    x['transfer_type'] = 'modified'
    x['assumptions_checked'] = [cond('h为任意非零复增量'), cond('z0为任意复数')]

    if kind == 'correct':
        v = make_verification('f(z)=z^2在任意z0处复可微，导数2z0',
                              '差商=2z0+h，误差模|h|→0，覆盖所有复增量')
        x['normalized_claim_candidates'] = [v['normalized_claim']]
        x['reasoning_steps'] = [step('写出一般复增量h的差商'), step('化简为2z0+h'),
                                step('用|h|→0控制误差')]
        p['review_notes'] = ['结论与论证均成立；可给新迁移题，是否独立掌握由learner_state依证据决定']
    elif kind == 'incomplete':
        v = make_verification('f(z)=z^2在任意z0处复可微',
                              '学生只检验了实轴与虚轴两条路径，未处理一般复增量',
                              arg='incomplete', gaps=['须覆盖任意复增量h，而非有限条路径'])
        x['normalized_claim_candidates'] = [v['normalized_claim']]
        x['reasoning_steps'] = [step('两轴差商计算', 'ok'), step('一般复增量论证', 'gap', '缺失')]
        p['review_notes'] = ['结论成立但论证不完整；指向复导数定义，不把教师侧推导计入学生论证']
    elif kind == 'false':
        v = make_verification('f(z)=z̄在0处复可微且导数为1',
                              '沿实轴h=t差商为1，但沿h=it差商为-1，极限不存在',
                              claim='false', arg='invalid',
                              gaps=['复导数要求所有复增量趋零时差商同极限'],
                              ce='取h=it（t∈R, t→0），差商=conj(h)/h=-1，与实轴结果1不同',
                              kinds=['counterexample', 'definition_argument'])
        x['normalized_claim_candidates'] = [v['normalized_claim']]
        x['reasoning_steps'] = [step('实轴差商计算', 'ok'), step('虚轴差商计算', 'ok'),
                                step('由两路径不同否定极限存在', 'ok')]
        x['assumptions_checked'] = [cond('h为任意非零复增量', 'violated', '学生只用实增量')]
        x['counterexample_check'] = {'constructed': True, 'satisfies_premises': True,
                                     'refutes_conclusion': True,
                                     'note': 'h=it满足h≠0且|h|→0，落在定义允许的增量内'}
        p['review_notes'] = ['结论不成立；反例满足全部前提，可引导补出完整结论']
    elif kind == 'ambiguous':
        v = make_verification('（命题对象未定）最大模原理说明f在区域内部取最大值',
                              '“f取最大值”对复值函数无定义；若指|f|则需非常数全纯与连通开集',
                              claim='ambiguous', arg='not_provided')
        x['normalized_claim_candidates'] = ['若指|f|：连通开集上非常数全纯时|f|无内部最大值',
                                            '若指f本身：复值无排序，命题无意义']
        x['transfer_type'] = 'fails'
        x['reasoning_steps'] = [step('识别“最大值”所指对象', 'unchecked', '须先澄清')]
        x['assumptions_checked'] = [cond('区域连通且开', 'unknown'), cond('非常数全纯', 'unknown')]
        p['review_notes'] = ['先澄清对象与定义域，不据此升降掌握']
    elif kind == 'unresolved':
        v = make_verification('某级数一致收敛性待查证的逐项求导主张',
                              '缺少收敛性条件与定理出处，当前无法核验',
                              claim='unresolved', arg='unresolved',
                              gaps=['需确认紧集上一致收敛或相应定理条件'])
        x['normalized_claim_candidates'] = [v['normalized_claim']]
        x['reasoning_steps'] = [step('尝试核对收敛条件', 'unchecked')]
        x['unresolved_reason'] = '需读取定理原文核对一致收敛条件后再判；暂停依赖该结论的推进'
        p['review_notes'] = ['查证，不强行评分']
    elif kind == 'skipped':
        env = make_env(intent='pause', message='先暂停')
        m = base_output(env, 'skipped')
        x = m['payload']['extensions']['verifier_v1']
        x['skip_reason'] = '纯控制请求pause，不产生数学判定；未处理观点留待后续'
        x['transfer_type'] = 'unknown'
        m['payload']['review_notes'] = ['无判定；由dialogue给出进度摘要']
    elif kind == 'rechecked':
        m = sample('correct')
        x = m['payload']['extensions']['verifier_v1']
        x['disposition'] = 'rechecked'
        x['recheck_of'] = {'turn_id': 'turn-009', 'summary': '旧判定：仅验两轴，true/incomplete'}
        x['review_basis'].append('重审：学生补出一般增量论证，完整重跑定义与量词核对')
        m['payload']['review_notes'] = ['重审后判定为true/valid；旧结果不静默改写']
    elif kind == 'out_of_scope':
        v = make_verification('多复变中某推广结论', '超出首版一元复分析范围，未核验',
                              claim='unresolved', arg='unresolved')
        m = base_output(env, 'out_of_scope')
        x = m['payload']['extensions']['verifier_v1']
        x['claim_scope'] = {'objects': ['C^n上的全纯函数'], 'domain': ['C^n (n≥2)'],
                            'quantifiers': [], 'parameters': []}
        x['normalized_claim_candidates'] = [v['normalized_claim']]
        x['reasoning_steps'] = [step('识别课程范围', 'unchecked')]
        x['review_basis'] = ['首版范围限定为一元复分析']
        x['unresolved_reason'] = '多复变函数论超出首版范围，不强行评分'
        x['out_of_scope'] = True
        m['payload']['verification'] = v
        m['payload']['verdict'] = 'unresolved'
        m['payload']['review_notes'] = ['范围外；建议后续课程或教师复核']
    else:
        raise ValueError(kind)

    if kind not in ('skipped', 'out_of_scope', 'rechecked'):
        p['verification'] = v
        p['verdict'] = derive(v)
    return m


def make_input(env, recheck_of=None):
    msg = copy.deepcopy(env)
    if recheck_of:
        msg['payload']['extensions']['verifier_v1']['request']['recheck_of'] = recheck_of
        msg['payload']['extensions']['verifier_v1']['request']['claim_source'] = 'recheck'
    return msg


# ---------- 内置场景 ----------

LABELS = {
    'correct': '正确：z²一般增量证明 → true/valid',
    'incomplete': '不完整：只验两轴 → true/incomplete',
    'false': '错误：z̄沿实轴得1 → false/invalid + 反例',
    'ambiguous': '歧义：最大模原理对象未明 → ambiguous',
    'unresolved': '未确定：定理条件待查证 → unresolved',
    'skipped': '跳过的纯暂停请求 → 无判定',
    'rechecked': '重审：补出一般增量 → 回显turn_id',
    'out_of_scope': '范围外：多复变 → 双unresolved',
}

MUTATIONS = [
    ('谎称已持久化', 'correct', lambda m: m['payload'].update(persisted=True)),
    ('越权输出学生回复', 'correct', lambda m: m['payload'].update(response='你答对了')),
    ('越权输出掌握状态', 'correct', lambda m: m['payload'].update(proposed_mastery='supported')),
    ('越权提交证据', 'correct', lambda m: m['payload'].update(evidence={})),
    ('输出路由错误', 'correct', lambda m: m.update(source_module='dialogue')),
    ('state_revision为布尔', 'correct', lambda m: m.update(state_revision=True)),
    ('false搭配valid', 'correct', lambda m: m['payload']['verification'].update(claim_status='false')),
    ('valid却留缺口', 'correct', lambda m: m['payload']['verification'].update(gaps=['尚缺一步'])),
    ('valid含未核验步骤', 'correct',
     lambda m: m['payload']['extensions']['verifier_v1']['reasoning_steps'].append(step('某步', 'gap'))),
    ('valid只靠数值实验', 'correct',
     lambda m: m['payload']['verification'].update(evidence_kind=['numerical_experiment'])),
    ('冒称人工审阅', 'correct', lambda m: m['payload']['verification'].update(reviewer='human')),
    ('冒称形式化工具', 'correct', lambda m: m['payload']['verification'].update(reviewer='formal_tool')),
    ('formal_check却非formal_tool', 'correct',
     lambda m: (m['payload']['verification'].update(evidence_kind=['formal_check']),
                m['payload']['verification'].update(reviewer='model'))),
    ('缺少审阅局限声明', 'correct',
     lambda m: m['payload']['extensions']['verifier_v1'].update(reviewer_note='')),
    ('缺少review_basis', 'correct',
     lambda m: m['payload']['extensions']['verifier_v1'].update(review_basis=[])),
    ('构造反例却留空文本', 'correct',
     lambda m: m['payload']['extensions']['verifier_v1'].update(
         counterexample_check={'constructed': True, 'satisfies_premises': True,
                               'refutes_conclusion': True, 'note': ''})),
    ('反例未满足前提却判false', 'false',
     lambda m: m['payload']['extensions']['verifier_v1']['counterexample_check'].update(
         satisfies_premises=False)),
    ('反例判false却无依据', 'false',
     lambda m: (m['payload']['verification'].update(counterexample=None),
                m['payload']['verification'].update(gaps=[]))),
    ('verdict不按6.2派生', 'incomplete', lambda m: m['payload'].update(verdict='correct')),
    ('歧义只给一种解释', 'ambiguous',
     lambda m: m['payload']['extensions']['verifier_v1']['normalized_claim_candidates'].pop()),
    ('歧义却判valid', 'ambiguous',
     lambda m: m['payload']['verification'].update(argument_status='valid')),
    ('未确定却不写原因', 'unresolved',
     lambda m: m['payload']['extensions']['verifier_v1'].update(unresolved_reason=None)),
    ('已判定却无规范化命题', 'correct',
     lambda m: m['payload']['extensions']['verifier_v1'].update(normalized_claim_candidates=[])),
    ('暂停却给出判定', 'skipped',
     lambda m: m['payload'].update(verification=make_verification('x', 'y'), verdict='correct')),
    ('暂停却不写原因', 'skipped',
     lambda m: m['payload']['extensions']['verifier_v1'].update(skip_reason=None)),
    ('非暂停却无判定', 'correct', lambda m: m['payload'].update(verification=None)),
    ('范围外却强行评分', 'out_of_scope',
     lambda m: m['payload']['verification'].update(claim_status='true', argument_status='valid')),
    ('重审未回显关联', 'rechecked',
     lambda m: m['payload']['extensions']['verifier_v1'].update(recheck_of=None)),
    ('非重审却带重审关联', 'correct',
     lambda m: m['payload']['extensions']['verifier_v1'].update(
         recheck_of={'turn_id': 'turn-009', 'summary': 'x'})),
    ('数学判定未关联节点', 'correct', lambda m: m.update(node_id=None)),
    ('错误JSON字段类型', 'correct', lambda m: m['payload'].update(user_intent=[])),
    ('非法transfer_type', 'correct',
     lambda m: m['payload']['extensions']['verifier_v1'].update(transfer_type='magic')),
    ('非法步骤状态', 'correct',
     lambda m: m['payload']['extensions']['verifier_v1']['reasoning_steps'][0].update(status='maybe')),
    ('claim_scope缺字段', 'correct',
     lambda m: m['payload']['extensions']['verifier_v1'].update(claim_scope={'objects': []})),
]


def self_test():
    out = []

    def ck(name, cond, detail=''):
        out.append({'name': name, 'passed': bool(cond), 'detail': detail})

    for kind, label in LABELS.items():
        errs = validate(sample(kind))
        ck('合法示例 / ' + label, not errs, '；'.join(errs))
    for name, kind, fn in MUTATIONS:
        m = sample(kind)
        fn(m)
        ck('负例拒绝 / ' + name, bool(validate(m)))
    for x in (None, [], {}, {'payload': None}):
        ck('负例拒绝 / 非消息对象', bool(validate(x)))

    # 协议 6.2：覆盖 claim_status 4 种 × argument_status 5 种的全部组合。
    # false+valid 是矛盾组合，由 verification_errors 单独拒绝；此处只测派生值。
    for c in CLAIMS:
        for a in ARGS:
            if c == 'ambiguous':
                want = 'ambiguous'
            elif c == 'unresolved' or a == 'unresolved':
                want = 'unresolved'
            elif c == 'false':
                want = 'false'
            elif a == 'valid':
                want = 'correct'
            else:
                want = 'incomplete'
            ck('6.2派生表 / ' + c + '+' + a,
               derive({'claim_status': c, 'argument_status': a}) == want)
    ck('6.2派生 / null', derive(None) is None)

    env = make_env()
    good = sample('correct')
    ck('合法交接 / verifier→orchestrator', not check_pair(make_input(env), good),
       str(check_pair(make_input(env), good)))
    stale = copy.deepcopy(good)
    stale['state_revision'] = 7
    ck('过期revision被拒绝', bool(check_pair(make_input(env), stale)))
    bad = copy.deepcopy(good)
    bad['payload']['user_message'] = '被改写过的学生原话'
    ck('覆盖学生原话被拒绝', bool(check_pair(make_input(env), bad)))
    bad2 = copy.deepcopy(good)
    bad2['target_module'] = 'learner_state'
    ck('输出路由越权被拒绝', bool(check_pair(make_input(env), bad2)))

    env_r = make_env()
    rec = sample('rechecked')
    req = {'turn_id': 'turn-009', 'prior_summary': '旧判定', 'objection': '我补了一般增量'}
    ck('重审关联一致', not check_pair(make_input(env_r, req), rec),
       str(check_pair(make_input(env_r, req), rec)))
    ck('重审未回显被拒绝', bool(check_pair(make_input(env_r, req), sample('correct'))))
    return out


# ---------- 文件检查 ----------

def find_protocol(root, explicit=None):
    """协议路径由宿主提供；未指定时按根目录 → references/ 顺序查找。"""
    if explicit is not None:
        return explicit
    for p in (root / 'common_protocol.md', root / 'references' / 'common_protocol.md'):
        if p.is_file():
            return p
    return root / 'common_protocol.md'


def files(root, protocol):
    errors, warnings, info = [], [], []
    sk = root / 'SKILL.md'
    if not sk.is_file():
        sk = root / SKILL
    for p in (sk, root / README, root / CHECK):
        if not p.is_file():
            errors.append('缺少文件：' + str(p))
    if errors:
        info.append('文件层未完成：缺少配套文件')
        return errors, warnings, info
    s = sk.read_text(encoding='utf-8')
    rt = (root / README).read_text(encoding='utf-8')
    if not re.match(r'\A---\nname: ' + re.escape(NAME) + r'\ndescription: .+\n---', s):
        errors.append('技能frontmatter不符：name应为' + NAME)
    if VERSION not in s:
        errors.append('技能缺少协议版本声明')
    if '不得猜测字段含义' not in s:
        errors.append('技能缺少协议第12节要求的逐字声明')
    for sec in SECTIONS:
        if sec not in s:
            errors.append('技能缺少章节：' + sec)
    for word in ('安装', '使用', '检查', '人工验收', '不覆盖', '协议原文核对'):
        if word not in rt:
            errors.append('README缺少说明：' + word)
    if CHECK not in s:
        errors.append('技能正文未引用检查脚本')
    for text, label in ((s, '技能'), (rt, 'README')):
        if re.search(r'第\s*\d+\s*页', text):
            errors.append(label + '疑似编造教材页码')
        if '已逐页核对' in text:
            errors.append(label + '出现「已逐页核对」式表述')
    if not protocol.is_file():
        warnings.append('未找到共同协议 ' + str(protocol)
                        + '；请把 common_protocol.md 放入同目录或 references/，或用 --protocol 指定。'
                        + '本次仅完成三件套结构检查，未做协议标记与基线比对。')
        info.append('未核对：协议文件缺失')
    else:
        try:
            raw = protocol.read_bytes()
            t = raw.decode('utf-8')
            sha = hashlib.sha256(raw).hexdigest()
            version_ok = bool(re.search(r'版本[：:]\s*' + re.escape(VERSION) + r'(?:\s|$)', t))
            if not version_ok:
                warnings.append('协议版本行未匹配 ' + VERSION + '，请人工确认')
            missing = [k for k in ('claim_status', 'argument_status',
                                   'state_revision', 'verification') if k not in t]
            for k in missing:
                warnings.append('协议缺少标记：' + k)
            matched = sha == SOURCE_SHA
            if not matched:
                warnings.append('协议字节与基线不同；同版本不保证语义相同，请人工审阅差异')
            info.append({'path': str(protocol), 'version': VERSION,
                         'bytes': len(raw), 'sha256': sha,
                         'version_line_matched': version_ok,
                         'missing_markers': missing,
                         'baseline_matched': matched})
        except (OSError, UnicodeError) as exc:
            warnings.append('协议读取失败：' + str(exc))
            info.append('未核对：协议读取失败')
    return errors, warnings, info


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--root', type=Path, default=Path(__file__).resolve().parent)
    ap.add_argument('--protocol', type=Path, help='共同协议路径')
    ap.add_argument('--message', type=Path, help='检查一条本模块输出消息')
    ap.add_argument('--input', type=Path, help='配合--message检查关联与未覆盖字段')
    ap.add_argument('--self-test', action='store_true', help='只跑内置结构与一致性场景')
    ap.add_argument('--demo', action='store_true', help='内置场景 + 文件检查')
    ap.add_argument('--example', type=Path, help='写入合法输出样例；拒绝覆盖已有文件')
    ap.add_argument('--verbose', action='store_true')
    a = ap.parse_args()
    if a.input and not a.message:
        ap.error('--input需要--message')
    result = {'ok': False, 'errors': [], 'warnings': []}
    try:
        if a.example:
            with a.example.open('x', encoding='utf-8') as f:
                json.dump(sample('correct'), f, ensure_ascii=False, indent=2)
        if a.self_test or a.demo:
            tests = self_test()
            result['tests'] = tests
            result['ok'] = all(t['passed'] for t in tests)
            if a.demo:
                errs, warns, pinfo = files(a.root, find_protocol(a.root, a.protocol))
                result['errors'], result['warnings'], result['protocol_check'] = errs, warns, pinfo
                result['ok'] = result['ok'] and not errs
        else:
            errs, warns, pinfo = files(a.root, find_protocol(a.root, a.protocol))
            result['errors'], result['warnings'], result['protocol_check'] = errs, warns, pinfo
            if a.message:
                out = json.loads(a.message.read_text(encoding='utf-8'))
                if a.input:
                    result['errors'] = errs + check_pair(
                        json.loads(a.input.read_text(encoding='utf-8')), out)
                else:
                    result['errors'] = errs + validate(out)
            result['ok'] = not result['errors']
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as exc:
        result = {'ok': False, 'errors': [str(exc)], 'warnings': []}
    result['scope'] = ('仅结构与字段契约；不验证数学真伪、reason_summary是否支撑判定、'
                       '反例是否真实有效、资料出处真实性、rubric达标、真实存储或教学效果')
    if a.verbose and 'tests' in result:
        for t in result['tests']:
            print(('PASS ' if t['passed'] else 'FAIL ') + t['name']
                  + (' | ' + t['detail'] if t['detail'] else ''), file=sys.stderr)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result['ok'] else 1


if __name__ == '__main__':
    sys.exit(main())
