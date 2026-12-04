"""业务不变量与校验。"""
from __future__ import annotations


class RuleError(Exception):
    """可预期业务拒绝。"""


class PermError(PermissionError):
  pass


def require_text(value: str, label: str, min_len: int = 1, max_len: int = 120) -> str:
    v = (value or "").strip()
    if len(v) < min_len:
        raise RuleError(f"{label}不能为空")
    if len(v) > max_len:
        raise RuleError(f"{label}过长")
    return v


def require_positive(n: float, label: str) -> float:
    try:
        x = float(n)
    except (TypeError, ValueError) as exc:
        raise RuleError(f"{label}须为数字") from exc
    if x <= 0:
        raise RuleError(f"{label}须大于零")
    return x


def require_non_negative(n: float, label: str) -> float:
    try:
        x = float(n)
    except (TypeError, ValueError) as exc:
        raise RuleError(f"{label}须为数字") from exc
    if x < 0:
        raise RuleError(f"{label}不能为负")
    return x


# 浸酸 pH 合理区间（演示口径）
PICKLE_PH_MIN = 1.8
PICKLE_PH_MAX = 3.2

# 厚度检选合格带（毫米）
GAUGE_THICK_MIN = 0.9
GAUGE_THICK_MAX = 1.6

# 未封存鞣液禁止正式结批
LIQUOR_MUST_SEAL_FOR_FORMAL = True

# 厚度不合格禁止裁样发运扣面积
GAUGE_MUST_PASS_FOR_CUT = True

# ===========================================================================
# tannbark-08 · 交班事故「辛班试样色卡被色库页标成量产正式批」
# 编号 tannbark-08；主链路（写死）：试样色卡被色库页标成量产批。
# 本班写路径【择甲】，禁止甲乙两路并用：
#   甲 = 试样态核验闸校验与量产标记写入放进同一数据库事务落库；
#        核验不过 / 量产主键列被试样角标占用 → 事务回滚，正式量产栏零新增。
#   乙（影子标批匣）仅在交接簿对照栏保留口令，不作为本班写路径启用，
#        代码与 schema 中不存在影子标批匣写路径。
# ===========================================================================
TB_F08_ID = "tannbark-08"
TB_F08_INCIDENT_PHRASE = "试样被标量产批"
TB_F08_INCIDENT_FULL_PHRASE = "辛班试样色卡被色库页标成量产正式批"
TB_F08_MAIN_CHAIN = "试样色卡被色库页标成量产批"
TB_F08_LOCK_KIND = "试样标批闸"  # 争用段互斥名，逐字固定，禁止改写
TB_F08_WRITE_PATH = "甲"

# 正确性口径（取舍段写死，任何色库页绿标/总览对账都不得放宽）：
TB_F08_CORRECTNESS = (
    "正确性口径写死：现场事故是辛班试样色卡被色库页标成量产正式批。"
    "本班择甲为唯一写路径——试样态核验与量产标记写入同事务落库"
    "（试样态核验闸校验与量产标记写入在同一数据库事务内完成）；"
    "试样未通过试样态核验、或量产主键列被试样色卡号/试样角标占用时，整笔事务失败回滚，"
    "色库台账正式量产栏（color_production_ledger）零新增，试样标批闸锁行一并回滚。"
    "色库页量产绿标只由正式量产栏行同源派生，总览对账绿只由正式行-试样-核验记录逐行反连派生，"
    "二者不同构；禁止用单个角标开关/单点救齐三个红测，禁止甲乙两路并用。"
    "乙路径「影子标批匣暂存、正式量产栏升正前零改、确认后原子升正」仅作对照口径与口令留存。"
)

# 对照栏口令（逐字）
SWATCH_STATE_GATE_COMMAND = "SWATCH-GATE-试样态核验"  # 试样态核验闸口令（甲）
COLOR_LIB_LABEL_COMMAND = "COLOR-LIB-量产标记"        # 量产标记写口口令（甲）
SHADOW_LABEL_BOX_COMMAND = "SHADOW-LABEL-BOX"         # 影子标批匣口令（乙，仅对照，不启用）
LABEL_GATE_LOCK_COMMAND = "LOCK-试样标批闸"          # 试样标批闸争用口令