#!/usr/bin/env python3
"""关卡与提示设计：标准库检查器；不验证数学真伪，不写学习状态。"""
import argparse
import copy
import json
import re
import sys
from pathlib import Path

VERSION = '0.1.0-draft'
BRANCHES = {'true_valid', 'true_incomplete', 'true_invalid', 'false', 'ambiguous', 'unresolved', 'not_provided'}

def check(data):
    errors = []
    def require(ok, msg):
        if not ok: errors.append(msg)
    def text(x): return isinstance(x, str) and bool(x.strip())
    def texts(x): return isinstance(x, list) and bool(x) and all(text(i) for i in x)
    def integer(x): return type(x) is int and x >= 0
    if not isinstance(data, dict): return ['根必须是object']
    keys = {'protocol_version','session_id','turn_id','node_id','task_id','source_module','target_module','state_revision','payload'}
    require(set(data) == keys, '封套字段不匹配')
    require(data.get('protocol_version') == VERSION, '协议版本不匹配')
    for k in ('session_id','turn_id'): require(text(data.get(k)), k+'必须非空')
    require(data.get('source_module') == 'curriculum' and data.get('target_module') == 'orchestrator', '输出模块路由错误')
    require(integer(data.get('state_revision')), 'state_revision必须非负整数，不能是bool')
    p = data.get('payload')
    if not isinstance(p, dict) or set(p) != {'level_hint_v1'}: return errors + ['payload仅允许level_hint_v1']
    x = p['level_hint_v1']
    if not isinstance(x, dict): return errors + ['扩展必须是object']
    require(set(x) == {'extension_version','nodes','tasks','levels'}, '扩展字段不匹配')
    require(x.get('extension_version') == '1.0', '扩展版本错误')
    groups = {}
    for group, key in [('nodes','node_id'),('tasks','task_id'),('levels','level_id')]:
        rows = x.get(group)
        if not isinstance(rows, list) or not rows or not all(isinstance(r,dict) for r in rows):
            return errors + [group+'必须是非空object数组']
        ids = [r.get(key) for r in rows]
        if not all(text(i) for i in ids): return errors + [group+'编号必须非空字符串']
        require(len(ids) == len(set(ids)), group+'编号重复')
        groups[group] = {r[key]: r for r in rows}
    nodes, tasks = groups['nodes'], groups['tasks']
    for nid,n in nodes.items():
        for k in ('title','learning_goal','real_anchor','complex_change'): require(text(n.get(k)), nid+': '+k)
        require(texts(n.get('mastery_criteria')), nid+': mastery_criteria')
        pre = n.get('prerequisites')
        require(isinstance(pre,list) and all(text(i) and i in nodes for i in pre), nid+': 先修引用无效')
        tags = n.get('transfer_types')
        require(texts(tags) and all(t in {'preserved','modified','fails','strengthened'} for t in tags), nid+': 迁移枚举')
        refs = n.get('source_refs')
        require(isinstance(refs,list) and bool(refs), nid+': 来源缺失')
        if isinstance(refs,list):
            for r in refs:
                if not isinstance(r,dict): require(False,nid+': 来源应为object'); continue
                require(text(r.get('source_id')) and 'locator' in r and (r.get('locator') is None or text(r.get('locator'))) and r.get('verification') in {'original','bibliography_only','passage_checked'}, nid+': 来源格式')
    visiting, done = set(), set()
    def visit(nid):
        if nid in visiting: require(False,'先修依赖成环'); return
        if nid in done: return
        visiting.add(nid)
        pre = nodes[nid].get('prerequisites',[])
        if isinstance(pre,list):
            for p in pre:
                if isinstance(p,str) and p in nodes: visit(p)
        visiting.remove(nid); done.add(nid)
    for nid in nodes: visit(nid)
    for tid,t in tasks.items():
        require(texts(t.get('node_ids')) and all(i in nodes for i in t['node_ids']), tid+': 节点引用')
        require(text(t.get('prompt')) and texts(t.get('rubric')), tid+': 题目或rubric缺失')
        require(type(t.get('is_transfer')) is bool, tid+': is_transfer须bool')
        require(t.get('content_origin') in {'original','adapted','source_checked'}, tid+': content_origin')
        h=t.get('hint_ladder')
        require(isinstance(h,list) and len(h)==5 and all(isinstance(v,dict) and type(v.get('level')) is int and v['level']==i and text(v.get('text')) for i,v in enumerate(h)), tid+': H0–H4须完整有序')
        if isinstance(h,list) and h and isinstance(h[0],dict): require(h[0].get('text')==t.get('prompt'),tid+': H0须等于prompt')
        d=t.get('design')
        if not isinstance(d,dict): require(False,tid+': design缺失'); continue
        require(text(d.get('teacher_solution')),tid+': 完整教师解答缺失')
        b=d.get('branches')
        require(isinstance(b,dict) and set(b)==BRANCHES and all(text(v) for v in b.values()),tid+': 回答分支不完整')
        require(d.get('review_status') in {'model_checked','human_checked','unresolved'},tid+': 审核状态')
        require(d.get('reviewer') in {'model','human'},tid+': reviewer')
        if d.get('review_status')=='human_checked': require(d.get('reviewer')=='human',tid+': 人工审核标签冲突')
        if d.get('review_status')=='model_checked': require(d.get('reviewer')=='model',tid+': 模型审核标签冲突')
        require(type(d.get('answer_exposed')) is bool,tid+': answer_exposed须bool；未知历史须先澄清')
        parent=d.get('parent_task_id')
        require('parent_task_id' in d and (parent is None or (isinstance(parent,str) and parent in tasks and parent!=tid)),tid+': 父任务引用')
    for lid,l in groups['levels'].items():
        require(text(l.get('title')) and texts(l.get('completion_criteria')),lid+': 关卡目标缺失')
        ns,ts,trs=l.get('node_ids'),l.get('task_ids'),l.get('transfer_task_ids')
        require(texts(ns) and all(i in nodes for i in ns),lid+': 节点引用')
        require(texts(ts) and all(i in tasks for i in ts),lid+': 任务引用')
        require(texts(trs) and isinstance(ts,list) and all(i in ts and i in tasks for i in trs),lid+': 迁移任务引用')
        if texts(ts) and texts(ns):
            covered=set()
            for tid in ts:
                if tid not in tasks: continue
                ids=tasks[tid].get('node_ids',[])
                if texts(ids):
                    covered.update(ids)
                    require(set(ids)<=set(ns),lid+': 任务节点不属于关卡')
            require(set(ns)<=covered,lid+': 关卡节点未被任务覆盖')
        if texts(trs):
            for tid in trs:
                if tid not in tasks: continue
                t=tasks[tid]; d=t.get('design',{})
                require(t.get('is_transfer') is True,lid+': 迁移标记缺失')
                require(isinstance(d,dict) and d.get('answer_exposed') is False,lid+': 迁移候选已暴露答案')
    nid,tid=data.get('node_id'),data.get('task_id')
    require(nid is None or (text(nid) and nid in nodes),'封套node_id不可解析')
    require(tid is None or (text(tid) and tid in tasks),'封套task_id不可解析')
    if isinstance(tid,str) and tid in tasks:
        require(nid is not None and nid in tasks[tid].get('node_ids',[]),'封套题目节点不匹配')
    return errors

