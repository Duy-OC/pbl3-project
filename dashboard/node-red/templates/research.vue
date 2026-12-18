<template>
  <section class="noc noc-research">
    <header class="noc-heading">
      <div>
        <h1>Algorithm Comparison · K1–K3 &amp; S1–S2</h1>
        <p>Đo tự động &amp; so sánh thuật toán Handover (RSSI, SAW, TOPSIS Euclidean) · Chưa bật Skip Handover</p>
      </div>
      <div class="noc-badge">Lưu tại <b>docs/ketqua/handover/{{ activeScenario }}</b></div>
    </header>

    <!-- Bộ điều khiển đo tự động + Thanh phần trăm -->
    <div class="noc-panel">
      <div class="noc-study-toolbar">
        <div class="noc-segments" role="group" aria-label="Chọn kịch bản">
          <button type="button" :aria-pressed="activeScenario==='K1'" @click="activeScenario='K1'">K1 · Telemetry (9 lượt)</button>
          <button type="button" :aria-pressed="activeScenario==='K2'" @click="activeScenario='K2'">K2 · Ping-pong (18 lượt)</button>
          <button type="button" :aria-pressed="activeScenario==='K3'" @click="activeScenario='K3'">K3 · Giao A/B/C (18 lượt)</button>
          <button type="button" :aria-pressed="activeScenario==='S1'" @click="activeScenario='S1'">S1 · Quét Ping-pong (105 lượt)</button>
          <button type="button" :aria-pressed="activeScenario==='S2'" @click="activeScenario='S2'">S2 · Quét RLF (210 lượt)</button>
        </div>

        <div class="noc-segments" role="group" aria-label="Chế độ chạy">
          <button type="button" :aria-pressed="runMode==='sitl'" :disabled="isRunning" @click="runMode='sitl'">SITL thật (TCP → Central)</button>
          <button type="button" :aria-pressed="runMode==='offline'" :disabled="isRunning" @click="runMode='offline'">Mô phỏng nhanh</button>
        </div>

        <div class="noc-actions">
          <button type="button" class="noc-btn noc-btn-primary" :disabled="isRunning" @click="sendCmd('start', activeScenario)">
            ▶ Đo tự động {{ activeScenario }}
          </button>
          <button type="button" class="noc-btn" :disabled="isRunning" @click="sendCmd('start', 'ALL')">
            ▶▶ Đo tất cả K1–K3 (45 lượt)
          </button>
          <button type="button" class="noc-btn noc-btn-danger" :disabled="!isRunning" @click="sendCmd('stop')">
            ■ Dừng
          </button>
          <button type="button" class="noc-btn" :disabled="isRunning" @click="sendCmd('clear', activeScenario)">
            Xoá KQ {{ activeScenario }}
          </button>
        </div>
      </div>

      <p class="noc-quiet" style="margin-bottom:6px">{{ scenarioInfo.description }}</p>

      <div class="noc-progress-wrap">
        <div class="noc-progress-head">
          <span>
            Trạng thái: <strong :class="statusClass">{{ statusText }}</strong>
            <span v-if="state.currentRun" class="noc-quiet"> · {{ state.currentRun }}</span>
          </span>
          <b>{{ progressPct }}% ({{ state.completed || 0 }}/{{ state.total || scenarioRunsCount }} lượt)</b>
        </div>
        <div class="noc-progress-track" role="progressbar" :aria-valuenow="progressPct" aria-valuemin="0" aria-valuemax="100">
          <div class="noc-progress-fill" :style="{width: progressPct + '%'}"></div>
        </div>
      </div>
    </div>

    <!-- Đồ thị so sánh phía dưới -->
    <div class="noc-study-toolbar">
      <div class="noc-toolbar noc-study-filters">
        <label>Chỉ số đồ thị
          <select v-model="metric" class="noc-study-metric">
            <option v-for="m in metricChoices" :key="m.id" :value="m.id">{{ m.label }}</option>
          </select>
        </label>
        <label v-if="activeScenario==='S2'">Tốc độ (S2)
          <select v-model.number="s2Speed" class="noc-study-metric">
            <option :value="5">5 m/s</option>
            <option :value="10">10 m/s</option>
          </select>
        </label>
      </div>
      <span class="noc-quiet">Đã lưu {{ currentRuns.length }} lượt trong {{ activeScenario }}</span>
    </div>

    <!-- Đồ thị SVG cho S1 & S2 (Đường cong theo H/TTT + Heatmap) -->
    <div v-if="isSweep" class="noc-study-grid">
      <div class="noc-panel">
        <div class="noc-toolbar">
          <h2>Đường cong {{ activeMetric.label }} theo H &amp; TTT</h2>
          <span class="noc-quiet">{{ activeScenario==='S2' ? s2Speed + ' m/s' : '2 m/s' }}</span>
        </div>
        <p v-if="!sweepChartRows.length" class="noc-empty">Chưa có dữ liệu đo cho {{ activeScenario }}. Nhấn "▶ Đo tự động {{ activeScenario }}" để vẽ đồ thị.</p>
        <div v-else>
          <svg viewBox="0 0 540 270" style="width:100%;height:auto;background:#0e1928;border:1px solid #293b51;border-radius:8px;display:block">
            <g v-for="t in sweepLineChart.yTicks" :key="'yt'+t.val">
              <line x1="54" :y1="t.y" x2="520" :y2="t.y" stroke="#1f3047" stroke-dasharray="3 3" />
              <text x="48" :y="t.y + 4" text-anchor="end" fill="#9fb2cb" font-size="11">{{ t.label }}</text>
            </g>
            <g v-for="x in sweepLineChart.xTicks" :key="'xt'+x.val">
              <line :x1="x.x" y1="20" :x2="x.x" y2="225" stroke="#18263a" />
              <text :x="x.x" y="242" text-anchor="middle" fill="#9fb2cb" font-size="11">{{ x.val }} dB</text>
            </g>
            <line x1="54" y1="20" x2="54" y2="225" stroke="#3b5370" />
            <line x1="54" y1="225" x2="520" y2="225" stroke="#3b5370" />
            <text x="287" y="262" text-anchor="middle" fill="#a6b7ce" font-size="11">Hysteresis H (dB)</text>
            <g v-for="s in sweepLineChart.series" :key="'ser'+s.ttt">
              <polyline :points="s.points" fill="none" :stroke="s.color" stroke-width="2.2" />
              <circle v-for="p in s.pts" :key="'pt'+s.ttt+'_'+p.h" :cx="p.x" :cy="p.y" r="3.6" :fill="s.color">
                <title>H={{ p.h }} dB, TTT={{ s.ttt }} ms: {{ formatVal(p.val, activeMetric.digits) }}</title>
              </circle>
            </g>
          </svg>
          <div style="display:flex;flex-wrap:wrap;gap:12px;margin-top:8px;font-size:12px;color:#cfe0f5">
            <span v-for="s in sweepLineChart.series" :key="'lg'+s.ttt" style="display:inline-flex;align-items:center;gap:5px">
              <i :style="{width:'12px',height:'3px',background:s.color,display:'inline-block'}"></i>TTT={{ s.ttt }}ms
            </span>
          </div>
        </div>
      </div>

      <div class="noc-panel">
        <div class="noc-toolbar">
          <h2>Ma trận Heatmap {{ activeMetric.label }} (H × TTT)</h2>
          <span class="noc-quiet">{{ activeScenario==='S2' ? s2Speed + ' m/s' : '2 m/s' }}</span>
        </div>
        <p v-if="!sweepChartRows.length" class="noc-empty">Chưa có dữ liệu heatmap.</p>
        <svg v-else viewBox="0 0 540 270" style="width:100%;height:auto;background:#0e1928;border:1px solid #293b51;border-radius:8px;display:block">
          <text v-for="(h, hi) in sweepHeatmap.hVals" :key="'hh'+h" :x="88 + hi * 62 + 28" y="24" text-anchor="middle" fill="#a6b7ce" font-size="11">H={{ h }}</text>
          <g v-for="(ttt, ti) in sweepHeatmap.tttVals" :key="'ht'+ttt">
            <text x="80" :y="38 + ti * 42 + 22" text-anchor="end" fill="#a6b7ce" font-size="11">{{ ttt }} ms</text>
            <g v-for="(h, hi) in sweepHeatmap.hVals" :key="'cell'+ttt+'_'+h">
              <rect :x="88 + hi * 62" :y="38 + ti * 42" width="56" height="36" rx="5"
                    :fill="sweepHeatmap.cell(h, ttt).bg"
                    :stroke="sweepHeatmap.cell(h, ttt).isOpt ? '#7cf2c2' : '#22344d'"
                    :stroke-width="sweepHeatmap.cell(h, ttt).isOpt ? 2.2 : 1" />
              <text :x="88 + hi * 62 + 28" :y="38 + ti * 42 + 22" text-anchor="middle" fill="#f3f8ff" font-size="11" font-weight="600">
                {{ sweepHeatmap.cell(h, ttt).label }}
              </text>
            </g>
          </g>
        </svg>
      </div>
    </div>

    <!-- Đồ thị cột SVG cho K1–K3 -->
    <div v-else class="noc-study-grid">
      <div class="noc-panel">
        <div class="noc-toolbar">
          <h2>{{ activeMetric.label }} (Trung bình)</h2>
          <span class="noc-quiet">{{ activeScenario }}</span>
        </div>
        <p v-if="!summaryRows.length" class="noc-empty">Chưa có dữ liệu đo cho {{ activeScenario }}. Nhấn "▶ Đo tự động {{ activeScenario }}" để vẽ đồ thị.</p>
        <svg v-else viewBox="0 0 540 260" style="width:100%;height:auto;background:#0e1928;border:1px solid #293b51;border-radius:8px;display:block">
          <g v-for="t in buildBarChart(metric, activeMetric.digits).yTicks" :key="'by'+t.val">
            <line x1="48" :y1="t.y" x2="520" :y2="t.y" stroke="#1f3047" stroke-dasharray="3 3" />
            <text x="42" :y="t.y + 4" text-anchor="end" fill="#9fb2cb" font-size="11">{{ t.label }}</text>
          </g>
          <line x1="48" y1="22" x2="48" y2="205" stroke="#3b5370" />
          <line x1="48" y1="205" x2="520" y2="205" stroke="#3b5370" />
          <g v-for="(b, idx) in buildBarChart(metric, activeMetric.digits).bars" :key="'bar'+idx">
            <rect :x="b.x" :y="b.y" :width="b.w" :height="b.h" rx="4" :fill="b.color" />
            <text :x="b.x + b.w/2" :y="b.y - 6" text-anchor="middle" fill="#e5edf9" font-size="11" font-weight="600">{{ b.valLabel }}</text>
            <text :x="b.x + b.w/2" :y="222" text-anchor="middle" fill="#cfe0f5" font-size="10">{{ b.label1 }}</text>
            <text v-if="b.label2" :x="b.x + b.w/2" :y="236" text-anchor="middle" fill="#9fb2cb" font-size="10">{{ b.label2 }}</text>
          </g>
        </svg>
      </div>

      <div class="noc-panel">
        <div class="noc-toolbar">
          <h2>Gap telemetry tối đa trung bình (ms)</h2>
          <span class="noc-quiet">3 seed: 11, 22, 33</span>
        </div>
        <p v-if="!summaryRows.length" class="noc-empty">Chưa có dữ liệu gap.</p>
        <svg v-else viewBox="0 0 540 260" style="width:100%;height:auto;background:#0e1928;border:1px solid #293b51;border-radius:8px;display:block">
          <g v-for="t in buildBarChart('avgMaxGapMs', 1).yTicks" :key="'gy'+t.val">
            <line x1="48" :y1="t.y" x2="520" :y2="t.y" stroke="#1f3047" stroke-dasharray="3 3" />
            <text x="42" :y="t.y + 4" text-anchor="end" fill="#9fb2cb" font-size="11">{{ t.label }}</text>
          </g>
          <line x1="48" y1="22" x2="48" y2="205" stroke="#3b5370" />
          <line x1="48" y1="205" x2="520" y2="205" stroke="#3b5370" />
          <g v-for="(b, idx) in buildBarChart('avgMaxGapMs', 1).bars" :key="'gbar'+idx">
            <rect :x="b.x" :y="b.y" :width="b.w" :height="b.h" rx="4" :fill="b.color" />
            <text :x="b.x + b.w/2" :y="b.y - 6" text-anchor="middle" fill="#e5edf9" font-size="11" font-weight="600">{{ b.valLabel }}</text>
            <text :x="b.x + b.w/2" :y="222" text-anchor="middle" fill="#cfe0f5" font-size="10">{{ b.label1 }}</text>
            <text v-if="b.label2" :x="b.x + b.w/2" :y="236" text-anchor="middle" fill="#9fb2cb" font-size="10">{{ b.label2 }}</text>
          </g>
        </svg>
      </div>
    </div>

    <!-- Kết luận vùng tối ưu tự động cho S1 / S2 -->
    <div v-if="isSweep && sweepSummaryText" class="noc-panel">
      <div class="noc-toolbar">
        <h2>Thống kê vùng tối ưu (S1 &amp; S2)</h2>
        <span class="noc-quiet">Tự động tổng hợp sau khi đo</span>
      </div>
      <p class="noc-note" style="margin:0">{{ sweepSummaryText }}</p>
    </div>

    <!-- Bảng tổng hợp -->
    <div class="noc-panel">
      <div class="noc-toolbar">
        <h2>Bảng tổng hợp kết quả · {{ activeScenario }}</h2>
        <span class="noc-quiet">Trung bình theo tổ hợp</span>
      </div>
      <p v-if="!summaryRows.length" class="noc-empty">Chưa có dữ liệu tổng hợp.</p>
      <div v-else class="noc-scroll">
        <table class="noc-results-table">
          <thead>
            <tr>
              <th scope="col">Phương pháp</th>
              <th scope="col">Tốc độ</th>
              <th scope="col">H / TTT</th>
              <th scope="col">Số lượt</th>
              <th scope="col">Handover / lượt</th>
              <th scope="col">Ping-pong / lượt</th>
              <th scope="col">Mất telemetry (%)</th>
              <th scope="col">RLF (%)</th>
              <th scope="col">Gap tối đa (ms)</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="row in summaryRows" :key="row.key">
              <th scope="row">{{ methodName(row.method) }}</th>
              <td>{{ row.speed }} m/s</td>
              <td>{{ (row.filterOn || row.hysteresis > 0 || row.tttMs > 0) ? (row.hysteresis + ' dB / ' + row.tttMs + ' ms') : 'Tắt (0 / 0)' }}</td>
              <td>{{ row.count }}</td>
              <td>{{ formatVal(row.avgHandovers, 2) }}</td>
              <td>{{ formatVal(row.avgPingPong, 2) }}</td>
              <td>{{ formatVal(row.avgPlrPct, 2) }}%</td>
              <td>{{ formatVal(row.avgRlfPct ?? 0, 1) }}%</td>
              <td>{{ formatVal(row.avgMaxGapMs, 1) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <!-- Bảng chi tiết từng lượt -->
    <div class="noc-panel">
      <div class="noc-toolbar">
        <h2>Chi tiết từng lượt đo ({{ isSweep ? 'seed 1, 2, 3' : 'seed 11, 22, 33' }})</h2>
        <span class="noc-quiet">{{ currentRuns.length }} lượt</span>
      </div>
      <p v-if="!currentRuns.length" class="noc-empty">Chưa có lượt đo nào.</p>
      <div v-else class="noc-scroll">
        <table class="noc-results-table">
          <thead>
            <tr>
              <th scope="col">Mã lượt</th>
              <th scope="col">Thuật toán</th>
              <th scope="col">Tốc độ</th>
              <th scope="col">Lọc H/TTT</th>
              <th scope="col">Seed</th>
              <th scope="col">Chuỗi gateway</th>
              <th scope="col">Handover</th>
              <th scope="col">Ping-pong</th>
              <th scope="col">Mất (%)</th>
              <th scope="col">Gap max (ms)</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="r in currentRuns" :key="r.runId">
              <th scope="row">{{ r.runId }}</th>
              <td>{{ methodName(r.method) }}</td>
              <td>{{ r.speed }} m/s</td>
              <td>{{ (r.filterOn || r.hysteresis > 0 || r.tttMs > 0) ? (r.hysteresis + ' dB / ' + r.tttMs + ' ms') : 'Tắt' }}</td>
              <td>{{ r.seed }}</td>
              <td>{{ r.routeChain }}</td>
              <td>{{ r.handovers }}</td>
              <td>{{ r.pingPong }}</td>
              <td>{{ formatVal(r.plrPct, 2) }}%</td>
              <td>{{ r.maxGapMs }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  </section>
</template>

<script>
export default {
  data() {
    return {
      activeScenario: 'K1',
      runMode: 'sitl',
      s2Speed: 5,
      metric: 'avgPlrPct',
      metricChoices: [
        { id: 'avgPlrPct', label: 'Tỷ lệ mất telemetry (%)', digits: 2 },
        { id: 'avgPingPong', label: 'Ping-pong / lượt', digits: 2 },
        { id: 'avgRlfPct', label: 'Tỷ lệ RLF (%)', digits: 1 },
        { id: 'avgHandovers', label: 'Handover xác nhận / lượt', digits: 2 },
        { id: 'avgMaxGapMs', label: 'Gap tối đa (ms)', digits: 1 }
      ]
    };
  },
  watch: {
    activeScenario(next) {
      if (next === 'K1') this.metric = 'avgPlrPct';
      else if (next === 'K2' || next === 'S1') this.metric = 'avgPingPong';
      else if (next === 'S2') this.metric = 'avgRlfPct';
      else this.metric = 'avgHandovers';
    }
  },
  computed: {
    state() { return this.msg?.payload || {}; },
    isRunning() { return this.state.status === 'running'; },
    isSweep() { return this.activeScenario === 'S1' || this.activeScenario === 'S2'; },
    scenarioInfo() {
      return this.state.scenarios?.[this.activeScenario] || {
        description: 'Chọn kịch bản K1–K3 hoặc S1–S2 để chạy đo tự động.'
      };
    },
    scenarioRunsCount() {
      if (this.state.scenarios?.[this.activeScenario]?.totalRuns) {
        return this.state.scenarios[this.activeScenario].totalRuns;
      }
      return { K1: 9, K2: 18, K3: 18, S1: 105, S2: 210 }[this.activeScenario] || 18;
    },
    sweepSummaryText() {
      const s1 = this.state.summaries?.S1 || [];
      const s2 = this.state.summaries?.S2 || [];
      if (!s1.length && !s2.length) return '';
      const s2Safe = new Set();
      if (s2.length) {
        const byPair = new Map();
        for (const r of s2) {
          const k = `${r.hysteresis}|${r.tttMs}`;
          if (!byPair.has(k)) byPair.set(k, []);
          byPair.get(k).push(r);
        }
        for (const [k, list] of byPair.entries()) {
          if (list.every(x => (Number(x.avgRlfPct) || 0) === 0)) s2Safe.add(k);
        }
      }
      if (s1.length && s2.length) {
        const candidates = s1
          .filter(r => s2Safe.has(`${r.hysteresis}|${r.tttMs}`))
          .sort((a, b) => (a.avgPingPong - b.avgPingPong) || (a.hysteresis - b.hysteresis) || (a.tttMs - b.tttMs));
        if (candidates.length) {
          const best = candidates[0];
          return `Vùng đạt chuẩn (RLF = 0% ở S2 tại 5 & 10 m/s): ${s2Safe.size} tổ hợp. Điểm tối ưu (Ping-pong thấp nhất ở S1): H = ${best.hysteresis} dB, TTT = ${best.tttMs} ms (Ping-pong TB = ${this.formatVal(best.avgPingPong, 2)}, Gap TB = ${this.formatVal(best.avgMaxGapMs, 1)} ms).`;
        }
        return `Đã đo S1 (${s1.length} tổ hợp) và S2 (${s2.length} tổ hợp), nhưng chưa có tổ hợp nào đạt RLF = 0% trên tất cả tốc độ.`;
      }
      if (s1.length) {
        const best = [...s1].sort((a, b) => (a.avgPingPong - b.avgPingPong) || (a.hysteresis - b.hysteresis) || (a.tttMs - b.tttMs))[0];
        return `S1: Ngưỡng nhỏ nhất triệt tiêu Ping-pong tốt nhất hiện tại là H = ${best.hysteresis} dB, TTT = ${best.tttMs} ms (Ping-pong TB = ${this.formatVal(best.avgPingPong, 2)}). Hãy chạy thêm S2 để kiểm tra giới hạn RLF.`;
      }
      return `S2: Có ${s2Safe.size} tổ hợp (H, TTT) đạt RLF = 0% ở cả 5 m/s và 10 m/s. Hãy chạy thêm S1 để chọn điểm có Ping-pong thấp nhất trong vùng này.`;
    },
    progressPct() {
      if (Number.isFinite(this.state.percent) && this.state.total > 0) return this.state.percent;
      return this.currentRuns.length ? 100 : 0;
    },
    statusText() {
      const map = {
        idle: 'Sẵn sàng',
        running: 'Đang đo tự động',
        completed: 'Hoàn tất',
        stopped: 'Đã dừng',
        error: 'Lỗi: ' + (this.state.error || '')
      };
      return map[this.state.status] || 'Sẵn sàng';
    },
    statusClass() {
      if (this.state.status === 'running') return 'Stale';
      if (this.state.status === 'completed') return 'Online';
      if (this.state.status === 'error') return 'Offline';
      return 'Unknown';
    },
    currentRuns() {
      return this.state.results?.[this.activeScenario] || [];
    },
    summaryRows() {
      return this.state.summaries?.[this.activeScenario] || [];
    },
    activeMetric() {
      return this.metricChoices.find(m => m.id === this.metric) || this.metricChoices[0];
    },
    sweepChartRows() {
      if (!this.isSweep) return [];
      const targetSpeed = this.activeScenario === 'S2' ? this.s2Speed : 2;
      return this.summaryRows.filter(r => Number(r.speed) === targetSpeed);
    },
    optimalPairKey() {
      const s1 = this.state.summaries?.S1 || [];
      const s2 = this.state.summaries?.S2 || [];
      const s2Safe = new Set();
      if (s2.length) {
        const byPair = new Map();
        for (const r of s2) {
          const k = `${r.hysteresis}|${r.tttMs}`;
          if (!byPair.has(k)) byPair.set(k, []);
          byPair.get(k).push(r);
        }
        for (const [k, list] of byPair.entries()) {
          if (list.every(x => (Number(x.avgRlfPct) || 0) === 0)) s2Safe.add(k);
        }
      }
      if (s1.length && s2.length) {
        const cands = s1.filter(r => s2Safe.has(`${r.hysteresis}|${r.tttMs}`))
          .sort((a, b) => (a.avgPingPong - b.avgPingPong) || (a.hysteresis - b.hysteresis) || (a.tttMs - b.tttMs));
        return cands.length ? `${cands[0].hysteresis}|${cands[0].tttMs}` : null;
      }
      if (s1.length) {
        const best = [...s1].sort((a, b) => (a.avgPingPong - b.avgPingPong) || (a.hysteresis - b.hysteresis) || (a.tttMs - b.tttMs))[0];
        return `${best.hysteresis}|${best.tttMs}`;
      }
      return null;
    },
    sweepLineChart() {
      const rows = this.sweepChartRows;
      const hVals = [0, 1, 2, 3, 4, 5, 6];
      const tttVals = [0, 100, 200, 400, 640];
      const colors = ['#ff7b72', '#f2cc60', '#79c0ff', '#56d364', '#d2a8ff'];
      const vals = rows.map(r => Number(r[this.metric]) || 0);
      const maxVal = Math.max(1, ...vals);
      const xOf = h => 54 + (h / 6) * 466;
      const yOf = v => 225 - ((Number(v) || 0) / maxVal) * 198;
      const yTicks = [0, 0.25, 0.5, 0.75, 1].map(f => {
        const v = maxVal * f;
        return { val: v, y: yOf(v), label: this.formatVal(v, this.activeMetric.digits) };
      });
      const xTicks = hVals.map(h => ({ val: h, x: xOf(h) }));
      const series = tttVals.map((ttt, idx) => {
        const pts = hVals
          .map(h => rows.find(r => Number(r.hysteresis) === h && Number(r.tttMs) === ttt))
          .filter(Boolean)
          .map(r => ({ h: Number(r.hysteresis), val: Number(r[this.metric]) || 0, x: xOf(Number(r.hysteresis)), y: yOf(r[this.metric]) }));
        return { ttt, color: colors[idx], pts, points: pts.map(p => `${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(' ') };
      }).filter(s => s.pts.length > 0);
      return { yTicks, xTicks, series };
    },
    sweepHeatmap() {
      const rows = this.sweepChartRows;
      const hVals = [0, 1, 2, 3, 4, 5, 6];
      const tttVals = [0, 100, 200, 400, 640];
      const vals = rows.map(r => Number(r[this.metric]) || 0);
      const maxVal = Math.max(1e-6, ...vals);
      const cell = (h, ttt) => {
        const r = rows.find(x => Number(x.hysteresis) === h && Number(x.tttMs) === ttt);
        if (!r) return { bg: '#131e2e', label: '—', isOpt: false };
        const v = Number(r[this.metric]) || 0;
        const ratio = Math.min(1, Math.max(0, v / maxVal));
        const hue = Math.round((1 - ratio) * 145);
        const bg = `hsla(${hue}, 62%, 34%, 0.85)`;
        const isOpt = this.optimalPairKey === `${h}|${ttt}`;
        return { bg, label: this.formatVal(v, this.activeMetric.digits), isOpt };
      };
      return { hVals, tttVals, cell };
    }
  },
  methods: {
    buildBarChart(key, digits = 2) {
      const rows = this.summaryRows;
      const maxVal = Math.max(1, ...rows.map(r => Number(r[key]) || 0));
      const yOf = v => 205 - ((Number(v) || 0) / maxVal) * 175;
      const yTicks = [0, 0.25, 0.5, 0.75, 1].map(f => {
        const v = maxVal * f;
        return { val: v, y: yOf(v), label: this.formatVal(v, digits) };
      });
      const n = Math.max(1, rows.length);
      const slot = 468 / n;
      const w = Math.min(54, Math.max(18, slot * 0.62));
      const bars = rows.map((r, i) => {
        const v = Number(r[key]) || 0;
        const y = yOf(v);
        const h = Math.max(2, 205 - y);
        const x = 52 + i * slot + (slot - w) / 2;
        const shortM = r.method === 'topsis' ? 'TOPSIS' : r.method.toUpperCase();
        const sub = this.activeScenario === 'K2' ? (r.filterOn ? 'H/TTT ON' : 'H/TTT OFF') : (this.activeScenario === 'K3' ? `${r.speed} m/s` : '');
        return { x, y, w, h, color: this.methodColor(r.method), valLabel: this.formatVal(v, digits), label1: shortM, label2: sub };
      });
      return { yTicks, bars };
    },
    sendCmd(action, target) {
      this.send({ payload: { action, target, mode: this.runMode } });
    },
    methodName(id) {
      return { rssi: 'RSSI', saw: 'SAW', topsis: 'TOPSIS (Euclidean)' }[id] || id;
    },
    methodColor(id) {
      return { rssi: '#68c9a6', saw: '#e6b878', topsis: '#679de4' }[id] || '#679de4';
    },
    formatGroupLabel(row) {
      if (this.activeScenario === 'S1' || this.activeScenario === 'S2') {
        const sp = this.activeScenario === 'S2' ? `${row.speed}m/s · ` : '';
        return `${sp}H=${row.hysteresis}dB · TTT=${row.tttMs}ms`;
      }
      const filterLabel = this.activeScenario === 'K2' ? (row.filterOn ? ' · Lọc Bật' : ' · Lọc Tắt') : '';
      const speedLabel = this.activeScenario === 'K3' ? ` · ${row.speed}m/s` : '';
      return `${this.methodName(row.method)}${speedLabel}${filterLabel}`;
    },
    barWidth(val, rows, key = this.metric) {
      const max = Math.max(0.001, ...rows.map(r => Number(r[key]) || 0));
      return Math.min(100, Math.round(((Number(val) || 0) / max) * 100));
    },
    formatVal(val, digits = 2) {
      return Number.isFinite(Number(val)) ? Number(val).toFixed(digits) : 'N/A';
    }
  }
};
</script>
