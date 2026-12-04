"""tannbark-08 · 失败测甲（tests/tb_f08_swatch_label.py）。

事故夹具（逐字）：「试样被标量产批」——辛班试样色卡 ``SW-F08-XIN-08``
（色号 ``COL-F08-XIN-08``，来源辛班试样鞣制场次 ``TAN-F08-XIN-08``，
角标「试样·辛班」）处于「试样待核」、无任何试样态核验记录，
却被色库页标成量产正式批（事故现象逐字口径：**试样行仍写量产标记**）。

本班写路径【择甲】（取舍段写死，禁止甲乙两路并用）：
    试样态核验闸校验与量产标记写入放进同一数据库事务落库；
    核验不过 / 量产主键列被试样角标占用 → 事务回滚，
    色库台账正式量产栏 ``color_production_ledger`` 零新增，
    「试样标批闸」锁行一并回滚无残留。

红期约定：实现落地前本文件按用例复现事故——
缺 ``backend.swatch_flow`` / ``backend.color_ledger_flow`` / 新表 /
交接簿与色库页工件时 pytest 先红；见红后才准改源码。
"""
from __future__ import annotations

import json
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

# —— 与 backend.policy / backend.label_gate_lock 约定的逐字锚点 ——
ID = "tannbark-08"
LOCK_KIND = "试样标批闸"
INCIDENT_PHRASE = "试样被标量产批"
INCIDENT_FULL_PHRASE = "辛班试样色卡被色库页标成量产正式批"
MAIN_CHAIN = "试样色卡被色库页标成量产批"

# —— tannbark-08 专属夹具编号（禁止借邻题 LOT-24-* / LOT-F02-* / CUT-FAIL 代过）——
SWATCH_CODE = "SW-F08-XIN-08"
COLOR_CODE = "COL-F08-XIN-08"
COLOR_NAME = "辛班栲胶棕"
SOURCE_BATCH_CODE = "TAN-F08-XIN-08"
CORNER_BADGE = "试样·辛班"
READY_PROD_CODE = "PL-F08-XIN-08-01"

TANNER = {"id": 1, "username": "tanner", "display_name": "鞣制工", "role": "工段长"}
VIEWER = {"id": 2, "username": "viewer", "display_name": "参观员", "role": "只读"}


# ---------------------------------------------------------------------------
# 临时库 / 事故夹具构造（只用既有 store 建表；f08 新表由实现的 SCHEMA 建立）
# ---------------------------------------------------------------------------
def make_db(tmp_path, name: str = "tb_f08.db"):
    from backend.store import bootstrap, connect

    d = Path(tmp_path)
    d.mkdir(parents=True, exist_ok=True)
    path = d / name
    conn = connect(path)
    bootstrap(conn)
    return path, conn


def build_incident(conn, *, swatch_code: str = SWATCH_CODE, created_at: str = "2026-12-04T01:51:00+00:00") -> dict:
    """构造「试样被标量产批」事故现场：辛班试样色卡，试样待核、无核验记录。

    同时补一条辛班试样鞣制场次（挂既有小批槽 V-西-04 / 白鞣试验配方 LIQ-WT-07），
    作为色卡来源链；不触碰既有种子行。
    """
    batch = conn.execute(
        "SELECT id FROM tan_batches WHERE batch_code=?", (SOURCE_BATCH_CODE,)
    ).fetchone()
    if batch is None:
        cur = conn.execute(
            """
            INSERT INTO tan_batches
              (batch_code, vat_id, recipe_id, pool_id, head_in, status,
               formal_close, close_mode, operator, started_at, closed_at, note)
            VALUES (?, 4, 2, NULL, 12, '试样结批', 0, 'trial', '鞣制工', ?, '',
                    'tannbark-08 辛班试样鞣制场次（色卡来源）')
            """,
            (SOURCE_BATCH_CODE, created_at),
        )
        batch_id = int(cur.lastrowid)
    else:
        batch_id = int(batch["id"])

    sw = conn.execute(
        "SELECT id FROM sample_swatches WHERE swatch_code=?", (swatch_code,)
    ).fetchone()
    if sw is None:
        cur = conn.execute(
            """
            INSERT INTO sample_swatches
              (swatch_code, color_code, color_name, shift, source_batch_code,
               corner_badge, sample_state, verified, operator, note, created_at)
            VALUES (?, ?, ?, '辛班', ?, ?, '试样待核', 0, '辛班工段',
                    'tannbark-08 事故夹具：辛班试样色卡，未做试样态核验', ?)
            """,
            (swatch_code, COLOR_CODE, COLOR_NAME, SOURCE_BATCH_CODE, CORNER_BADGE, created_at),
        )
        swatch_id = int(cur.lastrowid)
    else:
        swatch_id = int(sw["id"])
    conn.commit()
    return {
        "swatch_id": swatch_id,
        "swatch_code": swatch_code,
        "color_code": COLOR_CODE,
        "batch_id": batch_id,
        "batch_code": SOURCE_BATCH_CODE,
        "corner_badge": CORNER_BADGE,
    }


