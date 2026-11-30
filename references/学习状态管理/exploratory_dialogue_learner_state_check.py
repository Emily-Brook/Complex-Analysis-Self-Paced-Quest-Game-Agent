#!/usr/bin/env python3
"""学习状态管理（learner_state）检查器：结构、封套、状态机与幂等，不验证数学真伪。"""
import argparse
import copy
import hashlib
import json
import re
import sys
from datetime import datetime
from pathlib import Path

VERSION = '0.1.0-draft'
SOURCE_SHA = '8719ef47c67e5d65ac9db4dde85d3a639811a8392c374703e151343d2a96c475'
NAME = 'exploratory-dialogue-learner-state'
SKILL = 'exploratory_dialogue_learner_state_skill.md'
README = 'exploratory_dialogue_learner_state_readme.md'
CHECK = 'exploratory_dialogue_learner_state_check.py'

MASTERY = ('unknown', 'exploring', 'supported', 'independent', 'needs-review')
LEVEL = {'unknown': 0, 'exploring': 1, 'needs-review': 1, 'supported': 2, 'independent': 3}
CLAIMS = ('true', 'false', 'ambiguous', 'unresolved')
ARGS = ('valid', 'incomplete', 'invalid', 'not_provided', 'unresolved')
KINDS = ('definition_argument', 'counterexample', 'symbolic_computation',
         'numerical_experiment', 'visual_observation', 'source_checked', 'formal_check')
INTENTS = ('explore', 'hint', 'explain', 'example', 'visualize', 'change_task',
           'skip', 'pause', 'progress', 'challenge', 'resume')
OPERATIONS = ('commit_evidence', 'correct_evidence', 'query', 'clear')
STATUSES = ('committed', 'no_change', 'idempotent_replay', 'rejected_stale',
            'rejected_invalid', 'rejected_unsupported', 'unknown_write', 'queried', 'cleared')
SCOPES = ('node', 'session', 'all')
CAUSES = ('none', 'typo', 'ambiguity', 'tool_fault', 'misconception')
NEXT_STEP = {
    'unknown': '先做一次诊断性尝试，暴露当前直觉',
    'exploring': '继续检验当前猜想，必要时换表征或主动找反例',
    'supported': '在未看过答案的新迁移题中独立完成论证',
    'independent': '进入后继节点或综合挑战，保持间隔复习',
    'needs-review': '回看定义与关键反例，再做一次同类判定',
}


def is_int(x, low=0, high=None):
    return type(x) is int and x >= low and (high is None or x <= high)


def is_str(x):
    return isinstance(x, str) and bool(x.strip())


def strs(x):
    return isinstance(x, list) and all(is_str(t) for t in x)


# ---------- 协议对象校验 ----------

def _verification_errors(v):
    if not isinstance(v, dict):
        return ['verification必须为对象']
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
    if 'counterexample' not in v or (v['counterexample'] is not None and not is_str(v['counterexample'])):
        e.append('counterexample应为文本或null')
    if isinstance(v.get('evidence_kind'), list):
        if any(k not in KINDS for k in v['evidence_kind']):
            e.append('evidence_kind取值无效')
    if v.get('reviewer') not in ('model', 'human', 'formal_tool'):
        e.append('reviewer无效')
    return e


def verification_errors(v):
    try:
        return _verification_errors(v)
    except (TypeError, KeyError, AttributeError):
        return ['verification含错误字段类型']


def _iso_ok(s):
    try:
        return datetime.fromisoformat(s.replace('Z', '+00:00')).utcoffset() is not None
    except (ValueError, TypeError, AttributeError):
        return False


def _evidence_errors(ev, env):
    if not isinstance(ev, dict):
        return ['evidence必须为对象']
    e = []
    for k in ('evidence_id', 'summary'):
        if not is_str(ev.get(k)):
            e.append('证据缺少' + k)
    for k in ('node_id', 'task_id', 'turn_id'):
        if not is_str(ev.get(k)):
            e.append('证据缺少' + k)
        elif ev.get(k) != env.get(k):
            e.append('证据关联不匹配：' + k)
    if not is_int(ev.get('max_hint_level'), 0, 4):
        e.append('max_hint_level应为0–4整数')
    for k in ('answer_exposed', 'is_transfer'):
        if type(ev.get(k)) is not bool:
            e.append(k + '应为布尔值')
    if not isinstance(ev.get('verification'), dict):
        e.append('证据缺少判定对象')
    else:
        e.extend(verification_errors(ev['verification']))
    if 'created_at' not in ev:
        e.append('证据缺少created_at')
    elif ev['created_at'] is not None and not _iso_ok(ev['created_at']):
        e.append('created_at须为带时区ISO 8601或null')
    return e


