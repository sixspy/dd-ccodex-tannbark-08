"""tannbark-08 · 失败测乙面（tests/tb_f08_mirage_swatch.py）。

断言事故的页面形态（逐字口径）：**色库页把试样刷成量产假绿**——
辛班未核验试样色卡在色库页读模型里不得呈现量产正式绿标。

修复后必须成立：
  - 色库页读模型的 production / green / tag_class / writable 只由
    色库台账正式量产栏 ``color_production_ledger`` 行 + 试样态核验闸派生，
    不接受任何客户端传入状态；
  - 未核验夹具行 ``production=False、green=False、tag_class='bad'``；
  - 色库页模板绿标 class 绑定 ``row.tag_class``，标量产按钮
    ``:disabled`` 绑定 ``selected.writable``；
  - 页序色库页起手、试样页再核（index.html / app.js 同序）；
  - 五页在册可服务：色库页 / 试样页 / 鞣槽页(batches) / 总览页(dashboard) / 干燥页(dry)；
  - 总览对账是独立集合核对（正式行 ↔ 试样/核验逐行反连），
    能抓「试样角标写入量产主键列」的脏行，与页面绿标不同构。

说明：本班写路径择甲（见 tb_f08_swatch_label.py），乙路径的影子标批匣
仅在交接簿对照栏留口令；本文件守护的是【页面假绿】独立表面，不启用影子写路径。
"""
from __future__ import annotations

import re
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

LOCK_KIND = "试样标批闸"
MAIN_CHAIN = "试样色卡被色库页标成量产批"
SWATCH_CODE = "SW-F08-XIN-08"
COLOR_CODE = "COL-F08-XIN-08"
COLOR_NAME = "辛班栲胶棕"
SOURCE_BATCH_CODE = "TAN-F08-XIN-08"
CORNER_BADGE = "试样·辛班"
READY_SWATCH_CODE = "SW-F08-XIN-08-READY"
READY_PROD_CODE = "PL-F08-XIN-READY-01"
TANNER = {"id": 1, "username": "tanner", "display_name": "鞣制工", "role": "工段长"}


def make_db(tmp_path, name: str = "tb_f08_mirage.db"):
    from backend.store import bootstrap, connect

    d = Path(tmp_path)
    d.mkdir(parents=True, exist_ok=True)
    path = d / name
    conn = connect(path)
    bootstrap(conn)
    return path, conn


def build_incident(conn, *, swatch_code: str = SWATCH_CODE, created_at: str = "2026-12-04T01:51:00+00:00") -> dict:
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
    cur = conn.execute(
        """
        INSERT INTO sample_swatches
          (swatch_code, color_code, color_name, shift, source_batch_code,
           corner_badge, sample_state, verified, operator, note, created_at)
        VALUES (?, ?, ?, '辛班', ?, ?, '试样待核', 0, '辛班工段',
                'tannbark-08 事故夹具：辛班试样色卡，未做试样态核验', ?)
        ON CONFLICT(swatch_code) DO NOTHING
        """,
        (swatch_code, COLOR_CODE, COLOR_NAME, SOURCE_BATCH_CODE, CORNER_BADGE, created_at),
    )
    swatch_id = int(
        conn.execute("SELECT id FROM sample_swatches WHERE swatch_code=?", (swatch_code,)).fetchone()["id"]
    )
    conn.commit()
    return {"swatch_id": swatch_id, "swatch_code": swatch_code}


def seed_ready_labeled_swatch(conn) -> dict:
    """造一个已核验、已由甲事务正式标量产的对照色卡（绿标正确行）。"""
    from backend import color_ledger_flow, swatch_flow

    fx = build_incident(conn, swatch_code=READY_SWATCH_CODE)
    swatch_flow.verify_sample_state(
        conn, TANNER, fx["swatch_id"], check_code="CHK-F08-READY", memo="对照：核验通过"
    )
    rec = color_ledger_flow.label_as_production(
        conn, TANNER, prod_label_code=READY_PROD_CODE, swatch_id=fx["swatch_id"],
        note="对照正式量产色卡",
    )
    fx["prod_label_code"] = rec["prod_label_code"]
    return fx


@pytest.fixture
def api(tmp_path, monkeypatch):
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


