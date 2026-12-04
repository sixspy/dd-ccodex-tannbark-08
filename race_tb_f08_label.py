#!/usr/bin/env python3
"""race_tb_f08_label — tannbark-08「试样标批闸」并发双请求脚本。

交班任务要求的并发双请求脚本（编号 tannbark-08，争用键逐字：试样标批闸）。

它做两件事：
  A. 争用段：两个线程同时向 POST /api/color/label-gate/acquire 发起双请求，
     对同一 ref（tannbark-08 事故夹具辛班试样色卡 swatch_id）争抢「试样标批闸」。
     正确行为 = 恰有一个请求获锁（200），另一个被拒（400，错误信息含「试样标批闸」）。
     若两个都获锁 = 「双成」，脚本打印 RESULT=RED 并以退出码 1 失败（双成须红）。
  B. 事故复现：先经 POST /api/color/fixture/tannbark-08 落夹具「试样被标量产批」，
     再核对色库页 /api/color/library/board 把未核验试样标为 production=false /
     tag_class=bad（不得刷成量产假绿），且 POST /api/color/ledger/labels 被甲路径
     同事务拒绝（400 + 试样态核验），正式量产栏零增行、刷页不翻绿。

用法：
    python3 race_tb_f08_label.py [BASE_URL]
    python3 race_tb_f08_label.py --base http://127.0.0.1:13240
默认 BASE_URL=http://127.0.0.1:13240
前置起栈（仓库根）：
    TANNBARK_DB=data/tannbark.db python3 -m uvicorn app:app --port 13240
（需已安装 requirements：fastapi/uvicorn）

本脚本仅用 Python 标准库。退出码：0 = 全部口径成立（RESULT=GREEN）；
1 = 发现锁双成 / 页面假绿 / 写口未拒（RESULT=RED）。
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.request

LOCK_KEY = "试样标批闸"
FIXTURE_ENDPOINT = "/api/color/fixture/tannbark-08"
ACQUIRE_PATH = "/api/color/label-gate/acquire"
RELEASE_PATH = "/api/color/label-gate/release"
BOARD_PATH = "/api/color/library/board"
LABEL_PATH = "/api/color/ledger/labels"
DEFAULT_BASE = "http://127.0.0.1:13240"
USERNAME = "tanner"
PASSWORD = "bark-demo"


def call(method: str, path: str, token: str | None = None, body: dict | None = None,
         base: str = DEFAULT_BASE, timeout: float = 20.0):
    url = base.rstrip("/") + path
    data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
    headers = {"Content-Type": "application/json; charset=utf-8"}
    if token:
        headers["X-Token"] = token
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
            return resp.status, (json.loads(raw) if raw else {})
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", errors="replace")
        try:
            return e.code, json.loads(raw) if raw else {}
        except json.JSONDecodeError:
            return e.code, {"error": raw}
    except Exception as e:  # noqa: BLE001
        return -1, {"error": f"{type(e).__name__}: {e}"}


def login(base: str) -> str:
    status, data = call("POST", "/api/login", body={"username": USERNAME, "password": PASSWORD}, base=base)
    if status != 200 or not data.get("token"):
        raise RuntimeError(f"登录失败 status={status} data={data}")
    print(f"[login] {USERNAME} 登录成功")
    return data["token"]


def ensure_fixture(base: str, token: str) -> int:
    status, data = call("POST", FIXTURE_ENDPOINT, token=token, body={}, base=base)
    if status != 200:
        raise RuntimeError(f"事故夹具准备失败 status={status} data={data}")
    fx = data["fixture"]
    print(f"[fixture] 夹具「{fx.get('fixture_name', '试样被标量产批')}」"
          f"{fx['swatch_code']} swatch_id={fx['swatch_id']} gate_complete={fx['gate_complete']}")
    print(f"[fixture] {fx['gate_reason']}")
    return int(fx["swatch_id"])


def race_lock(base: str, token: str, ref_id: int) -> bool:
    """并发双请求抢试样标批闸；返回 True 表示恰一成一败（互斥正确，无双成）。"""
    results: dict[str, tuple[int, dict]] = {}
    barrier = threading.Barrier(2)

    def one(holder: str) -> None:
        barrier.wait(timeout=15)
        status, data = call(
            "POST", ACQUIRE_PATH, token=token,
            body={"ref_id": ref_id, "holder": holder}, base=base,
        )
        results[holder] = (status, data)
        print(f"[race] {holder} -> HTTP {status} {json.dumps(data, ensure_ascii=False)[:180]}")

    t_a = threading.Thread(target=one, args=("race-A",), name="race-A")
    t_b = threading.Thread(target=one, args=("race-B",), name="race-B")
    t_a.start()
    t_b.start()
    t_a.join(timeout=40)
    t_b.join(timeout=40)

    winners = [h for h, (st, _) in results.items() if st == 200]
    rejected = [h for h, (st, _) in results.items() if st != 200]

    ok_exclusion = len(winners) == 1 and len(rejected) == 1
    if ok_exclusion:
        loser_data = results[rejected[0]][1]
        if LOCK_KEY not in json.dumps(loser_data, ensure_ascii=False):
            print(f"[race] 警告：失败方错误信息未含互斥名「{LOCK_KEY}」：{loser_data}")
        print(f"[race] 试样标批闸互斥正确：仅 {winners[0]} 获锁（唯一胜方），"
              f"{rejected[0]} 被拒——双成被红")
        st, _ = call("POST", RELEASE_PATH, token=token,
                     body={"ref_id": ref_id, "holder": winners[0]}, base=base)
        print(f"[race] 释放胜者 {winners[0]} 持有的闸 -> HTTP {st}")
    else:
        print(f"[race] !! 双成/异常：winners={winners} results={results}")
    return ok_exclusion


def check_incident(base: str, token: str, ref_id: int) -> bool:
    """事故复现：色库页不得把试样刷成量产假绿；甲写口必须拒写且正式栏零增。"""
    ok = True
    status, board = call("GET", BOARD_PATH, token=token, base=base)
    if status != 200:
        print(f"[incident] 色库页读取失败 HTTP {status} {board}")
        return False
    row = next((x for x in board.get("items", []) if int(x.get("swatch_id", -1)) == ref_id), None)
    if row is None:
        print(f"[incident] 色库页未见夹具 swatch_id={ref_id}")
        return False
    print(f"[incident] 色库页行：{row.get('swatch_code')} state={row.get('label_state')} "
          f"production={row.get('production')} green={row.get('green')} tag_class={row.get('tag_class')}")
    if row.get("production") is True or row.get("green") is True or row.get("tag_class") == "ok":
        print("[incident] !! 量产假绿：未核验辛班试样被色库页刷成量产正式绿")
        ok = False
    else:
        print("[incident] 色库页未把试样刷成量产假绿（红标禁标）")

    prod_code = f"PL-RACE-{int(time.time())}"
    status, data = call("POST", LABEL_PATH, token=token,
                        body={"prod_label_code": prod_code, "swatch_id": ref_id}, base=base)
    err = str(data.get("error", ""))
    print(f"[incident] 未核验试样开量产写口 {prod_code} -> HTTP {status} {err[:140]}")
    if status == 400 and ("试样" in err and "核验" in err):
        print("[incident] 甲路径事务拒写正确（试样态核验闸不过，正式量产栏零新增）")
    else:
        print(f"[incident] !! 写口未按口径拒写（期望 400 且错误含『试样』『核验』）")
        ok = False

    status2, board2 = call("GET", BOARD_PATH, token=token, base=base)
    row2 = next((x for x in board2.get("items", []) if int(x.get("swatch_id", -1)) == ref_id), None)
    if row2 and (row2.get("production") is not False or row2.get("tag_class") == "ok"):
        print("[incident] !! 拒写后色库页状态异常翻绿")
        ok = False
    return ok


def main() -> int:
    ap = argparse.ArgumentParser(description="tannbark-08 试样标批闸并发双请求脚本")
    ap.add_argument("base_pos", nargs="?", default=None, help="BASE_URL 位置参数")
    ap.add_argument("--base", default=None, help="BASE_URL 选项")
    args = ap.parse_args()
    base = args.base or args.base_pos or os.environ.get("BASE_URL", DEFAULT_BASE)
    base = base.rstrip("/")
    print(f"=== race_tb_f08_label · {LOCK_KEY} 并发双请求 · base={base} ===")
    try:
        token = login(base)
        ref_id = ensure_fixture(base, token)
        race_ok = race_lock(base, token, ref_id)
        incident_ok = check_incident(base, token, ref_id)
    except Exception as e:  # noqa: BLE001
        print(f"[fatal] {type(e).__name__}: {e}")
        print("RESULT=RED")
        return 1

    if race_ok and incident_ok:
        print("RESULT=GREEN：试样标批闸无双成（唯一胜方）；未核验试样写口被甲事务拒写、色库页无量产假绿。")
        return 0
    print("RESULT=RED：存在锁双成或事故口径失效，按任务要求判红。")
    return 1


if __name__ == "__main__":
    sys.exit(main())
