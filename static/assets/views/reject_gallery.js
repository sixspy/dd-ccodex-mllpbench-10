(function () {
  window.RejectGalleryView = {
    props: ["refreshTick"],
    data: function () {
      return {
        rows: [],
        archive: [],
        orphanVersions: [],
        orphanStats: null,
        rebindInputs: {},
        rebindMsg: {},
        busy: false,
      };
    },
    watch: {
      refreshTick: function () {
        this.load();
      },
    },
    mounted: function () {
      this.load();
    },
    methods: {
      load: async function () {
        const rej = await window.MllpApi.rejects();
        if (rej.status === 200) {
          this.rows = rej.data.rows || [];
        }
        const arc = await window.MllpApi.archive();
        if (arc.status === 200) {
          this.archive = arc.data.rows || [];
        }
        const ov = await window.MllpApi.orphanVersions();
        if (ov.status === 200) {
          this.orphanVersions = ov.data.rows || [];
        }
        const os = await window.MllpApi.orphanStats();
        if (os.status === 200) {
          this.orphanStats = os.data;
        }
      },
      isSource: function (row) {
        return row.version === 1;
      },
      rebind: async function (row) {
        const cid = (this.rebindInputs[row.id] || "").trim();
        if (!cid) {
          this.rebindMsg = Object.assign({}, this.rebindMsg, {
            [row.id]: "请填写真实原单号",
          });
          return;
        }
        this.busy = true;
        const res = await window.MllpApi.rebindOrphan(row.id, cid);
        this.busy = false;
        const msg = res.data && res.data.ok ? "已派生新版本入册" : (res.data && res.data.error) || "重绑失败";
        this.rebindMsg = Object.assign({}, this.rebindMsg, { [row.id]: msg });
        this.load();
      },
    },
    template: `
    <section class="panel reject-gallery">
      <header>
        <h2>拒收廊与归档旁路</h2>
        <p class="muted">在途与归档分栏展示，避免 archive_mix 混读。</p>
      </header>
      <div class="orphan-corridor" v-if="orphanStats">
        <h3>孤立应答留证廊</h3>
        <div class="orphan-metrics">
          <span class="pill danger">孤立应答拒纳数 {{ orphanStats.orphan_ack_rejected_total }}</span>
          <span class="pill">留证版本 {{ orphanStats.orphan_ack_versions }}</span>
          <span class="pill warn">冻结原版 {{ orphanStats.version_frozen }}</span>
          <span class="pill ok">已重绑 {{ orphanStats.version_rebound }}</span>
          <span class="pill" :class="orphanStats.orphan_ack_landed_rows === 0 ? 'ok' : 'danger'">
            孤立升册行 {{ orphanStats.orphan_ack_landed_rows }}
          </span>
        </div>
        <p class="muted">
          无在途原单的孤立 ACK 不进正式落地册，原始字节冻结为 version=1；
          值班核对原单号后派生新版本帧重过状态校验入册，原版本永久冻结。
        </p>
        <table>
          <thead>
            <tr><th>版本ID</th><th>版本</th><th>关联原单(MSA-2)</th><th>应答码</th><th>状态</th><th>创建</th><th>操作</th></tr>
          </thead>
          <tbody>
            <tr v-for="row in orphanVersions" :key="row.id">
              <td>{{ row.id }}</td>
              <td>v{{ row.version }}</td>
              <td>{{ row.control_id || '（空）' }}</td>
              <td>{{ row.ack_code || '—' }}</td>
              <td>
                <span class="pill" :class="row.status === 'frozen' ? 'warn' : 'ok'">
                  {{ row.status === 'frozen' ? '冻结' : '重绑入册' }}
                </span>
              </td>
              <td><small>{{ row.created_at }}</small></td>
              <td>
                <template v-if="isSource(row)">
                  <input v-model="rebindInputs[row.id]" placeholder="真实原单号" />
                  <button class="secondary" :disabled="busy" @click="rebind(row)">派生重绑</button>
                  <small class="warn-line" v-if="rebindMsg[row.id]">{{ rebindMsg[row.id] }}</small>
                </template>
                <small v-else class="muted">原帧冻结 · 已派生</small>
              </td>
            </tr>
            <tr v-if="!orphanVersions.length">
              <td colspan="7" class="muted">暂无孤立应答留证</td>
            </tr>
          </tbody>
        </table>
      </div>
      <div class="split">
        <div>
          <h3>拒收廊</h3>
          <ul class="timeline">
            <li v-for="row in rows" :key="row.id">
              <strong>{{ row.control_id || '（无控制号）' }}</strong>
              <span>{{ row.reason }}</span>
              <small>{{ row.created_at }}</small>
            </li>
          </ul>
        </div>
        <div>
          <h3>只读归档</h3>
          <ul class="timeline muted-archive">
            <li v-for="row in archive" :key="row.id">
              {{ row.control_id }} · {{ row.message_type }}
              <small>{{ row.archived_at }}</small>
            </li>
          </ul>
        </div>
      </div>
    </section>
    `,
  };
})();