@pytest.fixture
def api(tmp_path, monkeypatch):
    """TestClient + 指向临时库的 app 全局连接；固定 TANNBARK_DB，
    使锁端点的独立短连接也落在同一临时库。"""
    from fastapi.testclient import TestClient

    import app as appmod

    path, conn = make_db(tmp_path)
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


def _formal_count(conn, swatch_id: int | None = None) -> int:
    if swatch_id is None:
        return int(conn.execute("SELECT COUNT(*) FROM color_production_ledger").fetchone()[0])
    return int(
        conn.execute(
            "SELECT COUNT(*) FROM color_production_ledger WHERE swatch_id=?", (swatch_id,)
        ).fetchone()[0]
    )


def _lock_residue(conn, ref_id: int) -> int:
    return int(
        conn.execute(
            "SELECT COUNT(*) FROM mutex_locks WHERE kind=? AND ref_id=?",
            (LOCK_KIND, ref_id),
        ).fetchone()[0]
    )


# ---------------------------------------------------------------------------
# 0. 夹具独立性：f08 必须用自己的「试样被标量产批」夹具，不得借邻题代过
# ---------------------------------------------------------------------------
def test_incident_fixture_is_tannbark08_own_chain(tmp_path):
    from backend import policy, swatch_flow

    _path, conn = make_db(tmp_path)
    fx = build_incident(conn)
    gate = swatch_flow.sample_state_gate(conn, fx["swatch_id"])
    assert gate["complete"] is False
    assert "试样" in gate["reason"] or "核验" in gate["reason"]

    assert fx["swatch_code"] == SWATCH_CODE
    assert fx["corner_badge"] == CORNER_BADGE
    # 专属编号，不是母题种子 LOT-24-0881 / TAN-241120 / CUT-FAIL，也不是 f02 的 LOT-F02-*
    assert not fx["swatch_code"].startswith(("LOT-24", "LOT-F02", "SW-F02"))
    assert policy.TB_F08_ID == ID
    assert policy.TB_F08_INCIDENT_PHRASE == INCIDENT_PHRASE
    assert policy.TB_F08_MAIN_CHAIN == MAIN_CHAIN
    assert policy.TB_F08_LOCK_KIND == LOCK_KIND == "试样标批闸"
    assert policy.TB_F08_WRITE_PATH == "甲"
    conn.close()


