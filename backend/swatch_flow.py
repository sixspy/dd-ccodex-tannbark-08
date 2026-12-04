"""tannbark-08 · 试样色卡服务（辛班试样色卡 / 试样态核验闸）。

主链路（写死）：试样色卡被色库页标成量产批。

本服务拥有 ``sample_swatches``（试样色卡主表，含试样角标 ``corner_badge``）
与 ``swatch_state_checks``（试样态核验记录）：

- :func:`create_swatch` 登记辛班试样色卡，初始「试样待核 / verified=0」；
- :func:`verify_sample_state` 落一笔通过的试样态核验记录并把色卡置「试样已核」；
- :func:`sample_state_gate` / :func:`require_sample_verified` 是核验闸，
  被色库台账服务的甲路径事务在同一事务内调用——核验不过即抛 ``RuleError``，
  由甲事务回滚，正式量产栏零新增。

边界纪律：``corner_badge``（试样角标）只属于试样行/试样页展示，
本服务绝不把它写入色库台账的量产主键列（``color_production_ledger.prod_label_code``）。
"""
from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from typing import Any

from backend import identity, policy


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def list_swatches(conn: sqlite3.Connection, shift: str | None = None) -> list[dict]:
    if shift:
        rows = conn.execute(
            "SELECT * FROM sample_swatches WHERE shift=? ORDER BY id DESC",
            (shift.strip(),),
        ).fetchall()
    else:
        rows = conn.execute("SELECT * FROM sample_swatches ORDER BY id DESC").fetchall()
    return [dict(r) for r in rows]


def get_swatch(conn: sqlite3.Connection, swatch_id: int) -> dict | None:
    row = conn.execute(
        "SELECT * FROM sample_swatches WHERE id=?", (int(swatch_id),)
    ).fetchone()
    return dict(row) if row else None


def create_swatch(
    conn: sqlite3.Connection,
    user: dict,
    *,
    swatch_code: str,
    color_code: str,
    color_name: str,
    shift: str = "辛班",
    source_batch_code: str = "",
    corner_badge: str = "试样",
    note: str = "",
) -> dict[str, Any]:
    """登记一张试样色卡（初始试样待核，不得直接带量产标记）。"""
    swatch_code = policy.require_text(swatch_code, "试样色卡号", min_len=2, max_len=40)
    color_code = policy.require_text(color_code, "色号", min_len=1, max_len=40)
    color_name = policy.require_text(color_name, "色名", min_len=1, max_len=60)
    shift = policy.require_text(shift or "辛班", "班次", min_len=1, max_len=20)
    corner_badge = policy.require_text(corner_badge or "试样", "试样角标", min_len=1, max_len=40)
    if conn.execute(
        "SELECT 1 FROM sample_swatches WHERE swatch_code=?", (swatch_code,)
    ).fetchone():
        raise policy.RuleError(f"试样色卡号重复：{swatch_code}")

    cur = conn.execute(
        """
        INSERT INTO sample_swatches
          (swatch_code, color_code, color_name, shift, source_batch_code,
           corner_badge, sample_state, verified, operator, note, created_at)
        VALUES (?, ?, ?, ?, ?, ?, '试样待核', 0, ?, ?, ?)
        """,
        (
            swatch_code,
            color_code,
            color_name,
            shift,
            (source_batch_code or "").strip(),
            corner_badge,
            user.get("display_name") or user.get("username") or "工段长",
            note or "",
            _now(),
        ),
    )
    swatch_id = int(cur.lastrowid)
    conn.commit()
    identity.audit(
        conn,
        user["username"],
        "登记试样色卡",
        f"{swatch_code} {color_name} 班次={shift} 角标={corner_badge}",
    )
    return get_swatch(conn, swatch_id)  # type: ignore[return-value]


def _latest_check(conn: sqlite3.Connection, swatch_id: int) -> dict | None:
    row = conn.execute(
        """
        SELECT * FROM swatch_state_checks
        WHERE swatch_id=? AND check_result='通过'
        ORDER BY id DESC LIMIT 1
        """,
        (int(swatch_id),),
    ).fetchone()
    return dict(row) if row else None


