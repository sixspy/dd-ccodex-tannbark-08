"""tannbark-08 争用段 · 试样标批闸（锁争用服务）。

互斥名逐字固定为 ``试样标批闸``（写入 ``mutex_locks.kind``），
以辛班试样色卡 ``sample_swatches.id`` 为 ``ref_id``：

- 试样态核验落账（``swatch_flow.verify_sample_state`` 的核验记录口径）与
- 色库台账量产标记写入（``color_ledger_flow.label_as_production``，甲路径事务内）

争抢同一把闸，保证同一张试样色卡的「核验 → 标量产」串行化。

双成禁止：两个不同 holder 并发 acquire 同一 (kind, ref_id) 时，
恰有一个成功，另一个抛 :class:`LabelGateLockError`
（tests/tb_f08_race_label.py 断言「试样标批闸双成须红」）。

本模块在既有 ``backend.mutex`` 的 ``mutex_locks`` 表与 UPSERT 语义之上封装，
并提供 ``commit=False`` 变体，供甲路径把「锁获取 + 试样态核验闸 + 量产栏插入」
放进同一数据库事务（成功一次提交，失败由调用方 rollback，锁行一并回滚）。

争用段另起：本模块只裁锁，不承载甲/乙写路径选型；代码中不存在影子标批匣写路径。
"""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Iterator

from backend import policy

#: 互斥名（交接簿争用键），逐字固定
LOCK_KIND = policy.TB_F08_LOCK_KIND  # "试样标批闸"


class LabelGateLockError(policy.RuleError):
    """试样标批闸争用失败：同一试样色卡已被其他持有者占用（双成禁止）。"""


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def acquire(
    conn: sqlite3.Connection,
    ref_id: int,
    holder: str,
    *,
    kind: str = LOCK_KIND,
    ttl_sec: int = 900,
    commit: bool = True,
) -> dict:
    """获取试样标批闸。

    ``commit=True``（默认，HTTP 锁端点/独立并发段使用）：UPSERT 后立即提交；
    争用失败回滚本连接未决语句并抛 :class:`LabelGateLockError`。
    ``commit=False``（甲路径事务内使用）：不提交，锁行留在调用方事务里，
    由调用方随核验闸/量产插入一并 commit 或 rollback。
    """
    kind = (kind or LOCK_KIND).strip()
    holder = (holder or "").strip() or "unknown"
    ref_id = int(ref_id)
    conn.execute(
        """
        INSERT INTO mutex_locks (kind, ref_id, holder, acquired_at)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(kind, ref_id) DO UPDATE SET
          holder=excluded.holder,
          acquired_at=excluded.acquired_at
        WHERE mutex_locks.holder = excluded.holder
        """,
        (kind, ref_id, holder, _now()),
    )
    row = conn.execute(
        "SELECT holder FROM mutex_locks WHERE kind=? AND ref_id=?",
        (kind, ref_id),
    ).fetchone()
    if row and row["holder"] != holder:
        if commit:
            conn.rollback()
        raise LabelGateLockError(
            f"试样标批闸争用失败：{kind} ref=swatch#{ref_id} 已被 {row['holder']} 持有，"
            f"并发双成被禁止（争用口令 {policy.LABEL_GATE_LOCK_COMMAND}）"
        )
    if commit:
        conn.commit()
    return {"kind": kind, "ref_id": ref_id, "holder": holder, "acquired": True}


def release(
    conn: sqlite3.Connection,
    ref_id: int,
    holder: str,
    *,
    kind: str = LOCK_KIND,
    commit: bool = True,
) -> None:
    """释放试样标批闸（仅持有方本人可删）。"""
    kind = (kind or LOCK_KIND).strip()
    holder = (holder or "").strip()
    conn.execute(
        "DELETE FROM mutex_locks WHERE kind=? AND ref_id=? AND holder=?",
        (kind, int(ref_id), holder),
    )
    if commit:
        conn.commit()


def list_locks(conn: sqlite3.Connection, kind: str = LOCK_KIND) -> list[dict]:
    rows = conn.execute(
        "SELECT id, kind, ref_id, holder, acquired_at FROM mutex_locks "
        "WHERE kind=? ORDER BY acquired_at DESC",
        (kind,),
    ).fetchall()
    return [dict(r) for r in rows]


@contextmanager
def chain_lock(
    conn: sqlite3.Connection, ref_id: int, holder: str, *, kind: str = LOCK_KIND
) -> Iterator[dict]:
    """独立业务段使用的锁上下文：获取→产出→释放（异常也释放）。"""
    lock = acquire(conn, ref_id, holder, kind=kind, commit=True)
    try:
        yield lock
    finally:
        try:
            release(conn, ref_id, holder, kind=kind, commit=True)
        except sqlite3.Error:
            conn.rollback()
