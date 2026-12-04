"""tannbark-08 · 色库台账服务（色库台账 · 正式量产栏 · 本班唯一写路径：甲）。

事故：辛班试样色卡 ``SW-F08-XIN-08`` 被色库页标成量产正式批
（事故现象逐字口径：「试样行仍写量产标记」/ 页面「色库页把试样刷成量产假绿」）。

甲路径（取舍定稿，禁止与乙路径并用）：
    把「试样态核验闸校验」与「量产标记写入正式量产栏」放进同一数据库事务：
      1. 事务内取 ``试样标批闸``（与试样核验/标批并发互斥，ref=swatch_id）；
      2. 过试样态核验闸 ``swatch_flow.require_sample_verified``
         （必须有已落地的通过核验记录）；
      3. 量产主键分离校验：``prod_label_code`` 不得等于试样色卡号或试样角标
         （试样角标禁止写入量产主键列）；
      4. 向正式量产栏 ``color_production_ledger`` 增行（量产标记=量产正式批）；
      5. 释放锁并一次 commit。
    任一步失败 → rollback：未核验/主键被角标占用时正式栏绝不增行，锁行一并回滚。

色库页读模型 :func:`color_library_board` 的 ``production/green/tag_class/writable``
只由正式量产栏行 + 核验闸派生，不接受任何客户端传入状态（防「写口假绿」）。
对账 :func:`reconcile_color_library` 是另一套独立集合反连，专抓绕过写口的脏正式行。

乙路径「影子标批匣」仅在交接簿与工艺手册对照栏留存中文口令与文字，
本模块与 store schema 中不存在任何影子标批匣写表/写路径（本班择甲，禁止两路并用）。
"""
from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from typing import Any

from backend import identity, label_gate_lock, policy, swatch_flow


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


WRITE_PATH_JIA = "甲·试样态核验与量产标记同事务"


# ---------------------------------------------------------------------------
# 正式量产栏（色库台账）读取
# ---------------------------------------------------------------------------
def list_labels(conn: sqlite3.Connection, swatch_id: int | None = None) -> list[dict]:
    if swatch_id is not None:
        rows = conn.execute(
            """
            SELECT l.*, s.swatch_code AS swatch_code_seen
            FROM color_production_ledger l
            JOIN sample_swatches s ON s.id = l.swatch_id
            WHERE l.swatch_id=?
            ORDER BY l.id DESC
            """,
            (int(swatch_id),),
        ).fetchall()
    else:
        rows = conn.execute(
            """
            SELECT l.*, s.swatch_code AS swatch_code_seen
            FROM color_production_ledger l
            JOIN sample_swatches s ON s.id = l.swatch_id
            ORDER BY l.id DESC
            """
        ).fetchall()
    return [dict(r) for r in rows]


def _latest_label(conn: sqlite3.Connection, swatch_id: int) -> dict | None:
    row = conn.execute(
        "SELECT * FROM color_production_ledger WHERE swatch_id=? ORDER BY id DESC LIMIT 1",
        (int(swatch_id),),
    ).fetchone()
    return dict(row) if row else None


# ---------------------------------------------------------------------------
# 色库页读模型：逐张试样色卡给出口径化量产状态（假绿防护的唯一来源）
# ---------------------------------------------------------------------------
def color_library_board(conn: sqlite3.Connection) -> list[dict]:
    """色库页读模型。

    ``production/green`` 表示「是否已是量产正式批」，只认正式量产栏行；
    ``writable`` 表示「当前能否走甲写口标量产」（核验通过且尚无正式行）。
    未核验试样一律红标 ``bad``，绝不可刷成量产绿。
    """
    board: list[dict] = []
    for sw in swatch_flow.list_swatches(conn):
        swatch_id = int(sw["id"])
        gate = swatch_flow.sample_state_gate(conn, swatch_id)
        latest = _latest_label(conn, swatch_id)
        formal_count = int(
            conn.execute(
                "SELECT COUNT(*) FROM color_production_ledger WHERE swatch_id=?",
                (swatch_id,),
            ).fetchone()[0]
        )
        verified = bool(int(sw["verified"]) == 1 and gate["check"] is not None)

        if latest is not None:
            # 正式栏有行：量产绿只由这一行同源派生（对账另查其依据是否被篡改）
            production, green, writable = True, True, False
            tag_class = "ok"
            label_state = "量产正式批·已入账"
            prod_code = latest["prod_label_code"]
            label_mark = latest["label_mark"]
            labeled_at = latest["labeled_at"]
        elif verified:
            production, green, writable = False, False, True
            tag_class = "wait"
            label_state = "试样已核·待标量产"
            prod_code, label_mark, labeled_at = "", "", ""
        else:
            production, green, writable = False, False, False
            tag_class = "bad"
            label_state = "试样未核验·禁标量产"
            prod_code, label_mark, labeled_at = "", "", ""

        board.append(
            {
                "swatch_id": swatch_id,
                "swatch_code": sw["swatch_code"],
                "color_code": sw["color_code"],
                "color_name": sw["color_name"],
                "shift": sw["shift"],
                "source_batch_code": sw["source_batch_code"],
                "corner_badge": sw["corner_badge"],
                "sample_state": sw["sample_state"],
                "verified": 1 if verified else 0,
                "gate_complete": bool(gate["complete"]),
                "gate_reason": gate["reason"],
                "gate_command": policy.SWATCH_STATE_GATE_COMMAND,
                "production": production,
                "green": green,
                "writable": writable,
                "tag_class": tag_class,
                "label_state": label_state,
                "prod_label_code": prod_code,
                "label_mark": label_mark,
                "labeled_at": labeled_at,
                "formal_rows": formal_count,
                "lock_key": policy.TB_F08_LOCK_KIND,
                "write_path": policy.TB_F08_WRITE_PATH,
                "label_command": policy.COLOR_LIB_LABEL_COMMAND,
            }
        )
    return board


