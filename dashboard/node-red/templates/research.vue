<template>
  <section class="noc noc-research">
    <header class="noc-heading">
      <div>
        <h1>Algorithm Comparison · PX4 SITL</h1>
        <p>Điều khiển UAV theo từng kịch bản, lặp 5 lượt/thuật toán và cập nhật bảng + biểu đồ trực tiếp</p>
      </div>
      <div class="noc-heading-status">
        <span class="noc-badge" :class="status.running ? 'Stale' : status.phase === 'error' ? 'Offline' : 'Online'">
          {{ status.running ? `Đang đo ${status.scenario} · ${status.algo} (${status.current_run}/${status.total_runs})` : 'Sẵn sàng' }}
        </span>
      </div>
    </header>

    <!-- 1. Tabs chọn kịch bản đo -->
    <div class="noc-study-toolbar">
      <div class="noc-segments" role="group" aria-label="Kịch bản đo">
        <button
          v-for="sc in scenarioList"
          :key="sc.id"
          type="button"
          :aria-pressed="scenarioId === sc.id"
          @click="selectScenario(sc.id)"
        >
          {{ sc.id }} · {{ sc.short }}
        </button>
      </div>
    </div>

    <!-- 2. Mô tả ngắn gọn kịch bản đang chọn -->
    <div class="noc-panel">
      <div class="noc-toolbar">
        <h2>{{ activeScenario.id }} · {{ activeScenario.title }}</h2>
        <span class="noc-quiet">{{ activeScenario.goal }}</span>
      </div>
      <p>{{ activeScenario.desc }}</p>
    </div>

    <!-- 3. Bộ điều khiển đổi thuật toán & chạy đo 5 lần -->
    <div class="noc-panel">
      <div class="noc-toolbar">
        <h2>Điều khiển đo · {{ activeScenario.id }}</h2>
        <span class="noc-quiet">Node-RED làm client điều khiển qua Central TCP 5760</span>
      </div>

      <div class="noc-runner-row">
        <div class="noc-segments" role="group" aria-label="Chọn thuật toán handover">
          <button
            v-for="m in methods"
            :key="m.id"
            type="button"
            :aria-pressed="algoId === m.id"
            :disabled="status.running"
            @click="algoId = m.id"
          >
            {{ m.id }} · {{ m.name }} {{ scenarioResults[m.id] ? '✓' : '' }}
          </button>
        </div>
      </div>

      <div class="noc-runner-row">
        <label>
          File .plan:
          <select v-model="planPath" class="noc-input" :disabled="status.running">
            <option v-for="p in availablePlans" :key="p" :value="p">{{ p }}</option>
          </select>
        </label>
        <label>
          Hoặc đường dẫn tùy chỉnh:
          <input v-model="planPath" type="text" class="noc-input" style="min-width:220px" :disabled="status.running" />
        </label>
        <label>
          Số lượt lặp:
          <input v-model.number="repeats" type="number" min="1" max="50" class="noc-input" style="width:70px" :disabled="status.running" />
        </label>
        <button type="button" class="noc-btn noc-btn-primary" :disabled="status.running" @click="runTest()">
          {{ scenarioResults[algoId] ? `Đo thêm ${algoId} (+${repeats} lần)` : `Chạy đo ${algoId} (${repeats} lần)` }}
        </button>
        <button type="button" class="noc-btn" :disabled="status.running" @click="runTest('ALL')">
          Đo cả kịch bản {{ activeScenario.id }} (A1→A4)
        </button>
        <button v-if="status.running" type="button" class="noc-btn noc-btn-danger" @click="stopTest">
          Dừng
        </button>
      </div>

      <div class="noc-status-banner">
        <span><strong>Trạng thái:</strong> {{ status.message || 'Chưa chạy phiên đo nào.' }}</span>
        <span v-if="feedback" class="Stale">{{ feedback }}</span>
      </div>
    </div>

    <!-- 4. Bảng thông tin tổng hợp (để trống khi chưa đo) -->
    <div class="noc-panel">
      <div class="noc-toolbar">
        <h2>Bảng tổng hợp kết quả · {{ activeScenario.id }}</h2>
        <span class="noc-quiet">Thuật toán chưa đo để trống (—); mỗi lần đo thêm sẽ được lưu nối tiếp vào kết quả</span>
      </div>
      <div class="noc-scroll">
        <table class="noc-results-table">
          <thead>
            <tr>
              <th scope="col">Thuật toán</th>
              <th scope="col">Số lượt</th>
              <th scope="col">HO / chuyến</th>
              <th scope="col">Ping-pong (%)</th>
              <th scope="col">HO fail (%)</th>
              <th scope="col">Loss toàn chuyến (%)</th>
              <th scope="col">Khoảng trống p95 (ms)</th>
              <th scope="col">RTT p95 (ms)</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="m in methods" :key="m.id" :class="{ 'noc-emphasis': m.id === algoId }">
              <th scope="row">{{ m.id }} · {{ m.name }}</th>
              <td>{{ cell(scenarioResults[m.id]?.runs, 0) }}</td>
              <td>{{ cell(scenarioResults[m.id]?.ho_per_flight, 2) }}</td>
              <td>{{ cell(scenarioResults[m.id]?.ping_pong_pct, 2) }}</td>
              <td>{{ cell(scenarioResults[m.id]?.ho_fail_pct, 2) }}</td>
              <td>{{ cell(scenarioResults[m.id]?.loss_pct, 2) }}</td>
              <td>{{ cell(scenarioResults[m.id]?.gap_p95_ms, 1) }}</td>
              <td>{{ cell(scenarioResults[m.id]?.rtt_p95_ms, 1) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <!-- 5. Bản đồ mạng: 3 vùng gateway, quỹ đạo bay và điểm handover thời gian thực -->
    <div class="noc-panel">
      <div class="noc-toolbar">
        <h2>Bản đồ mạng · {{ activeScenario.id }}</h2>
        <span class="noc-quiet">
          {{ liveUav && liveUav.scenario === scenarioId ? `Đang bay ${liveUav.algo} · Lượt ${liveUav.run} — đánh dấu handover thời gian thực` : '3 vùng phủ Gateway (R = 40 m), quỹ đạo và tất cả điểm handover theo lượt' }}
        </span>
      </div>
      <div class="noc-map" style="border-radius:8px;overflow:hidden">
        <svg class="noc-map-canvas" viewBox="0 0 640 420" width="100%" style="max-height:430px;display:block" role="img" :aria-label="`Bản đồ mạng kịch bản ${activeScenario.id}`">
          <defs>
            <pattern id="noc-research-grid" width="32" height="32" patternUnits="userSpaceOnUse">
              <path d="M 32 0 L 0 0 0 32" fill="none" stroke="#1b2a3e" stroke-width="0.8" />
            </pattern>
            <marker id="noc-traj-arrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
              <path d="M 0 1 L 10 5 L 0 9 z" fill="#93c5fd" />
            </marker>
          </defs>
          <rect width="640" height="420" fill="url(#noc-research-grid)" />

          <!-- 3 vùng phủ Gateway -->
          <g v-for="(g, gi) in zones" :key="g.id" :transform="mapAt(g.antenna_position_m.x, g.antenna_position_m.y)">
            <circle
              :r="(g.coverage_radius_m || 40) * mapTransform.scale"
              :fill="gwColor(g, gi)"
              fill-opacity="0.08"
              :stroke="gwColor(g, gi)"
              stroke-opacity="0.65"
              stroke-width="1.5"
              stroke-dasharray="5 4"
            />
            <circle r="4.5" :fill="gwColor(g, gi)" />
            <text x="9" y="-8" :fill="gwColor(g, gi)" font-size="13" font-weight="700">GW {{ g.id }}</text>
          </g>

          <!-- Quỹ đạo bay dự kiến (.plan) có mũi tên chỉ hướng -->
          <g v-for="seg in trajectorySegments" :key="seg.key">
            <line
              :x1="seg.x1" :y1="seg.y1" :x2="seg.x2" :y2="seg.y2"
              stroke="#93c5fd"
              stroke-width="2.4"
              stroke-dasharray="7 4"
              stroke-opacity="0.9"
              marker-end="url(#noc-traj-arrow)"
            />
          </g>
          <g v-for="(pt, wi) in trajectory" :key="'wp-' + wi" :transform="mapAt(pt.x, pt.y)">
            <circle r="3.5" fill="#dbeafe" stroke="#1e3a5f" stroke-width="1" />
            <text :x="wi === 0 ? -14 : 6" :y="wi % 2 === 0 ? -8 : 14" fill="#dbeafe" font-size="10.5" font-weight="600">
              {{ wi === 0 ? 'Start' : wi === trajectory.length - 1 ? 'End' : `WP${wi + 1}` }}
            </text>
          </g>

          <!-- Đường bay thực tế của UAV (cập nhật thời gian thực) -->
          <polyline
            v-if="actualFlightPathAttr"
            :points="actualFlightPathAttr"
            fill="none"
            stroke="#22d3ee"
            stroke-width="2.6"
            stroke-linecap="round"
            stroke-linejoin="round"
            stroke-opacity="0.95"
          />

          <!-- Điểm handover của từng thuật toán (đánh theo thời gian thực qua tất cả các lượt) -->
          <g v-for="pt in allHandoverMarkers" :key="pt.key" :transform="mapAt(pt.x, pt.y)">
            <circle r="5.5" :fill="pt.color" fill-opacity="0.92" stroke="#0b1320" stroke-width="1.5">
              <title>{{ pt.algo }} · Lượt {{ pt.run }} → GW {{ pt.gateway }} ({{ pt.x }} m, {{ pt.y }} m)</title>
            </circle>
            <text x="7" y="4" :fill="pt.color" font-size="10" font-weight="600">{{ pt.algo }}#{{ pt.run }}</text>
          </g>

          <!-- Vị trí UAV thời gian thực khi đang bay -->
          <g v-if="liveUav && liveUav.scenario === scenarioId && Number.isFinite(liveUav.x) && Number.isFinite(liveUav.y)" :transform="mapAt(liveUav.x, liveUav.y)">
            <circle r="10" fill="#72b2ff" fill-opacity="0.28" />
            <circle r="5" fill="#e4f3ff" stroke="#72b2ff" stroke-width="1.5" />
            <text x="10" y="15" fill="#f0f6ff" font-size="12" font-weight="700">UAV ({{ liveUav.algo }} #{{ liveUav.run }})</text>
          </g>

          <text x="615" y="24" text-anchor="middle" fill="#8ea4bf" font-size="12">N ↑</text>
        </svg>
      </div>
      <div class="noc-map-footer" style="margin-top:8px">
        <div style="display:flex;gap:14px;flex-wrap:wrap;align-items:center">
          <span style="display:inline-flex;align-items:center;gap:6px;font-size:13px;color:#93c5fd">
            <span style="width:18px;border-top:2px dashed #93c5fd;display:inline-block"></span>
            <span>Quỹ đạo .plan</span>
          </span>
          <span style="display:inline-flex;align-items:center;gap:6px;font-size:13px;color:#22d3ee">
            <span style="width:18px;border-top:2.5px solid #22d3ee;display:inline-block"></span>
            <span>Đường bay thực tế</span>
          </span>
          <span v-for="m in methods" :key="'leg-' + m.id" style="display:inline-flex;align-items:center;gap:6px;font-size:13px">
            <span :style="{ width:'10px', height:'10px', borderRadius:'50%', background:m.color, display:'inline-block' }"></span>
            <span>{{ m.id }} ({{ (scenarioResults[m.id]?.handover_points || []).filter(p => Number.isFinite(p.x) && Number.isFinite(p.y)).length }} điểm)</span>
          </span>
        </div>
        <span class="noc-quiet">File: {{ activeScenario.defaultPlan }}</span>
      </div>
    </div>

    <!-- 6. Ba biểu đồ cột so sánh từ kết quả đo của kịch bản đang chọn -->
    <div class="noc-chart-grid">
      <div class="noc-panel noc-bars">
        <div class="noc-toolbar"><h2>Biểu đồ 1 · HO/chuyến &amp; Ping-pong</h2></div>
        <p class="noc-quiet" style="margin-bottom:6px">Handover / chuyến</p>
        <div v-for="m in methods" :key="m.id + '-ho'" class="noc-bar-row">
          <span>{{ m.id }}</span>
          <div class="noc-bar-track"><div class="noc-bar" :style="{ width: barWidth(scenarioResults[m.id]?.ho_per_flight, 'ho_per_flight') + '%', background: m.color }"></div></div>
          <b>{{ cell(scenarioResults[m.id]?.ho_per_flight, 2) }}</b>
        </div>
        <p class="noc-quiet" style="margin:12px 0 6px">Ping-pong (%)</p>
        <div v-for="m in methods" :key="m.id + '-pp'" class="noc-bar-row">
          <span>{{ m.id }}</span>
          <div class="noc-bar-track"><div class="noc-bar" :style="{ width: barWidth(scenarioResults[m.id]?.ping_pong_pct, 'ping_pong_pct') + '%', background: m.color }"></div></div>
          <b>{{ cell(scenarioResults[m.id]?.ping_pong_pct, 1) }}</b>
        </div>
      </div>

      <div class="noc-panel noc-bars">
        <div class="noc-toolbar"><h2>Biểu đồ 2 · Loss &amp; Khoảng trống p95</h2></div>
        <p class="noc-quiet" style="margin-bottom:6px">Loss toàn chuyến (%)</p>
        <div v-for="m in methods" :key="m.id + '-loss'" class="noc-bar-row">
          <span>{{ m.id }}</span>
          <div class="noc-bar-track"><div class="noc-bar" :style="{ width: barWidth(scenarioResults[m.id]?.loss_pct, 'loss_pct') + '%', background: m.color }"></div></div>
          <b>{{ cell(scenarioResults[m.id]?.loss_pct, 2) }}</b>
        </div>
        <p class="noc-quiet" style="margin:12px 0 6px">Khoảng trống p95 (ms)</p>
        <div v-for="m in methods" :key="m.id + '-gap'" class="noc-bar-row">
          <span>{{ m.id }}</span>
          <div class="noc-bar-track"><div class="noc-bar" :style="{ width: barWidth(scenarioResults[m.id]?.gap_p95_ms, 'gap_p95_ms') + '%', background: m.color }"></div></div>
          <b>{{ cell(scenarioResults[m.id]?.gap_p95_ms, 1) }}</b>
        </div>
      </div>

      <div class="noc-panel noc-bars">
        <div class="noc-toolbar"><h2>Biểu đồ 3 · RTT p95 &amp; HO fail</h2></div>
        <p class="noc-quiet" style="margin-bottom:6px">RTT đầu cuối p95 (ms)</p>
        <div v-for="m in methods" :key="m.id + '-rtt'" class="noc-bar-row">
          <span>{{ m.id }}</span>
          <div class="noc-bar-track"><div class="noc-bar" :style="{ width: barWidth(scenarioResults[m.id]?.rtt_p95_ms, 'rtt_p95_ms') + '%', background: m.color }"></div></div>
          <b>{{ cell(scenarioResults[m.id]?.rtt_p95_ms, 1) }}</b>
        </div>
        <p class="noc-quiet" style="margin:12px 0 6px">Handover thất bại (%)</p>
        <div v-for="m in methods" :key="m.id + '-fail'" class="noc-bar-row">
          <span>{{ m.id }}</span>
          <div class="noc-bar-track"><div class="noc-bar" :style="{ width: barWidth(scenarioResults[m.id]?.ho_fail_pct, 'ho_fail_pct') + '%', background: m.color }"></div></div>
          <b>{{ cell(scenarioResults[m.id]?.ho_fail_pct, 1) }}</b>
        </div>
      </div>
    </div>
  </section>
</template>

<script>
export default {
  data() {
    return {
      scenarioId: 'K1',
      algoId: 'A1',
      planPath: 'config/plans/K1_K3.plan',
      repeats: 5,
      feedback: '',
      scenarioList: [
        {
          id: 'K1',
          short: 'Chuyển vùng bình thường',
          title: 'Chuyển vùng bình thường (A → B)',
          goal: 'Kiểm tra chuyển tuyến cơ bản',
          defaultPlan: 'config/plans/K1_K3.plan',
          desc: 'UAV bay thẳng từ vùng phủ A (0,0) sang B (60,0) ở độ cao 25 m. RSSI của A giảm, B tăng; RTT và loss nền tương đương.',
          formula: 'A1 chuyển khi RSSI(B) − RSSI(A) ≥ H_RSSI trong T ms; đánh giá HO/chuyến ≈ 1, Gap p95, Loss.'
        },
        {
          id: 'K2',
          short: 'Dao động biên',
          title: 'Dao động ở biên A–B',
          goal: 'Đánh giá chống ping-pong',
          defaultPlan: 'config/plans/K2.plan',
          desc: 'UAV bay qua lại quanh vùng giao A–B (x ≈ 25..35 m) với nhiễu RSSI ngắn hạn.',
          formula: 'HPR (%) = (Số lần quay lại GW cũ trong ≤ 5000 ms) / (Tổng HO thành công) × 100.'
        },
        {
          id: 'K3',
          short: 'B mạnh sóng nhưng xấu',
          title: 'B mạnh sóng nhưng RTT/loss xấu',
          goal: 'Đánh giá vai trò RTT & loss',
          defaultPlan: 'config/plans/K1_K3.plan',
          desc: 'UAV bay A → B, bật UDP relay tiêm trễ RTT (+240..300 ms) và rớt gói (35–45%) trên đường B theo lịch k3_schedule.json.',
          formula: 'Thời gian phản ứng = t_đổi_tuyến − t_bắt_đầu_suy_giảm; đối chiếu RTT p95 và Loss toàn chuyến.'
        },
        {
          id: 'K4a',
          short: 'B tốt ngắn hạn',
          title: 'B tốt ngắn hạn và có thể bỏ qua',
          goal: 'So sánh A4 (MDP) vs A1–A3',
          defaultPlan: 'config/plans/K4a.plan',
          desc: 'UAV bay A → sượt B → C. B chỉ trội hơn trong thời gian ngắn trong khi A vẫn khả dụng đến khi vào C.',
          formula: 'Kỳ vọng MDP chọn chuỗi A → C (1 HO) thay vì A → B → C (2 HO) để giảm chi phí chuyển λ.'
        },
        {
          id: 'K4b',
          short: 'B tuyến cần thiết',
          title: 'B là tuyến cần thiết ở đoạn giữa',
          goal: 'Kiểm tra chuyển kịp vào B',
          defaultPlan: 'config/plans/K4b.plan',
          desc: 'UAV bay A → sâu vào B → C; ở đoạn giữa A ra ngoài bán kính 40 m trước khi C khả dụng.',
          formula: 'Kiểm tra chuyển kịp sang B trước khi A mất phủ; ưu tiên Loss toàn chuyến và Gap p95.'
        }
      ],
      methods: [
        { id: 'A1', name: 'RSSI + H + TTT', color: '#68c9a6' },
        { id: 'A2', name: 'SAW + H + TTT', color: '#e6b878' },
        { id: 'A3', name: 'Reward tức thời', color: '#bf9aeb' },
        { id: 'A4', name: 'MDP v3', color: '#679de4' }
      ]
    };
  },
  computed: {
    state() {
      return this.msg?.payload || {};
    },
    status() {
      return this.state.status || { running: false, current_run: 0, total_runs: 0, phase: 'idle', message: 'Chưa chạy phiên đo nào.' };
    },
    availablePlans() {
      const list = this.state.plans;
      return Array.isArray(list) && list.length ? list : [
        'config/plans/K1_K3.plan',
        'config/plans/K2.plan',
        'config/plans/K4a.plan',
        'config/plans/K4b.plan'
      ];
    },
    activeScenario() {
      return this.scenarioList.find(s => s.id === this.scenarioId) || this.scenarioList[0];
    },
    scenarioResults() {
      return this.state.scenarios?.[this.scenarioId] || {};
    },
    liveUav() {
      return this.state.live_uav || null;
    },
    zones() {
      const list = this.state.zones;
      if (Array.isArray(list) && list.length) return list;
      return [
        { id: 'A', antenna_position_m: { x: 0, y: 0 }, coverage_radius_m: 40, display: { color: '#1687ff' } },
        { id: 'B', antenna_position_m: { x: 60, y: 0 }, coverage_radius_m: 40, display: { color: '#ff8800' } },
        { id: 'C', antenna_position_m: { x: 30, y: -51.96 }, coverage_radius_m: 40, display: { color: '#a645ed' } }
      ];
    },
    trajectory() {
      return this.state.trajectories?.[this.scenarioId] || [];
    },
    mapTransform() {
      const xs = [];
      const ys = [];
      for (const g of this.zones) {
        const p = g.antenna_position_m || { x: 0, y: 0 };
        const r = g.coverage_radius_m || 40;
        xs.push(p.x - r, p.x + r);
        ys.push(p.y - r, p.y + r);
      }
      for (const pt of this.trajectory) {
        xs.push(pt.x);
        ys.push(pt.y);
      }
      if (!xs.length) return { scale: 1, minX: 0, maxY: 0, ox: 320, oy: 210 };
      const minX = Math.min(...xs);
      const maxX = Math.max(...xs);
      const minY = Math.min(...ys);
      const maxY = Math.max(...ys);
      const pad = 28;
      const w = Math.max(1, maxX - minX);
      const h = Math.max(1, maxY - minY);
      const scale = Math.min((640 - pad * 2) / w, (420 - pad * 2) / h);
      const ox = (640 - w * scale) / 2 - minX * scale;
      const oy = (420 - h * scale) / 2 + maxY * scale;
      return { scale, ox, oy };
    },
    trajectorySegments() {
      const segs = [];
      for (let i = 1; i < this.trajectory.length; i++) {
        const a = this.trajectory[i - 1];
        const b = this.trajectory[i];
        const x1 = this.mapTransform.ox + a.x * this.mapTransform.scale;
        const y1 = this.mapTransform.oy - a.y * this.mapTransform.scale;
        const x2 = this.mapTransform.ox + b.x * this.mapTransform.scale;
        const y2 = this.mapTransform.oy - b.y * this.mapTransform.scale;
        segs.push({ key: `seg-${i}`, x1: x1.toFixed(1), y1: y1.toFixed(1), x2: x2.toFixed(1), y2: y2.toFixed(1) });
      }
      return segs;
    },
    actualFlightPathAttr() {
      let pts = null;
      if (this.liveUav && this.liveUav.scenario === this.scenarioId && Array.isArray(this.liveUav.path)) {
        pts = this.liveUav.path;
      } else {
        const algoPath = this.scenarioResults[this.algoId]?.last_flight_path;
        if (Array.isArray(algoPath) && algoPath.length) {
          pts = algoPath;
        } else {
          for (const m of this.methods) {
            const p = this.scenarioResults[m.id]?.last_flight_path;
            if (Array.isArray(p) && p.length) { pts = p; break; }
          }
        }
      }
      if (!pts || pts.length < 2) return '';
      return pts
        .filter(p => Array.isArray(p) && Number.isFinite(p[0]) && Number.isFinite(p[1]))
        .map(p => {
          const x = this.mapTransform.ox + p[0] * this.mapTransform.scale;
          const y = this.mapTransform.oy - p[1] * this.mapTransform.scale;
          return `${x.toFixed(1)},${y.toFixed(1)}`;
        })
        .join(' ');
    },
    allHandoverMarkers() {
      const out = [];
      for (const m of this.methods) {
        const pts = this.scenarioResults[m.id]?.handover_points;
        if (!Array.isArray(pts)) continue;
        pts.forEach((pt, idx) => {
          if (!Number.isFinite(pt.x) || !Number.isFinite(pt.y)) return;
          out.push({
            key: `${m.id}-${pt.run}-${pt.handover_id}-${idx}`,
            algo: m.id,
            color: m.color,
            run: pt.run,
            gateway: pt.gateway || '?',
            x: pt.x,
            y: pt.y
          });
        });
      }
      return out;
    }
  },
  watch: {
    'state.commandResult'(res) {
      if (res && !res.ok && res.error) {
        this.feedback = res.error;
      } else if (res && res.ok) {
        this.feedback = '';
      }
    }
  },
  methods: {
    selectScenario(id) {
      this.scenarioId = id;
      const found = this.scenarioList.find(s => s.id === id);
      if (found) this.planPath = found.defaultPlan;
    },
    runTest(targetAlgo) {
      this.feedback = '';
      this.send({
        payload: {
          action: 'run',
          scenario: this.scenarioId,
          algo: targetAlgo || this.algoId,
          plan: this.planPath,
          repeats: this.repeats
        }
      });
    },
    stopTest() {
      this.send({ payload: { action: 'stop' } });
    },
    cell(value, digits = 2) {
      return Number.isFinite(value) ? Number(value).toFixed(digits) : '—';
    },
    barWidth(value, key) {
      if (!Number.isFinite(value)) return 0;
      const vals = this.methods
        .map(m => this.scenarioResults[m.id]?.[key])
        .filter(Number.isFinite);
      const max = vals.length ? Math.max(...vals) : 0;
      if (max <= 0) return 0;
      return Math.max(4, Math.min(100, (value / max) * 100));
    },
    mapAt(x, y) {
      const px = this.mapTransform.ox + Number(x) * this.mapTransform.scale;
      const py = this.mapTransform.oy - Number(y) * this.mapTransform.scale;
      return `translate(${px.toFixed(1)}, ${py.toFixed(1)})`;
    },
    gwColor(g, idx) {
      return g?.display?.color || ['#1687ff', '#ff8800', '#a645ed'][idx % 3];
    }
  }
};
</script>