# ---------------------------------------------------------------------------
# 1. 色库页读模型：未核验试样行不得刷成量产假绿
# ---------------------------------------------------------------------------
def test_color_library_board_unverified_sample_is_not_production_green(tmp_path):
    from backend import color_ledger_flow

    _path, conn = make_db(tmp_path)
    incident = build_incident(conn)
    ready = seed_ready_labeled_swatch(conn)

    items = color_ledger_flow.color_library_board(conn)
    by_id = {row["swatch_id"]: row for row in items}
    assert len(items) >= 2

    bad = by_id[incident["swatch_id"]]
    assert bad["swatch_code"] == SWATCH_CODE
    assert bad["shift"] == "辛班"
    assert bad["corner_badge"] == CORNER_BADGE
    assert bad["gate_complete"] is False
    assert bad["writable"] is False
    assert bad["production"] is False, "未核验试样被读模型标成量产（写口/读模型假绿）"
    assert bad["green"] is False, "色库页把试样刷成量产假绿"
    assert bad["tag_class"] != "ok"
    assert bad["tag_class"] == "bad"
    assert "试样" in bad["label_state"] and ("禁" in bad["label_state"] or "未核验" in bad["label_state"])
    assert bad["prod_label_code"] in ("", None)
    assert bad["lock_key"] == LOCK_KIND

    good = by_id[ready["swatch_id"]]
    assert good["gate_complete"] is True
    assert good["production"] is True
    assert good["green"] is True
    assert good["tag_class"] == "ok"
    assert good["prod_label_code"] == READY_PROD_CODE
    # 正确绿标行的量产主键是独立批号，不是试样号/角标
    assert good["prod_label_code"] != READY_SWATCH_CODE
    conn.close()


def test_api_color_board_marks_sample_red_and_label_still_rejected(api):
    incident = build_incident(api.conn)
    headers = auth_headers(api.client)

    r = api.client.get("/api/color/library/board", headers=headers)
    assert r.status_code == 200, r.text
    row = next(x for x in r.json()["items"] if x["swatch_id"] == incident["swatch_id"])
    assert row["production"] is False
    assert row["green"] is False
    assert row["tag_class"] == "bad"

    # 绕过页面直调标量产写口，甲事务仍硬拒
    w = api.client.post(
        "/api/color/ledger/labels",
        headers=headers,
        json={"prod_label_code": "PL-MIRAGE-REPRO", "swatch_id": incident["swatch_id"]},
    )
    assert w.status_code == 400, w.text
    assert "试样" in w.json()["error"]

    # 再刷色库页：未核验行依旧红，不存在「错误请求一次就翻绿」通道
    r2 = api.client.get("/api/color/library/board", headers=headers)
    row2 = next(x for x in r2.json()["items"] if x["swatch_id"] == incident["swatch_id"])
    assert row2["green"] is False
    assert row2["tag_class"] != "ok"
    assert row2["production"] is False


def test_color_board_requires_login(api):
    r = api.client.get("/api/color/library/board")
    assert r.status_code == 401


# ---------------------------------------------------------------------------
# 2. 前端色库页/试样页工件：绿标绑定服务端 tag_class、按钮禁用、页序色库先于试样
# ---------------------------------------------------------------------------
def test_colorlib_page_source_binds_green_to_server_state():
    js = (ROOT / "frontend" / "js" / "views" / "colorlib.js").read_text(encoding="utf-8")
    assert "ViewColorLib" in js
    assert "colorBoard" in js  # BarkApi.colorBoard()
    # 绿标/样式必须由服务端 row.tag_class / row.green 驱动，禁止硬编码 ok
    assert "row.tag_class" in js
    assert re.search(r":class=\"[^\"]*row\.tag_class", js), "绿标 class 未绑定 row.tag_class"
    assert "row.green" in js or "row.production" in js
    assert ":disabled=\"!selected || !selected.writable\"" in js, "标量产按钮未按服务端 writable 禁用"
    # 页面必须把事故口径与争用键写出来
    assert "假绿" in js or "量产假绿" in js
    assert "试样" in js
    assert LOCK_KIND in js
    assert "COLOR-LIB-量产标记" in js


def test_swatch_page_source_is_second_page_with_verify_action():
    js = (ROOT / "frontend" / "js" / "views" / "swatch.js").read_text(encoding="utf-8")
    assert "ViewSwatch" in js
    assert "试样态核验" in js
    assert "corner_badge" in js, "试样页必须展示试样角标字段"
    assert "colorSwatchVerify" in js or "/verify" in js, "试样页必须能落试样态核验"
    assert LOCK_KIND in js or "试样标批闸" in js


def test_index_and_app_register_pages_colorlib_before_swatch():
    html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    assert "js/views/colorlib.js" in html
    assert "js/views/swatch.js" in html
    assert "js/views/dry.js" in html
    assert html.index("views/colorlib.js") < html.index("views/swatch.js"), "页序须色库页起手再核试样页"

    app_js = (ROOT / "frontend" / "js" / "app.js").read_text(encoding="utf-8")
    assert "ViewColorLib" in app_js and "ViewSwatch" in app_js and "ViewDry" in app_js
    m_color = re.search(r"\{\s*id:\s*[\"']colorlib[\"']", app_js)
    m_swatch = re.search(r"\{\s*id:\s*[\"']swatch[\"']", app_js)
    assert m_color and m_swatch
    assert m_color.start() < m_swatch.start(), "导航页序必须色库页在试样页之前"
    # 五页锚词齐全
    for word in ("色库", "试样", "鞣槽", "总览", "干燥"):
        assert word in app_js, f"导航/骨架缺五页锚词：{word}"


