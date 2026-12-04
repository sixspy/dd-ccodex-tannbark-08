const ViewDashboard = {
  emits: ["msg"],
  data() {
    return { stats: {}, meta: null, colorOverview: null };
  },
  async mounted() {
    await this.reload();
  },
  methods: {
    async reload() {
      try {
        const [d, m, c] = await Promise.all([
          BarkApi.dashboard(),
          BarkApi.meta(),
          BarkApi.colorOverview().catch(() => null),
        ]);
        this.stats = d.data || {};
        this.meta = m;
        this.colorOverview = c ? c.data : null;
      } catch (e) {
        this.$emit("msg", e.message);
      }
    },
  },
  template: `
  <div>
    <div class="flow-chain">
      <span>生皮入池</span><span class="sep">→</span>
      <span>浸酸测值</span><span class="sep">→</span>
      <span>鞣液封存</span><span class="sep">→</span>
      <span>鞣制结批</span><span class="sep">→</span>
      <span>干燥</span><span class="sep">→</span>
      <span>厚度检选</span><span class="sep">→</span>
      <span>成革库位</span><span class="sep">→</span>
      <span>裁样发运</span>
    </div>
    <div class="panel">
      <h3>台账概览</h3>
      <div class="stat-grid">
        <div class="stat-card"><div class="num">{{ stats.hide_lots || 0 }}</div><div class="lbl">生皮批次</div></div>
        <div class="stat-card"><div class="num">{{ stats.pools || 0 }}</div><div class="lbl">入池单</div></div>
        <div class="stat-card"><div class="num">{{ stats.sealed_recipes || 0 }}</div><div class="lbl">已封存配方</div></div>
        <div class="stat-card"><div class="num">{{ stats.formal_batches || 0 }}</div><div class="lbl">正式结批</div></div>
        <div class="stat-card"><div class="num">{{ stats.passed_gauge || 0 }}</div><div class="lbl">合格检厚</div></div>
        <div class="stat-card"><div class="num">{{ stats.cut_orders || 0 }}</div><div class="lbl">发运单</div></div>
        <div class="stat-card"><div class="num">{{ stats.sample_swatches || 0 }}</div><div class="lbl">试样色卡</div></div>
        <div class="stat-card"><div class="num">{{ stats.production_labels || 0 }}</div><div class="lbl">色库量产栏</div></div>
      </div>
      <button class="btn" style="margin-top:12px" @click="reload">刷新</button>
    </div>
    <div class="panel" v-if="colorOverview">
      <h3>色库对账 · tannbark-08（试样色卡被色库页标成量产批）</h3>
      <p style="font-size:0.86rem;line-height:1.7;color:#e8dcc8">
        主链路：{{ colorOverview.main_chain }} · 争用键：<span class="tag bad">{{ colorOverview.lock_key }}</span>
        · 本班路径：<span class="tag ok">{{ colorOverview.chosen_path }}（同事务核验+量产标记）</span>
      </p>
      <div class="row" style="margin-top:8px">
        <span class="tag" :class="colorOverview.reconcile.green ? 'ok' : 'bad'">
          reconcile 对账：{{ colorOverview.reconcile.green
            ? '绿（正式量产行均与试样/核验逐行反连、量产主键独立）'
            : '红（发现 ' + colorOverview.reconcile.mismatches.length + ' 条脏正式行）' }}
        </span>
        <span class="tag wait">试样 {{ colorOverview.stats.swatches }} · 已核验 {{ colorOverview.stats.verified }} · 量产 {{ colorOverview.stats.production }} · 红标行 {{ colorOverview.stats.red_rows }}</span>
      </div>
      <table class="data" v-if="!colorOverview.reconcile.green" style="margin-top:10px">
        <thead><tr><th>类型</th><th>量产主键</th><th>问题明细</th></tr></thead>
        <tbody>
          <tr v-for="(m, i) in colorOverview.reconcile.mismatches" :key="i">
            <td><span class="tag bad">{{ m.kind }}</span></td>
            <td><code class="cmd-chip">{{ m.prod_label_code }}</code></td>
            <td style="font-size:0.82rem">{{ m.detail }}</td>
          </tr>
        </tbody>
      </table>
      <p style="font-size:0.78rem;color:#8a9468;margin-top:8px">
        对账为独立集合核对（reconcile），与色库页 row.tag_class 绿标不同构：可抓绕过写口的脏行（如试样角标写入量产主键列）。
      </p>
    </div>
    <div class="panel" v-if="meta">
      <h3>系统元信息</h3>
      <p style="font-size:0.88rem;line-height:1.7;color:#e8dcc8">
        {{ meta.name }} · {{ meta.domain }} / {{ meta.subdomain }}<br/>
        端口 {{ meta.port }} · 不变量：{{ (meta.invariants||[]).join('；') }}
      </p>
    </div>
  </div>
  `,
};
