#!/usr/bin/env python3
"""探索式对话引导0.2：协议交接的部分结构/一致性检查，不验证数学真伪。"""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import re
import sys

VERSION = '0.1.0-draft'
SOURCE_SHA = '8719ef47c67e5d65ac9db4dde85d3a639811a8392c374703e151343d2a96c475'
CLAIMS = {'true','false','ambiguous','unresolved'}
ARGS = {'valid','incomplete','invalid','not_provided','unresolved'}
MASTERY = {'unknown','exploring','supported','independent','needs-review'}
INTENTS = {'explore','hint','explain','example','visualize','change_task','skip','pause','progress','challenge','resume'}
PHASES = {'diagnose','conjecture','test','revise','prove','transfer','reflect','paused'}
KINDS = {'definition_argument','counterexample','symbolic_computation','numerical_experiment','visual_observation','source_checked','formal_check'}

def derive(v):
    if v is None: return None
    c, a = v.get('claim_status'), v.get('argument_status')
    if c == 'ambiguous': return 'ambiguous'
    if c == 'unresolved' or a == 'unresolved': return 'unresolved'
    if c == 'false': return 'false'
    return 'correct' if a == 'valid' else 'incomplete'

def integer(x, low=0, high=None):
    return type(x) is int and x >= low and (high is None or x <= high)

def string(x): return isinstance(x, str) and bool(x.strip())
def strings(x): return isinstance(x, list) and all(string(t) for t in x)

def _verification(v):
    if v is None: return []
    if not isinstance(v, dict): return ['verification应为对象或null']
    errors = []
    for k in ('normalized_claim','reason_summary'):
        if not string(v.get(k)): errors.append(k+'必须为非空文本')
    for k in ('assumptions','gaps','evidence_kind'):
        if not strings(v.get(k)): errors.append(k+'必须为字符串数组')
    if v.get('claim_status') not in CLAIMS: errors.append('claim_status无效')
    if v.get('argument_status') not in ARGS: errors.append('argument_status无效')
    if v.get('claim_status') == 'false' and v.get('argument_status') == 'valid': errors.append('false不得搭配valid')
    if 'counterexample' not in v or (v['counterexample'] is not None and not string(v['counterexample'])): errors.append('counterexample应为文本或null')
    if isinstance(v.get('evidence_kind'), list) and any(not isinstance(k,str) or k not in KINDS for k in v['evidence_kind']): errors.append('evidence_kind无效')
    if v.get('reviewer') not in {'model','human','formal_tool'}: errors.append('reviewer无效')
    return errors

