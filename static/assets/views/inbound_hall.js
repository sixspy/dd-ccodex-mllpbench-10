(function () {
  window.InboundHallView = {
    props: ["tokenReady"],
    emits: ["ingested"],
    data: function () {
      return {
        payload: "",
        facility: "LAB",
        busy: false,
        lastReport: null,
        hexPreview: "",
        queue: null,
        hall: null,
      };
    },
    mounted: function () {
      this.refreshQueue();
    },
    methods: {
      refreshQueue: async function () {
        const res = await window.MllpApi.queueStats();
        if (res.status === 200) {
          this.queue = res.data;
        }
        const hall = await window.MllpApi.inboundHall();
        if (hall.status === 200) {
          this.hall = hall.data;
        }
      },
      // 报告状态到提示区语义：只有 landed/acked 才算可签收绿。
      reportTone: function (report) {
        if (!report) {
          return "idle";
        }
        if (report.status === "quarantined") {
          return "danger";
        }
        return report.green_ok ? "ok" : "warn";
      },
      reportHint: function (report) {
        if (!report) {
          return "";
        }
        if (report.status === "quarantined") {
          return "无在途原单，整帧拒纳留证；落地册零增，不显示签收成功。";
        }
        if (report.green_ok) {
          return "已关联在途原单并签收。";
        }
        return "未达可签收状态。";
      },
      submit: async function () {
        if (!this.payload.trim()) {
          return;
        }
        this.busy = true;
        const res = await window.MllpApi.ingestText(this.payload, this.facility);
        this.busy = false;
        if (res.status === 200 && res.data.report) {
          this.lastReport = res.data.report;
          this.$emit("ingested");
          this.refreshQueue();
        }
      },
      loadSample: async function () {
        this.busy = true;
        const res = await window.MllpApi.ingestSample();
        this.busy = false;
        if (res.data && res.data.payload_text) {
          this.payload = res.data.payload_text;
          this.lastReport = res.data.report;
          this.$emit("ingested");
          this.refreshQueue();
        }
      },
    },
    template: `
    <section class="panel inbound-hall">
      <header>
        <h2>入站大厅</h2>
        <p class="muted">粘贴 HL7 文本或加载样本 ORU，经 MLLP 逻辑落册。</p>
      </header>
      <div class="queue-banner" v-if="queue">
        在途深度：{{ queue.depth }}
        <span :class="queue.soft_green ? 'pill ok' : 'pill warn'">软阈 {{ queue.soft_limit }}</span>
        <span v-if="hall" class="pill" :class="hall.false_green ? 'danger' : 'ok'">
          {{ hall.false_green ? '孤立回执假绿' : '孤立回执已拒纳' }}
        </span>
      </div>
      <div class="orphan-banner" v-if="hall">
        孤立应答拒纳数：{{ hall.orphan_ack_rejected_total }}
        <span class="muted"> · {{ hall.hint }}</span>
      </div>
      <label>发送设施</label>
      <select v-model="facility">
        <option value="LAB">检验 LAB</option>
        <option value="REG">挂号 REG</option>
        <option value="RIS">放射 RIS</option>
      </select>
      <label>HL7 载荷</label>
      <textarea v-model="payload" rows="12" placeholder="MSH|..."></textarea>
      <div class="actions">
        <button :disabled="busy" @click="submit">提交入站</button>
        <button class="secondary" :disabled="busy" @click="loadSample">注入样本 ORU</button>
      </div>
      <div v-if="lastReport" class="report-box" :class="'tone-' + reportTone(lastReport)">
        <h3>
          最近报告
          <span class="pill" :class="reportTone(lastReport) === 'ok' ? 'ok' : (reportTone(lastReport) === 'danger' ? 'danger' : 'warn')">
            {{ lastReport.status }}
          </span>
        </h3>
        <p>控制号：{{ lastReport.control_id }}</p>
        <p v-if="lastReport.ack_referenced_control_id">
          关联原单（MSA-2）：{{ lastReport.ack_referenced_control_id }}
        </p>
        <p>问题：{{ $root.fmtIssues(lastReport.issues) }}</p>
        <p class="report-hint">{{ reportHint(lastReport) }}</p>
      </div>
    </section>
    `,
  };
})();