def evidence_errors(ev, env):
    try:
        return _evidence_errors(ev, env)
    except (TypeError, KeyError, AttributeError):
        return ['证据含错误字段类型']


def evidence_level(ev, rubric_ok):
    """单条证据可支撑的最高等级；None 表示不参与状态判断。"""
    v = ev.get('verification')
    if not isinstance(v, dict):
        return None
    if v.get('claim_status') in ('ambiguous', 'unresolved') or v.get('argument_status') == 'unresolved':
        return None
    if v.get('claim_status') != 'true' or v.get('argument_status') != 'valid':
        return 'exploring'
    if (ev.get('is_transfer') is True and ev.get('answer_exposed') is False
            and ev.get('max_hint_level') == 0 and rubric_ok):
        return 'independent'
    return 'supported'


def independent_ok(ev, req):
    v = ev['verification']
    r = req.get('rubric') or {}
    return (ev.get('is_transfer') is True
            and ev.get('answer_exposed') is False
            and ev.get('max_hint_level') == 0
            and req.get('hint_level') == 0
            and v.get('claim_status') == 'true'
            and v.get('argument_status') == 'valid'
            and r.get('checked') is True
            and r.get('reviewer') in ('model', 'human'))


# ---------- 状态存储（内存模拟，非真实持久化） ----------

def new_state():
    return {'revision': 0, 'nodes': {}, 'evidence': {}, 'rubric': {},
            'corrections': [], 'applied': {}}


def node_view(st, node):
    n = st['nodes'].get(node)
    if not n:
        return {'node_id': node, 'mastery': 'unknown', 'evidence_ids': [],
                'misconceptions': [], 'next_step': None, 'updated_at': None}
    return {'node_id': node, 'mastery': n['mastery'],
            'evidence_ids': list(n['evidence_ids']),
            'misconceptions': [m['reason'] for m in n['misconceptions'] if m.get('resolved_at') is None],
            'next_step': n['next_step'], 'updated_at': n['updated_at']}


def recompute(st, node):
    n = st['nodes'].get(node)
    if not n:
        return 'unknown'
    best = None
    for eid in n['evidence_ids']:
        lv = evidence_level(st['evidence'][eid], st['rubric'].get(eid) is True)
        if lv and (best is None or LEVEL[lv] > LEVEL[best]):
            best = lv
    if best is None:
        return 'unknown'
    open_mis = [m for m in n['misconceptions'] if m.get('resolved_at') is None]
    if open_mis and best != 'independent':
        return 'needs-review'
    return best


def _base(st, req, status, prev):
    return {'extension_version': '1.0', 'update_id': req.get('update_id'),
            'update_status': status, 'previous_revision': prev, 'new_revision': st['revision'],
            'node_state': None, 'changes': [], 'corrections': [], 'rejected_reason': None,
            'storage': {'kind': 'memory', 'confirmed': False},
            'external_history_deleted': False}


def _reject(st, req, prev, status, reason):
    r = _base(st, req, status, prev)
    r['rejected_reason'] = reason
    return st, r


def _get_node(st, node, now):
    return st['nodes'].setdefault(node, {'mastery': 'unknown', 'evidence_ids': [],
                                         'misconceptions': [], 'next_step': None,
                                         'updated_at': now})


def _decide(before, want, cand, v, req, ok_independent):
    if want == before:
        return 'committed', None
    if (v.get('claim_status') in ('ambiguous', 'unresolved')
            or v.get('argument_status') == 'unresolved'):
        return 'rejected_unsupported', '判定为ambiguous/unresolved，不得据此升降掌握'
    if want == 'needs-review':
        if req.get('failure_cause') != 'misconception' or not is_str(req.get('reason')):
            return 'rejected_unsupported', 'needs-review应记录failure_cause=misconception并写明理由'
        return 'committed', None
    if LEVEL[want] < LEVEL[before]:
        return 'rejected_unsupported', '未确认概念误解或未更正证据时不得降级'
    if want == 'independent' and not ok_independent:
        return 'rejected_unsupported', 'independent需新迁移题、未看答案、全程无提示、true/valid且rubric已审'
    if LEVEL[want] > LEVEL[cand]:
        return 'rejected_unsupported', '现有证据最多支撑到' + cand
    return 'committed', None


