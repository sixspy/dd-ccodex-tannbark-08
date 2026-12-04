"""tannbark-08 事故夹具（线上栈/并发脚本共用，幂等）。

经 ``POST /api/color/fixture/tannbark-08`` 或 ``race_tb_f08_label.py`` 调用，
在当前部署库（默认 data/tannbark.db，可用 TANNBARK_DB 覆盖）中确保存在
交班笔录所述专属场景——夹具逐字名：**「试样被标量产批」**：

    辛班试样色卡 SW-F08-XIN-08（色号 COL-F08-XIN-08「辛班栲胶棕」，
    来源辛班试样鞣制场次 TAN-F08-XIN-08，试样角标「试样·辛班」）
    —— 处于「试样待核」、没有任何试样态核验记录，
    却被色库页标成量产正式批（事故现场起点）。

与 tests/tb_f08_*.py 的构造保持同一编号口径；不触碰既有种子行、
登录账号与库路径；不得借邻题（tannbark-02 榨水干燥 / 母题封存配方 / 厚度检）
夹具代过本班独核。
"""
from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from typing import Any

SWATCH_CODE = "SW-F08-XIN-08"
COLOR_CODE = "COL-F08-XIN-08"
COLOR_NAME = "辛班栲胶棕"
SOURCE_BATCH_CODE = "TAN-F08-XIN-08"
CORNER_BADGE = "试样·辛班"
SHIFT = "辛班"
FIXTURE_MARK = "tannbark-08"


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def ensure_incident(conn: sqlite3.Connection) -> dict[str, Any]:
    """幂等确保事故夹具存在；返回 swatch/batch id 与当前核验闸状态。"""
    now = _now()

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
            (SOURCE_BATCH_CODE, now),
        )
        batch_id = int(cur.lastrowid)
    else:
        batch_id = int(batch["id"])

    sw = conn.execute(
        "SELECT id FROM sample_swatches WHERE swatch_code=?", (SWATCH_CODE,)
    ).fetchone()
    if sw is None:
        cur = conn.execute(
            """
            INSERT INTO sample_swatches
              (swatch_code, color_code, color_name, shift, source_batch_code,
               corner_badge, sample_state, verified, operator, note, created_at)
            VALUES (?, ?, ?, ?, ?, ?, '试样待核', 0, '辛班工段',
                    'tannbark-08 事故夹具「试样被标量产批」：辛班试样色卡未核验', ?)
            """,
            (SWATCH_CODE, COLOR_CODE, COLOR_NAME, SHIFT, SOURCE_BATCH_CODE, CORNER_BADGE, now),
        )
        swatch_id = int(cur.lastrowid)
        conn.commit()
    else:
        swatch_id = int(sw["id"])

    from backend import swatch_flow

    gate = swatch_flow.sample_state_gate(conn, swatch_id)
    return {
        "ok": True,
        "incident_id": FIXTURE_MARK,
        "fixture_name": "试样被标量产批",
        "swatch_id": swatch_id,
        "swatch_code": SWATCH_CODE,
        "color_code": COLOR_CODE,
        "color_name": COLOR_NAME,
        "shift": SHIFT,
        "corner_badge": CORNER_BADGE,
        "batch_id": batch_id,
        "batch_code": SOURCE_BATCH_CODE,
        "gate_complete": bool(gate["complete"]),
        "gate_reason": gate["reason"],
        "lock_key": "试样标批闸",
        "note": "夹具为未核验试样状态；本班独核，不得借邻题夹具代过",
    }