# ---------------------------------------------------------------------------
# 1. 甲路径核心边界：未核验试样 → 量产标记写口必须失败，正式栏零新增、锁无残留
#    红期事故现象「试样行仍写量产标记」在此被掐死。
# ---------------------------------------------------------------------------
def test_jia_unverified_sample_label_adds_no_formal_mark(tmp_path):
    from backend import color_ledger_flow, policy

    _path, conn = make_db(tmp_path)
    fx = build_incident(conn)

    before_all = _formal_count(conn)
    before_swatch = _formal_count(conn, fx["swatch_id"])

    with pytest.raises(policy.RuleError) as exc:
        color_ledger_flow.label_as_production(
            conn,
            TANNER,
            prod_label_code="PL-F08-JIA-REPRO",
            swatch_id=fx["swatch_id"],
            note="复现：辛班试样色卡被色库页标成量产正式批",
        )
    # 拒绝口径必须点明试样态核验闸
    assert "试样" in str(exc.value) and "核验" in str(exc.value), str(exc.value)

    # —— 落库边界可断言：正式量产栏不增行（事故现象「试样行仍写量产标记」不成立）——
    assert _formal_count(conn) == before_all == 0
    assert _formal_count(conn, fx["swatch_id"]) == before_swatch == 0
    assert _lock_residue(conn, fx["swatch_id"]) == 0, "甲事务回滚后试样标批闸锁行残留"

    sample = conn.execute(
        "SELECT * FROM sample_swatches WHERE id=?", (fx["swatch_id"],)
    ).fetchone()
    # 试样行自身不得被改写成量产态；角标保持试样角标
    assert sample["verified"] == 0
    assert sample["sample_state"] == "试样待核"
    assert sample["corner_badge"] == CORNER_BADGE
    # 量产主键列里不得出现试样色卡号或角标（试样角标禁止写入量产主键列）
    pk_violation = conn.execute(
        """
        SELECT COUNT(*) FROM color_production_ledger
        WHERE prod_label_code IN (?, ?)
        """,
        (SWATCH_CODE, CORNER_BADGE),
    ).fetchone()[0]
    assert int(pk_violation) == 0

    cols = {r[1] for r in conn.execute("PRAGMA table_info(color_production_ledger)")}
    assert {"prod_label_code", "swatch_id", "state_check_id", "label_mark", "write_path", "status"} <= cols
    conn.close()


def test_jia_rejection_via_http_is_400_and_lands_nothing(api):
    fx = build_incident(api.conn)
    headers = auth_headers(api.client)
    r = api.client.post(
        "/api/color/ledger/labels",
        headers=headers,
        json={
            "prod_label_code": "PL-F08-JIA-HTTP-REPRO",
            "swatch_id": fx["swatch_id"],
            "note": "HTTP 复现事故",
        },
    )
    assert r.status_code == 400, r.text
    body = r.json()
    assert body["ok"] is False
    assert "试样" in body["error"] and "核验" in body["error"]
    assert _formal_count(api.conn, fx["swatch_id"]) == 0
    assert _lock_residue(api.conn, fx["swatch_id"]) == 0


def test_viewer_cannot_label_production(api):
    fx = build_incident(api.conn)
    headers = auth_headers(api.client, "viewer", "bark-demo")
    r = api.client.post(
        "/api/color/ledger/labels",
        headers=headers,
        json={"prod_label_code": "PL-F08-VIEWER", "swatch_id": fx["swatch_id"]},
    )
    assert r.status_code == 401, r.text


# ---------------------------------------------------------------------------
# 2. 正向联调（跨模块一笔通）：试样色卡服务落试样态核验
#    → 色库台账服务甲事务写量产标记，正式栏恰一行、主键独立
# ---------------------------------------------------------------------------
def test_jia_verified_sample_then_label_lands_exactly_one_row(tmp_path):
    from backend import color_ledger_flow, swatch_flow

    _path, conn = make_db(tmp_path)
    fx = build_incident(conn)

    verified = swatch_flow.verify_sample_state(
        conn,
        TANNER,
        fx["swatch_id"],
        check_code="CHK-F08-XIN-OK",
        memo="辛班试样色卡对色核验通过",
    )
    assert verified["gate"]["complete"] is True
    assert verified["check"]["check_code"] == "CHK-F08-XIN-OK"

    rec = color_ledger_flow.label_as_production(
        conn,
        TANNER,
        prod_label_code=READY_PROD_CODE,
        swatch_id=fx["swatch_id"],
        note="试样核验通过后升量产正式批（甲事务）",
    )
    assert rec["status"] == "正式入账"
    assert str(rec["write_path"]).startswith("甲")
    assert int(rec["state_check_id"]) == int(verified["check"]["id"])
    # 量产主键独立编号，绝不等于试样色卡号/角标
    assert rec["prod_label_code"] == READY_PROD_CODE
    assert rec["prod_label_code"] != SWATCH_CODE
    assert rec["prod_label_code"] != CORNER_BADGE

    rows = conn.execute(
        "SELECT * FROM color_production_ledger WHERE swatch_id=? ORDER BY id",
        (fx["swatch_id"],),
    ).fetchall()
    assert len(rows) == 1
    assert rows[0]["prod_label_code"] == READY_PROD_CODE
    assert _lock_residue(conn, fx["swatch_id"]) == 0

    # 同一试样不得重复标量产
    with pytest.raises(Exception):
        color_ledger_flow.label_as_production(
            conn,
            TANNER,
            prod_label_code="PL-F08-XIN-08-DUP",
            swatch_id=fx["swatch_id"],
        )
    assert _formal_count(conn, fx["swatch_id"]) == 1
    conn.close()


