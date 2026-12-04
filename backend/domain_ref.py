"""制革工艺参考表与换算（手册页调用）。"""
from __future__ import annotations

from typing import Any

from backend import policy

TAN_PROCESS_STEPS = [
    {"step": 1, "name": "生皮分选", "desc": "按原皮瑕疵与规格分档，登记头数与毛面积。"},
    {"step": 2, "name": "清水浸水", "desc": "控制水温与时间，使原皮充分回水。"},
    {"step": 3, "name": "浸灰脱毛", "desc": "碱性工序，除去毛发，须控制膨胀度。"},
    {"step": 4, "name": "浸酸", "desc": "降低 pH，为鞣剂渗透创造条件，须连续测值。"},
    {"step": 5, "name": "鞣液配制", "desc": "按配方称量鞣剂、盐、加脂剂，双人复核。"},
    {"step": 6, "name": "配方封存", "desc": "封存后生成校验摘要，正式批次仅引用已封存配方。"},
    {"step": 7, "name": "鞣制循环", "desc": "控制浴比、温度与翻动，记录进出场次。"},
    {"step": 8, "name": "厚度检选", "desc": "按样片测厚，不合格不得进入裁样发运扣面积。"},
    {"step": 9, "name": "成革入库", "desc": "按库位容量平方米计量上架。"},
    {"step": 10, "name": "裁样发运", "desc": "裁切样片发运，同步扣减原皮面积台账。"},
]

SPECIES_GRADE_TABLE: list[dict[str, Any]] = [
    {"species": "黄牛皮", "grade": "A", "min_area_m2": 4.2, "defect_max": 2},
    {"species": "黄牛皮", "grade": "B", "min_area_m2": 3.6, "defect_max": 5},
    {"species": "黄牛皮", "grade": "C", "min_area_m2": 3.0, "defect_max": 8},
    {"species": "绵羊皮", "grade": "A", "min_area_m2": 0.9, "defect_max": 3},
    {"species": "绵羊皮", "grade": "B", "min_area_m2": 0.75, "defect_max": 6},
    {"species": "山羊皮", "grade": "A", "min_area_m2": 0.65, "defect_max": 3},
    {"species": "猪皮", "grade": "A", "min_area_m2": 1.1, "defect_max": 4},
    {"species": "猪皮", "grade": "B", "min_area_m2": 0.9, "defect_max": 7},
]

TANNIN_TYPES = [
    {"code": "QT", "name": "栲胶", "ph_range": "3.8-4.5", "note": "植物鞣，收缩少"},
    {"code": "WT", "name": "白鞣", "ph_range": "3.2-4.0", "note": "浅色胚革"},
    {"code": "CH", "name": "铬鞣", "ph_range": "3.5-4.2", "note": "湿蓝，渗透快"},
    {"code": "AL", "name": "铝鞣", "ph_range": "3.0-3.8", "note": "航空航天软革"},
    {"code": "SY", "name": "合成鞣", "ph_range": "3.3-4.3", "note": "匀染助渗"},
]

DEFECT_CODES = [
    {"code": "L01", "name": "刀伤", "action": "降级或转工业革"},
    {"code": "L02", "name": "虫斑", "action": "分拣另处"},
    {"code": "L03", "name": "厚度不匀", "action": "返揉或挑厚检"},
    {"code": "L04", "name": "颜色发花", "action": "禁止高档发运"},
    {"code": "L05", "name": "松面", "action": "加脂返工"},
    {"code": "L06", "name": "粒纹损伤", "action": "降级"},
    {"code": "L07", "name": "含油过高", "action": "脱脂再鞣"},
    {"code": "L08", "name": "面积虚高", "action": "复核皮面积台账"},
]

VAT_TEMP_PROFILE = [
    {"phase": "浸水", "temp_c": 18, "tolerance": 2},
    {"phase": "浸酸", "temp_c": 20, "tolerance": 1},
    {"phase": "初鞣", "temp_c": 28, "tolerance": 2},
    {"phase": "复鞣", "temp_c": 35, "tolerance": 2},
    {"phase": "中和", "temp_c": 32, "tolerance": 2},
    {"phase": "加脂", "temp_c": 38, "tolerance": 3},
]