def _validate(m):
    errors = []
    if not isinstance(m, dict): return ['消息必须为对象']
    if m.get('protocol_version') != VERSION: errors.append('协议版本不匹配')
    for k in ('session_id','turn_id'):
        if not string(m.get(k)): errors.append(k+'缺失或为空')
    for k in ('node_id','task_id'):
        if k not in m or (m[k] is not None and not string(m[k])): errors.append(k+'应为文本或null')
    if not integer(m.get('state_revision')): errors.append('state_revision无效')
    if m.get('source_module') != 'dialogue' or m.get('target_module') != 'orchestrator': errors.append('输出路由必须dialogue→orchestrator')
    p = m.get('payload')
    if not isinstance(p, dict): return errors+['payload必须为对象']
    for k in ('verification','verdict','user_intent','user_message','mode','phase','hint_level','stalled_turns','proposed_response','proposed_mastery','persisted','extensions'):
        if k not in p: errors.append('缺少payload.'+k)
    if p.get('user_intent') not in INTENTS: errors.append('user_intent无效')
    if not string(p.get('user_message')) or not string(p.get('proposed_response')): errors.append('用户消息和回复不得为空')
    if p.get('mode') not in {'explore','explain','paused'} or p.get('phase') not in PHASES: errors.append('mode/phase无效')
    if not integer(p.get('hint_level'),0,4) or not integer(p.get('stalled_turns')): errors.append('提示或卡点计数无效')
    if p.get('persisted') is not False: errors.append('对话模块不得声称持久化')
    v = p.get('verification')
    ve = verification(v); errors.extend(ve)
    if not ve and p.get('verdict') != derive(v): errors.append('verdict与双维度判定不一致')
    if v is not None and (m.get('node_id') is None or m.get('task_id') is None): errors.append('数学判定必须关联节点与任务')
    ext = p.get('extensions')
    d = ext.get('dialogue') if isinstance(ext, dict) else None
    if not isinstance(d, dict): return errors+['缺少extensions.dialogue']
    for k in ('core_questions','previous_mastery','previous_hint_level','task_action','adaptation','evidence'):
        if k not in d: errors.append('缺少dialogue.'+k)
    q = d.get('core_questions')
    if not integer(q): errors.append('core_questions必须为非负整数')
    if p.get('mode') == 'explore' and p.get('user_intent') != 'progress' and q != 1: errors.append('探索每轮一个核心问题')
    if p.get('mode') == 'paused' and (q != 0 or p.get('phase') != 'paused' or v is not None): errors.append('暂停必须零问题、paused阶段、无判定')
    if p.get('phase') == 'paused' and p.get('mode') != 'paused': errors.append('暂停阶段须使用paused模式')
    if p.get('user_intent') == 'pause' and p.get('mode') != 'paused': errors.append('暂停意图未被响应')
    if p.get('user_intent') == 'explain' and p.get('mode') != 'explain': errors.append('解释意图未被响应')
    before, after = d.get('previous_mastery'), p.get('proposed_mastery')
    if before not in MASTERY or after not in MASTERY: errors.append('掌握枚举无效')
    if (v is None or (isinstance(v,dict) and (v.get('claim_status') in {'ambiguous','unresolved'} or v.get('argument_status') == 'unresolved'))) and before != after: errors.append('无判定或未确定时不可升降掌握')
    if not integer(d.get('previous_hint_level'),0,4): errors.append('previous_hint_level无效')
    if d.get('task_action') not in {'same','new','resume'}: errors.append('task_action无效')
    if d.get('adaptation') not in {'none','split','escalate','explain','pause'}: errors.append('adaptation无效')
    if integer(p.get('stalled_turns')) and p['stalled_turns'] >= 2 and p.get('mode') == 'explore':
        if d.get('adaptation') == 'escalate':
            if not (integer(d.get('previous_hint_level'),0,4) and integer(p.get('hint_level'),0,4) and p['hint_level'] > d['previous_hint_level']): errors.append('升级提示未提高级别')
        elif d.get('adaptation') != 'split': errors.append('连续卡住应拆分或升级')
    e = d.get('evidence')
    if e is not None:
        if not isinstance(e,dict): errors.append('evidence应为对象或null')
        else:
            for k in ('evidence_id','summary'):
                if not string(e.get(k)): errors.append('证据缺少'+k)
            for k in ('node_id','task_id','turn_id'):
                if e.get(k) != m.get(k) or not string(e.get(k)): errors.append('证据关联不匹配：'+k)
            if not integer(e.get('max_hint_level'),0,4): errors.append('证据提示级别无效')
            for k in ('answer_exposed','is_transfer'):
                if type(e.get(k)) is not bool: errors.append('证据'+k+'应为布尔值')
            if 'verification' not in e or e.get('verification') is None: errors.append('证据缺少有效判定')
            else: errors.extend(verification(e['verification']))
            if e.get('verification') != v: errors.append('当前证据必须对应本轮判定')
            if 'created_at' not in e: errors.append('证据缺少created_at')
            elif e['created_at'] is not None:
                try:
                    from datetime import datetime
                    if datetime.fromisoformat(e['created_at'].replace('Z','+00:00')).utcoffset() is None: errors.append('时间缺少时区')
                except (ValueError,TypeError,AttributeError): errors.append('时间格式无效')
    if after == 'independent' and before != 'independent':
        if not isinstance(e,dict) or not (e.get('is_transfer') is True and e.get('answer_exposed') is False and e.get('max_hint_level') == 0 and p.get('hint_level') == 0 and isinstance(v,dict) and v.get('claim_status') == 'true' and v.get('argument_status') == 'valid'):
            errors.append('独立掌握缺少迁移、无提示、未曝光答案和有效论证证据')
    if after != before and after in {'supported','needs-review'} and not isinstance(e,dict): errors.append('状态变更缺少证据')
    return errors