def apply_update(state, env, req, now):
    """纯函数：返回(新状态, result)。now为带时区ISO字符串。"""
    st = copy.deepcopy(state)
    prev = st['revision']
    op = req.get('operation')
    if op not in OPERATIONS:
        return _reject(st, req, prev, 'rejected_invalid', 'operation非法')
    if req.get('extension_version') != '1.0':
        return _reject(st, req, prev, 'rejected_invalid', 'extension_version应为1.0')
    if not is_str(req.get('update_id')):
        return _reject(st, req, prev, 'rejected_invalid', '缺少update_id')
    uid = req['update_id']
    if uid in st['applied']:
        r = copy.deepcopy(st['applied'][uid])
        r['update_status'] = 'idempotent_replay'
        return st, r
    if not is_int(req.get('expected_revision')) or req['expected_revision'] != prev:
        return _reject(st, req, prev, 'rejected_stale',
                       'expected_revision与当前%s不一致，请重读后重新评估' % prev)

    node = env.get('node_id')
    if op in ('commit_evidence', 'correct_evidence') and not is_str(node):
        return _reject(st, req, prev, 'rejected_invalid', '本操作要求可解析的node_id')

    if op == 'query':
        r = _base(st, req, 'queried', prev)
        r['node_state'] = node_view(st, node) if is_str(node) else None
        return st, r

    if op == 'clear':
        scope = req.get('scope')
        if scope not in SCOPES:
            return _reject(st, req, prev, 'rejected_invalid', 'clear需要scope=node/session/all')
        if not is_str(req.get('reason')):
            return _reject(st, req, prev, 'rejected_invalid', 'clear需要清除理由')
        removed = 0
        if scope == 'node':
            n = st['nodes'].pop(node, None)
            if n:
                removed = len(n['evidence_ids'])
            for eid in [k for k, v in st['evidence'].items() if v.get('node_id') == node]:
                st['evidence'].pop(eid, None)
                st['rubric'].pop(eid, None)
        else:
            removed = len(st['evidence'])
            st['nodes'].clear()
            st['evidence'].clear()
            st['rubric'].clear()
        if not removed:
            r = _base(st, req, 'no_change', prev)
            r['node_state'] = node_view(st, node) if is_str(node) else None
            return st, r
        st['revision'] += 1
        r = _base(st, req, 'cleared', prev)
        r['node_state'] = node_view(st, node) if is_str(node) else None
        r['changes'] = [{'kind': 'cleared', 'evidence_id': None,
                         'mastery_before': None, 'mastery_after': None,
                         'note': '已清除%s条证据；仅限本模块保存的记录' % removed}]
        r['external_history_deleted'] = False
        st['applied'][uid] = copy.deepcopy(r)
        return st, r

    if op == 'correct_evidence':
        eid = req.get('correction_of')
        if not is_str(eid) or eid not in st['evidence']:
            return _reject(st, req, prev, 'rejected_invalid', 'correction_of未指向已存证据')
        if not is_str(req.get('reason')):
            return _reject(st, req, prev, 'rejected_invalid', '更正必须写明理由')
        ev = st['evidence'][eid]
        if ev.get('revoked'):
            r = _base(st, req, 'no_change', prev)
            r['node_state'] = node_view(st, node)
            return st, r
        n = _get_node(st, ev['node_id'], now)
        before = n['mastery']
        ev['revoked'] = True
        ev['revoked_reason'] = req['reason']
        n['evidence_ids'] = [i for i in n['evidence_ids'] if i != eid]
        st['corrections'].append({'correction_id': 'cor-' + uid, 'evidence_id': eid,
                                  'reason': req['reason'], 'created_at': now})
        after = recompute(st, ev['node_id'])
        n['mastery'] = after
        n['next_step'] = NEXT_STEP[after]
        n['updated_at'] = now
        st['revision'] += 1
        r = _base(st, req, 'committed', prev)
        r['node_state'] = node_view(st, ev['node_id'])
        r['changes'] = [{'kind': 'evidence_revoked', 'evidence_id': eid,
                         'mastery_before': before, 'mastery_after': after,
                         'note': '撤销效力后按剩余证据重算'}]
        r['corrections'] = [dict(st['corrections'][-1])]
        st['applied'][uid] = copy.deepcopy(r)
        return st, r

    # commit_evidence
    ev = req.get('evidence')
    errs = evidence_errors(ev, env)
    if errs:
        return _reject(st, req, prev, 'rejected_invalid', '；'.join(errs))
    want = req.get('proposed_mastery')
    if want not in MASTERY:
        return _reject(st, req, prev, 'rejected_invalid', 'proposed_mastery非法')
    hint = req.get('hint_level', 4)
    if not is_int(hint, 0, 4):
        return _reject(st, req, prev, 'rejected_invalid', 'hint_level应为0–4整数')
    rubric = req.get('rubric')
    if rubric is not None:
        if not isinstance(rubric, dict) or type(rubric.get('checked')) is not bool \
                or rubric.get('reviewer') not in ('model', 'human'):
            return _reject(st, req, prev, 'rejected_invalid', 'rubric应为{checked:bool, reviewer}')

    eid = ev['evidence_id']
    old = st['evidence'].get(eid)
    if old is not None:
        if {k: v for k, v in old.items() if k not in ('revoked', 'revoked_reason')} == ev:
            r = _base(st, req, 'no_change', prev)
            r['node_state'] = node_view(st, node)
            return st, r
        return _reject(st, req, prev, 'rejected_invalid', 'evidence_id已存在且内容不同，不得覆盖历史证据')

    n = _get_node(st, node, now)
    before = n['mastery']
    base_lv = recompute(st, node)
    lv = evidence_level(ev, (rubric or {}).get('checked') is True)
    cand = base_lv
    if lv and LEVEL[lv] > LEVEL.get(cand, -1):
        cand = lv
    ok_ind = independent_ok(ev, req)
    status, reason = _decide(before, want, cand, ev['verification'], req, ok_ind)
    if status != 'committed':
        return _reject(st, req, prev, status, reason)

    st['evidence'][eid] = copy.deepcopy(ev)
    st['rubric'][eid] = (rubric or {}).get('checked') is True
    n['evidence_ids'].append(eid)
    v = ev['verification']
    if want == 'needs-review':
        n['misconceptions'].append({'reason': req['reason'], 'created_at': now, 'resolved_at': None})
    if v.get('claim_status') == 'true' and v.get('argument_status') == 'valid':
        for m in n['misconceptions']:
            if m.get('resolved_at') is None:
                m['resolved_at'] = now
    n['mastery'] = want
    n['next_step'] = NEXT_STEP[want]
    n['updated_at'] = now
    st['revision'] += 1

    note = '证据已记录，掌握未变'
    if LEVEL[want] > LEVEL[before]:
        note = '依据本证据升级'
        if want == 'supported' and ev.get('is_transfer') is not True and ev.get('max_hint_level') == 0:
            note = '有效但非迁移，记为支持下完成'
    r = _base(st, req, 'committed', prev)
    r['node_state'] = node_view(st, node)
    r['changes'] = [{'kind': 'evidence_added', 'evidence_id': eid,
                     'mastery_before': before, 'mastery_after': want, 'note': note}]
    st['applied'][uid] = copy.deepcopy(r)
    return st, r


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
        e.append('state_revision无效')
    if m.get('source_module') != 'learner_state' or m.get('target_module') != 'orchestrator':
        e.append('输出路由必须learner_state→orchestrator')
    p = m.get('payload')
    if not isinstance(p, dict):
        return e + ['payload必须为对象']
    for k in ('user_intent', 'verification', 'persisted', 'response', 'extensions'):
        if k not in p:
            e.append('缺少payload.' + k)
    if p.get('user_intent') not in INTENTS:
        e.append('user_intent无效')
    if type(p.get('persisted')) is not bool:
        e.append('persisted应为布尔值')
    resp = p.get('response')
    if not is_str(resp):
        e.append('response不得为空')
    else:
        for token in ('update_id', 'expected_revision', 'state_revision', 'claim_status', 'persisted'):
            if token in resp:
                e.append('response泄露内部字段：' + token)
    for bad in ('overall_score', 'total_score', 'score'):
        if bad in p:
            e.append('不得使用总体分数替代节点掌握：' + bad)
    ext = p.get('extensions')
    ls = ext.get('learner_state') if isinstance(ext, dict) else None
    if not isinstance(ls, dict):
        return e + ['缺少extensions.learner_state']
    if ls.get('extension_version') != '1.0':
        e.append('extension_version应为1.0')
    r = ls.get('result')
    if not isinstance(r, dict):
        return e + ['缺少extensions.learner_state.result']
    for k in ('update_id', 'update_status', 'previous_revision', 'new_revision',
              'node_state', 'changes', 'corrections', 'rejected_reason',
              'storage', 'external_history_deleted'):
        if k not in r:
            e.append('result缺少' + k)
    status = r.get('update_status')
    if status not in STATUSES:
        e.append('update_status无效')
    if not is_int(r.get('previous_revision')) or not is_int(r.get('new_revision')):
        e.append('revision应为非负整数')
    elif status in ('committed', 'cleared'):
        if r['new_revision'] != r['previous_revision'] + 1:
            e.append('写入成功必须使revision加1')
    elif r['new_revision'] != r['previous_revision']:
        e.append('%s不得改变revision' % status)
    stg = r.get('storage')
    if not isinstance(stg, dict) or stg.get('kind') not in ('memory', 'file', 'service') \
            or type(stg.get('confirmed')) is not bool:
        e.append('storage应为{kind,confirmed}')
    if type(r.get('external_history_deleted')) is not bool:
        e.append('external_history_deleted应为布尔值')
    elif r['external_history_deleted'] and status != 'cleared':
        e.append('仅清除操作可声明外部历史已删除')
    if p.get('persisted'):
        if status not in ('committed', 'cleared'):
            e.append('persisted=true仅适用于成功写入')
        if not (isinstance(stg, dict) and stg.get('confirmed') is True):
            e.append('persisted=true需storage.confirmed=true')
    if status.startswith('rejected') and not is_str(r.get('rejected_reason')):
        e.append('拒绝时必须给出可审阅理由')
    ns = r.get('node_state')
    if ns is not None:
        if not isinstance(ns, dict):
            e.append('node_state应为对象或null')
        else:
            for k in ('node_id', 'mastery', 'evidence_ids', 'misconceptions', 'next_step', 'updated_at'):
                if k not in ns:
                    e.append('node_state缺少' + k)
            if ns.get('mastery') not in MASTERY:
                e.append('node_state.mastery无效')
    if isinstance(r.get('changes'), list):
        for c in r['changes']:
            if not isinstance(c, dict) or 'kind' not in c:
                e.append('changes条目缺kind')
                break
    else:
        e.append('changes应为数组')
    if isinstance(r.get('corrections'), list):
        for c in r['corrections']:
            if not isinstance(c, dict) or not is_str(c.get('reason')):
                e.append('corrections条目缺理由')
                break
    else:
        e.append('corrections应为数组')
    if ns and ns.get('mastery') == 'independent' and not r.get('changes'):
        e.append('升为independent必须给出变更依据')
    if m.get('state_revision') != r.get('new_revision'):
        e.append('封套state_revision应等于result.new_revision')
    if p.get('verification') is not None and not verification_errors(p['verification']):
        changes = r.get('changes') if isinstance(r.get('changes'), list) else []
        upgraded = [c for c in changes if isinstance(c, dict)
                    and c.get('mastery_after') in ('supported', 'independent')
                    and c.get('mastery_before') != c.get('mastery_after')]
        if upgraded:
            v = p['verification']
            if v['claim_status'] != 'true' or v['argument_status'] != 'valid':
                e.append('判定未达true/valid却据此升级到supported/independent')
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
    if i.get('target_module') != 'learner_state':
        e.append('输入目标不是learner_state')
    if i.get('source_module') not in ('orchestrator', 'dialogue'):
        e.append('输入来源应为orchestrator或dialogue')
    for k in ('protocol_version', 'session_id', 'turn_id', 'node_id', 'task_id'):
        if k not in i or i.get(k) != o.get(k):
            e.append('关联字段不匹配：' + k)
    ip, op = i.get('payload'), o.get('payload')
    if not isinstance(ip, dict) or not isinstance(op, dict):
        return e + ['输入payload无效']
    if ip.get('verification') != op.get('verification'):
        e.append('输出覆盖了输入的verification')
    req = (ip.get('extensions') or {}).get('learner_state', {}).get('request')
    res = ((op.get('extensions') or {}).get('learner_state') or {}).get('result')
    if not isinstance(req, dict):
        return e + ['输入缺少extensions.learner_state.request']
    if not isinstance(res, dict):
        return e + ['输出缺少result']
    if req.get('update_id') != res.get('update_id'):
        e.append('update_id未回显')
    if req.get('expected_revision') != res.get('previous_revision'):
        e.append('previous_revision应等于expected_revision')
    if i.get('state_revision') != res.get('previous_revision'):
        e.append('输入读取版本与处理前版本不一致，疑似过期结果')
    return e


