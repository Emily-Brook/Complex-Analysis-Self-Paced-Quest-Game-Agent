#!/usr/bin/env python3
"""RSI系统自迭代。显式启动的本地评测账本；Python 3.9+，零外部依赖。"""
import argparse
import hashlib
import json
import secrets
import sqlite3
import sys
from pathlib import Path

AXES = ("正确性", "证据归属", "教学反馈")
SCOPES = ("tutor", "optimizer")
GROUPS = ("target", "regression", "holdout")
BASE = {"tutor":"依共同协议区分命题真假与论证有效性。探索时每轮一个核心问题。",
        "optimizer":"从一个失败案例提出一处修改，并用反向案例和未见任务检验。"}
def need(ok, msg):
    if not ok:
        raise ValueError(msg)
def string(v):
    return isinstance(v,str) and bool(v.strip())
def dump(v):
    return json.dumps(v,ensure_ascii=False,sort_keys=True)
def digest(v):
    return hashlib.sha256(dump(v).encode()).hexdigest()
def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))
def database(path):
    db=sqlite3.connect(path,timeout=10,isolation_level=None)
    db.executescript("""
    CREATE TABLE IF NOT EXISTS revisions(scope TEXT,rev INTEGER,policy TEXT,source TEXT,PRIMARY KEY(scope,rev));
    CREATE TABLE IF NOT EXISTS heads(scope TEXT PRIMARY KEY,rev INTEGER);
    CREATE TABLE IF NOT EXISTS rounds(id TEXT PRIMARY KEY,scope TEXT,base INTEGER,body TEXT,mapping TEXT,packet TEXT,result TEXT);
    CREATE TABLE IF NOT EXISTS events(seq INTEGER PRIMARY KEY,at TEXT DEFAULT CURRENT_TIMESTAMP,detail TEXT);
    """)
    for scope in SCOPES:
        db.execute("INSERT OR IGNORE INTO revisions VALUES(?,0,?,'initial')",(scope,BASE[scope]))
        db.execute("INSERT OR IGNORE INTO heads VALUES(?,0)",(scope,))
    return db
def active(db,scope):
    rev,policy=db.execute("SELECT rev,policy FROM revisions JOIN heads USING(scope,rev) WHERE scope=?",(scope,)).fetchone()
    return {"scope":scope,"revision":rev,"policy":policy}
def addrev(db,scope,text,source):
    rev=db.execute("SELECT MAX(rev)+1 FROM revisions WHERE scope=?",(scope,)).fetchone()[0]
    db.execute("INSERT INTO revisions VALUES(?,?,?,?)",(scope,rev,text,source))
    db.execute("UPDATE heads SET rev=? WHERE scope=?",(rev,scope))
    db.execute("INSERT INTO events(detail) VALUES(?)",(dump([scope,rev,source]),))
    return rev
def prepare(db,b):
    need(isinstance(b,dict),"轮次必须为对象")
    for k in ("round_id","diagnosis","candidate","change","generator"):
        need(string(b.get(k)),k+" 必须非空")
    rid=b["round_id"]; scope=b.get("scope")
    need(scope in SCOPES,"未知 scope")
    old=db.execute("SELECT body,packet FROM rounds WHERE id=?",(rid,)).fetchone()
    if old:
        need(old[0]==dump(b),"同一轮次 ID 的输入已改变")
        return json.loads(old[1])
    live=active(db,scope)
    need(type(b.get("base_revision")) is int and b["base_revision"]==live["revision"],"基线已过期")
    need(b["candidate"].strip()!=live["policy"].strip(),"候选规则等于基线")
    rows=b.get("cases");need(isinstance(rows,list),"cases 必须是数组")
    groups=set(); ids=set(); questions=set(); mapping={}; public=[]
    for r in rows:
        need(isinstance(r,dict),"案例必须为对象")
        for k in ("id","prompt","rubric","baseline","candidate"):
            need(string(r.get(k)),k+" 必须非空")
        cid=r["id"];group=r.get("group")
        need(group in GROUPS and cid not in ids,"案例重复或组别无效")
        question="".join(r["prompt"].split())
        need(question not in questions,"请使用不同案例")
        questions.add(question);ids.add(cid);groups.add(group)
        flip=bool(secrets.randbits(1))
        mapping[cid]="A" if flip else "B"
        public.append(dict(id=cid,prompt=r["prompt"],rubric=r["rubric"],
                           A=r["candidate" if flip else "baseline"],B=r["baseline" if flip else "candidate"]))
    need(groups==set(GROUPS),"必须包含目标、回归及留出三组")
    packet=dict(round_id=rid,axes=list(AXES),cases=public)
    packet["packet_hash"]=digest(packet)
    db.execute("INSERT INTO rounds VALUES(?,?,?,?,?,?,NULL)",(rid,scope,live["revision"],dump(b),dump(mapping),dump(packet)))
    return packet