def verification(v):
    try: return _verification(v)
    except (TypeError, KeyError, AttributeError): return ['verification含错误字段类型']

def validate(m):
    try: return _validate(m)
    except (TypeError, KeyError, AttributeError): return ['消息含错误字段类型']

def check_pair(i,o):
    errors=validate(o)
    if not isinstance(i,dict) or not isinstance(o,dict): return errors+['输入输出均须为对象']
    if i.get('target_module') != 'dialogue': errors.append('输入目标不是dialogue')
    for k in ('protocol_version','session_id','turn_id','node_id','task_id','state_revision'):
        if k not in i or i.get(k)!=o.get(k): errors.append('过期或不匹配字段：'+k)
    ip,op=i.get('payload'),o.get('payload')
    if not isinstance(ip,dict) or not isinstance(op,dict): return errors+['输入payload无效']
    for k in ('verification','verdict','user_message','user_intent'):
        if k not in ip or ip.get(k)!=op.get(k): errors.append('对话输出覆盖了输入：'+k)
    return errors

def fixture():
    return {'protocol_version':VERSION,'session_id':'demo','turn_id':'turn-1','node_id':None,'task_id':None,'source_module':'dialogue','target_module':'orchestrator','state_revision':0,'payload':{'user_intent':'pause','user_message':'暂停','mode':'paused','phase':'paused','hint_level':0,'stalled_turns':0,'verification':None,'verdict':None,'proposed_response':'先暂停；下次从当前问题继续。','proposed_mastery':'unknown','persisted':False,'extensions':{'dialogue':{'core_questions':0,'previous_mastery':'unknown','previous_hint_level':0,'task_action':'same','adaptation':'pause','evidence':None}}}}

def self_test():
    good=fixture(); cases=[('合法暂停',good,False)]
    for key,value in [('persisted',True),('verdict','correct'),('hint_level',True),('proposed_mastery','independent'),('mode','explore')]:
        bad=copy.deepcopy(good);bad['payload'][key]=value;cases.append((key,bad,True))
    cases += [('空对象',{},True),('非对象',[],True)]
    results=[{'name':n,'passed':bool(validate(m))==fails} for n,m,fails in cases]
    i=copy.deepcopy(good);i['source_module']='orchestrator';i['target_module']='dialogue'
    results.append({'name':'合法交接','passed':not check_pair(i,good)})
    stale=copy.deepcopy(good);stale['state_revision']=1
    results.append({'name':'过期revision','passed':bool(check_pair(i,stale))})
    for c,a,want in [('true','valid','correct'),('true','invalid','incomplete'),('false','invalid','false'),('ambiguous','unresolved','ambiguous'),('false','unresolved','unresolved')]:
        results.append({'name':c+'/'+a,'passed':derive({'claim_status':c,'argument_status':a})==want})
    math=fixture()
    math.update(node_id='CA-DER-001',task_id='task-new')
    v=dict(normalized_claim='z²处处复可微',assumptions=[],claim_status='true',argument_status='valid',reason_summary='差商2z0+h趋于2z0',gaps=[],counterexample=None,evidence_kind=['definition_argument'],reviewer='model')
    math['payload'].update(user_intent='explore',mode='explore',phase='transfer',verification=v,verdict='correct',proposed_mastery='independent')
    d=math['payload']['extensions']['dialogue']
    d.update(core_questions=1,adaptation='none',evidence=dict(evidence_id='ev1',node_id='CA-DER-001',task_id='task-new',turn_id='turn-1',summary='一般增量证明',max_hint_level=0,answer_exposed=False,is_transfer=True,verification=v,created_at=None))
    results.append({'name':'合法独立迁移','passed':not validate(math)})
    for key,value in [('answer_exposed',True),('max_hint_level',2),('is_transfer',False),('task_id','stale')]:
        bad=copy.deepcopy(math);bad['payload']['extensions']['dialogue']['evidence'][key]=value
        results.append({'name':'证据拒绝/'+key,'passed':bool(validate(bad))})
    bad=copy.deepcopy(math);bad['payload']['verification']['claim_status']='false'
    results.append({'name':'false-valid矛盾','passed':bool(validate(bad))})
    bad=copy.deepcopy(math);bad['payload']['user_intent']=[]
    results.append({'name':'错误JSON字段类型','passed':bool(validate(bad))})
    incoming=copy.deepcopy(math);incoming.update(source_module='verifier',target_module='dialogue')
    bad=copy.deepcopy(math);bad['payload']['verification']['reason_summary']='另一个结论'
    results.append({'name':'覆盖检验结果','passed':bool(check_pair(incoming,bad))})
    return results