def sample_state_gate(conn: sqlite3.Connection, swatch_id: int) -> dict[str, Any]:
    """试样态核验闸读模型：返回是否齐套、原因、色卡与最新通过核验记录。"""
    swatch = get_swatch(conn, swatch_id)
    if swatch is None:
        return {
            "complete": False,
            "reason": f"试样色卡不存在：id={swatch_id}",
            "swatch": None,
            "check": None,
            "gate_command": policy.SWATCH_STATE_GATE_COMMAND,
        }
    check = _latest_check(conn, swatch_id)
    complete = bool(int(swatch["verified"]) == 1 and check is not None)
    if complete:
        reason = (
            f"试样态核验通过：{swatch['swatch_code']} 已落核验记录 {check['check_code']}"
            f"（口令 {policy.SWATCH_STATE_GATE_COMMAND}）"
        )
    else:
        reason = (
            f"试样态核验闸不通过：{swatch['swatch_code']}（{swatch['shift']}班）"
            f"仍为「{swatch['sample_state']}」且无通过的试样态核验记录，"
            f"禁止标量产正式批（口令 {policy.SWATCH_STATE_GATE_COMMAND}）"
        )
    return {
        "complete": complete,
        "reason": reason,
        "swatch": swatch,
        "check": check,
        "gate_command": policy.SWATCH_STATE_GATE_COMMAND,
    }


def require_sample_verified(conn: sqlite3.Connection, swatch_id: int) -> dict[str, Any]:
    """甲事务内调用的硬闸：核验不过即抛 RuleError（事务回滚→正式栏零新增）。"""
    gate = sample_state_gate(conn, swatch_id)
    if not gate["complete"]:
        raise policy.RuleError(gate["reason"])
    return gate


def verify_sample_state(
    conn: sqlite3.Connection,
    user: dict,
    swatch_id: int,
    *,
    check_code: str,
    check_result: str = "通过",
    memo: str = "",
) -> dict[str, Any]:
    """试样页动作：落一笔试样态核验记录，并把色卡置「试样已核」。

    独立事务提交（试样页核验动作）；色库台账甲写口在其事务内通过
    :func:`require_sample_verified` 复核该核验依据，杜绝核验与标批之间的空档。
    """
    check_code = policy.require_text(check_code, "试样态核验记录号", min_len=2, max_len=40)
    check_result = (check_result or "通过").strip()
    swatch = get_swatch(conn, swatch_id)
    if swatch is None:
        raise policy.RuleError("试样色卡不存在")
    if int(swatch["verified"]) == 1:
        raise policy.RuleError(f"试样色卡 {swatch['swatch_code']} 已通过试样态核验，禁止重复核验")
    if conn.execute(
        "SELECT 1 FROM swatch_state_checks WHERE check_code=?", (check_code,)
    ).fetchone():
        raise policy.RuleError(f"试样态核验记录号重复：{check_code}")
    if check_result != "通过":
        raise policy.RuleError("试样态核验结论须为「通过」才可放行标量产")

    now = _now()
    cur = conn.execute(
        """
        INSERT INTO swatch_state_checks
          (check_code, swatch_id, check_result, gate_command, checker, checked_at, memo)
        VALUES (?, ?, '通过', ?, ?, ?, ?)
        """,
        (
            check_code,
            int(swatch_id),
            policy.SWATCH_STATE_GATE_COMMAND,
            user.get("display_name") or user.get("username") or "质检员",
            now,
            memo or "",
        ),
    )
    check_id = int(cur.lastrowid)
    conn.execute(
        """
        UPDATE sample_swatches
        SET verified=1, sample_state='试样已核', verified_by=?, verified_at=?, verify_note=?
        WHERE id=?
        """,
        (
            user.get("display_name") or user.get("username") or "质检员",
            now,
            memo or "",
            int(swatch_id),
        ),
    )
    conn.commit()
    identity.audit(
        conn,
        user["username"],
        "试样态核验",
        f"{swatch['swatch_code']} check={check_code} {memo or ''}",
    )
    check = dict(conn.execute("SELECT * FROM swatch_state_checks WHERE id=?", (check_id,)).fetchone())
    return {
        "check": check,
        "swatch": get_swatch(conn, swatch_id),
        "gate": sample_state_gate(conn, swatch_id),
    }
