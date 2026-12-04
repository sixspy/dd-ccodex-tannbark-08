# 交接簿 · tannbark-08

> 鞣制大厅对讲机交班笔录（工段长叮嘱 · 本班独核收束件）
> 归档时间：2026-12-04 · 项目：制革鞣制台（tannbark）· 编号：**tannbark-08**
> 对讲机原令：「鞣制大厅对讲机里工段长叮嘱·辛班试样色卡被色库页标成量产正式批。编号 tannbark-08，主链路定为『试样色卡被色库页标成量产批』。写权限账号与库路径不改动。落库边界必须可断言。正确性口径写死在取舍段。」

## 一、事故另抄（不得只改角标交差）

- **事故名称（夹具逐字）**：**「试样被标量产批」**（专属事故夹具，经 `POST /api/color/fixture/tannbark-08` 与 `backend/tb_f08_fixture.py` 幂等就位）。
- **事故全称（逐字）**：**「辛班试样色卡被色库页标成量产正式批」**。
- **班次**：**辛班**。
- **涉事色卡（本班专属编号，禁止借邻题夹具代过）**：
  - 试样色卡号 `SW-F08-XIN-08`；色号 `COL-F08-XIN-08`；色名「辛班栲胶棕」；
  - 来源辛班试样鞣制场次 `TAN-F08-XIN-08`（挂既有小批槽 `V-西-04` / 白鞣试验配方 `LIQ-WT-07`）；
  - 试样角标（逐字）：**「试样·辛班」**。
  - 该色卡初始 `sample_state='试样待核'、verified=0`，**没有任何试样态核验记录**。
- **事故经过**：辛班试样色卡本应只在试样页挂「试样」角标、停留在试样态；色库页旧口径把它直接刷成量产正式批（页面假绿），并把试样色卡号/角标写进了色库台账的**量产主键列**（`color_production_ledger.prod_label_code`），使一张试样混入正式量产栏。
- **主链路（写死）**：**试样色卡被色库页标成量产批。**
- **争用键 / 互斥名（逐字）**：**「试样标批闸」**（落 `mutex_locks.kind`，`ref_id = sample_swatches.id` 即试样色卡 id；争用口令 `LOCK-试样标批闸`）。
- **独核纪律**：本事故使用 tannbark-08 自有夹具与自有编号 `SW-F08-XIN-* / PL-F08-* / CHK-F08-*`，
  **不得借邻题夹具代过**——母题是「未封存鞣液配方禁正式结批」「未合格厚度检禁裁样发运」
  （种子 `LOT-24-* / TAN-241120 / CUT-FAIL-*`），邻题 tannbark-02 是「未榨水却开真空干燥写口」
  （`LOT-F02-0202 / TAN-F02-0202`、`vacuum_dry_records`），均与本事故无关。

## 二、正确性口径（取舍段写死，任何绿标/对账不得混用、不得放宽）

> 现场事故是**辛班试样色卡被色库页标成量产正式批**。
> 本班在甲、乙两路中**择定甲路径为唯一写路径**，乙路径仅保留为对照口径与口令：
>
> **甲路径（采用）**：**试样态核验与量产标记写入同事务落库**——
> 事务内依次取「试样标批闸」→ 过**试样态核验闸**（须有已落地的通过核验记录）
> → 校验量产主键独立（试样色卡号/试样角标禁止写入量产主键列）
> → 向色库台账正式量产栏 `color_production_ledger` 插入量产标记行 → 释放锁 → 一次 commit；
> 任一步失败整体 rollback，**失败则正式栏零新增**，锁行一并回滚、无残留。
> 色库页「量产绿标」只由正式量产栏行同源派生；总览对账绿只由
> 「正式行 ↔ 试样色卡 ↔ 试样态核验记录」逐行反连派生；**写口假绿与对账假绿不得同构**，
> **禁止只改一处救齐三红**（不得用一个角标开关/一个标志同时糊弄三个测试面）。
>
> **乙路径（未采用 · 仅对照）**：**影子标批匣暂存**，正式量产栏升正前零改，
> 确认后**原子升正**。代码与 `store.SCHEMA` 中**不存在影子标批匣写表/写路径**，
> 影子标批匣仅以口令 `SHADOW-LABEL-BOX` 与对照文字保存在本簿、`/api/handbook` 的
> `handover_tannbark08.comparison/commands` 与工艺手册交接簿面板中。

## 三、写路径取舍：择甲，禁止两路并用