def files(root,protocol):
    errors=[]; warnings=[]
    sk=root/'SKILL.md'
    if not sk.exists(): sk=root/'exploratory_dialogue_skill.md'
    for p in (sk,root/'exploratory_dialogue_readme.md',root/'exploratory_dialogue_check.py',protocol):
        if not p.is_file(): errors.append('缺少文件：'+str(p))
    if errors:return errors,warnings
    s=sk.read_text(encoding='utf-8');p=protocol.read_text(encoding='utf-8')
    if not re.match(r'\A---\nname: exploratory-dialogue-guide\ndescription: .+\n---',s):errors.append('技能frontmatter不符本项目格式')
    if VERSION not in s or '版本：'+VERSION not in p:errors.append('协议版本声明不匹配')
    if hashlib.sha256(protocol.read_bytes()).hexdigest()!=SOURCE_SHA:warnings.append('协议字节与基线不同；同版本不保证语义相同，请人工审阅差异')
    return errors,warnings

def main():
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('--root',type=Path,default=Path(__file__).resolve().parent)
    a.add_argument('--protocol',type=Path)
    a.add_argument('--message',type=Path,help='检查本模块输出消息')
    a.add_argument('--input',type=Path,help='配合--message检查关联及检验结果未被覆盖')
    a.add_argument('--self-test',action='store_true')
    a.add_argument('--write-example',type=Path,help='写入合法暂停输出示例；拒绝覆盖')
    args=a.parse_args()
    if args.input and not args.message:a.error('--input需要--message')
    try:
        if args.write_example:
            with args.write_example.open('x',encoding='utf-8') as f:json.dump(fixture(),f,ensure_ascii=False,indent=2)
        if args.self_test:
            tests=self_test();result={'ok':all(x['passed'] for x in tests),'tests':tests}
        else:
            errors,warnings=files(args.root,args.protocol or args.root/'common_protocol.md')
            if args.message:
                out=json.loads(args.message.read_text(encoding='utf-8'))
                errors.extend(check_pair(json.loads(args.input.read_text(encoding='utf-8')),out) if args.input else validate(out))
            result={'ok':not errors,'errors':errors,'warnings':warnings}
    except (OSError,UnicodeError,json.JSONDecodeError) as exc:result={'ok':False,'errors':[str(exc)]}
    result['scope']='仅部分结构及字段一致性；不验证数学、人工标注真实性、数据库幂等或教学效果'
    print(json.dumps(result,ensure_ascii=False,indent=2))
    return 0 if result['ok'] else 1
if __name__=='__main__':sys.exit(main())