THICKNESS_BY_USE = [
    {"use": "鞋面革", "mm_min": 1.0, "mm_max": 1.4},
    {"use": "皮带革", "mm_min": 3.0, "mm_max": 3.8},
    {"use": "沙发革", "mm_min": 1.1, "mm_max": 1.6},
    {"use": "手套革", "mm_min": 0.6, "mm_max": 0.9},
    {"use": "汽车座垫", "mm_min": 1.2, "mm_max": 1.5},
]

CUSTOMER_SEGMENTS = [
    {"seg": "高端箱包", "species": ["黄牛皮"], "thick_mm": 1.2, "note": "粒面完整"},
    {"seg": "劳保鞋", "species": ["黄牛皮", "猪皮"], "thick_mm": 1.3, "note": "耐磨"},
    {"seg": "裘皮辅料", "species": ["绵羊皮"], "thick_mm": 0.8, "note": "轻软"},
    {"seg": "工业垫片", "species": ["猪皮", "山羊皮"], "thick_mm": 1.0, "note": "强度优先"},
]


def suggest_pick_ph(species_name: str) -> float:
    key = (species_name or "").strip()
    if "牛" in key:
        return 2.8
    if "羊" in key:
        return 2.6
    if "猪" in key:
        return 2.9
    return 2.7


def area_per_head(species_name: str, grade: str = "B") -> float | None:
    for row in SPECIES_GRADE_TABLE:
        if row["species"] == species_name and row["grade"] == grade:
            return float(row["min_area_m2"])
    return None


def tannin_dose_kg(area_m2: float, tannin_pct: float, bath_ratio: float = 1.2) -> float:
    """按面积与浴比估算鞣剂用量（演示）。"""
    base = max(area_m2, 0.1) * bath_ratio * 12.0
    return round(base * float(tannin_pct) / 100.0, 2)


def shrink_estimate(soak_hours: float, acid_ph: float) -> float:
    """收缩率粗算（演示，非标准）。"""
    h = max(soak_hours, 1.0)
    return round(0.08 + 0.01 * max(0.0, 3.0 - acid_ph) + 0.002 * h, 4)


def handbook() -> dict[str, Any]:
    return {
        "steps": TAN_PROCESS_STEPS,
        "species_grades": SPECIES_GRADE_TABLE,
        "tannins": TANNIN_TYPES,
        "defects": DEFECT_CODES,
        "vat_temps": VAT_TEMP_PROFILE,
        "thickness_uses": THICKNESS_BY_USE,
        "customers": CUSTOMER_SEGMENTS,
        "handover_tannbark08": TANNBARK08_HANDOVER,
    }


LONG_GLOSSARY: list[dict[str, str]] = [
    {"term": "浸酸", "defn": "用酸降低皮坯 pH，打开纤维便于鞣剂结合。"},
    {"term": "鞣液", "defn": "含鞣剂、盐及助剂的浴液，配方须封存后才用于正式结批。"},
    {"term": "结批", "defn": "一场鞣制结束关账；正式结批绑定已封存配方。"},
    {"term": "厚度检", "defn": "对成革样片测厚，判定可否进入裁样发运。"},
    {"term": "库位", "defn": "成革按平方米计量的立体货架单元。"},
    {"term": "扣皮面积", "defn": "裁样发运时从原皮批次剩余面积中扣减。"},
    {"term": "浴比", "defn": "鞣液体积或质量与生皮质量之比。"},
    {"term": "粒面", "defn": "天然表皮纹理层，高档革须保持完整。"},
    {"term": "加脂", "defn": "向皮纤维填充油脂以改善柔软度。"},
    {"term": "空桩", "defn": "预留接口但尚未对接外设驱动的模块。"},
]
for i in range(1, 41):
    LONG_GLOSSARY.append(
        {
            "term": f"工序备忘{i:02d}",
            "defn": f"车间口述规范条目{i:02d}：交接班时核对槽温、pH 与头数，不得以口头变更替代封存配方。",
        }
    )


def glossary() -> list[dict[str, str]]:
    return LONG_GLOSSARY