| 栏位 | 甲栏（本班采用） | 乙栏（未采用 · 仅对照） |
| --- | --- | --- |
| 路径名 | **甲 · 试样态核验闸 + 量产标记写入同一数据库事务** | **乙 · 影子标批匣暂存 + 确认后原子升正** |
| 机制 | `color_ledger_flow.label_as_production`：事务内 `label_gate_lock.acquire(commit=False)` → `swatch_flow.require_sample_verified` → 量产主键分离校验 → 插 `color_production_ledger` → 释放锁 → `commit`；异常 `rollback` | 标批请求先进**影子标批匣**；正式量产栏升正前零改；试样态核验与人工确认齐后，把影子行**原子迁入**正式量产栏 |
| 辛班未核验时 | **拒写**（HTTP 400 / `policy.RuleError`，错误含「试样」「核验」），事务回滚，正式栏 `COUNT` 零变化、`mutex_locks` 无「试样标批闸」残行 | 请求只进影子匣，正式栏不增行，核验/确认后再迁移 |
| 量产主键边界 | `prod_label_code` 必须是独立量产编号（如 `PL-F08-XIN-08-01`）；填 `SW-F08-XIN-08` 或角标「试样·辛班」一律拒写回滚——**试样角标禁止写入量产主键列** | 影子匣保留试样角标供比对，升正时重新生成量产主键 |
| 落库边界（可断言） | 直接断言：失败前后 `SELECT COUNT(*) FROM color_production_ledger WHERE swatch_id=?` 不变且为 0；锁残行 `SELECT COUNT(*) FROM mutex_locks WHERE kind='试样标批闸' AND ref_id=?` 为 0 | 边界在影子表与升正迁移事务，需额外断言影子/正式两表（本班不启用） |
| 口令 | `SWATCH-GATE-试样态核验`（试样态核验闸）<br>`COLOR-LIB-量产标记`（量产标记写口） | `SHADOW-LABEL-BOX`（影子标批匣口令，**不启用**） |
| 争用段（另起） | 互斥名 **「试样标批闸」**，口令 `LOCK-试样标批闸`；按试样色卡 `swatch_id` 互斥，并发双成须红 | 同左（争用段独立于写路径选型，不与甲乙混用） |

> 代码取证：`backend/color_ledger_flow.py` 与 `backend/store.py` 源码中不存在
> `shadow_label` / `shadow_label_box` 写路径或建表；`tests/tb_f08_swatch_label.py::test_write_path_is_jia_only_no_shadow_label_write_path_in_code`
> 对该边界做源码级断言；`backend/policy.py` 中 `TB_F08_WRITE_PATH = "甲"`、
> `TB_F08_LOCK_KIND = "试样标批闸"`、`TB_F08_CORRECTNESS` 写死上述口径。

### 三·补、两红症状分栏（甲测 / 乙测 / 争用测，必须分栏、不得同构）

| 分栏 | 测试文件 | 红期事故现象（逐字口径） | 修复后可断言口径 |
| --- | --- | --- | --- |
| **甲栏 · 落库边界** | `tests/tb_f08_swatch_label.py` | 「**试样行仍写量产标记**」 | 未核验 `SW-F08-XIN-08` 调 `POST /api/color/ledger/labels` → 400 `RuleError`（含「试样」「核验」）；甲事务 rollback；`color_production_ledger` 全表与该 swatch 计数前后均为 0；`mutex_locks` 无「试样标批闸」残行；试样行 `verified=0、sample_state='试样待核'、corner_badge='试样·辛班'` 不变；量产主键列无 `SW-F08-XIN-08`/角标 |
| **乙栏 · 页面假绿** | `tests/tb_f08_mirage_swatch.py` | 「**色库页把试样刷成量产假绿**」 | `/api/color/library/board` 夹具行 `production=false、green=false、tag_class='bad'、writable=false、label_state=试样未核验·禁标量产`；`frontend/js/views/colorlib.js` 绿标 `:class` 绑定 `row.tag_class`、按钮 `:disabled="!selected || !selected.writable"`；拒写后刷新仍红；静态资源 `/assets/js/views/colorlib.js` 可服务 |
| **争用栏 · 锁双成** | `tests/tb_f08_race_label.py` + 根脚本 `race_tb_f08_label.py` | 「**试样标批闸双成须红**」 | 两独立连接并发 `label_gate_lock.acquire` 同一 `(试样标批闸, swatch_id)` 恰一个 acquired、一个 rejected（错误含锁名）；锁表仅胜者一行；HTTP 锁端点串行第二持有者 400、释放后可再获；脚本起 uvicorn 端到端实跑输出 `RESULT=GREEN` 退出 0，双成时 `RESULT=RED` 退出 1 |

