/* tannbark-08 · 干燥页（干燥工序跨页核对 · 五页核对页序之一）
 * 说明：本页是制革主骨中「鞣制/复鞣之后、厚度检选之前」的干燥工序只读核对页，
 * 复用既有 /api/tan/batches 与 /api/vats 数据，不承载 tannbark-08 的标批写路径
 * （标批唯一写口在色库页 /api/color/ledger/labels，甲事务），
 * 也不借用邻题（tannbark-02 真空干燥写口）夹具或表。
 * 色卡对色以干燥后样片状态为准，故交班页序要求色库页起手、试样页再核后，
 * 到本页核对干燥工序队列，再回看鞣槽页与总览页。
 */
const ViewDry = {
  emits: ["msg"],
  data() {
    return { batches: [], vats: [] };
  },
  async mounted() {
    await this.reload();
  },
  computed: {
    dryingQueue() {
      // 已结批待检 / 状态含「待检」的场次进入干燥-整理队列视野
      return this.batches.filter((b) => b.status === "待检" || (b.formal_close === 1 && b.status !== "鞣制中"));
    },
    tanningNow() {
      return this.batches.filter((b) => b.status === "鞣制中");
    },
  },
  methods: {
    async reload() {
      try {
        const [b, v] = await Promise.all([BarkApi.batches(), BarkApi.vats()]);
        this.batches = b.items || [];
        this.vats = v.items || [];
      } catch (e) {
        this.$emit("msg", e.message);
      }
    },
  },
  template: `
  <div>
    <div class="panel tb-f08-banner">
      <h3>干燥页 · 干燥工序队列核对 · tannbark-08</h3>
      <p class="tb-f08-chain">页序：色库页起手 → 试样页再核 → 鞣槽页 → 总览页 → 干燥页</p>
      <p style="font-size:0.82rem;color:#c4a574;line-height:1.7;margin:6px 0 0">
        干燥是鞣制/复鞣后成革整理的关键工序，辛班试样色卡的对色结论以<strong>干燥后样片</strong>为准。
        本页只读核对干燥相关场次与鞣槽状态；tannbark-08 事故「试样被标量产批」的收口在
        色库页甲事务与试样页核验闸，本页不提供、也不替代任何标批写口。
      </p>
      <button class="btn btn-ghost" style="margin-top:8px" @click="reload">刷新干燥队列</button>
    </div>

    <div class="panel">
      <h3>干燥/待检队列（已结批场次）</h3>
      <table class="data">
        <thead><tr>
          <th>鞣制场次</th><th>鞣槽</th><th>配方</th><th>状态</th><th>正式结批</th><th>备注</th>
        </tr></thead>
        <tbody>
          <tr v-for="b in dryingQueue" :key="b.id">
            <td>{{ b.batch_code }}</td>
            <td>{{ b.vat_code }}</td>
            <td>{{ b.recipe_code }}</td>
            <td><span class="tag wait">{{ b.status }}</span></td>
            <td><span class="tag" :class="b.formal_close ? 'ok' : ''">{{ b.formal_close ? '是' : '否' }}</span></td>
            <td>{{ b.note || '—' }}</td>
          </tr>
          <tr v-if="!dryingQueue.length"><td colspan="6" style="text-align:center;color:#8a9468">
            暂无进入干燥视野的已结批场次
          </td></tr>
        </tbody>
      </table>
    </div>

    <div class="panel">
      <h3>在鞣场次（干燥前序）</h3>
      <table class="data">
        <thead><tr><th>鞣制场次</th><th>鞣槽</th><th>头数</th><th>状态</th><th>备注</th></tr></thead>
        <tbody>
          <tr v-for="b in tanningNow" :key="b.id">
            <td>{{ b.batch_code }}</td><td>{{ b.vat_code }}</td><td>{{ b.head_in }}</td>
            <td><span class="tag bad">{{ b.status }}</span></td><td>{{ b.note || '—' }}</td>
          </tr>
          <tr v-if="!tanningNow.length"><td colspan="5" style="text-align:center;color:#8a9468">暂无在鞣场次</td></tr>
        </tbody>
      </table>
    </div>

    <div class="panel">
      <h3>鞣槽状态（干燥温区参考）</h3>
      <table class="data">
        <thead><tr><th>槽号</th><th>容量(头)</th><th>状态</th><th>浴温℃</th><th>备注</th></tr></thead>
        <tbody>
          <tr v-for="v in vats" :key="v.id">
            <td>{{ v.vat_code }}</td><td>{{ v.capacity_heads }}</td>
            <td><span class="tag" :class="v.status === '空闲' ? '' : 'wait'">{{ v.status }}</span></td>
            <td>{{ v.bath_temp_c }}</td><td>{{ v.note || '—' }}</td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
  `,
};
