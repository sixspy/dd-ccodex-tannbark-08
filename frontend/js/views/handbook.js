const ViewHandbook = {
  emits: ["msg"],
  data() {
    return { steps: [], tannins: [], glossary: [], handover08: null };
  },
  async mounted() {
    try {
      const r = await BarkApi.handbook();
      this.steps = (r.data && r.data.steps) || [];
      this.tannins = (r.data && r.data.tannins) || [];
      this.glossary = r.glossary || [];
      this.handover08 = (r.data && r.data.handover_tannbark08) || null;
    } catch (e) {
      this.$emit("msg", e.message);
    }
  },
  template: `
  <div>
    <div class="panel tb-handover tb-f08-banner" v-if="handover08">
      <h3>交班交接簿 · {{ handover08.id }}（{{ handover08.shift }}口述笔录）</h3>
      <div class="handover-incident">
        <span class="handover-label">事故另抄（逐字）：</span>
        <strong>{{ handover08.incident_phrase }}</strong>
        <div style="margin-top:4px;font-size:0.88rem">{{ handover08.incident_full_phrase }}</div>
      </div>
      <table class="data handover-meta">
        <tbody>
          <tr><th>主链路（写死）</th><td class="tb-f08-chain">{{ handover08.main_chain }}</td></tr>
          <tr><th>争用键（互斥名）</th><td>
            <span class="tag bad">{{ handover08.lock_key }}</span>
            <span class="cmd-chip">{{ handover08.commands[3] && handover08.commands[3].command }}</span>
          </td></tr>
          <tr><th>本班写路径（取舍定稿）</th><td>
            <span class="tag ok">{{ handover08.chosen_path }} · {{ handover08.chosen_path_name }}</span><br/>
            <span style="color:#c4a574;font-size:0.82rem">{{ handover08.rejected_path }}</span>
          </td></tr>
          <tr><th>正确性口径（取舍段）</th><td class="correctness">{{ handover08.correctness }}</td></tr>
          <tr><th>取舍理由 / 禁令</th><td style="font-size:0.84rem;line-height:1.7">
            {{ handover08.tradeoff.why }}<br/>
            <span style="color:#e08a78">{{ handover08.tradeoff.forbidden }}</span>
          </td></tr>
          <tr><th>收束页序</th><td>{{ (handover08.acceptance_order || []).join(' → ') }}</td></tr>
        </tbody>
      </table>

      <h4 class="compare-title">对照栏（甲栏 / 乙栏 / 争用段 分栏，不得混口径）</h4>
      <table class="data compare-table">
        <thead><tr>
          <th style="width:11%">对照项</th>
          <th class="col-jia" style="width:33%">甲栏（本班采用 · 同事务核验+量产标记）</th>
          <th class="col-yi" style="width:33%">乙栏（未采用 · 影子标批匣口令）</th>
          <th class="col-race" style="width:23%">争用段 · 试样标批闸</th>
        </tr></thead>
        <tbody>
          <tr v-for="row in handover08.comparison" :key="row.item">
            <td><strong>{{ row.item }}</strong></td>
            <td class="col-jia-cell">{{ row.jia }}</td>
            <td class="col-yi-cell">{{ row.yi }}</td>
            <td class="col-race-cell">{{ row.race }}</td>
          </tr>
        </tbody>
      </table>

      <h4 class="compare-title">对照口令（逐字补记：试样态核验 / 量产标记 / 影子标批匣）</h4>
      <table class="data">
        <thead><tr><th>栏位</th><th>口令</th><th>含义</th></tr></thead>
        <tbody>
          <tr v-for="c in handover08.commands" :key="c.command">
            <td><span class="tag" :class="c.column.indexOf('甲')>=0 ? 'ok' : (c.column.indexOf('乙')>=0 ? 'wait' : 'bad')">{{ c.column }}</span></td>
            <td><code class="cmd-chip">{{ c.command }}</code></td>
            <td style="font-size:0.84rem">{{ c.say }}</td>
          </tr>
        </tbody>
      </table>
    </div>

    <div class="panel">
      <h3>鞣制工序文书</h3>
      <table class="data">
        <thead><tr><th>步</th><th>工序</th><th>说明</th></tr></thead>
        <tbody>
          <tr v-for="s in steps" :key="s.step">
            <td>{{ s.step }}</td><td>{{ s.name }}</td><td>{{ s.desc }}</td>
          </tr>
        </tbody>
      </table>
    </div>
    <div class="panel">
      <h3>鞣剂类型</h3>
      <table class="data">
        <thead><tr><th>代码</th><th>名称</th><th>pH带</th><th>备注</th></tr></thead>
        <tbody>
          <tr v-for="t in tannins" :key="t.code">
            <td>{{ t.code }}</td><td>{{ t.name }}</td><td>{{ t.ph_range }}</td><td>{{ t.note }}</td>
          </tr>
        </tbody>
      </table>
    </div>
    <div class="panel">
      <h3>术语摘编</h3>
      <div class="glossary-list">
        <div v-for="g in glossary" :key="g.term" style="margin-bottom:8px">
          <strong style="color:#c4a574">{{ g.term }}</strong>：{{ g.defn }}
        </div>
      </div>
    </div>
  </div>
  `,
};