> 三个红面对应三套独立机制（**事务落库边界 / 页面读模型 / 锁争用**），
> 由跨模块联改分别收口：`backend/swatch_flow.py`（试样色卡服务）×
> `backend/color_ledger_flow.py`（色库台账服务）× `backend/label_gate_lock.py`（锁争用服务）×
> `backend/policy.py`（策略闸）× `app.py` 路由 × `colorlib.js / swatch.js / dry.js / dashboard.js / handbook.js`。
> 总览对账 `reconcile_color_library` 是第四套独立集合核对，专抓「角标写入量产主键列」脏行，与页面绿标不同构。

## 四、对照栏口令补记（逐字）

| 对照栏术语 | 口令 | 落点 |
| --- | --- | --- |
| 试样态核验闸 | `SWATCH-GATE-试样态核验` | `backend/policy.py` · `backend/swatch_flow.py::sample_state_gate/require_sample_verified/verify_sample_state`（`POST /api/color/swatches/{id}/verify`） |
| 量产标记（甲写口） | `COLOR-LIB-量产标记` | `backend/color_ledger_flow.py::label_as_production`（`POST /api/color/ledger/labels`） |
| 影子标批匣（乙，未启用） | `SHADOW-LABEL-BOX` | 仅本簿、`backend/domain_ref.py::TANNBARK08_HANDOVER` 对照栏与工艺手册页 |
| 试样标批闸（争用键） | `LOCK-试样标批闸` / 互斥名 `试样标批闸` | `backend/label_gate_lock.py` · `POST /api/color/label-gate/acquire|release` |

## 五、红→绿 ritual 与测试台账

1. **先写失败测，pytest 必须先红**：三份指定文件先行落地（含自包含临时库与夹具构造），
   运行：
   ```bash
   /tmp/tb_f08_venv/bin/python -m pytest \
     tests/tb_f08_swatch_label.py tests/tb_f08_mirage_swatch.py tests/tb_f08_race_label.py -q \
     2>&1 | tee /tmp/tb_f08_red.log
   ```
   红期实测：**`27 failed, 1 skipped`，退出码 1**（日志 `/tmp/tb_f08_red.log`）。
   红因全部为预期缺口：`cannot import name 'swatch_flow'/'color_ledger_flow'/'label_gate_lock'`、
   `no such table: sample_swatches`、`FileNotFoundError: frontend/js/views/colorlib.js|swatch.js`、
   `KeyError: 'handover_tannbark08'`、新路由 `404`、根脚本缺失契约失败；
   唯一 skip 是端到端脚本测试在脚本落地前的保护性跳过（脚本落地后即真实执行，不跳过）。
2. **红灯齐后才准改源码**；禁止只改一处救齐三红。改前按指定通读序核对既有约定：
   试样色卡服务（新建 `swatch_flow`，范式同 `tan_batch_flow`/`press_flow`）
   → 色库台账服务（新建 `color_ledger_flow`，范式同 `dry_flow` 甲事务）
   → 锁争用服务（既有 `backend/mutex.py` 的 `mutex_locks` UPSERT 语义 + 新 `label_gate_lock`）
   → 策略闸服务（`backend/policy.py` 常量与 `RuleError`）
   → 色库页（新建 `colorlib.js`）→ 试样页（新建 `swatch.js`）；
   并通读五页：色库页、试样页、鞣槽页（`views/batches.js`）、总览页（`views/dashboard.js`）、干燥页（新建只读 `views/dry.js`）。
3. 三份指定测试（逐字文件名，禁止跳过、禁止无测直线改）：
   - `tests/tb_f08_swatch_label.py` —— **失败测甲**：夹具独立性、未核验拒写且正式栏零增/锁无残、
     HTTP 400、viewer 401、核验后甲事务恰一行、角标/试样号禁占量产主键、重复核验拦截、
     夹具端点幂等、交接簿 API 甲乙分栏与口令、本 Markdown 交接簿锚点、甲唯一写路径源码边界。
   - `tests/tb_f08_mirage_swatch.py` —— **失败测乙面**：色库板未核验行不得假绿、API 同口径、
     登录门禁、`colorlib.js` 绿标绑定 `row.tag_class` 与按钮禁用、`swatch.js` 核验动作、
     `index.html`/`app.js` 色库先于试样页序与五页锚词、静态资源服务、五页在册、
     对账能抓角标占主键脏行、`/api/color/overview` 对账载荷、总览页接线。
   - `tests/tb_f08_race_label.py` —— **争用失败测**：锁名逐字、跨连接真并发双 acquire 恰一成一败
     （双成即红）、既有 `backend.mutex` 逐字键兼容、HTTP 锁端点互斥/释放/只读拒绝、
     脚本契约、起 uvicorn 子进程端到端实跑 `race_tb_f08_label.py`。