# ---------- 示例构造 ----------

def make_env(node='CA-DER-001', task='DER-002', turn='turn-008', rev=0,
             session='demo-session', intent='explore', verification=None):
    return {'protocol_version': VERSION, 'session_id': session, 'turn_id': turn,
            'node_id': node, 'task_id': task, 'source_module': 'orchestrator',
            'target_module': 'learner_state', 'state_revision': rev,
            'payload': {'user_intent': intent, 'user_message': '（示例）', 'verification': verification}}


def make_evidence(env, eid='ev-1', claim='true', arg='valid', hint=0,
                  transfer=False, exposed=False, summary='一般增量差商论证',
                  created='2026-11-04T21:50:00+08:00'):
    v = {'normalized_claim': 'f(z)=z^2在每一点复可微',
         'assumptions': ['z0为任意复数', 'h为非零复增量'],
         'claim_status': claim, 'argument_status': arg,
         'reason_summary': '差商化为2z0+h，随h趋零而趋2z0',
         'gaps': [] if arg == 'valid' else ['尚需覆盖一般复增量'],
         'counterexample': None, 'evidence_kind': ['definition_argument'],
         'reviewer': 'model'}
    return {'evidence_id': eid, 'node_id': env['node_id'], 'task_id': env['task_id'],
            'turn_id': env['turn_id'], 'summary': summary, 'max_hint_level': hint,
            'answer_exposed': exposed, 'is_transfer': transfer,
            'verification': v, 'created_at': created}


