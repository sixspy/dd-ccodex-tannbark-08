/* tannbark-08 · 色库页（色库台账 · 量产正式栏）
 * 事故：辛班试样色卡被色库页标成量产正式批（页面假象逐字口径：色库页把试样刷成量产假绿）。
 * 本班写路径择甲：提交 /api/color/ledger/labels，服务端在同一事务内取「试样标批闸」、
 * 过试样态核验闸、校验量产主键独立后写正式量产栏；失败回滚，正式栏零新增。
 * 守护假绿：下表量产绿标只能来自 /api/color/library/board 的 row.tag_class / row.green
 * （服务端只认 color_production_ledger 正式行 + 核验闸），前端不得把未核验试样刷绿。
 */
const COLORLIB_LOCK_KIND = "试样标批闸";
const ViewColorLib = {
  props: { canWrite: Boolean },
  emits: ["msg"],
  data() {
    return {
      board: [],
      labels: [],
      overview: null,
      busy: false,
      lockKey: COLORLIB_LOCK_KIND,
      form: { prod_label_code: "", swatch_id: null, note: "" },
    };
  },
  async mounted() {
    await this.reload();
  },
  computed: {
    selected() {
      if (this.form.swatch_id === null || this.form.swatch_id === "") return null;
      const id = Number(this.form.swatch_id);
      return this.board.find((r) => r.swatch_id === id) || null;
    },
  },
  methods: {
    async reload() {
      try {
        const [b, labels, ov] = await Promise.all([
          BarkApi.colorBoard(),
          BarkApi.colorLabels().catch(() => ({ items: [] })),
          BarkApi.colorOverview().catch(() => null),
        ]);
        this.board = b.items || [];
        this.labels = labels.items || [];
        this.overview = ov ? ov.data : null;
      } catch (e) {
        this.$emit("msg", e.message);
      }
    },
    async reproduceFixture() {
      this.busy = true;
      try {
        const r = await BarkApi.colorFixtureTannbark08();
        const fx = r.fixture || {};
        this.$emit(
          "msg",
          `夹具「试样被标量产批」已就位：${fx.swatch_code}（${fx.shift}班，核验=${fx.gate_complete}）`
        );
        await this.reload();
      } catch (e) {
        this.$emit("msg", e.message);
      } finally {
        this.busy = false;
      }
    },
    async submitLabel() {
      if (!this.selected || !this.selected.writable) {
        this.$emit("msg", "试样态核验闸未过：色库标量产写口拒写（不得刷成量产假绿）");
        return;
      }
      try {
        await BarkApi.colorLabel({
          prod_label_code: this.form.prod_label_code,
          swatch_id: Number(this.form.swatch_id),
          note: this.form.note,
        });
        this.$emit("msg", "量产标记已随甲事务落库：色库台账正式量产栏增行（试样标批闸已裁决）");
        this.form.prod_label_code = "";
        this.form.note = "";
        await this.reload();
      } catch (e) {
        // 服务端甲事务回滚：未核验 / 量产主键撞试样角标时返回 400，正式栏不增行
        this.$emit("msg", e.message);
        await this.reload();
      }
    },
  },
  template: `
  <div>
    <div class="panel tb-f08-banner">
      <h3>色库页 · 色库台账量产正式栏 · tannbark-08</h3>
      <p class="tb-f08-chain">主链路（写死）：试样色卡被色库页标成量产批 · 事故夹具「试样被标量产批」（辛班）</p>
      <p style="font-size:0.82rem;color:#c4a574;line-height:1.7;margin:6px 0 0">
        防量产假绿：下表「量产状态」绿标只认色库台账正式量产栏行与试样态核验闸派生的
        <code>row.tag_class / row.green</code>；辛班未核验试样一律红标「试样未核验·禁标量产」，
        标量产按钮禁用；即使绕过页面直调写口，服务端同一事务也会拒写并回滚，正式栏零新增。
        试样角标只作角标展示，<strong>禁止写入量产主键列</strong>。
      </p>
      <div class="row" style="margin-top:8px">
        <span class="tag" :class="overview && overview.reconcile.green ? 'ok' : 'bad'" v-if="overview">
          色库对账：{{ overview.reconcile.green ? '绿（正式行均有核验依据且主键独立）' : '红（存在脏正式行）' }}
        </span>
        <span class="tag wait">争用键：{{ lockKey }}</span>
        <span class="cmd-chip">COLOR-LIB-量产标记</span>
        <button class="btn btn-ghost" v-if="canWrite" :disabled="busy" @click="reproduceFixture">
          复现夹具「试样被标量产批」
        </button>
      </div>
    </div>

    <div class="panel">
      <h3>色库页 · 试样色卡量产状态（色库页起手核对）</h3>
      <table class="data">
        <thead><tr>
          <th>试样色卡号</th><th>色号</th><th>色名</th><th>班次</th><th>试样角标</th>
          <th>试样态核验</th><th>量产状态（服务端派生）</th><th>量产主键</th>
        </tr></thead>
        <tbody>
          <tr v-for="row in board" :key="row.swatch_id">
            <td>{{ row.swatch_code }}</td>
            <td>{{ row.color_code }}</td>
            <td>{{ row.color_name }}</td>
            <td>{{ row.shift }}</td>
            <td><span class="tag wait">{{ row.corner_badge }}</span></td>
            <td>
              <span class="tag" :class="row.gate_complete ? 'ok' : 'bad'" :title="row.gate_reason">
                {{ row.gate_complete ? '已核验' : '未核验' }}
              </span>
            </td>
            <td>
              <!-- 量产绿标严格绑定服务端 row.tag_class / row.green，禁止本地刷成量产假绿 -->
              <span class="tag" :class="'tag ' + row.tag_class">{{ row.label_state }}</span>
              <span v-if="row.green" class="flash-ok">（量产正式绿）</span>
            </td>
            <td><code class="cmd-chip">{{ row.prod_label_code || '—' }}</code></td>
          </tr>
          <tr v-if="!board.length"><td colspan="8" style="text-align:center;color:#8a9468">
            色库暂无试样色卡（可点上方「复现夹具」）
          </td></tr>
        </tbody>
      </table>
    </div>

    <div class="panel">
      <h3>色库台账 · 正式量产栏（color_production_ledger）</h3>
      <table class="data">
        <thead><tr>
          <th>量产正式批号(量产主键)</th><th>来源试样色卡</th><th>色号/色名</th><th>班次</th>
          <th>量产标记</th><th>写路径</th><th>操作人</th><th>入账时间</th>
        </tr></thead>
        <tbody>
          <tr v-for="r in labels" :key="r.id">
            <td><code class="cmd-chip">{{ r.prod_label_code }}</code></td>
            <td>{{ r.swatch_code }}</td>
            <td>{{ r.color_code }} · {{ r.color_name }}</td>
            <td>{{ r.shift }}</td>
            <td><span class="tag ok">{{ r.label_mark }}</span></td>
            <td><span class="tag ok">{{ r.write_path }}</span></td>
            <td>{{ r.operator }}</td><td>{{ r.labeled_at }}</td>
          </tr>
          <tr v-if="!labels.length"><td colspan="8" style="text-align:center;color:#8a9468">
            正式量产栏暂无记录（未核验/主键违规的标批将被甲事务回滚，不增行）
          </td></tr>
        </tbody>
      </table>
    </div>

    <div class="panel" v-if="canWrite">
      <h3>色库页标量产写口（口令 COLOR-LIB-量产标记 · 甲事务 · 试样标批闸）</h3>
      <div class="row">
        <label>量产正式批号（独立量产主键，禁止填试样色卡号/角标）
          <input v-model="form.prod_label_code" placeholder="PL-F08-xxx"/>
        </label>
        <label>试样色卡
          <select v-model="form.swatch_id">
            <option :value="null">选择试样色卡</option>
            <option v-for="row in board" :key="row.swatch_id" :value="row.swatch_id"
                    :disabled="!row.writable">
              {{ row.swatch_code }} · {{ row.label_state }}
            </option>
          </select>
        </label>
        <button class="btn"
                :disabled="!selected || !selected.writable"
                @click="submitLabel">
          写入量产正式批
        </button>
      </div>
      <div class="row">
        <label style="flex:1">备注<input v-model="form.note"/></label>
      </div>
      <p class="msg" v-if="selected && !selected.writable && selected.tag_class==='bad'">
        该试样{{ selected.shift }}班未过试样态核验（{{ selected.gate_reason }}）：按钮已禁用；服务端写口同样拒写。
      </p>
      <p class="msg" v-else-if="selected && !selected.writable && selected.tag_class==='ok'">
        该试样已在正式量产栏入账（{{ selected.prod_label_code }}），禁止重复标批。
      </p>
    </div>
  </div>
  `,
};