def example():
    def node(i,title,pre,goal,anchor,change):
        return dict(node_id=i,title=title,prerequisites=pre,learning_goal=goal,real_anchor=anchor,complex_change=change,transfer_types=['modified'],mastery_criteria=[goal],source_refs=[dict(source_id='ORIGINAL',locator=None,verification='original')])
    nodes=[node('RA-LIM-001','二维极限',[],'能区分路径检验和一般极限证明','实极限','允许二维路径'),node('CA-NUM-001','复数运算',[],'能计算复数乘法和模','实数运算','新增虚数单位'),node('CA-DER-001','复导数',['RA-LIM-001','CA-NUM-001'],'用一般复增量证明可微','实导数','增量不局限于实轴')]
    branches=dict(true_valid='核对是否独立及新颖，再建议迁移。',true_incomplete='指出缺口，要求补一般增量。',true_invalid='指出无效推理，重新检验。',false='检验反例是否满足前提。',ambiguous='澄清命题，不更改掌握。',unresolved='暂停依赖结论的推进，交复核。',not_provided='邀请给一条理由，不推断错误。')
    def task(tid,prompt,hints,solution,transfer):
        return dict(task_id=tid,node_ids=['CA-DER-001'],prompt=prompt,rubric=['明确任意z0及非零复增量h','覆盖所有h趋于0，不只两轴','推导差商并给极限'],hint_ladder=[dict(level=i,text=s) for i,s in enumerate([prompt]+hints)],is_transfer=transfer,content_origin='original',design=dict(teacher_solution=solution,branches=branches.copy(),review_status='model_checked',reviewer='model',answer_exposed=False,parent_task_id=None))
    s1='任取z0∈C，h≠0，[(z0+h)²-z0²]/h=2z0+h；误差模为|h|→0，因此处处复可微，导数2z0。'
    s2='任取z0∈C，h≠0，差商=3z0²+3z0h+h²。误差模≤3|z0||h|+|h|²→0，因此处处复可微，导数3z0²。'
    tasks=[task('DER-BASE-001','怎样证明f(z)=z²在任意z0处复可微？',['回到复导数定义。','写出非零复增量h的差商。','展开分子为2z0h+h²，再约去h。',s1],s1,False),task('DER-TRANSFER-003','怎样证明g(z)=z³在任意z0处复可微？',['考虑一般复增量。','展开(z0+h)³-z0³。','差商为3z0²+3z0h+h²，估计与3z0²之差的模。',s2],s2,True)]
    return dict(protocol_version=VERSION,session_id='demo-session',turn_id='design-001',node_id=None,task_id=None,source_module='curriculum',target_module='orchestrator',state_revision=0,payload=dict(level_hint_v1=dict(extension_version='1.0',nodes=nodes,tasks=tasks,levels=[dict(level_id='L-DER-001',title='从路径到一般增量',node_ids=['CA-DER-001'],task_ids=[t['task_id'] for t in tasks],completion_criteria=['有效一般增量论证；是否独立由实际证据决定'],transfer_task_ids=['DER-TRANSFER-003'])])))