def test_static_page_assets_served_by_stack(api):
    r = api.client.get("/assets/js/views/colorlib.js")
    assert r.status_code == 200
    assert "row.tag_class".encode() in r.content
    r2 = api.client.get("/assets/js/views/swatch.js")
    assert r2.status_code == 200
    assert "试样态核验".encode("utf-8") in r2.content
    r3 = api.client.get("/assets/js/views/dry.js")
    assert r3.status_code == 200
    assert "干燥".encode("utf-8") in r3.content
    r4 = api.client.get("/")
    assert r4.status_code == 200 and "制革鞣制台".encode("utf-8") in r4.content


# ---------------------------------------------------------------------------
# 3. 五页在册：鞣槽页 / 总览页 / 干燥页 既有或新增视图仍注册可服务（防联改回归）
# ---------------------------------------------------------------------------
def test_other_named_pages_still_present_and_wired():
    batches = (ROOT / "frontend" / "js" / "views" / "batches.js").read_text(encoding="utf-8")
    dashboard = (ROOT / "frontend" / "js" / "views" / "dashboard.js").read_text(encoding="utf-8")
    dry = (ROOT / "frontend" / "js" / "views" / "dry.js").read_text(encoding="utf-8")
    api_js = (ROOT / "frontend" / "js" / "api.js").read_text(encoding="utf-8")

    assert "ViewBatches" in batches and "鞣制场次" in batches  # 鞣槽页
    assert "ViewDashboard" in dashboard  # 总览页
    assert "colorOverview" in dashboard and "reconcile" in dashboard, "总览页未接色库对账面板"
    assert "ViewDry" in dry and "干燥" in dry  # 干燥页
    assert "colorBoard" in api_js and "colorLabel" in api_js and "colorOverview" in api_js


# ---------------------------------------------------------------------------
# 4. 对账假绿不同构：独立集合核对能抓「角标写入量产主键列」脏行
# ---------------------------------------------------------------------------
def test_overview_reconciliation_catches_corner_badge_in_production_pk(tmp_path):
    from backend import color_ledger_flow

    _path, conn = make_db(tmp_path)
    incident = build_incident(conn)

    overview = color_ledger_flow.color_overview(conn)
    assert overview["id"] == "tannbark-08" or overview["incident_id"] == "tannbark-08"
    assert overview["lock_key"] == LOCK_KIND
    rec = overview["reconcile"]
    assert rec["green"] is True
    assert rec["mismatches"] == []

    # 正常落一条对照正式行
    seed_ready_labeled_swatch(conn)
    assert color_ledger_flow.reconcile_color_library(conn)["green"] is True

    # 模拟事故脏写：绕过服务，直接把试样色卡号塞进量产主键列（角标/试样号写量产主键）
    conn.execute(
        """
        INSERT INTO color_production_ledger
          (prod_label_code, swatch_id, swatch_code, color_code, color_name, shift,
           label_mark, gate_command, label_command, write_path, operator,
           status, labeled_at, note)
        VALUES (?, ?, ?, ?, ?, '辛班', '量产正式批', 'SWATCH-GATE-试样态核验',
                'COLOR-LIB-量产标记', '事故旧写口', '辛班工段', '正式入账',
                '2026-12-04T02:00:00+00:00', '模拟色库页误标脏行')
        """,
        (SWATCH_CODE, incident["swatch_id"], SWATCH_CODE, COLOR_CODE, COLOR_NAME),
    )
    conn.commit()

    rec_bad = color_ledger_flow.reconcile_color_library(conn)
    assert rec_bad["green"] is False
    assert rec_bad["mismatches"], "对账未发现试样号占用量产主键列的脏行"
    blob = str(rec_bad["mismatches"], ensure_ascii=False) if isinstance(rec_bad["mismatches"], bytes) else json_dumps(rec_bad["mismatches"])
    assert SWATCH_CODE in blob, rec_bad["mismatches"]

    # 读模型绿标字段与对账字段不同构
    board = color_ledger_flow.color_library_board(conn)
    bad_row = next(r for r in board if r["swatch_id"] == incident["swatch_id"])
    assert "tag_class" in bad_row and "writable" in bad_row
    assert "mismatches" in rec_bad and "basis" in rec_bad
    conn.close()


def json_dumps(obj) -> str:
    import json

    return json.dumps(obj, ensure_ascii=False)


def test_overview_api_reports_reconcile(api):
    build_incident(api.conn)
    headers = auth_headers(api.client)
    r = api.client.get("/api/color/overview", headers=headers)
    assert r.status_code == 200, r.text
    data = r.json()["data"]
    assert data["main_chain"] == MAIN_CHAIN
    assert data["lock_key"] == LOCK_KIND
    assert "reconcile" in data and "board" in data
