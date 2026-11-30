"""只读导出旧版 agent.py 当前节点进度摘要，向标准输出写 UTF-8 JSON。"""
import argparse
import json
import sqlite3
import sys
from pathlib import Path

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    path = parser.parse_args().database.resolve(strict=True)
    with sqlite3.connect(path.as_uri() + "?mode=ro", uri=True) as conn:
        row = conn.execute("SELECT version,data FROM progress WHERE id=1").fetchone()
    if row is None:
        raise ValueError("尚无进度记录")
    version, raw = row
    doc = json.loads(raw)
    task = doc["tasks"][doc["index"]]
    node = task["node_ids"][0]
    state = doc["state"]
    record = state["nodes"].get(node, {"mastery":"unknown","evidence_ids":[]})
    print(json.dumps({"protocol_version":"0.1.0-draft","source":"旧版 agent.py 只读摘要",
          "storage_version":version,"session_id":doc["session"],"state_revision":state["revision"],
          "node_id":node,"task_id":task["task_id"],"prompt":task["prompt"],"paused":doc["paused"],
          "max_hint_level":doc["hint"],"answer_exposed":doc["exposed"],"last_prompt":doc["last_prompt"],
          "node_record":record,"active_evidence":[state["evidence"][i] for i in record["evidence_ids"]]},
          ensure_ascii=False,indent=2))
if __name__=="__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, IndexError, sqlite3.Error) as exc:
        sys.exit("无法导出："+str(exc))