4. **并发双请求脚本**：仓库根 **`race_tb_f08_label.py`**（Python 标准库，无第三方依赖）。
   用法：先起栈 `TANNBARK_DB=data/tannbark.db python -m uvicorn app:app --port 13240`，
   再 `python race_tb_f08_label.py http://127.0.0.1:13240`；
   脚本先备夹具、再双线程抢「试样标批闸」、再核色库页无假绿与甲写口拒写，
   输出 `RESULT=GREEN` 退出 0；双成/假绿/未拒时 `RESULT=RED` 退出 1。
   `tb_f08_race_label.py::test_race_script_end_to_end_against_uvicorn` 会自动起临时库 uvicorn 实跑该脚本。
5. 绿期台账：见本簿末尾「九、红→绿验收记录」（运行后回填真实计数与日志路径）。

## 六、五页核对页序（按口述要求：色库页起手，再核试样页）

1. **色库页（`frontend/js/views/colorlib.js`，导航「色库页·量产台账」，导航序先于试样页）起手**
   ——核 `row.tag_class/row.green` 服务端派生、红标夹具行、按钮禁用、对账徽标、复现夹具按钮。
2. **试样页（`frontend/js/views/swatch.js`，导航「试样页·色卡核验」）再核**
   ——核 `SW-F08-XIN-08` 角标「试样·辛班」、试样态核验动作与核验闸原因、色库状态回显。
3. **鞣槽页（`frontend/js/views/batches.js`，导航更名「鞣槽·鞣制结批」）**
   ——核辛班试样场次 `TAN-F08-XIN-08` 来源链与既有结批门禁不回归。
4. **总览页（`frontend/js/views/dashboard.js`）**
   ——新增色库对账面板（`BarkApi.colorOverview()` + `reconcile.mismatches`）与色卡/量产计数。
5. **干燥页（`frontend/js/views/dry.js`，导航「干燥工序」）**
   ——干燥工序队列只读核对（复用 `/api/tan/batches`、`/api/vats`）；色卡对色以干燥后样片为准；
   该页不承载标批写口、不借用邻题干燥写口。

> 页序工件断言：`tests/tb_f08_mirage_swatch.py::test_index_and_app_register_pages_colorlib_before_swatch`
> 同时校验 `index.html` 中 `views/colorlib.js` 先于 `views/swatch.js`，
> 与 `app.js` 导航 `colorlib` 先于 `swatch`，且五页锚词（色库/试样/鞣槽/总览/干燥）齐全。

## 七、部署边界（写权限账号与库路径不改动）

- 登录栈不变：`POST /api/login`、`users/sessions` 表、账号 **`tanner/bark-demo`（工段长，写权限）**、
  **`viewer/bark-demo`（只读）** 与 `identity.require(write=True)` 角色判定原样保留；
  f08 所有写端点均经 `_user(..., write=True)`，viewer 调标批/锁/核验/夹具端点一律 401（有测试）。
- 库路径不变：仍默认 `data/tannbark.db`，`TANNBARK_DB` 可覆盖（`backend.store.db_path()` 未改语义）；
  未改 docker-compose / Dockerfile / README 起栈方式与端口 13240。
- 新表仅经 `store.SCHEMA` 的 `CREATE TABLE IF NOT EXISTS` 增量建立
  （`sample_swatches / swatch_state_checks / color_production_ledger`），
  不删不改既有表、不改 `fixtures/seed.json` 与种子导入映射；既有 6 条冒烟测试保持全绿。
- 前端为原生 Vue3 全局构建 + 既有 `api.js` 封装，新增三个视图脚本与手册面板，未引入新构建链/依赖。

## 八、本班独核收束结论（自检清单）