def make_request(uid, rev, op='commit_evidence', evidence=None, want=None,
                 hint=0, rubric=None, reason=None, correction_of=None,
                 scope=None, cause='none'):
    req = {'extension_version': '1.0', 'update_id': uid, 'expected_revision': rev,
           'operation': op, 'evidence': evidence, 'proposed_mastery': want,
           'hint_level': hint, 'failure_cause': cause, 'rubric': rubric,
           'reason': reason, 'correction_of': correction_of, 'scope': scope}
    return req


def make_message(env, req, result, response='已记录的进度。', persisted=False):
    return {'protocol_version': VERSION, 'session_id': env['session_id'],
            'turn_id': env['turn_id'], 'node_id': env['node_id'], 'task_id': env['task_id'],
            'source_module': 'learner_state', 'target_module': 'orchestrator',
            'state_revision': result['new_revision'],
            'payload': {'user_intent': env['payload']['user_intent'],
                        'verification': env['payload']['verification'],
                        'persisted': persisted, 'response': response,
                        'extensions': {'learner_state': {'extension_version': '1.0',
                                                         'result': result}}}}


def make_input(env, req):
    msg = {k: env[k] for k in ('protocol_version', 'session_id', 'turn_id', 'node_id',
                               'task_id', 'source_module', 'target_module', 'state_revision')}
    msg['payload'] = dict(env['payload'])
    msg['payload']['extensions'] = {'learner_state': {'extension_version': '1.0', 'request': req}}
    return msg