def self_test():
    good=example()
    assert not check(good),check(good)
    cases=[]
    def case(fn):
        x=copy.deepcopy(good); fn(x); cases.append(x)
    def ext(x): return x['payload']['level_hint_v1']
    case(lambda x:x.update(protocol_version='9'))
    case(lambda x:x.update(state_revision=True))
    case(lambda x:x.update(source_module='level_hint'))
    case(lambda x:x['payload'].update(persisted=True))
    case(lambda x:ext(x)['nodes'][0].update(prerequisites=['missing']))
    case(lambda x:ext(x)['nodes'][0].update(prerequisites=['CA-DER-001']))
    case(lambda x:ext(x)['tasks'][0]['hint_ladder'].pop())
    case(lambda x:ext(x)['tasks'][0]['hint_ladder'][0].update(level=True))
    case(lambda x:ext(x)['tasks'][0]['design']['branches'].pop('ambiguous'))
    case(lambda x:ext(x)['tasks'][0]['design'].update(review_status='human_checked'))
    case(lambda x:ext(x)['tasks'][1]['design'].update(answer_exposed=True))
    case(lambda x:ext(x)['tasks'][1].update(is_transfer=False))
    case(lambda x:ext(x)['levels'][0].update(task_ids=['missing']))
    case(lambda x:ext(x)['tasks'].append(copy.deepcopy(ext(x)['tasks'][0])))
    case(lambda x:x.update(node_id='CA-NUM-001',task_id='DER-BASE-001'))
    case(lambda x:ext(x)['tasks'][0].update(is_transfer=1))
    for i,x in enumerate(cases): assert check(x),f'负例{i+1}未检出'
    for x in (None,[],{}, {'payload':None}): assert check(x)
    print(f'PASS: {1+len(cases)+4} cases')

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--protocol',type=Path)
    p.add_argument('--plan',type=Path,help='检查JSON设计包')
    p.add_argument('--example',action='store_true',help='向标准输出写演示JSON；不会保存进度')
    p.add_argument('--self-test',action='store_true')
    a=p.parse_args()
    if a.example: print(json.dumps(example(),ensure_ascii=False,indent=2)); return 0
    if a.self_test: self_test(); return 0
    root=Path(__file__).resolve().parent
    errors=[]
    skill=root/'exploratory_dialogue_level_hint_skill.md'
    if not skill.exists(): skill=root/'SKILL.md'
    readme=root/'exploratory_dialogue_level_hint_readme.md'
    protocol=a.protocol or root/'references/common_protocol.md'
    try:
        s=skill.read_text(encoding='utf-8'); readme.read_text(encoding='utf-8')
        if not s.startswith('---\n') or 'name: exploratory-dialogue-level-hint' not in s or 'description:' not in s: errors.append('技能frontmatter不完整')
        t=protocol.read_text(encoding='utf-8')
        if not re.search(r'版本[：:]\s*0\.1\.0-draft(?:\s|$)',t): errors.append('协议版本不匹配')
        for k in ('state_revision','hint_level','claim_status','argument_status'):
            if k not in t: errors.append('协议缺少标记：'+k)
        data=json.loads(a.plan.read_text(encoding='utf-8')) if a.plan else example()
        errors.extend(check(data))
    except (OSError,UnicodeError,json.JSONDecodeError) as exc: errors.append(str(exc))
    if errors:
        print('\n'.join('ERROR: '+e for e in errors),file=sys.stderr); return 1
    print('PASS: 文件、协议标记及设计包结构；未验证数学真伪或教学效果')
    return 0

if __name__=='__main__': sys.exit(main())
