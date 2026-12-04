/* tannbark-08 · 试样页（辛班试样色卡 · 试样态核验）
 * 页序：色库页起手（colorlib.js）→ 本页再核试样真实状态。
 * 本页负责「试样态核验」动作（BarkApi.colorSwatchVerify），核验记录是色库台账
 * 甲事务标量产的硬闸依据；试样角标 corner_badge 只在本页/色库页作角标展示，
 * 绝不写入量产主键列。争用键逐字：试样标批闸。
 */
const ViewSwatch = {
  props: { canWrite: Boolean },
  emits: ["msg"],
  data() {
    return {
      swatches: [],
      board: [],
      form: { swatch_id: null, check_code: "", memo: "" },
    };
  },
  async mounted() {
    await this.reload();
  },
  computed: {
    selected() {
      if (this.form.swatch_id === null || this.form.swatch_id === "") return null;
      const id = Number(this.form.swatch_id);
      return this.swatches.find((s) => s.id === id) || null;
    },
    boardRow() {
      if (!this.selected) return null;
      return this.board.find((r) => r.swatch_id === this.selected.id) || null;
    },
  },
  methods: {
    boardRowOf(id) {
      return this.board.find((r) => r.swatch_id === id) || null;
    },
    async reload() {
      try {
        const [s, b] = await Promise.all([BarkApi.colorSwatches(), BarkApi.colorBoard()]);
        this.swatches = s.items || [];
        this.board = b.items || [];
      } catch (e) {
        this.$emit("msg", e.message);
      }
    },
    async verify() {
      if (!this.selected) {
        this.$emit("msg", "请先选择一张试样色卡");
        return;
      }
      if (!this.form.check_code) {
        this.$emit("msg", "请填写试样态核验记录号");
        return;
      }
      try {
        await BarkApi.colorSwatchVerify(this.selected.id, {
          check_code: this.form.check_code,
          check_result: "通过",
          memo: this.form.memo,
        });
        this.$emit("msg", `试样态核验已落地：${this.selected.swatch_code}（口令 SWATCH-GATE-试样态核验）`);
        this.form.check_code = "";
        this.form.memo = "";
        await this.reload();
      } catch (e) {
        this.$emit("msg", e.message);
      }
    },
  },
  template: `
  <div>
    <div class="panel tb-f08-banner">
      <h3>试样页 · 辛班试样色卡与试样态核验 · tannbark-08</h3>
      <p class="tb-f08-chain">再核页：色库页起手核对「量产假绿」后，回到本页核验试样真实状态</p>
      <p style="font-size:0.82rem;color:#c4a574;line-height:1.7;margin:6px 0 0">
        事故起点夹具 <strong>SW-F08-XIN-08</strong>（辛班，角标「试样·辛班」）初始为「试样待核」。
        只有本页落下通过的<strong>试样态核验</strong>记录，色库页甲事务才允许把量产标记写入正式量产栏；
        争用键「试样标批闸」按试样色卡 id 互斥，双成须红。
      </p>
    </div>

    <div class="panel">
      <h3>试样色卡台账（sample_swatches）</h3>
      <table class="data">
        <thead><tr>
          <th>试样色卡号</th><th>色号</th><th>色名</th><th>班次</th>
          <th>来源场次</th><th>试样角标</th><th>试样态</th><th>核验人/时间</th><th>色库量产状态</th>
        </tr></thead>
        <tbody>
          <tr v-for="s in swatches" :key="s.id">
            <td>{{ s.swatch_code }}</td>
            <td>{{ s.color_code }}</td>
            <td>{{ s.color_name }}</td>
            <td>{{ s.shift }}</td>
            <td>{{ s.source_batch_code || '—' }}</td>
            <td><span class="tag wait">{{ s.corner_badge }}</span></td>
            <td>
              <span class="tag" :class="s.verified ? 'ok' : 'bad'">{{ s.sample_state }}</span>
            </td>
            <td style="font-size:0.78rem">{{ s.verified_by || '—' }}<br/>{{ s.verified_at || '' }}</td>
            <td>
              <span v-if="boardRowOf(s.id)" class="tag" :class="'tag ' + boardRowOf(s.id).tag_class">
                {{ boardRowOf(s.id).label_state }}
              </span>
              <span v-else class="tag wait">—</span>
            </td>
          </tr>
          <tr v-if="!swatches.length"><td colspan="9" style="text-align:center;color:#8a9468">
            暂无试样色卡
          </td></tr>
        </tbody>
      </table>
    </div>

    <div class="panel" v-if="canWrite">
      <h3>试样态核验（口令 SWATCH-GATE-试样态核验）</h3>
      <div class="row">
        <label>试样色卡
          <select v-model="form.swatch_id">
            <option :value="null">选择试样色卡</option>
            <option v-for="s in swatches" :key="s.id" :value="s.id" :disabled="!!s.verified">
              {{ s.swatch_code }} · {{ s.sample_state }}{{ s.verified ? '（已核验）' : '' }}
            </option>
          </select>
        </label>
        <label>核验记录号<input v-model="form.check_code" placeholder="CHK-F08-xxx"/></label>
        <button class="btn" :disabled="!selected || !!selected.verified" @click="verify">落试样态核验</button>
      </div>
      <div class="row">
        <label style="flex:1">核验备注<input v-model="form.memo" placeholder="对色结论 / 样片状态"/></label>
      </div>
      <p class="msg" v-if="boardRow && !boardRow.gate_complete">
        核验闸状态：{{ boardRow.gate_reason }}
      </p>
      <p class="msg" v-else-if="boardRow && boardRow.gate_complete">
        核验闸已通过（{{ boardRow.gate_reason }}）；可回色库页走甲事务标量产。
      </p>
    </div>
  </div>
  `,
};