# ---------------------------------------------------------------------------
# 甲路径唯一写口：试样态核验闸 + 量产标记写入 同一事务
# ---------------------------------------------------------------------------
def label_as_production(
    conn: sqlite3.Connection,
    user: dict,
    *,
    prod_label_code: str,
    swatch_id: int,
    label_mark: str = "量产正式批",
    note: str = "",
) -> dict[str, Any]:
    """把辛班试样色卡标为量产正式批（甲事务）。

    成功返回正式栏新行；任一校验失败抛 ``policy.RuleError`` 并整体回滚，
    正式量产栏零新增、试样标批闸锁行不残留。
    """
    prod_label_code = policy.require_text(prod_label_code, "量产正式批号(量产主键)", min_len=2, max_len=60)
    label_mark = policy.require_text(label_mark or "量产正式批", "量产标记", min_len=1, max_len=40)
    swatch_id = int(policy.require_positive(swatch_id, "试样色卡"))

    swatch = swatch_flow.get_swatch(conn, swatch_id)
    if swatch is None:
        raise policy.RuleError("试样色卡不存在")
    if conn.execute(
        "SELECT 1 FROM color_production_ledger WHERE prod_label_code=?", (prod_label_code,)
    ).fetchone():
        raise policy.RuleError(f"量产正式批号重复：{prod_label_code}")
    if conn.execute(
        "SELECT 1 FROM color_production_ledger WHERE swatch_id=?", (swatch_id,)
    ).fetchone():
        raise policy.RuleError(
            f"试样色卡 {swatch['swatch_code']} 已标量产正式批，禁止重复标批（一卡一正式行）"
        )

    # 量产主键分离：试样色卡号与试样角标都不得写进量产主键列
    forbidden_pk = {swatch["swatch_code"].strip(), (swatch["corner_badge"] or "").strip()}
    if prod_label_code.strip() in forbidden_pk:
        raise policy.RuleError(
            "试样角标/试样色卡号禁止写入量产主键列：量产正式批号须使用独立量产编号"
            f"（收到 {prod_label_code}，试样号 {swatch['swatch_code']}，角标 {swatch['corner_badge']}；"
            f"口令 {policy.COLOR_LIB_LABEL_COMMAND}）"
        )

    holder = (user.get("username") or user.get("display_name") or "工段长").strip()
    label_id: int | None = None
    gate: dict[str, Any] | None = None
    try:
        # —— 甲：试样标批闸 + 试样态核验闸 + 量产栏插入 同一事务 ——
        label_gate_lock.acquire(conn, swatch_id, holder, commit=False)
        gate = swatch_flow.require_sample_verified(conn, swatch_id)
        check = gate["check"]
        assert check is not None

        # 事务内再查一次唯一性（防并发双请求在锁外看到旧状态）
        if conn.execute(
            "SELECT 1 FROM color_production_ledger WHERE prod_label_code=?", (prod_label_code,)
        ).fetchone():
            raise policy.RuleError(f"量产正式批号重复：{prod_label_code}")
        if conn.execute(
            "SELECT 1 FROM color_production_ledger WHERE swatch_id=?", (swatch_id,)
        ).fetchone():
            raise policy.RuleError("该试样色卡已存在量产正式行，禁止重复标批")

        cur = conn.execute(
            """
            INSERT INTO color_production_ledger
              (prod_label_code, swatch_id, swatch_code, color_code, color_name, shift,
               label_mark, state_check_id, gate_command, label_command, write_path,
               operator, status, labeled_at, note)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                prod_label_code,
                swatch_id,
                swatch["swatch_code"],
                swatch["color_code"],
                swatch["color_name"],
                swatch["shift"],
                label_mark,
                int(check["id"]),
                policy.SWATCH_STATE_GATE_COMMAND,
                policy.COLOR_LIB_LABEL_COMMAND,
                WRITE_PATH_JIA,
                user.get("display_name") or holder,
                "正式入账",
                _now(),
                note or "",
            ),
        )
        label_id = int(cur.lastrowid)
        label_gate_lock.release(conn, swatch_id, holder, commit=False)
        conn.commit()
    except Exception:
        conn.rollback()
        raise

    identity.audit(
        conn,
        user["username"],
        "色库台账量产标记写入（甲·同事务核验闸）",
        f"{prod_label_code} swatch={swatch['swatch_code']} check={gate['check']['check_code']}",
    )
    record = dict(
        conn.execute("SELECT * FROM color_production_ledger WHERE id=?", (label_id,)).fetchone()
    )
    record["gate"] = gate
    return record


# ---------------------------------------------------------------------------
# 总览对账（独立集合核对，与色库页绿标不同构；专抓脏正式行/角标占主键）
# ---------------------------------------------------------------------------
def reconcile_color_library(conn: sqlite3.Connection) -> dict[str, Any]:
    """把每条正式量产栏行与试样行、核验记录逐行反连核对。

    发现以下任一项即 ``green=False`` 并列出 mismatch：
      - 正式行找不到试样色卡；
      - 量产主键列等于试样色卡号/试样角标（试样角标写入量产主键列的事故形态）；
      - 试样未核验或缺少通过的核验记录 / 核验外键悬空。
    """
    mismatches: list[dict[str, Any]] = []
    rows = conn.execute(
        """
        SELECT l.*, s.swatch_code AS s_code, s.corner_badge AS s_badge,
               s.verified AS s_verified, s.sample_state AS s_state, s.shift AS s_shift
        FROM color_production_ledger l
        LEFT JOIN sample_swatches s ON s.id = l.swatch_id
        ORDER BY l.id
        """
    ).fetchall()

    for r in rows:
        d = dict(r)
        code = d.get("prod_label_code") or ""
        if d.get("s_code") is None:
            mismatches.append(
                {
                    "kind": "missing_swatch",
                    "prod_label_code": code,
                    "detail": f"正式量产行 {code} 找不到试样色卡 swatch_id={d.get('swatch_id')}",
                }
            )
            continue
        if code.strip() in {(d.get("s_code") or "").strip(), (d.get("s_badge") or "").strip()}:
            mismatches.append(
                {
                    "kind": "pk_separation_violation",
                    "prod_label_code": code,
                    "swatch_code": d.get("s_code"),
                    "detail": (
                        f"量产主键列 {code} 写入了试样色卡号/角标"
                        f"（试样号 {d.get('s_code')}，角标 {d.get('s_badge')}）"
                    ),
                }
            )
        check_id = d.get("state_check_id")
        check_ok = False
        if check_id:
            chk = conn.execute(
                "SELECT check_result FROM swatch_state_checks WHERE id=?", (int(check_id),)
            ).fetchone()
            check_ok = bool(chk and chk["check_result"] == "通过")
        if not int(d.get("s_verified") or 0) or not check_ok:
            mismatches.append(
                {
                    "kind": "gate_basis_missing",
                    "prod_label_code": code,
                    "swatch_code": d.get("s_code"),
                    "detail": (
                        f"正式量产行 {code} 的试样态核验依据缺失"
                        f"（swatch.verified={d.get('s_verified')}，state_check_id={check_id}）"
                    ),
                }
            )

    return {
        "green": not mismatches,
        "mismatches": mismatches,
        "checked_labels": len(rows),
        "basis": "color_production_ledger ↔ sample_swatches ↔ swatch_state_checks 逐行反连",
        "lock_key": policy.TB_F08_LOCK_KIND,
    }


def color_overview(conn: sqlite3.Connection) -> dict[str, Any]:
    board = color_library_board(conn)
    reconcile = reconcile_color_library(conn)
    return {
        "id": policy.TB_F08_ID,
        "incident_id": policy.TB_F08_ID,
        "incident_phrase": policy.TB_F08_INCIDENT_PHRASE,
        "incident_full_phrase": policy.TB_F08_INCIDENT_FULL_PHRASE,
        "main_chain": policy.TB_F08_MAIN_CHAIN,
        "lock_key": policy.TB_F08_LOCK_KIND,
        "chosen_path": policy.TB_F08_WRITE_PATH,
        "correctness": policy.TB_F08_CORRECTNESS,
        "commands": {
            "swatch_gate": policy.SWATCH_STATE_GATE_COMMAND,
            "label_mark": policy.COLOR_LIB_LABEL_COMMAND,
            "lock": policy.LABEL_GATE_LOCK_COMMAND,
        },
        "reconcile": reconcile,
        "board": board,
        "stats": {
            "swatches": len(board),
            "verified": sum(1 for r in board if r["gate_complete"]),
            "production": sum(1 for r in board if r["production"]),
            "red_rows": sum(1 for r in board if r["tag_class"] == "bad"),
        },
    }