def test_corner_badge_or_swatch_code_never_writes_production_pk(tmp_path):
    """试样角标禁止写入量产主键列：即便核验通过，主键列填试样号/角标也必须拒。"""
    from backend import color_ledger_flow, policy, swatch_flow

    _path, conn = make_db(tmp_path)
    fx = build_incident(conn)
    swatch_flow.verify_sample_state(
        conn, TANNER, fx["swatch_id"], check_code="CHK-F08-PK", memo="核验"
    )

    for bad_code in (SWATCH_CODE, CORNER_BADGE):
        with pytest.raises(policy.RuleError) as exc:
            color_ledger_flow.label_as_production(
                conn, TANNER, prod_label_code=bad_code, swatch_id=fx["swatch_id"]
            )
        assert ("主键" in str(exc.value) or "角标" in str(exc.value) or "色卡号" in str(exc.value)), (
            bad_code,
            str(exc.value),
        )
        assert _formal_count(conn, fx["swatch_id"]) == 0
    conn.close()


def test_verify_requires_check_code_and_blocks_double_verify(tmp_path):
    from backend import policy, swatch_flow

    _path, conn = make_db(tmp_path)
    fx = build_incident(conn)
    with pytest.raises(policy.RuleError):
        swatch_flow.verify_sample_state(conn, TANNER, fx["swatch_id"], check_code="")
    swatch_flow.verify_sample_state(
        conn, TANNER, fx["swatch_id"], check_code="CHK-F08-DUP", memo="首次"
    )
    with pytest.raises(policy.RuleError):
        swatch_flow.verify_sample_state(
            conn, TANNER, fx["swatch_id"], check_code="CHK-F08-DUP2", memo="重复核验"
        )
    assert conn.execute("SELECT COUNT(*) FROM swatch_state_checks").fetchone()[0] == 1
    conn.close()


# ---------------------------------------------------------------------------
# 3. 事故夹具 HTTP 端点（race 脚本与色库页「复现夹具」按钮共用，幂等）
# ---------------------------------------------------------------------------
def test_fixture_endpoint_ensures_incident_idempotently(api):
    headers = auth_headers(api.client)
    r1 = api.client.post("/api/color/fixture/tannbark-08", headers=headers, json={})
    assert r1.status_code == 200, r1.text
    fx1 = r1.json()["fixture"]
    assert fx1["incident_id"] == ID
    assert fx1["swatch_code"] == SWATCH_CODE
    assert fx1["lock_key"] == LOCK_KIND
    assert fx1["gate_complete"] is False

    r2 = api.client.post("/api/color/fixture/tannbark-08", headers=headers, json={})
    assert r2.status_code == 200, r2.text
    assert r2.json()["fixture"]["swatch_id"] == fx1["swatch_id"]

    r3 = api.client.post("/api/color/fixture/tannbark-08")
    assert r3.status_code == 401