# ===========================================================================
# tannbark-08 交班交接簿：事故另抄 + 争用键「试样标批闸」+ 取舍段
# + 甲/乙/争用三栏对照（分栏承载，禁止混口径）+ 三口令逐字补记
# ===========================================================================
TANNBARK08_HANDOVER: dict[str, Any] = {
    "id": policy.TB_F08_ID,
    "title": "交班口述笔录 · 工段长对讲机叮嘱：辛班试样色卡被色库页标成量产正式批",
    "source": "鞣制大厅对讲机交班笔录（编号 tannbark-08）",
    "shift": "辛班",
    "incident_phrase": policy.TB_F08_INCIDENT_PHRASE,
    "incident_full_phrase": policy.TB_F08_INCIDENT_FULL_PHRASE,
    "main_chain": policy.TB_F08_MAIN_CHAIN,
    "lock_key": policy.TB_F08_LOCK_KIND,
    "chosen_path": policy.TB_F08_WRITE_PATH,
    "chosen_path_name": "甲 · 试样态核验与量产标记写入同一数据库事务落库",
    "rejected_path": "乙 · 影子标批匣暂存（正式量产栏升正前零改，确认后原子升正）；仅存对照口令，本班禁止两路并用",
    "correctness": policy.TB_F08_CORRECTNESS,
    "tradeoff": {
        "decision": "择甲",
        "why": (
            "工单要求落库边界必须可断言：甲把试样态核验闸与量产标记写入锁进同一事务，"
            "核验不过或量产主键被试样角标占用即 rollback，color_production_ledger 正式栏零新增、"
            "试样标批闸锁行无残留，COUNT 前后可直接断言；乙的影子标批匣会引入第二写区与升正迁移，"
            "与『须择甲或乙其一、禁止两路并用』冲突，故乙只在对照栏保留口令与文字。"
        ),
        "forbidden": (
            "禁止甲乙两路并用；禁止只改角标交差（试样角标禁止写入量产主键列）；"
            "禁止只改一处救齐三红；写口假绿（色库页）与对账假绿（总览反连）不得同构；"
            "本班独核，不得借 tannbark-02 榨水干燥或母题封存配方/厚度检夹具代过。"
        ),
    },
    "commands": [
        {
            "slot": "试样态核验闸",
            "command": policy.SWATCH_STATE_GATE_COMMAND,
            "column": "甲栏（采用）",
            "say": "辛班试样色卡先落通过的试样态核验记录，核验闸才放行量产标记写口。",
        },
        {
            "slot": "量产标记写口",
            "command": policy.COLOR_LIB_LABEL_COMMAND,
            "column": "甲栏（采用）",
            "say": "同一事务内取试样标批闸、过核验闸、校验量产主键独立后写入色库台账正式量产栏，失败整体回滚。",
        },
        {
            "slot": "影子标批匣",
            "command": policy.SHADOW_LABEL_BOX_COMMAND,
            "column": "乙栏（未采用 · 仅对照）",
            "say": "乙路径口令：标批请求先进影子标批匣暂存，正式量产栏升正前零改，确认后原子升正；本班不启用、无对应写表。",
        },
        {
            "slot": "试样标批闸锁",
            "command": policy.LABEL_GATE_LOCK_COMMAND,
            "column": "争用段",
            "say": "互斥名逐字「试样标批闸」，落 mutex_locks.kind，ref_id=试样色卡 id；并发双请求恰一成一败，双成须红。",
        },
    ],
    # 对照栏：甲 / 乙 / 争用段 必须分栏承载，逐行对照、不得混口径
    "comparison": [
        {
            "item": "红测症状分栏（甲测/乙测/争用测各管一面，不得同构、不得互借口径）",
            "jia": (
                "甲测 tests/tb_f08_swatch_label.py 锁定落库边界：事故现象逐字口径「试样行仍写量产标记」"
                "必须被掐死——辛班未核验试样调 /api/color/ledger/labels 即 400 RuleError（点明试样态核验），"
                "甲事务回滚，color_production_ledger 正式栏 COUNT 前后均为 0，mutex_locks 无「试样标批闸」残行，"
                "试样行 verified 仍为 0、角标仍为「试样·辛班」。"
            ),
            "yi": (
                "乙测 tests/tb_f08_mirage_swatch.py 锁定页面假象：事故现象逐字口径「色库页把试样刷成量产假绿」"
                "必须被掐死——/api/color/library/board 对未核验夹具行返回 production=false、green=false、"
                "tag_class=bad、label_state=试样未核验·禁标量产；colorlib.js 绿标 :class 绑定 row.tag_class、"
                "标量产按钮 :disabled 绑定 selected.writable；刷新不翻绿。"
            ),
            "race": (
                "争用测 tests/tb_f08_race_label.py + 根脚本 race_tb_f08_label.py 锁定争用段："
                "「试样标批闸双成须红」——两独立连接并发 acquire 同一 (试样标批闸, swatch_id) 恰一成一败；"
                "HTTP 锁端点串行第二持有者 400；脚本端到端实跑输出 RESULT=GREEN，双成时 RESULT=RED 退出 1。"
            ),
        },
        {
            "item": "写路径定稿（择甲，禁止两路并用）",
            "jia": "甲：试样态核验闸校验与量产标记写入同一数据库事务，一次 commit；本班唯一写路径。",
            "yi": "乙：影子标批匣暂存标批请求，正式量产栏升正前零改，确认后原子升正；仅留口令对照，代码无影子写路径。",
            "race": "争用段另起：互斥名「试样标批闸」，ref_id=试样色卡 id，与写路径选型不混用。",
        },
        {
            "item": "辛班未核验试样时行为",
            "jia": "核验闸不过 → 事务失败回滚，标量产写口拒写（HTTP 400 RuleError），正式量产栏零新增、锁行回滚。",
            "yi": "请求只进影子标批匣，正式量产栏不增行，待试样态核验与人工确认后原子升正。",
            "race": "核验落账与量产标记写入争抢同一把试样标批闸，并发双成必须裁决出唯一胜方。",
        },
        {
            "item": "试样角标 / 量产主键边界",
            "jia": "prod_label_code 必须是独立量产编号；等于试样色卡号 SW-F08-XIN-08 或角标「试样·辛班」一律拒写回滚。",
            "yi": "影子匣内保留试样角标用于比对，升正迁移时重新生成量产主键，角标不进入量产主键列。",
            "race": "锁表 (kind,ref_id) 唯一约束 + UPSERT 裁决，mutex_locks 仅留胜者一行。",
        },
        {
            "item": "假绿防护与对账",
            "jia": "色库页量产绿标只由正式量产栏行同源派生；总览 reconcile 把正式行与试样/核验逐行反连，脏行即红灯，与页面绿标不同构。",
            "yi": "影子匣/待升正状态不得把试样刷成量产假绿；影子与正式分账计数，迁移原子可核对。",
            "race": "锁持有可经 GET /api/color/label-gate/locks 与 /api/mutex/locks 核查。",
        },
    ],
    "acceptance_order": ["色库页起手", "再核试样页", "鞣槽页", "总览页", "干燥页"],
    "five_pages": [
        {"page": "色库页", "artifact": "frontend/js/views/colorlib.js", "role": "事故页面起手核对（假绿防护主面）"},
        {"page": "试样页", "artifact": "frontend/js/views/swatch.js", "role": "再核辛班试样态核验与角标"},
        {"page": "鞣槽页", "artifact": "frontend/js/views/batches.js", "role": "辛班试样鞣制场次 TAN-F08-XIN-08 来源链"},
        {"page": "总览页", "artifact": "frontend/js/views/dashboard.js", "role": "色库对账面板（独立反连）"},
        {"page": "干燥页", "artifact": "frontend/js/views/dry.js", "role": "干燥工序跨页核对（色卡判色以干燥后样片为准）"},
    ],
    "red_tests": [
        {"file": "tests/tb_f08_swatch_label.py", "label": "失败测甲", "anchor": "试样行仍写量产标记"},
        {"file": "tests/tb_f08_mirage_swatch.py", "label": "失败测乙面", "anchor": "色库页把试样刷成量产假绿"},
        {"file": "tests/tb_f08_race_label.py", "label": "争用失败测", "anchor": "试样标批闸双成须红"},
    ],
}