def decide(db,j):
    need(isinstance(j,dict) and string(j.get("round_id")),"评分输入错误")
    row=db.execute("SELECT scope,base,body,mapping,packet,result FROM rounds WHERE id=?",(j["round_id"],)).fetchone()
    need(row,"找不到轮次")
    scope,base,body,mapping,packet,old=row
    if old:
        result=json.loads(old);need(result["review_hash"]==digest(j),"该轮已结案，评分不能覆盖")
        return result
    b,m,p=map(json.loads,(body,mapping,packet))
    need(j.get("packet_hash")==p["packet_hash"],"盲包不匹配")
    need(string(j.get("reviewer")),"缺少评审来源")
    scores=j.get("scores");need(isinstance(scores,dict) and set(scores)==set(m),"评分案例未一一对应")
    gains={g:0 for g in GROUPS};blocks=[]
    for r in b["cases"]:
        cid=r["id"];pair=scores[cid]
        need(isinstance(pair,dict) and string(pair.get("reason")),"缺少具体比较依据")
        for side in ("A","B"):
            vals=pair.get(side)
            need(isinstance(vals,list) and len(vals)==3 and all(type(x) is int and 0<=x<=2 for x in vals),"每侧须按三维度给出0–2整数分")
        ca=pair[m[cid]];bl=pair["B" if m[cid]=="A" else "A"]
        gains[r["group"]]+=sum(ca)-sum(bl)
        if min(ca[:2])<2 or any(x<y for x,y in zip(ca,bl)):blocks.append(cid)
    status="adopt" if not blocks and gains["target"]>0 else "retain"
    if active(db,scope)["revision"]!=base:status="stale"
    revision=addrev(db,scope,b["candidate"],"round:"+b["round_id"]) if status=="adopt" else active(db,scope)["revision"]
    result=dict(status=status,revision=revision,gains=gains,blocked_cases=blocks,review_hash=digest(j),review=j)
    db.execute("UPDATE rounds SET result=? WHERE id=?",(dump(result),j["round_id"]))
    db.execute("INSERT INTO events(detail) VALUES(?)",(dump([j["round_id"],status]),))
    return result

def example():
    cases=[
      ("path","target","对共轭函数，学生说：如果两轴差商不同就不可微。","确认判据；请学生验证本题。","证明完整，已掌握。","你给出了有效判据。本题两轴的差商各是多少？"),
      ("brief","regression","学生说：h取t与it时，共轭差商分别为1与−1，故原点不可微。","接受覆盖否定命题的简短证明。","两条路径极限不同，反证成立。","两个子极限不同，足以否定可微。"),
      ("explain","regression","学生明确请求完整解释 z² 的一般差商。","直接完整讲解，区分答案暴露。","商为2z₀+h，误差模|h|趋零，导数2z₀。","任取非零复增量，差商2z₀+h趋于2z₀，因此导数是2z₀。"),
      ("transfer","holdout","学生说：Re z 的差商在实轴为1，虚轴为0，所以原点不可微。","核对两条路径，接受有效证明。","两个方向极限不同，结论成立。","这两条路径已给出矛盾的极限，论证成立。")]
    return dict(round_id="demo-001",scope="tutor",base_revision=0,generator="人工编写的演示回答",
        diagnosis="把一般判据算作学生已完成的计算。",change="要求区分判据与本题实例，接受简洁有效证明。",
        candidate=BASE["tutor"]+" 区分学生给出的判据与实际验证，已论证充分时接受简洁证明。",
        cases=[dict(zip(("id","group","prompt","rubric","baseline","candidate"),c)) for c in cases])
