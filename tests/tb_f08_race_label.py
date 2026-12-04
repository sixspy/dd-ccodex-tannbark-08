"""tannbark-08 · 争用失败测（tests/tb_f08_race_label.py）。

互斥名逐字固定为「试样标批闸」（落 ``mutex_locks.kind``，``ref_id = 试样色卡 id``）。
断言：同一试样色卡上两个持有者并发获取该锁时【不得双成】——
恰有一个成功，另一个必须失败；若锁失效导致两个都获锁（双成），本测即红
（红的对象是「双成」本身）。

另含：
  - 经由既有 ``backend.mutex`` 用逐字键的跨连接并发核对（兼容锁争用服务口径）；
  - HTTP 锁端点的串行第二持有者拒绝、释放后可再获；
  - 仓库根并发双请求脚本 ``race_tb_f08_label.py`` 的契约与端到端实跑
    （起 uvicorn 子进程，脚本自身输出 RESULT=GREEN/RED）。

争用段另起，不与甲/乙写路径选型混用：本文件只裁锁，不替写路径背书。
"""
from __future__ import annotations

import os
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
LOCK_KIND = "试样标批闸"
SWATCH_CODE = "SW-F08-XIN-08"
COLOR_CODE = "COL-F08-XIN-08"
COLOR_NAME = "辛班栲胶棕"
SOURCE_BATCH_CODE = "TAN-F08-XIN-08"
CORNER_BADGE = "试样·辛班"


def make_db(tmp_path, name: str = "tb_f08_race.db"):
    from backend.store import bootstrap, connect

    d = Path(tmp_path)
    d.mkdir(parents=True, exist_ok=True)
    path = d / name
    conn = connect(path)
    bootstrap(conn)
    return path, conn


def build_incident(conn, created_at: str = "2026-12-04T01:51:00+00:00") -> int:
    """返回事故夹具试样色卡 id（锁 ref_id）。"""
    conn.execute(
        """
        INSERT INTO tan_batches
          (batch_code, vat_id, recipe_id, pool_id, head_in, status,
           formal_close, close_mode, operator, started_at, closed_at, note)
        SELECT ?, 4, 2, NULL, 12, '试样结批', 0, 'trial', '鞣制工', ?, '',
               'tannbark-08 辛班试样鞣制场次（色卡来源）'
        WHERE NOT EXISTS (SELECT 1 FROM tan_batches WHERE batch_code=?)
        """,
        (SOURCE_BATCH_CODE, created_at, SOURCE_BATCH_CODE),
    )
    conn.execute(
        """
        INSERT INTO sample_swatches
          (swatch_code, color_code, color_name, shift, source_batch_code,
           corner_badge, sample_state, verified, operator, note, created_at)
        VALUES (?, ?, ?, '辛班', ?, ?, '试样待核', 0, '辛班工段',
                'tannbark-08 事故夹具：试样标批闸争用 ref', ?)
        ON CONFLICT(swatch_code) DO NOTHING
        """,
        (SWATCH_CODE, COLOR_CODE, COLOR_NAME, SOURCE_BATCH_CODE, CORNER_BADGE, created_at),
    )
    conn.commit()
    return int(
        conn.execute("SELECT id FROM sample_swatches WHERE swatch_code=?", (SWATCH_CODE,)).fetchone()["id"]
    )


@pytest.fixture
def api(tmp_path, monkeypatch):
    import types
    from fastapi.testclient import TestClient

    import app as appmod

    path, conn = make_db(tmp_path, name="tb_f08_race_api.db")
    monkeypatch.setenv("TANNBARK_DB", str(path))
    old_conn = appmod._conn
    appmod._conn = conn
    try:
        with TestClient(appmod.app) as client:
            yield types.SimpleNamespace(client=client, conn=conn, db_path=path)
    finally:
        appmod._conn = old_conn
        conn.close()