# ---------- 内置场景 ----------

def demo():
    out = []

    def check(name, cond, detail=''):
        out.append({'name': name, 'passed': bool(cond), 'detail': detail})

    now = '2026-11-04T21:50:00+08:00'
    st = new_state()
    env = make_env()

    # 1 只验两轴：true/incomplete → exploring
    e1 = make_evidence(env, 'ev-1', arg='incomplete', summary='只验了两条坐标轴')
    r1 = make_request('u-001', 0, evidence=e1, want='exploring')
    st, res1 = apply_update(st, env, r1, now)
    check('1 只验两轴进入exploring',
          res1['update_status'] == 'committed' and res1['node_state']['mastery'] == 'exploring'
          and st['revision'] == 1, res1['update_status'])

    # 2 提示H2后完成：true/valid → supported
    env['state_revision'] = st['revision']
    e2 = make_evidence(env, 'ev-2', hint=2, summary='H2子目标后补出一般增量论证')
    r2 = make_request('u-002', 1, evidence=e2, want='supported', hint=2)
    st, res2 = apply_update(st, env, r2, now)
    check('2 支持下完成进入supported',
          res2['update_status'] == 'committed' and res2['node_state']['mastery'] == 'supported'
          and st['revision'] == 2, res2['update_status'])

    # 3 新迁移题、无提示、未看答案、rubric已审 → independent
    env['state_revision'] = st['revision']
    e3 = make_evidence(env, 'ev-3', transfer=True, exposed=False, summary='新迁移题z^3独立论证')
    r3 = make_request('u-003', 2, evidence=e3, want='independent', hint=0,
                      rubric={'checked': True, 'reviewer': 'model'})
    st, res3 = apply_update(st, env, r3, now)
    check('3 独立迁移进入independent',
          res3['update_status'] == 'committed' and res3['node_state']['mastery'] == 'independent'
          and st['revision'] == 3, res3['update_status'])
    msg3 = make_message(env, r3, res3)
    check('3b 输出消息通过校验', not validate(msg3), str(validate(msg3)))
    check('3c 输入输出配对一致', not check_pair(make_input(env, r3), msg3))

    # 4 同一update_id重放 → 幂等
    st, res4 = apply_update(st, env, copy.deepcopy(r3), now)
    check('4 重复update_id幂等',
          res4['update_status'] == 'idempotent_replay' and st['revision'] == 3,
          res4['update_status'])

    # 5 过期版本 → 拒绝
    stale = make_request('u-004', 1, evidence=make_evidence(env, 'ev-4'), want='supported', hint=2)
    st, res5 = apply_update(st, env, stale, now)
    check('5 过期revision被拒绝',
          res5['update_status'] == 'rejected_stale' and st['revision'] == 3,
          res5['update_status'])

    # 6 更正误判证据 → 重算降级
    env['state_revision'] = st['revision']
    r6 = make_request('u-006', 3, op='correct_evidence', reason='该题与课堂例题等价，不构成迁移',
                      correction_of='ev-3')
    st, res6 = apply_update(st, env, r6, now)
    check('6 更正后重算降级',
          res6['update_status'] == 'committed' and res6['node_state']['mastery'] == 'supported'
          and res6['corrections'] and st['revision'] == 4, res6['update_status'])

    # 7 升independent但没审rubric → 拒绝
    env['state_revision'] = st['revision']
    e7 = make_evidence(env, 'ev-7', transfer=True, summary='又一道迁移题')
    r7 = make_request('u-007', 4, evidence=e7, want='independent', hint=0)
    st, res7 = apply_update(st, env, r7, now)
    check('7 缺少rubric不得升independent',
          res7['update_status'] == 'rejected_unsupported' and st['revision'] == 4,
          res7['update_status'])

    # 8 ambiguous判定 → 不升降
    env['state_revision'] = st['revision']
    e8 = make_evidence(env, 'ev-8', claim='ambiguous', arg='unresolved', summary='题意含混')
    r8 = make_request('u-008', 4, evidence=e8, want='needs-review', cause='misconception',
                      reason='误以为C–R充分')
    st, res8 = apply_update(st, env, r8, now)
    check('8 ambiguous不得改状态',
          res8['update_status'] == 'rejected_unsupported' and st['revision'] == 4,
          res8['update_status'])

    # 9 笔误请求降级 → 拒绝
    env['state_revision'] = st['revision']
    e9 = make_evidence(env, 'ev-9', claim='false', arg='invalid', summary='笔误写错符号')
    r9 = make_request('u-009', 4, evidence=e9, want='exploring', cause='typo')
    st, res9 = apply_update(st, env, r9, now)
    check('9 笔误不得降级',
          res9['update_status'] == 'rejected_unsupported' and st['revision'] == 4,
          res9['update_status'])

    # 10 记录概念误解 → needs-review
    env['state_revision'] = st['revision']
    e10 = make_evidence(env, 'ev-10', claim='true', arg='invalid', summary='把单点C–R当作充分条件')
    r10 = make_request('u-010', 4, evidence=e10, want='needs-review', cause='misconception',
                       reason='把单点C–R当作复可微的充分条件')
    st, res10 = apply_update(st, env, r10, now)
    check('10 概念误解进入needs-review',
          res10['update_status'] == 'committed' and res10['node_state']['mastery'] == 'needs-review'
          and st['revision'] == 5, res10['update_status'])

    # 11 查询不改变版本
    env['state_revision'] = st['revision']
    r11 = make_request('u-011', 5, op='query')
    st, res11 = apply_update(st, env, r11, now)
    check('11 查询不改变revision',
          res11['update_status'] == 'queried' and st['revision'] == 5,
          res11['update_status'])

    # 12 清除记录
    env['state_revision'] = st['revision']
    r12 = make_request('u-012', 5, op='clear', scope='node', reason='用户要求删除本节点记录')
    st, res12 = apply_update(st, env, r12, now)
    check('12 清除后节点回到unknown',
          res12['update_status'] == 'cleared' and res12['node_state']['mastery'] == 'unknown'
          and res12['external_history_deleted'] is False and st['revision'] == 6,
          res12['update_status'])

    # 13 已supported时提交偏弱证据，状态保持但不误报
    st2, env2 = new_state(), make_env()
    rA = make_request('a-1', 0, evidence=make_evidence(env2, 'ev-a', hint=2), want='supported', hint=2)
    st2, resA = apply_update(st2, env2, rA, now)
    env2['state_revision'] = st2['revision']
    eB = make_evidence(env2, 'ev-b', arg='incomplete', summary='另一题只验两轴')
    rB = make_request('a-2', 1, evidence=eB, want='supported', hint=2)
    st2, resB = apply_update(st2, env2, rB, now)
    msgB = make_message(env2, rB, resB)
    msgB['payload']['verification'] = eB['verification']
    check('13 已supported时较弱证据不误报',
          not validate(msgB) and resB['node_state']['mastery'] == 'supported', str(validate(msgB)))

    # 14 消息层负例：谎称已持久化
    bad = make_message(env, r1, res1, persisted=True)
    check('14 谎称persisted被拒绝', bool(validate(bad)))
    bad2 = make_message(env, r1, res1, response='update_id=u-001 已处理')
    check('15 泄露内部字段被拒绝', bool(validate(bad2)))
    bad3 = copy.deepcopy(make_message(env, r3, res3))
    bad3['payload']['extensions']['learner_state']['result']['previous_revision'] = 99
    check('16 revision关系错误被拒绝', bool(validate(bad3)))
    bad4 = copy.deepcopy(make_message(env, r3, res3))
    bad4['payload']['verification'] = None
    inp4 = make_input(env, r3)
    inp4['payload']['verification'] = e3['verification']
    check('17 覆盖verification被拒绝', bool(check_pair(inp4, bad4)))
    return out