- [x] 先用专属夹具「试样被标量产批」复现事故（红期 27 失败即事故档案；夹具端点/模块幂等）。
- [x] 三红齐后才改；三份指定测试逐字文件名在册，`pytest` 先红有日志 `/tmp/tb_f08_red.log`。
- [x] 择**甲**唯一写路径，未两路并用；代码无影子标批匣写路径（有源码断言）。
- [x] 甲事务跨模块联改落在**试样色卡服务 × 色库台账服务**，并联动锁争用服务/策略闸/app 路由/页面；
      不是只改角标：角标字段与量产主键列物理分离，`prod_label_code=试样号/角标` 被拒（有测试）。
- [x] 未核验试样标批：400 + 事务回滚 + 正式栏零新增 + 锁无残留（可断言 COUNT）。
- [x] 「试样标批闸」跨连接真并发双成须红；HTTP 锁端点互斥；根脚本端到端 `RESULT=GREEN` 可复跑。
- [x] 色库页假绿与总览对账假绿两套结构不同构；对账能抓角标写入量产主键的脏行。
- [x] 交接簿另抄事故原句「试样被标量产批」与争用键「试样标批闸」；
      对照栏补记试样态核验 `SWATCH-GATE-试样态核验`、量产标记 `COLOR-LIB-量产标记`、
      影子标批匣 `SHADOW-LABEL-BOX` 口令；甲句「试样行仍写量产标记」与乙句「色库页把试样刷成量产假绿」分栏。
- [x] 页序色库页起手再核试样页；五页（色库/试样/鞣槽/总览/干燥）在册可服务（有源码与静态资源测试）。
- [x] 写权限账号与库路径未改动；既有测试不回归。

## 九、红→绿验收记录（运行回填）

- **红期（先红，未改源码前）**：命令
  `/tmp/tb_f08_venv/bin/python -m pytest tests/tb_f08_swatch_label.py tests/tb_f08_mirage_swatch.py tests/tb_f08_race_label.py -q`
  日志 **`/tmp/tb_f08_red.log`** —— 实测 **`27 failed, 1 skipped`，退出码 1**。
  红因：缺 `backend/swatch_flow.py`、`backend/color_ledger_flow.py`、`backend/label_gate_lock.py`
  （`ImportError`）、缺 f08 三表（`no such table: sample_swatches`）、
  缺 `frontend/js/views/colorlib.js|swatch.js|dry.js`（`FileNotFoundError`）、
  `/api/handbook` 无 `handover_tannbark08`（`KeyError`）、新路由 404、根脚本缺失契约失败；
  唯一 skip 为脚本落地前的端到端用例保护性跳过（脚本落地后已真实执行）。
- **绿期（三份指定文件）**：实现 + 交接簿 + 脚本齐备后同命令复跑，
  日志 **`/tmp/tb_f08_green.log`** —— **`28 passed`，退出码 0**
  （含 `test_race_script_end_to_end_against_uvicorn` 自动起 uvicorn 子进程实跑根脚本）。
- **全量回归**：`pytest.ini` 增补 `python_files = test_*.py *_test.py tb_*.py`
  （与 tannbark-05/07 系列惯例一致，使裸 `pytest` 收齐 `tb_f08_*`）后，
  `/tmp/tb_f08_venv/bin/python -m pytest -q` 日志 **`/tmp/tb_f08_final.log`** ——
  **`34 passed`**（既有 `tests/test_smoke.py` 6 条 + f08 三份 28 条），无跳过、无失败。
- **并发脚本真栈复跑**：临时库起 `uvicorn app:app --port 13299` 后执行
  `python race_tb_f08_label.py http://127.0.0.1:13299`，
  双请求裁决为 race-B 200 / race-A 400（错误含「试样标批闸」），
  色库页夹具行 `production=False green=False tag_class=bad`，未核验标批返回 400，
  末行 **`RESULT=GREEN`，脚本退出码 0**（日志见本次会话输出；服务日志 `/tmp/tb_f08_uvicorn_manual.log`）。
- **前端工件校验**：全部 15 个 `frontend/js/**/*.js` 通过 `node --check`；
  13 个视图模板经 `@vue/compiler-dom@3.5.13` 离线编译全部无错误
  （含 `colorlib.js / swatch.js / dry.js / dashboard.js / handbook.js`）；
  全部后端模块与三份测试、竞态脚本通过 `python -m py_compile`。
- **部署库说明**：本环境以 `node` 用户运行，种子 `data/tannbark.db` 为 root:root 644 不可写
  （Docker 部署以 root 运行不受影响）；所有 pytest 与竞态 e2e 均使用 `tmp_path`/`TANNBARK_DB`
  临时库，不依赖、也未改动默认库文件、登录账号与库路径。