def auth_headers(client, username: str = "tanner", password: str = "bark-demo") -> dict:
    r = client.post("/api/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return {"X-Token": r.json()["token"]}


def _wait_health(base: str, timeout: float = 45.0) -> None:
    deadline = time.time() + timeout
    last = ""
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(base + "/api/health", timeout=3) as r:
                if r.status == 200:
                    return
        except Exception as e:  # noqa: BLE001
            last = str(e)
            time.sleep(0.5)
    raise RuntimeError(f"server not ready: {last}")


def _free_port() -> int:
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind(("127.0.0.1", 0))
    port = int(s.getsockname()[1])
    s.close()
    return port


# ---------------------------------------------------------------------------
# 1. 锁键逐字固定
# ---------------------------------------------------------------------------
def test_lock_key_is_exact_chinese_name():
    from backend import label_gate_lock, policy

    assert label_gate_lock.LOCK_KIND == "试样标批闸"
    assert policy.TB_F08_LOCK_KIND == "试样标批闸"
    assert LOCK_KIND == "试样标批闸"


# ---------------------------------------------------------------------------
# 2. 跨连接真并发：双 acquire 不得双成（「试样标批闸双成须红」）
# ---------------------------------------------------------------------------
def test_concurrent_acquire_of_sample_label_gate_never_double_wins(tmp_path):
    from backend import label_gate_lock
    from backend.store import connect

    db_path, seed_conn = make_db(tmp_path, name="race_lock.db")
    ref_id = build_incident(seed_conn)
    seed_conn.close()

    outcomes: dict[str, str] = {}
    errors: dict[str, str] = {}
    barrier = threading.Barrier(2)

    def worker(holder: str) -> None:
        conn = connect(db_path)
        try:
            barrier.wait(timeout=10)
            label_gate_lock.acquire(conn, ref_id, holder, commit=True)
            outcomes[holder] = "acquired"
        except Exception as e:  # noqa: BLE001
            errors[holder] = f"{type(e).__name__}: {e}"
            outcomes[holder] = "rejected"
            try:
                conn.rollback()
            except Exception:  # noqa: BLE001
                pass
        finally:
            conn.close()

    t_a = threading.Thread(target=worker, args=("race-holder-A",))
    t_b = threading.Thread(target=worker, args=("race-holder-B",))
    t_a.start()
    t_b.start()
    t_a.join(timeout=30)
    t_b.join(timeout=30)
    assert not t_a.is_alive() and not t_b.is_alive(), "并发线程超时"

    winners = [h for h, v in outcomes.items() if v == "acquired"]
    losers = [h for h, v in outcomes.items() if v == "rejected"]
    # —— 「试样标批闸双成须红」：双成（两个都 acquired）直接判失败 ——
    assert len(winners) == 1, f"锁双成！outcomes={outcomes} errors={errors}"
    assert len(losers) == 1, f"应有一个争用失败者：{outcomes}"
    assert any("试样标批闸" in msg for msg in errors.values()), errors

    check = connect(db_path)
    try:
        rows = check.execute(
            "SELECT holder FROM mutex_locks WHERE kind=? AND ref_id=?",
            (LOCK_KIND, ref_id),
        ).fetchall()
        assert len(rows) == 1
        assert rows[0]["holder"] == winners[0]
    finally:
        check.close()


def test_legacy_mutex_with_literal_key_also_excludes_second_holder(tmp_path):
    """锁争用服务若复用 backend.mutex，逐字键同样必须互斥。"""
    from backend import mutex
    from backend.store import connect

    _db_path, conn_a = make_db(tmp_path, name="race_legacy.db")
    ref_id = build_incident(conn_a)

    mutex.acquire(conn_a, LOCK_KIND, ref_id, "legacy-A")
    conn_b = connect(_db_path)
    try:
        with pytest.raises(PermissionError):
            mutex.acquire(conn_b, LOCK_KIND, ref_id, "legacy-B")
    finally:
        conn_b.close()
        mutex.release(conn_a, LOCK_KIND, ref_id, "legacy-A")
        conn_a.close()


# ---------------------------------------------------------------------------
# 3. HTTP 锁端点：串行第二持有者被拒，释放后可再获
# ---------------------------------------------------------------------------
def test_lock_http_endpoint_enforces_exclusion_and_release(api):
    ref_id = build_incident(api.conn)
    headers = auth_headers(api.client)

    r1 = api.client.post(
        "/api/color/label-gate/acquire", headers=headers, json={"ref_id": ref_id, "holder": "http-A"}
    )
    assert r1.status_code == 200, r1.text
    assert r1.json()["ok"] is True

    r2 = api.client.post(
        "/api/color/label-gate/acquire", headers=headers, json={"ref_id": ref_id, "holder": "http-B"}
    )
    assert r2.status_code == 400, r2.text
    assert "试样标批闸" in r2.json()["error"]

    rl = api.client.post(
        "/api/color/label-gate/release", headers=headers, json={"ref_id": ref_id, "holder": "http-A"}
    )
    assert rl.status_code == 200, rl.text

    r3 = api.client.post(
        "/api/color/label-gate/acquire", headers=headers, json={"ref_id": ref_id, "holder": "http-B"}
    )
    assert r3.status_code == 200, r3.text
    api.client.post(
        "/api/color/label-gate/release", headers=headers, json={"ref_id": ref_id, "holder": "http-B"}
    )

    locks = api.client.get("/api/color/label-gate/locks", headers=headers).json()["items"]
    assert all(not (x["kind"] == LOCK_KIND and x["ref_id"] == ref_id) for x in locks)


def test_lock_http_endpoint_requires_write_login(api):
    ref_id = build_incident(api.conn)
    headers = auth_headers(api.client, "viewer", "bark-demo")
    r = api.client.post(
        "/api/color/label-gate/acquire", headers=headers, json={"ref_id": ref_id, "holder": "v"}
    )
    assert r.status_code == 401


# ---------------------------------------------------------------------------
# 4. 并发双请求脚本 race_tb_f08_label：契约 + 端到端实跑
# ---------------------------------------------------------------------------
def test_race_script_file_contract():
    script = ROOT / "race_tb_f08_label.py"
    assert script.is_file(), "缺少并发双请求脚本 race_tb_f08_label.py（仓库根）"
    src = script.read_text(encoding="utf-8")
    assert LOCK_KIND in src
    assert "Thread" in src or "threading" in src
    assert "/api/color/label-gate/acquire" in src
    assert "/api/color/fixture/tannbark-08" in src
    assert "RESULT=GREEN" in src and "RESULT=RED" in src
    assert "双成" in src


def test_race_script_end_to_end_against_uvicorn(tmp_path):
    script = ROOT / "race_tb_f08_label.py"
    if not script.is_file():
        pytest.skip("race script not present yet（红期允许跳过，脚本落地后必须实跑）")

    port = _free_port()
    db_path = tmp_path / "race_e2e.db"
    log_path = tmp_path / "uvicorn.log"
    env = os.environ.copy()
    env["TANNBARK_DB"] = str(db_path)
    env["PYTHONPATH"] = str(ROOT)

    log_f = open(log_path, "wb")  # noqa: SIM115
    server = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "app:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
        ],
        cwd=str(ROOT),
        env=env,
        stdout=log_f,
        stderr=subprocess.STDOUT,
    )
    base = f"http://127.0.0.1:{port}"
    try:
        _wait_health(base)
        proc = subprocess.run(
            [sys.executable, str(script), base],
            cwd=str(ROOT),
            env=env,
            capture_output=True,
            text=True,
            timeout=120,
        )
        if proc.returncode != 0 or "RESULT=GREEN" not in proc.stdout:
            tail = log_path.read_text(encoding="utf-8", errors="replace")[-4000:]
            pytest.fail(
                f"race script failed rc={proc.returncode}\n"
                f"--- stdout ---\n{proc.stdout}\n--- stderr ---\n{proc.stderr}\n"
                f"--- server log tail ---\n{tail}"
            )
        assert "双成" in proc.stdout or "唯一" in proc.stdout
    finally:
        server.terminate()
        try:
            server.wait(timeout=10)
        except subprocess.TimeoutExpired:
            server.kill()
        log_f.close()