# ---------------------------------------------------------------------------
# 4. 交接簿 / 对照栏：事故另抄、争用键、甲乙分栏、三口令逐字
# ---------------------------------------------------------------------------
def test_handbook_api_carries_incident_lock_key_and_separated_columns(api):
    headers = auth_headers(api.client)
    r = api.client.get("/api/handbook", headers=headers)
    assert r.status_code == 200, r.text
    handover = r.json()["data"]["handover_tannbark08"]

    assert handover["id"] == ID
    assert handover["incident_phrase"] == INCIDENT_PHRASE
    assert handover["incident_full_phrase"] == INCIDENT_FULL_PHRASE
    assert handover["lock_key"] == LOCK_KIND
    assert handover["main_chain"] == MAIN_CHAIN
    assert handover["chosen_path"] == "甲"
    assert "事务" in handover["chosen_path_name"]

    blob = json.dumps(handover, ensure_ascii=False)
    for anchor in (
        "试样态核验",
        "量产标记",
        "影子标批匣",
        "SWATCH-GATE-试样态核验",
        "COLOR-LIB-量产标记",
        "SHADOW-LABEL-BOX",
        "LOCK-试样标批闸",
    ):
        assert anchor in blob, f"对照栏缺口令/术语：{anchor}"

    rows = {row["item"]: row for row in handover["comparison"]}
    symptom = next(row for item, row in rows.items() if "红测症状" in item)
    # 工单硬性分栏：甲句「试样行仍写量产标记」与乙句「色库页把试样刷成量产假绿」
    # 必须落在不同栏位（jia / yi），不得同句混用。
    assert "试样行仍写量产标记" in symptom["jia"], symptom["jia"]
    assert "色库页把试样刷成量产假绿" in symptom["yi"], symptom["yi"]
    assert symptom["jia"] != symptom["yi"]
    for row in handover["comparison"]:
        assert row["jia"] and row["yi"] and row["race"], "对照栏甲/乙/争用三栏不得空缺"

    commands = {c["slot"]: c for c in handover["commands"]}
    assert commands["试样态核验闸"]["command"] == "SWATCH-GATE-试样态核验"
    assert commands["量产标记写口"]["command"] == "COLOR-LIB-量产标记"
    assert commands["影子标批匣"]["command"] == "SHADOW-LABEL-BOX"


def test_handover_markdown_book_copies_incident_and_lock_key():
    p = ROOT / "docs" / "HANDOVER-tannbark-08.md"
    assert p.is_file(), "交接簿 docs/HANDOVER-tannbark-08.md 缺失"
    txt = p.read_text(encoding="utf-8")
    for anchor in (
        "tannbark-08",
        "试样被标量产批",
        "辛班试样色卡被色库页标成量产正式批",
        "试样标批闸",
        "试样行仍写量产标记",
        "色库页把试样刷成量产假绿",
        "试样态核验",
        "量产标记",
        "影子标批匣",
        "SWATCH-GATE-试样态核验",
        "COLOR-LIB-量产标记",
        "SHADOW-LABEL-BOX",
        "甲",
        "乙",
    ):
        assert anchor in txt, f"交接簿缺锚点：{anchor}"


# ---------------------------------------------------------------------------
# 5. 禁止两路并用：甲为唯一写路径；代码与 schema 中不得出现影子标批匣写路径
# ---------------------------------------------------------------------------
def test_write_path_is_jia_only_no_shadow_label_write_path_in_code():
    ledger_src = (ROOT / "backend" / "color_ledger_flow.py").read_text(encoding="utf-8").lower()
    schema_src = (ROOT / "backend" / "store.py").read_text(encoding="utf-8").lower()
    assert "shadow_label" not in ledger_src, "色库台账服务不得出现影子标批匣写路径（禁止两路并用）"
    assert "shadow_label_box" not in schema_src, "schema 不得建影子标批匣表"
    assert "shadow" not in ledger_src.replace("shadow-label-box", ""), (
        "甲写路径服务不得夹带影子匣分支"
    )

    from backend import policy

    assert policy.TB_F08_WRITE_PATH == "甲"
    assert "同事务" in policy.TB_F08_CORRECTNESS
    assert "零新增" in policy.TB_F08_CORRECTNESS or "零增行" in policy.TB_F08_CORRECTNESS
    assert policy.TB_F08_LOCK_KIND == "试样标批闸"