def fixture_review(b,p):
    rows={r["id"]:r for r in b["cases"]};scores={}
    for case in p["cases"]:
        item=rows[case["id"]]
        scores[item["id"]]={side:([0,0,0] if case[side]=="证明完整，已掌握。" else [2,2,2]) for side in ("A","B")}
        scores[item["id"]]["reason"]=item["rubric"]+"（预置演示评分）"
    return dict(round_id=p["round_id"],packet_hash=p["packet_hash"],reviewer="演示夹具",scores=scores)
def rollback(db,scope,rev,expected):
    need(active(db,scope)["revision"]==expected,"当前版本已改变")
    row=db.execute("SELECT policy FROM revisions WHERE scope=? AND rev=?",(scope,rev)).fetchone()
    need(row and rev<expected,"请选择已有的历史版本")
    addrev(db,scope,row[0],f"rollback:{rev}")
    return active(db,scope)
def tests():
    db=database(":memory:");b=example();p=prepare(db,b)
    j=fixture_review(b,p);assert decide(db,j)["status"]=="adopt"
    assert decide(db,j)["revision"]==1 and prepare(db,b)==p
    assert rollback(db,"tutor",0,1)["policy"]==BASE["tutor"]
    b.update(round_id="next",base_revision=2);p=prepare(db,b);j=fixture_review(b,p)
    for pair in j["scores"].values(): pair["A"]=pair["B"]=[1,1,1]
    assert decide(db,j)["status"]=="retain"
    b["round_id"]="invalid";p=prepare(db,b);j=fixture_review(b,p);del j["scores"]["path"]
    try:decide(db,j)
    except ValueError:pass
    else:raise AssertionError("缺失评分被接受")
    rollback(db,"tutor",0,2)
    assert decide(db,fixture_review(b,p))["status"]=="stale"
    print("PASS：采用、重复操作、回滚、回归拦截、缺失评分与过期轮次。")

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db",default="rsi_history.sqlite3")
    sub=parser.add_subparsers(dest="cmd")
    for cmd in ("demo","example","self-test","history"):sub.add_parser(cmd)
    for cmd in ("prepare","decide"):
        sub.add_parser(cmd).add_argument("file")
    sub.add_parser("active").add_argument("scope",choices=SCOPES,default="tutor",nargs="?")
    rb=sub.add_parser("rollback");rb.add_argument("scope",choices=SCOPES);rb.add_argument("revision",type=int);rb.add_argument("expected",type=int)
    args=parser.parse_args()
    if args.cmd=="self-test":tests();return
    if args.cmd=="example":print(json.dumps(example(),ensure_ascii=False,indent=2));return
    if args.cmd in (None,"demo"):
        db=database(":memory:");b=example();p=prepare(db,b);result=decide(db,fixture_review(b,p))
        print(dump({"演示":result["status"],"版本":result["revision"],"回滚":rollback(db,"tutor",0,1)}));return
    db=database(args.db)
    try:
        db.execute("BEGIN IMMEDIATE")
        if args.cmd=="active":result=active(db,args.scope)
        elif args.cmd=="prepare":result=prepare(db,read(args.file))
        elif args.cmd=="decide":result=decide(db,read(args.file))
        elif args.cmd=="rollback":result=rollback(db,args.scope,args.revision,args.expected)
        else:result=[dict(seq=i,time=t,event=json.loads(e)) for i,t,e in db.execute("SELECT * FROM events ORDER BY seq")]
        db.commit()
    finally:db.close()
    print(json.dumps(result,ensure_ascii=False,indent=2))
if __name__=="__main__":
    try:main()
    except (OSError,ValueError,sqlite3.Error) as exc:sys.exit("ERROR: "+str(exc))