# ---------- 文件检查 ----------

SECTIONS = ('协议声明', '职责与边界', '输入', '输出', '证据校验', '掌握状态机',
            '重算与更正', '版本、幂等与故障', '记录生命周期', '硬约束', '自检清单', '自动检查')


def file_check(root, protocol):
    errors, warnings = [], []
    sk = root / SKILL
    if not sk.is_file():
        alt = root / 'SKILL.md'
        if alt.is_file():
            sk = alt
    for p in (sk, root / README, root / CHECK, protocol):
        if not p.is_file():
            errors.append('缺少文件：' + str(p))
    if errors:
        return errors, warnings
    s = sk.read_text(encoding='utf-8')
    r = root / README
    rt = r.read_text(encoding='utf-8')
    p = protocol.read_text(encoding='utf-8')
    if not re.match(r'\A---\nname: ' + re.escape(NAME) + r'\ndescription: .+\n---', s):
        errors.append('技能frontmatter不符：name应为' + NAME)
    if VERSION not in s or '版本：' + VERSION not in p:
        errors.append('协议版本声明不匹配')
    for sec in SECTIONS:
        if sec not in s:
            errors.append('技能缺少章节：' + sec)
    for word in ('安装', '使用', '检查', '人工验收', '不覆盖'):
        if word not in rt:
            errors.append('README缺少说明：' + word)
    if CHECK not in s:
        errors.append('技能正文未引用检查脚本')
    for text, label in ((s, '技能'), (rt, 'README')):
        if re.search(r'第\s*\d+\s*页', text):
            errors.append(label + '疑似编造教材页码')
        if '已逐页核对' in text:
            errors.append(label + '出现“已逐页核对”式表述')
    if hashlib.sha256(protocol.read_bytes()).hexdigest() != SOURCE_SHA:
        warnings.append('协议字节与基线不同；同版本不保证语义相同，请人工审阅差异')
    return errors, warnings


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--root', type=Path, default=Path(__file__).resolve().parent)
    ap.add_argument('--protocol', type=Path)
    ap.add_argument('--message', type=Path, help='检查一条本模块输出消息')
    ap.add_argument('--input', type=Path, help='配合--message检查关联与判定未被覆盖')
    ap.add_argument('--demo', action='store_true', help='文件检查 + 内置状态机场景')
    ap.add_argument('--self-test', action='store_true', help='只跑内置状态机场景')
    ap.add_argument('--example', type=Path, help='写入合法输出样例；拒绝覆盖')
    ap.add_argument('--verbose', action='store_true')
    a = ap.parse_args()
    if a.input and not a.message:
        ap.error('--input需要--message')
    result = {'ok': False, 'errors': [], 'warnings': []}
    try:
        if a.example:
            now = '2026-11-04T21:50:00+08:00'
            env = make_env()
            ev = make_evidence(env, 'ev-example', hint=2)
            req = make_request('u-example', 0, evidence=ev, want='supported', hint=2)
            st, res = apply_update(new_state(), env, req, now)
            with a.example.open('x', encoding='utf-8') as f:
                json.dump(make_message(env, req, res), f, ensure_ascii=False, indent=2)
        if a.self_test or a.demo:
            tests = demo()
            result['tests'] = tests
            result['ok'] = all(t['passed'] for t in tests)
            if a.demo:
                errs, warns = file_check(a.root, a.protocol or a.root / 'common_protocol.md')
                result['errors'] = errs
                result['warnings'] = warns
                result['ok'] = result['ok'] and not errs
        else:
            errs, warns = file_check(a.root, a.protocol or a.root / 'common_protocol.md')
            result['errors'], result['warnings'] = errs, warns
            if a.message:
                out = json.loads(a.message.read_text(encoding='utf-8'))
                if a.input:
                    result['errors'] = errs + check_pair(
                        json.loads(a.input.read_text(encoding='utf-8')), out)
                else:
                    result['errors'] = errs + validate(out)
            result['ok'] = not result['errors']
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        result = {'ok': False, 'errors': [str(exc)], 'warnings': []}
    result['scope'] = '仅结构与字段契约；不验证数学真伪、rubric达标、证据真实性、真实持久化或教学效果'
    if a.verbose and 'tests' in result:
        for t in result['tests']:
            print(('PASS ' if t['passed'] else 'FAIL ') + t['name'] + (' ' + t['detail'] if t['detail'] else ''))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if result['ok']:
        return 2 if result.get('warnings') else 0
    return 1 if result.get('errors') or any(not t['passed'] for t in result.get('tests', [])) else 2


if __name__ == '__main__':
    sys.exit(main())
