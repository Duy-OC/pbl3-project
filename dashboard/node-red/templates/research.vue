<template>
  <section class="noc noc-research">
    <header class="noc-heading">
      <div>
        <h1>PBL3 · Hệ thống Khảo sát &amp; Đánh giá ARTS-SAW (Chuẩn Khoa học)</h1>
        <p>
          Phân biệt rõ: <b>Bước 0</b> (Bay PX4 SITL thực tế lấy CSV quỹ đạo) vs <b>Phần 1–5</b> (Replay Monte Carlo với bộ sinh nhiễu kênh tách rời ACK · Phương pháp v{{ state.methodologyVersion || '2.0.0' }} · Commit {{ state.gitCommit || '—' }}).
        </p>
      </div>
      <div class="noc-actions">
        <button type="button" class="noc-btn" @click="showParams = !showParams">
          {{ showParams ? 'Ẩn tham số thực tế' : 'Xem tham số thực tế' }}
        </button>
        <div class="noc-badge">Lưu tại <b>docs/ketqua/handover/{{ state.studyFileName || 'study_results_v2.json' }}</b></div>
      </div>
    </header>

    <!-- CẢNH BÁO TƯƠNG THÍCH PHIÊN BẢN -->
    <div v-if="state.compatibilityWarning" class="noc-panel" style="border-color:#f59e0b;background:rgba(245,158,11,0.12)">
      <strong style="color:#fbbf24">⚠ Cảnh báo phiên bản / dữ liệu khảo sát:</strong>
      <span style="color:#fde68a;margin-left:6px">{{ state.compatibilityWarning }}</span>
    </div>

    <!-- PANEL XEM THAM SỐ THỰC TẾ -->
    <div v-if="showParams" class="noc-panel">
      <div class="noc-toolbar">
        <h2>Tham số thực tế của hệ thống (từ config/proxy.json &amp; config/zones.json)</h2>
        <button type="button" class="noc-btn" @click="showParams = false">Đóng</button>
      </div>
      <div class="noc-study-grid">
        <div>
          <h3>Kênh truyền &amp; Bộ lọc L3 (proxy.json)</h3>
          <table class="noc-results-table">
            <tbody>
              <tr><th>Ref RSSI / d0</th><td>{{ state.proxyRssiConfig?.reference_rssi_dbm ?? -40 }} dBm @ {{ state.proxyRssiConfig?.reference_distance_m ?? 1 }} m</td></tr>
              <tr><th>Path-loss exponent (n)</th><td>{{ state.proxyRssiConfig?.path_loss_exponent ?? 2.0 }}</td></tr>
              <tr><th>Shadowing std / corr dist</th><td>{{ state.proxyRssiConfig?.shadowing_stddev_db ?? 3.0 }} dB / {{ state.proxyRssiConfig?.shadowing_correlation_distance_m ?? 5.0 }} m</td></tr>
              <tr><th>Measurement noise / Rounding</th><td>{{ state.proxyRssiConfig?.measurement_noise_stddev_db ?? 1.5 }} dB / {{ state.proxyRssiConfig?.rounding_step_db ?? 1.0 }} dB</td></tr>
              <tr><th>L3 Filter alpha</th><td>{{ state.proxyRssiConfig?.l3_filter_a ?? 0.5 }}</td></tr>
              <tr><th>Dynamic NLoS loss</th><td>{{ state.proxyRssiConfig?.dynamic_nlos?.nlos_loss_db ?? 15.0 }} dB (3D Ray-AABB từ map_PBL3.sdf)</td></tr>
            </tbody>
          </table>
        </div>
        <div>
          <h3>Phân bổ Seed &amp; Chuẩn hóa vật lý</h3>
          <table class="noc-results-table">
            <tbody>
              <tr><th>Tập seed hiệu chỉnh (Phần 1–4)</th><td>Seed 1 .. {{ calibSeeds }} ({{ calibSeeds }} lượt/cấu hình)</td></tr>
              <tr><th>Tập seed đánh giá (Phần 5)</th><td>Seed 201 .. {{ 200 + evalSeeds }} ({{ evalSeeds }} lượt/cấu hình)</td></tr>
              <tr><th>Chuẩn hóa RSSI / RT / Load</th><td>RSSI: [-90,-40] dBm · RT: [0,10] s (C++ Central) · Load: [0,1]</td></tr>
              <tr><th>Tách RNG</th><td>channelRng (shadow+noise) tách biệt hoàn toàn khỏi ackRng</td></tr>
              <tr><th>Chỉ số tầng gói (Throughput/Jitter/Loss)</th><td>N/A (Engine mô phỏng tầng handover/liên kết, không mô phỏng gói)</td></tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>

    <!-- BƯỚC 0: BAY THẬT LẤY CSV -->
    <div class="noc-panel">
      <div class="noc-toolbar">
        <h2>Bước 0 · Lượt bay PX4 SITL thực tế lấy CSV quỹ đạo &amp; Cấu hình Seed Monte Carlo</h2>
        <div class="noc-actions">
          <label style="font-size:12px;color:#cfe0f5">
            Seed hiệu chỉnh:
            <input v-model.number="calibSeeds" type="number" min="3" max="500" style="width:56px;background:#0e1928;color:#fff;border:1px solid #293b51;border-radius:4px;padding:2px 5px">
          </label>
          <label style="font-size:12px;color:#cfe0f5">
            Seed đánh giá:
            <input v-model.number="evalSeeds" type="number" min="3" max="500" style="width:56px;background:#0e1928;color:#fff;border:1px solid #293b51;border-radius:4px;padding:2px 5px">
          </label>
          <button type="button" class="noc-btn noc-btn-danger" :disabled="!isRunning" @click="sendCmd('stop')">■ Dừng</button>
          <button type="button" class="noc-btn" :disabled="isRunning" @click="sendCmd('clear_study')">Xóa KQ v2</button>
        </div>
      </div>

      <div class="noc-study-toolbar" style="margin-bottom:8px">
        <div class="noc-actions">
          <button v-for="rec in recordingList" :key="rec.key" type="button"
                  class="noc-btn" :class="{'noc-btn-primary': !rec.exists}"
                  :disabled="isRunning" @click="sendCmd('record_csv', { key: rec.key })">
            ▶ Bay PX4 SITL: {{ rec.scenario }} · {{ rec.speed }} m/s
          </button>
        </div>
      </div>

      <div class="noc-scroll" style="margin-bottom:10px">
        <table class="noc-results-table">
          <thead>
            <tr>
              <th>Kịch bản (Lượt bay thực tế)</th><th>Tốc độ</th><th>Trạng thái</th><th>Số mẫu</th><th>SHA-256 (8 ký tự)</th><th>File CSV</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="rec in recordingList" :key="'row_'+rec.key">
              <th scope="row">{{ rec.title }}</th>
              <td>{{ rec.speed }} m/s</td>
              <td><strong :class="rec.exists ? 'Online' : 'Offline'">{{ rec.exists ? 'Đã có' : 'Chưa bay' }}</strong></td>
              <td>{{ rec.rows || 0 }}</td>
              <td style="font-family:monospace;font-size:11.5px">{{ rec.sha256 ? rec.sha256.slice(0, 8) : '—' }}</td>
              <td>
                <a v-if="rec.exists" :href="rec.url" target="_blank" style="color:#79c0ff;text-decoration:underline">{{ rec.relPath }}</a>
                <span v-else class="noc-quiet">—</span>
              </td>
            </tr>
          </tbody>
        </table>
      </div>

      <div class="noc-progress-wrap">
        <div class="noc-progress-head">
          <span>
            Trạng thái: <strong :class="statusClass">{{ statusText }}</strong>
            <span v-if="state.currentRun" class="noc-quiet"> · {{ state.currentRun }}</span>
          </span>
          <b>{{ progressPct }}% ({{ state.completed || 0 }}/{{ state.total || 0 }})</b>
        </div>
        <div class="noc-progress-track">
          <div class="noc-progress-fill" :style="{width: progressPct + '%'}"></div>
        </div>
      </div>
    </div>

    <!-- BẢN ĐỒ 2D LỘ TRÌNH & 12 TÒA NHÀ 3D -->
    <div class="noc-panel">
      <div class="noc-toolbar">
        <h2>Bản đồ lộ trình 2D · {{ previewRouteSpec.title }}</h2>
        <div class="noc-segments" role="group">
          <button type="button" :aria-pressed="mapPreview==='K1'" @click="mapPreview='K1'">K1 · A → B</button>
          <button type="button" :aria-pressed="mapPreview==='K2'" @click="mapPreview='K2'">K2 · Dao động x=30</button>
          <button type="button" :aria-pressed="mapPreview==='K3'" @click="mapPreview='K3'">K3 · A → C → B (3D NLoS)</button>
          <button type="button" :aria-pressed="mapPreview==='K4'" @click="mapPreview='K4'">K4 · K3 + Tải C</button>
          <button type="button" :aria-pressed="mapPreview==='K5'" @click="mapPreview='K5'">K5 · K3 + Mất B</button>
        </div>
      </div>
      <div class="noc-study-grid" style="grid-template-columns:minmax(0,1.45fr) minmax(0,1fr);align-items:start">
        <div>
          <svg viewBox="0 0 640 370" class="noc-svg-box">
            <defs>
              <pattern id="pbl3-scen-grid" width="25" height="25" patternUnits="userSpaceOnUse"><path d="M25 0H0V25" fill="none" stroke="#1b2a3d" stroke-width="1"/></pattern>
              <marker id="pbl3-arrow" viewBox="0 0 10 10" refX="7" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
                <path d="M 0 1 L 10 5 L 0 9 z" fill="#38bdf8" />
              </marker>
            </defs>
            <rect width="640" height="370" fill="url(#pbl3-scen-grid)"/>
            <g v-for="b in routeMap.buildings" :key="b.name">
              <rect :x="b.x" :y="b.y" :width="b.w" :height="b.h" fill="#442736" fill-opacity="0.72" stroke="#a65468" stroke-width="1.1" rx="2">
                <title>{{ b.name }} (cao {{ b.height }} m)</title>
              </rect>
              <text v-if="b.height >= 12" :x="b.x + b.w/2" :y="b.y + b.h/2 + 3.5" text-anchor="middle" fill="#f3b6c4" font-size="9.5" font-weight="600">{{ b.height }}m</text>
            </g>
            <g v-for="g in routeMap.zones" :key="g.id">
              <circle :cx="g.cx" :cy="g.cy" :r="g.r" :fill="g.overloaded ? '#ef4444' : g.color" :fill-opacity="g.overloaded ? 0.15 : 0.06" :stroke="g.overloaded ? '#f87171' : g.color" stroke-width="1.5" stroke-dasharray="5 4"/>
              <circle :cx="g.cx" :cy="g.cy" r="4.8" :fill="g.overloaded ? '#f87171' : g.color"/>
              <text :x="g.cx + 8" :y="g.cy - 7" :fill="g.overloaded ? '#fca5a5' : g.color" font-size="13" font-weight="700">{{ g.label }}</text>
            </g>
            <line v-for="(seg, si) in routeMap.segments" :key="'seg'+si" :x1="seg.x1" :y1="seg.y1" :x2="seg.x2" :y2="seg.y2" stroke="#38bdf8" stroke-width="2.5" marker-end="url(#pbl3-arrow)"/>
            <g v-for="wp in routeMap.waypoints" :key="'wp'+wp.idx">
              <circle :cx="wp.x" :cy="wp.y" r="8.2" :fill="wp.isStart ? '#22c55e' : wp.isEnd ? '#f59e0b' : '#1d4ed8'" stroke="#e5edf9" stroke-width="1.3"/>
              <text :x="wp.x" :y="wp.y + 3.5" text-anchor="middle" fill="#fff" font-size="9.5" font-weight="700">{{ wp.idx }}</text>
            </g>
          </svg>
        </div>
        <div style="font-size:12.5px;line-height:1.55;color:#cfe0f5">
          <div style="background:#0e1928;border:1px solid #293b51;border-radius:7px;padding:9px 11px;margin-bottom:9px">
            <small style="display:block;color:#83b5f7;margin-bottom:4px">WAYPOINT (WORLD ENU · M) · {{ previewRouteSpec.speeds }}</small>
            <div v-for="wp in routeMap.waypoints" :key="'wpl_'+wp.idx" style="font-family:monospace;font-size:12px;color:#dbe7f5">
              WP{{ wp.idx }}: ({{ wp.wx }}, {{ wp.wy }}, {{ wp.wz }} m)
            </div>
          </div>
          <p class="noc-quiet" style="margin:0">{{ previewRouteSpec.note }}</p>
        </div>
      </div>
    </div>

    <!-- CHỌN 5 PHẦN NGHIÊN CỨU -->
    <div class="noc-study-toolbar">
      <div class="noc-segments" role="group">
        <button type="button" :aria-pressed="activePart===1" @click="activePart=1">Phần 1 · RSSI vs SAW vs TOPSIS</button>
        <button type="button" :aria-pressed="activePart===2" @click="activePart=2">Phần 2 · Heatmap H×TTT (SAW 3c)</button>
        <button type="button" :aria-pressed="activePart===3" @click="activePart=3">Phần 3 · Adaptive TTT (SAW 3c)</button>
        <button type="button" :aria-pressed="activePart===4" @click="activePart=4">Phần 4 · RT, Skip &amp; Độ nhạy</button>
        <button type="button" :aria-pressed="activePart===5" @click="activePart=5">Phần 5 · Đánh giá ARTS-SAW</button>
      </div>
    </div>

    <!-- ==================== PHẦN 1 ==================== -->
    <div v-if="activePart===1">
      <div class="noc-panel">
        <div class="noc-toolbar">
          <h2>Phần 1 · So sánh RSSI, SAW (3c) và TOPSIS (3c) · Không H/TTT/Skip</h2>
          <div class="noc-actions">
            <select v-model="p1ScenarioFilter" style="font-size:12px">
              <option value="ALL">Tất cả kịch bản (K1–K4)</option>
              <option value="K1">Chỉ K1 (2, 5, 10 m/s)</option>
              <option value="K2">Chỉ K2 (2 m/s)</option>
              <option value="K3">Chỉ K3 (2, 5, 10 m/s)</option>
              <option value="K4">Chỉ K4 (Quét tải C 0–95%)</option>
            </select>
            <button type="button" class="noc-btn" :disabled="!part1HasData" @click="exportPartCsv(1)">Xuất CSV</button>
            <button type="button" class="noc-btn" :disabled="!part1HasData" @click="exportPartJson(1)">Xuất JSON</button>
            <button type="button" class="noc-btn noc-btn-primary" :disabled="isRunning" @click="sendCmd('run_part1', { method: 'ALL', opts: { seeds: calibSeeds } })">▶▶ Chạy Phần 1 ({{ calibSeeds }} seed)</button>
          </div>
        </div>
        <p class="noc-quiet" style="margin-bottom:8px"><b>Mục tiêu:</b> Đánh giá 3 thuật toán nền với cùng điều kiện kênh, cùng trọng số w = (1/3, 1/3, 1/3) cho SAW và TOPSIS, H = 0, TTT = 0, không Skip, và kiểm chứng thực nghiệm hiện tượng rank reversal.</p>
        <div class="noc-scroll">
          <table class="noc-results-table">
            <thead><tr><th>Thuật toán</th><th>RSSI</th><th>RT (0–10s)</th><th>Load</th><th>H / TTT / Skip</th><th>Seed</th></tr></thead>
            <tbody>
              <tr><td>RSSI</td><td>Có</td><td>Không</td><td>Không</td><td>0 / 0 ms / Không</td><td>1..{{ calibSeeds }}</td></tr>
              <tr><td>SAW (3c)</td><td>Có (w=1/3)</td><td>Có (w=1/3)</td><td>Có (w=1/3)</td><td>0 / 0 ms / Không</td><td>1..{{ calibSeeds }}</td></tr>
              <tr><td>TOPSIS (3c)</td><td>Có (w=1/3)</td><td>Có (w=1/3)</td><td>Có (w=1/3)</td><td>0 / 0 ms / Không</td><td>1..{{ calibSeeds }}</td></tr>
            </tbody>
          </table>
        </div>
      </div>

      <div class="noc-study-grid" v-if="part1HasData">
        <!-- 1.1 Số handover theo thuật toán và vận tốc (K1 & K3) -->
        <div class="noc-panel">
          <h3>1.1 — Số handover theo vận tốc <small class="noc-quiet">(K1 &amp; K3 · 2, 5, 10 m/s)</small></h3>
          <svg viewBox="0 0 560 250" class="noc-svg-box">
            <g transform="translate(72,14)">
              <rect x="0" y="-5" width="10" height="10" fill="#68c9a6" rx="2"/><text x="14" y="4" fill="#cfe0f5" font-size="10">RSSI</text>
              <rect x="58" y="-5" width="10" height="10" fill="#e6b878" rx="2"/><text x="72" y="4" fill="#cfe0f5" font-size="10">SAW</text>
              <rect x="116" y="-5" width="10" height="10" fill="#679de4" rx="2"/><text x="130" y="4" fill="#cfe0f5" font-size="10">TOPSIS</text>
            </g>
            <text x="16" y="114" transform="rotate(-90 16 114)" text-anchor="middle" fill="#9fb2cb" font-size="10.5" font-weight="600">Số Handover (lần)</text>
            <g v-for="t in p1HoChart.yTicks" :key="'p1hoy'+t.val">
              <line x1="68" :y1="t.y" x2="536" :y2="t.y" stroke="#1f3047" stroke-dasharray="3 3"/>
              <text x="62" :y="t.y+4" text-anchor="end" fill="#9fb2cb" font-size="10">{{ t.label }}</text>
            </g>
            <line x1="68" y1="32" x2="68" y2="196" stroke="#3b5370"/>
            <line x1="68" y1="196" x2="536" y2="196" stroke="#3b5370"/>
            <g v-for="b in p1HoChart.bars" :key="'p1hob'+b.id">
              <rect :x="b.x" :y="b.y" :width="b.w" :height="b.h" :fill="b.color" rx="2"/>
              <text :x="b.x+b.w/2" :y="b.y-4" text-anchor="middle" fill="#e5edf9" font-size="8.5">{{ b.val }}</text>
              <text v-if="b.groupLabel" :x="b.groupX" y="212" text-anchor="middle" fill="#cfe0f5" font-size="9.5">{{ b.groupLabel }}</text>
            </g>
            <text x="302" y="236" text-anchor="middle" fill="#9fb2cb" font-size="10.5" font-weight="600">Kịch bản &amp; Vận tốc (m/s)</text>
          </svg>
        </div>

        <!-- 1.2 Tỷ lệ RLF theo thuật toán và vận tốc (K1 & K3) -->
        <div class="noc-panel">
          <h3>1.2 — Tỷ lệ RLF (%) theo vận tốc <small class="noc-quiet">(K1 &amp; K3)</small></h3>
          <svg viewBox="0 0 560 250" class="noc-svg-box">
            <g transform="translate(72,14)">
              <line x1="0" y1="0" x2="16" y2="0" stroke="#68c9a6" stroke-width="2.4"/><text x="20" y="4" fill="#cfe0f5" font-size="10">RSSI (K1)</text>
              <line x1="88" y1="0" x2="104" y2="0" stroke="#e6b878" stroke-width="2.4"/><text x="108" y="4" fill="#cfe0f5" font-size="10">SAW (K1)</text>
              <line x1="176" y1="0" x2="192" y2="0" stroke="#679de4" stroke-width="2.4"/><text x="196" y="4" fill="#cfe0f5" font-size="10">TOPSIS (K1)</text>
              <line x1="278" y1="0" x2="294" y2="0" stroke="#c084fc" stroke-width="2" stroke-dasharray="4 3"/><text x="298" y="4" fill="#cfe0f5" font-size="10">K3 (nét đứt)</text>
            </g>
            <text x="16" y="114" transform="rotate(-90 16 114)" text-anchor="middle" fill="#9fb2cb" font-size="10.5" font-weight="600">RLF (%)</text>
            <g v-for="t in makeTicks(0, 100, 4, 196, 32, '%')" :key="'p1k1y'+t.val">
              <line x1="68" :y1="t.y" x2="536" :y2="t.y" stroke="#1f3047" stroke-dasharray="3 3"/>
              <text x="62" :y="t.y+4" text-anchor="end" fill="#9fb2cb" font-size="10">{{ t.label }}</text>
            </g>
            <line x1="68" y1="32" x2="68" y2="196" stroke="#3b5370"/>
            <line x1="68" y1="196" x2="536" y2="196" stroke="#3b5370"/>
            <g v-for="ln in p1RlfLines" :key="'p1ln'+ln.id">
              <polyline :points="ln.points" fill="none" :stroke="ln.color" stroke-width="2.2" :stroke-dasharray="ln.dash"/>
              <circle v-for="pt in ln.pts" :key="ln.id+pt.sp" :cx="pt.x" :cy="pt.y" r="3.6" :fill="ln.color"/>
            </g>
            <text x="120" y="212" text-anchor="middle" fill="#cfe0f5" font-size="10.5">2 m/s</text>
            <text x="302" y="212" text-anchor="middle" fill="#cfe0f5" font-size="10.5">5 m/s</text>
            <text x="484" y="212" text-anchor="middle" fill="#cfe0f5" font-size="10.5">10 m/s</text>
            <text x="302" y="236" text-anchor="middle" fill="#9fb2cb" font-size="10.5" font-weight="600">Vận tốc UAV (m/s)</text>
          </svg>
        </div>

        <!-- 1.3 Ping-pong tại K2 -->
        <div class="noc-panel">
          <h3>1.3 — Ping-pong tại K2 <small class="noc-quiet">(2 m/s · CI 95%)</small></h3>
          <svg viewBox="0 0 560 250" class="noc-svg-box">
            <g transform="translate(72,14)">
              <rect x="0" y="-5" width="10" height="10" fill="#68c9a6" rx="2"/><text x="14" y="4" fill="#cfe0f5" font-size="10">RSSI</text>
              <rect x="58" y="-5" width="10" height="10" fill="#e6b878" rx="2"/><text x="72" y="4" fill="#cfe0f5" font-size="10">SAW</text>
              <rect x="116" y="-5" width="10" height="10" fill="#679de4" rx="2"/><text x="130" y="4" fill="#cfe0f5" font-size="10">TOPSIS</text>
            </g>
            <text x="16" y="114" transform="rotate(-90 16 114)" text-anchor="middle" fill="#9fb2cb" font-size="10.5" font-weight="600">Ping-pong (lần/phút)</text>
            <g v-for="t in p1K2Chart.yTicks" :key="'p1k2y'+t.val">
              <line x1="68" :y1="t.y" x2="536" :y2="t.y" stroke="#1f3047" stroke-dasharray="3 3"/>
              <text x="62" :y="t.y+4" text-anchor="end" fill="#9fb2cb" font-size="10">{{ t.label }}</text>
            </g>
            <line x1="68" y1="32" x2="68" y2="196" stroke="#3b5370"/>
            <line x1="68" y1="196" x2="536" y2="196" stroke="#3b5370"/>
            <g v-for="b in p1K2Chart.bars" :key="'p1k2b'+b.id">
              <rect :x="b.x" :y="b.y" :width="b.w" :height="b.h" :fill="b.color" rx="3"/>
              <line :x1="b.x+b.w/2" :y1="b.errTop" :x2="b.x+b.w/2" :y2="b.errBot" stroke="#fff" stroke-width="1.4"/>
              <text :x="b.x+b.w/2" :y="b.errTop-5" text-anchor="middle" fill="#e5edf9" font-size="10">{{ b.val }}</text>
              <text :x="b.x+b.w/2" y="212" text-anchor="middle" fill="#cfe0f5" font-size="10.5">{{ b.label }}</text>
            </g>
            <text x="302" y="236" text-anchor="middle" fill="#9fb2cb" font-size="10.5" font-weight="600">Thuật toán</text>
          </svg>
        </div>

        <!-- 1.4 Tỷ lệ phục vụ gateway quá tải theo tải C (K4 sweep) -->
        <div class="noc-panel">
          <h3>1.4 — Phục vụ gateway quá tải theo tải C <small class="noc-quiet">(K4 · 5 m/s)</small></h3>
          <svg viewBox="0 0 560 250" class="noc-svg-box">
            <g transform="translate(72,14)">
              <line x1="0" y1="0" x2="16" y2="0" stroke="#68c9a6" stroke-width="2.4"/><text x="20" y="4" fill="#cfe0f5" font-size="10">RSSI</text>
              <line x1="68" y1="0" x2="84" y2="0" stroke="#e6b878" stroke-width="2.4"/><text x="88" y="4" fill="#cfe0f5" font-size="10">SAW</text>
              <line x1="134" y1="0" x2="150" y2="0" stroke="#679de4" stroke-width="2.4"/><text x="154" y="4" fill="#cfe0f5" font-size="10">TOPSIS</text>
            </g>
            <text x="16" y="114" transform="rotate(-90 16 114)" text-anchor="middle" fill="#9fb2cb" font-size="10.5" font-weight="600">Thời gian quá tải (%)</text>
            <g v-for="t in makeTicks(0, 100, 4, 196, 32, '%')" :key="'p1k4swy'+t.val">
              <line x1="68" :y1="t.y" x2="536" :y2="t.y" stroke="#1f3047" stroke-dasharray="3 3"/>
              <text x="62" :y="t.y+4" text-anchor="end" fill="#9fb2cb" font-size="10">{{ t.label }}</text>
            </g>
            <g v-for="xt in p1LoadTicks" :key="'p1k4swx'+xt.label">
              <line :x1="xt.x" y1="32" :x2="xt.x" y2="196" stroke="#172436"/>
              <text :x="xt.x" y="212" text-anchor="middle" fill="#9fb2cb" font-size="10">{{ xt.label }}</text>
            </g>
            <line x1="68" y1="32" x2="68" y2="196" stroke="#3b5370"/>
            <line x1="68" y1="196" x2="536" y2="196" stroke="#3b5370"/>
            <polyline v-for="ln in p1K4SweepLines" :key="'p1sw_'+ln.id" :points="ln.points" fill="none" :stroke="ln.color" stroke-width="2.3"/>
            <text x="302" y="236" text-anchor="middle" fill="#9fb2cb" font-size="10.5" font-weight="600">Tải Gateway C (%)</text>
          </svg>
        </div>

        <!-- 1.5 Điểm SAW/TOPSIS và RSSI theo thời gian tại K3 -->
        <div class="noc-panel">
          <h3>1.5 — Điểm SAW/TOPSIS &amp; RSSI theo thời gian <small class="noc-quiet">(K3 · 5 m/s)</small></h3>
          <svg viewBox="0 0 560 250" class="noc-svg-box">
            <g transform="translate(72,14)">
              <line x1="0" y1="0" x2="14" y2="0" stroke="#e6b878" stroke-width="2.2"/><text x="18" y="4" fill="#cfe0f5" font-size="9.5">SAW(C)</text>
              <line x1="72" y1="0" x2="86" y2="0" stroke="#679de4" stroke-width="2.2"/><text x="90" y="4" fill="#cfe0f5" font-size="9.5">TOPSIS(C)</text>
              <line x1="158" y1="0" x2="172" y2="0" stroke="#68c9a6" stroke-width="2" stroke-dasharray="4 3"/><text x="176" y="4" fill="#cfe0f5" font-size="9.5">RSSI(C) dBm (phải)</text>
            </g>
            <text x="16" y="114" transform="rotate(-90 16 114)" text-anchor="middle" fill="#e6b878" font-size="10" font-weight="600">Điểm [0..1]</text>
            <g v-for="t in makeTicks(0, 1, 4, 196, 32, '')" :key="'p1scyl'+t.val">
              <line x1="68" :y1="t.y" x2="504" :y2="t.y" stroke="#1f3047" stroke-dasharray="3 3"/>
              <text x="62" :y="t.y+4" text-anchor="end" fill="#e6b878" font-size="10">{{ t.label }}</text>
            </g>
            <text x="546" y="114" transform="rotate(-90 546 114)" text-anchor="middle" fill="#68c9a6" font-size="10" font-weight="600">RSSI (dBm)</text>
            <g v-for="t in makeTicks(-95, -45, 5, 196, 32, '')" :key="'p1scyr'+t.val">
              <text x="510" :y="t.y+4" text-anchor="start" fill="#68c9a6" font-size="10">{{ t.label }}</text>
            </g>
            <g v-for="xt in p1K3TimeTicks" :key="'p1scx'+xt.label">
              <line :x1="xt.x" y1="32" :x2="xt.x" y2="196" stroke="#172436"/>
              <text :x="xt.x" y="212" text-anchor="middle" fill="#9fb2cb" font-size="10">{{ xt.label }}</text>
            </g>
            <line x1="68" y1="32" x2="68" y2="196" stroke="#3b5370"/>
            <line x1="504" y1="32" x2="504" y2="196" stroke="#3b5370"/>
            <line x1="68" y1="196" x2="504" y2="196" stroke="#3b5370"/>
            <polyline :points="p1K3ScoreLines.sawC" fill="none" stroke="#e6b878" stroke-width="2.2"/>
            <polyline :points="p1K3ScoreLines.topsisC" fill="none" stroke="#679de4" stroke-width="2.2"/>
            <polyline :points="p1K3ScoreLines.rssiC" fill="none" stroke="#68c9a6" stroke-width="2" stroke-dasharray="4 3"/>
            <text x="286" y="236" text-anchor="middle" fill="#9fb2cb" font-size="10.5" font-weight="600">Thời gian bay K3 (s)</text>
          </svg>
        </div>

        <!-- 1.6 Gateway phục vụ theo thời gian -->
        <div class="noc-panel">
          <h3>1.6 — Gateway phục vụ theo thời gian <small class="noc-quiet">(K4 · C=85% · 5 m/s)</small></h3>
          <svg viewBox="0 0 560 250" class="noc-svg-box">
            <g transform="translate(72,14)">
              <rect x="0" y="-5" width="12" height="10" fill="#68c9a6" rx="2"/><text x="16" y="4" fill="#cfe0f5" font-size="10">RSSI</text>
              <rect x="64" y="-5" width="12" height="10" fill="#e6b878" rx="2"/><text x="80" y="4" fill="#cfe0f5" font-size="10">SAW</text>
              <rect x="124" y="-5" width="12" height="10" fill="#679de4" rx="2"/><text x="140" y="4" fill="#cfe0f5" font-size="10">TOPSIS</text>
            </g>
            <text x="16" y="114" transform="rotate(-90 16 114)" text-anchor="middle" fill="#9fb2cb" font-size="10.5" font-weight="600">Gateway (A / C / B)</text>
            <g v-for="xt in p1K4TimeTicks" :key="'p1f4x'+xt.label">
              <line :x1="xt.x" y1="30" :x2="xt.x" y2="196" stroke="#172436"/>
              <text :x="xt.x" y="212" text-anchor="middle" fill="#9fb2cb" font-size="10">{{ xt.label }}</text>
            </g>
            <line x1="68" y1="30" x2="68" y2="196" stroke="#3b5370"/>
            <line x1="68" y1="196" x2="536" y2="196" stroke="#3b5370"/>
            <g v-for="band in p1K4Timeline" :key="'p1tl'+band.id">
              <text x="62" :y="band.yMid" text-anchor="end" :fill="band.color" font-size="10" font-weight="700">{{ band.label }}</text>
              <polyline :points="band.points" fill="none" :stroke="band.color" stroke-width="2.1"/>
            </g>
            <text x="302" y="236" text-anchor="middle" fill="#9fb2cb" font-size="10.5" font-weight="600">Thời gian bay (s) · Mỗi dải: A (trên) → C (giữa) → B (dưới)</text>
          </svg>
        </div>

        <!-- 1.7 Kiểm tra ảnh hưởng thay đổi tập ứng viên (Rank Reversal) -->
        <div class="noc-panel" style="grid-column:1 / -1">
          <h3>1.7 — Kiểm tra thực nghiệm thay đổi tập ứng viên lên thứ tự xếp hạng SAW và TOPSIS (K3 · vùng giao 3 trạm)</h3>
          <div v-if="state.part1?.rankReversal" class="noc-study-grid">
            <div>
              <table class="noc-results-table">
                <thead><tr><th>Thuật toán</th><th>Số tick có đủ 3 trạm (A,B,C)</th><th>Số lần đảo thứ tự khi loại 1 trạm</th><th>Tỷ lệ đảo hạng (%)</th></tr></thead>
                <tbody>
                  <tr>
                    <td><strong style="color:#e6b878">SAW (3c)</strong></td>
                    <td>{{ state.part1.rankReversal.totalTripleTicks }}</td>
                    <td>{{ state.part1.rankReversal.sawReversals }}</td>
                    <td>{{ state.part1.rankReversal.sawReversalPct }}%</td>
                  </tr>
                  <tr>
                    <td><strong style="color:#679de4">TOPSIS (3c)</strong></td>
                    <td>{{ state.part1.rankReversal.totalTripleTicks }}</td>
                    <td>{{ state.part1.rankReversal.topsisReversals }}</td>
                    <td>{{ state.part1.rankReversal.topsisReversalPct }}%</td>
                  </tr>
                </tbody>
              </table>
            </div>
            <div style="font-size:12.5px;color:#cfe0f5">
              <div v-if="state.part1.rankReversal.examples?.length">
                <b>Ví dụ thực nghiệm ghi nhận được:</b>
                <div v-for="(ex, i) in state.part1.rankReversal.examples.slice(0, 3)" :key="'rr'+i" style="font-family:monospace;font-size:11.5px;margin-top:4px;color:#9fb2cb">
                  Seed {{ ex.seed }} @ x={{ ex.x }}m · Loại {{ ex.removed }} → {{ ex.pair }}: Full={{ JSON.stringify(ex.fullScores) }} vs Sub={{ JSON.stringify(ex.subScores) }}
                </div>
              </div>
              <div v-else class="noc-quiet">Không ghi nhận sự kiện đảo thứ tự nào trong tập mẫu kiểm tra.</div>
            </div>
          </div>
        </div>
      </div>

      <div class="noc-panel" v-if="part1HasData">
        <h3>Bảng tổng hợp Phần 1 (Mean ± CI95% · Std · Median · P95 · Số lượt hợp lệ)</h3>
        <div class="noc-scroll">
          <table class="noc-results-table">
            <thead>
              <tr>
                <th>Kịch bản</th><th>Thuật toán</th><th>HO (lần)</th><th>PP/phút</th><th>RLF (%)</th><th>Outage (ms / sự kiện)</th><th>HO Delay (ms · valid)</th><th>Overload (%)</th><th>Throughput/Jitter/Loss</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="r in part1TableRows" :key="r.key">
                <th scope="row">{{ r.scen }}</th>
                <td><strong :style="{color: methodColor(r.method)}">{{ r.method.toUpperCase() }}</strong></td>
                <td>{{ fmtCI(r.data.handovers) }}</td>
                <td>{{ fmtCI(r.data.pingPongPerMin) }}</td>
                <td>{{ fmtCI(r.data.rlfPct) }}</td>
                <td>{{ fmtCI(r.data.outageDurationMs) }} ({{ r.data.outageEvents?.mean?.toFixed(2) ?? '0' }})</td>
                <td>{{ fmtDelay(r.data.hoDelayMs) }}</td>
                <td>{{ fmtCI(r.data.overloadPct) }}</td>
                <td class="noc-quiet">N/A</td>
              </tr>
            </tbody>
          </table>
        </div>
        <p style="margin-top:10px;color:#cfe0f5;font-size:13px"><b>Kết luận dựa trên số liệu:</b> {{ part1Conclusion }}</p>
      </div>
    </div>

    <!-- ==================== PHẦN 2 ==================== -->
    <div v-if="activePart===2">
      <div class="noc-panel">
        <div class="noc-toolbar">
          <h2>Phần 2 · Khảo sát Fixed Hysteresis × Fixed TTT (chỉ SAW 3 tiêu chí · 42 tổ hợp)</h2>
          <div class="noc-actions">
            <label style="font-size:12px;color:#cfe0f5">RLF ≤ <input v-model.number="threshRlf" type="number" min="0" max="100" style="width:46px;background:#0e1928;color:#fff;border:1px solid #293b51;border-radius:4px;padding:2px 4px">%</label>
            <label style="font-size:12px;color:#cfe0f5">PP ≤ <input v-model.number="threshPp" type="number" min="0" max="50" style="width:46px;background:#0e1928;color:#fff;border:1px solid #293b51;border-radius:4px;padding:2px 4px">/phút</label>
            <button type="button" class="noc-btn" :disabled="!part2HasData" @click="exportPartCsv(2)">Xuất CSV</button>
            <button type="button" class="noc-btn" :disabled="!part2HasData" @click="exportPartJson(2)">Xuất JSON</button>
            <button type="button" class="noc-btn noc-btn-primary" :disabled="isRunning" @click="sendCmd('run_part2', { opts: { threshRlf, threshPp, seeds: calibSeeds } })">▶▶ Quét 42 ô Heatmap SAW 3c ({{ calibSeeds }} seed)</button>
          </div>
        </div>
        <p class="noc-quiet" style="margin-bottom:8px"><b>Mục tiêu:</b> Tìm cặp (H, TTT) cố định cho SAW 3 tiêu chí trên K1 (2, 5, 10 m/s) và K2 (2 m/s) với tập seed hiệu chỉnh 1..{{ calibSeeds }}.</p>
        <div v-if="part2HasData" style="padding:8px 12px;border-radius:6px;margin-top:6px"
             :style="{background: state.part2.status==='NO_FEASIBLE_CONFIGURATION' ? 'rgba(239,68,68,0.15)' : 'rgba(34,197,94,0.12)', border: state.part2.status==='NO_FEASIBLE_CONFIGURATION' ? '1px solid #ef4444' : '1px solid #22c55e'}">
          <b>Trạng thái: {{ state.part2.status || 'UNKNOWN' }}</b> · Vùng khả thi: <b>{{ part2SafeCount }} / 42 ô</b>
          <span v-if="state.part2.selected"> · Cấu hình được chọn: <b>H = {{ state.part2.selected.h }}, TTT = {{ state.part2.selected.ttt }} ms</b></span>
          <div class="noc-quiet" style="margin-top:4px;color:#dbe7f5">{{ state.part2.reason }}</div>
        </div>
      </div>

      <div class="noc-study-grid" v-if="part2HasData">
        <div class="noc-panel" v-for="hm in part2Heatmaps" :key="hm.id">
          <h3>{{ hm.title }}</h3>
          <div class="noc-scroll">
            <table class="noc-results-table" style="text-align:center">
              <thead>
                <tr>
                  <th>H \ TTT</th>
                  <th v-for="t in state.part2.tttVals" :key="hm.id+'_t'+t">{{ t }} ms</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="h in state.part2.hVals" :key="hm.id+'_h'+h">
                  <th scope="row">{{ h.toFixed(2) }}</th>
                  <td v-for="t in state.part2.tttVals" :key="hm.id+'_'+h+'_'+t" :style="hm.cellStyle(h, t)">
                    {{ hm.cellText(h, t) }}
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </div>

      <div class="noc-panel" v-if="part2HasData">
        <h3>Bảng chi tiết 42 tổ hợp H × TTT (SAW 3c · {{ state.part2.seeds || calibSeeds }} seed)</h3>
        <div class="noc-scroll" style="max-height:320px">
          <table class="noc-results-table">
            <thead>
              <tr><th>H</th><th>TTT (ms)</th><th>Số HO (K1 5m/s)</th><th>PP/phút (K2)</th><th>RLF xấu nhất (%)</th><th>Delay K1 10 m/s (ms · valid)</th><th>Khả thi</th></tr>
            </thead>
            <tbody>
              <tr v-for="c in part2TableRows" :key="c.h+'_'+c.ttt">
                <td>{{ c.h.toFixed(2) }}</td>
                <td>{{ c.ttt }}</td>
                <td>{{ (c.handovers ?? 0).toFixed(2) }}</td>
                <td>{{ c.pingPongPerMin.toFixed(2) }}</td>
                <td>{{ c.worstRlfPct.toFixed(1) }}%</td>
                <td>{{ c.k1DelayMs !== null ? `${c.k1DelayMs.toFixed(1)} (n=${c.k1DelayValid ?? '?'})` : 'N/A (n=0)' }}</td>
                <td><strong :class="c.feasible ? 'Online' : 'Offline'">{{ c.feasible ? 'Đạt' : 'Loại' }}</strong></td>
              </tr>
            </tbody>
          </table>
        </div>
        <p style="margin-top:10px;color:#cfe0f5;font-size:13px"><b>Kết luận dựa trên số liệu:</b> {{ state.part2.reason || 'Chưa có dữ liệu.' }}</p>
      </div>
    </div>

    <!-- ==================== PHẦN 3 ==================== -->
    <div v-if="activePart===3">
      <div class="noc-panel">
        <div class="noc-toolbar">
          <h2>Phần 3 · Khảo sát Adaptive TTT trên SAW 3 tiêu chí (T1 Fixed · T2 Speed · T3 RT)</h2>
          <div class="noc-actions">
            <select v-model="p3ScenarioFilter" style="font-size:12px">
              <option value="ALL">Tất cả (K1, K2, K3)</option>
              <option value="K1">Chỉ K1</option>
              <option value="K2">Chỉ K2</option>
              <option value="K3">Chỉ K3</option>
            </select>
            <button type="button" class="noc-btn" :disabled="!part3HasData" @click="exportPartCsv(3)">Xuất CSV</button>
            <button type="button" class="noc-btn" :disabled="!part3HasData" @click="exportPartJson(3)">Xuất JSON</button>
            <button type="button" class="noc-btn noc-btn-primary" :disabled="isRunning" @click="sendCmd('run_part3', { opts: { seeds: calibSeeds } })">
              ▶▶ Chạy Phần 3 (H={{ state.part2?.selected?.h ?? '0.06 (fallback)' }}, TTT={{ state.part2?.selected?.ttt ?? '300 (fallback)' }} ms)
            </button>
          </div>
        </div>
        <p class="noc-quiet" style="margin-bottom:4px">
          <b>Mục tiêu:</b> So sánh T1 (Fixed TTT), T2 (Speed-Adaptive TTT) và T3 (RT-Adaptive TTT) trên SAW 3 tiêu chí, giữ nguyên H từ Phần 2, trên K1 (2, 5, 10 m/s), K2 (2 m/s), K3 (2, 5, 10 m/s). Giới hạn TTT hiệu dụng: [100, 640] ms.
        </p>
        <p v-if="state.part3?.usingFallback" style="color:#fbbf24;font-size:12.5px;margin:4px 0 0">
          ⚠ Lưu ý: Phần 3 đang sử dụng cấu hình fallback (H={{ state.part3.hBase }}, TTT={{ state.part3.tttBase }} ms) do Phần 2 chưa có cấu hình khả thi.
        </p>
      </div>

      <div class="noc-study-grid" v-if="part3HasData">
        <!-- 3.1 Độ trễ handover theo tốc độ -->
        <div class="noc-panel">
          <h3>3.1 — Độ trễ Handover (ms) theo tốc độ <small class="noc-quiet">(K1 · valid n)</small></h3>
          <svg viewBox="0 0 560 250" class="noc-svg-box">
            <g transform="translate(72,14)">
              <rect x="0" y="-5" width="12" height="10" fill="#e6b878" rx="2"/><text x="16" y="4" fill="#cfe0f5" font-size="10">T1 Fixed</text>
              <rect x="78" y="-5" width="12" height="10" fill="#38bdf8" rx="2"/><text x="94" y="4" fill="#cfe0f5" font-size="10">T2 Speed</text>
              <rect x="160" y="-5" width="12" height="10" fill="#c084fc" rx="2"/><text x="176" y="4" fill="#cfe0f5" font-size="10">T3 RT-Adaptive</text>
            </g>
            <text x="16" y="114" transform="rotate(-90 16 114)" text-anchor="middle" fill="#9fb2cb" font-size="10.5" font-weight="600">Độ trễ HO (ms)</text>
            <g v-for="t in p3DelayChart.yTicks" :key="'f32y'+t.val">
              <line x1="68" :y1="t.y" x2="536" :y2="t.y" stroke="#1f3047" stroke-dasharray="3 3"/>
              <text x="62" :y="t.y+4" text-anchor="end" fill="#9fb2cb" font-size="10">{{ t.label }}</text>
            </g>
            <line x1="68" y1="32" x2="68" y2="196" stroke="#3b5370"/>
            <line x1="68" y1="196" x2="536" y2="196" stroke="#3b5370"/>
            <g v-for="b in p3DelayChart.bars" :key="'f32b'+b.id">
              <rect :x="b.x" :y="b.y" :width="b.w" :height="b.h" :fill="b.color" rx="3"/>
              <text :x="b.x+b.w/2" :y="b.y-5" text-anchor="middle" fill="#e5edf9" font-size="9.5">{{ b.val }}</text>
              <text v-if="b.groupLabel" :x="b.groupX" y="212" text-anchor="middle" fill="#cfe0f5" font-size="10.5">{{ b.groupLabel }}</text>
            </g>
            <text x="302" y="236" text-anchor="middle" fill="#9fb2cb" font-size="10.5" font-weight="600">Vận tốc UAV (m/s)</text>
          </svg>
        </div>

        <!-- 3.2 RLF theo tốc độ -->
        <div class="noc-panel">
          <h3>3.2 — Tỷ lệ RLF (%) theo tốc độ <small class="noc-quiet">(K1 · 2, 5, 10 m/s)</small></h3>
          <svg viewBox="0 0 560 250" class="noc-svg-box">
            <g transform="translate(72,14)">
              <line x1="0" y1="0" x2="16" y2="0" stroke="#e6b878" stroke-width="2.4"/><text x="20" y="4" fill="#cfe0f5" font-size="10">T1 Fixed</text>
              <line x1="84" y1="0" x2="100" y2="0" stroke="#38bdf8" stroke-width="2.4"/><text x="104" y="4" fill="#cfe0f5" font-size="10">T2 Speed</text>
              <line x1="170" y1="0" x2="186" y2="0" stroke="#c084fc" stroke-width="2.4"/><text x="190" y="4" fill="#cfe0f5" font-size="10">T3 RT-Adaptive</text>
            </g>
            <text x="16" y="114" transform="rotate(-90 16 114)" text-anchor="middle" fill="#9fb2cb" font-size="10.5" font-weight="600">RLF (%)</text>
            <g v-for="t in makeTicks(0, 100, 4, 196, 32, '%')" :key="'p3rlfy'+t.val">
              <line x1="68" :y1="t.y" x2="536" :y2="t.y" stroke="#1f3047" stroke-dasharray="3 3"/>
              <text x="62" :y="t.y+4" text-anchor="end" fill="#9fb2cb" font-size="10">{{ t.label }}</text>
            </g>
            <line x1="68" y1="32" x2="68" y2="196" stroke="#3b5370"/>
            <line x1="68" y1="196" x2="536" y2="196" stroke="#3b5370"/>
            <g v-for="ln in p3RlfLines" :key="'p3rlfln'+ln.id">
              <polyline :points="ln.points" fill="none" :stroke="ln.color" stroke-width="2.3"/>
              <circle v-for="pt in ln.pts" :key="ln.id+pt.sp" :cx="pt.x" :cy="pt.y" r="3.8" :fill="ln.color"/>
            </g>
            <text x="120" y="212" text-anchor="middle" fill="#cfe0f5" font-size="10.5">2 m/s</text>
            <text x="302" y="212" text-anchor="middle" fill="#cfe0f5" font-size="10.5">5 m/s</text>
            <text x="484" y="212" text-anchor="middle" fill="#cfe0f5" font-size="10.5">10 m/s</text>
            <text x="302" y="236" text-anchor="middle" fill="#9fb2cb" font-size="10.5" font-weight="600">Vận tốc UAV (m/s)</text>
          </svg>
        </div>

        <!-- 3.3 Số handover theo tốc độ -->
        <div class="noc-panel">
          <h3>3.3 — Số handover theo tốc độ <small class="noc-quiet">(K1 &amp; K3)</small></h3>
          <svg viewBox="0 0 560 250" class="noc-svg-box">
            <g transform="translate(72,14)">
              <rect x="0" y="-5" width="10" height="10" fill="#e6b878" rx="2"/><text x="14" y="4" fill="#cfe0f5" font-size="10">T1 Fixed</text>
              <rect x="76" y="-5" width="10" height="10" fill="#38bdf8" rx="2"/><text x="90" y="4" fill="#cfe0f5" font-size="10">T2 Speed</text>
              <rect x="154" y="-5" width="10" height="10" fill="#c084fc" rx="2"/><text x="168" y="4" fill="#cfe0f5" font-size="10">T3 RT-Adaptive</text>
            </g>
            <text x="16" y="114" transform="rotate(-90 16 114)" text-anchor="middle" fill="#9fb2cb" font-size="10.5" font-weight="600">Số Handover</text>
            <g v-for="t in p3HoChart.yTicks" :key="'p3hoy'+t.val">
              <line x1="68" :y1="t.y" x2="536" :y2="t.y" stroke="#1f3047" stroke-dasharray="3 3"/>
              <text x="62" :y="t.y+4" text-anchor="end" fill="#9fb2cb" font-size="10">{{ t.label }}</text>
            </g>
            <line x1="68" y1="32" x2="68" y2="196" stroke="#3b5370"/>
            <line x1="68" y1="196" x2="536" y2="196" stroke="#3b5370"/>
            <g v-for="b in p3HoChart.bars" :key="'p3hob'+b.id">
              <rect :x="b.x" :y="b.y" :width="b.w" :height="b.h" :fill="b.color" rx="2"/>
              <text :x="b.x+b.w/2" :y="b.y-4" text-anchor="middle" fill="#e5edf9" font-size="8.5">{{ b.val }}</text>
              <text v-if="b.groupLabel" :x="b.groupX" y="212" text-anchor="middle" fill="#cfe0f5" font-size="9.5">{{ b.groupLabel }}</text>
            </g>
            <text x="302" y="236" text-anchor="middle" fill="#9fb2cb" font-size="10.5" font-weight="600">Kịch bản &amp; Tốc độ</text>
          </svg>
        </div>

        <!-- 3.4 Ping-pong tại K2 -->
        <div class="noc-panel">
          <h3>3.4 — Ping-pong tại K2 <small class="noc-quiet">(2 m/s)</small></h3>
          <svg viewBox="0 0 560 250" class="noc-svg-box">
            <g transform="translate(72,14)">
              <rect x="0" y="-5" width="10" height="10" fill="#e6b878" rx="2"/><text x="14" y="4" fill="#cfe0f5" font-size="10">T1 Fixed</text>
              <rect x="76" y="-5" width="10" height="10" fill="#38bdf8" rx="2"/><text x="90" y="4" fill="#cfe0f5" font-size="10">T2 Speed</text>
              <rect x="154" y="-5" width="10" height="10" fill="#c084fc" rx="2"/><text x="168" y="4" fill="#cfe0f5" font-size="10">T3 RT-Adaptive</text>
            </g>
            <text x="16" y="114" transform="rotate(-90 16 114)" text-anchor="middle" fill="#9fb2cb" font-size="10.5" font-weight="600">PP/phút</text>
            <g v-for="t in p3RlfPp.ppTicks" :key="'f34by'+t.val">
              <line x1="68" :y1="t.y" x2="536" :y2="t.y" stroke="#1f3047" stroke-dasharray="3 3"/>
              <text x="62" :y="t.y+4" text-anchor="end" fill="#9fb2cb" font-size="10">{{ t.label }}</text>
            </g>
            <line x1="68" y1="32" x2="68" y2="196" stroke="#3b5370"/>
            <line x1="68" y1="196" x2="536" y2="196" stroke="#3b5370"/>
            <g v-for="b in p3RlfPp.ppBars" :key="'f34b_'+b.id">
              <rect :x="b.x" :y="b.y" :width="b.w" :height="b.h" :fill="b.color" rx="3"/>
              <text :x="b.x+b.w/2" :y="b.y-5" text-anchor="middle" fill="#e5edf9" font-size="10">{{ b.val }}</text>
              <text :x="b.x+b.w/2" y="212" text-anchor="middle" fill="#cfe0f5" font-size="10.5">{{ b.label }}</text>
            </g>
            <text x="302" y="236" text-anchor="middle" fill="#9fb2cb" font-size="10.5" font-weight="600">Cơ chế TTT (T1 · T2 · T3)</text>
          </svg>
        </div>

        <!-- 3.5 CDF độ trễ handover -->
        <div class="noc-panel">
          <h3>3.5 — CDF Độ trễ Handover <small class="noc-quiet">(K1 · 10 m/s)</small></h3>
          <svg viewBox="0 0 560 250" class="noc-svg-box">
            <g transform="translate(72,14)">
              <line x1="0" y1="0" x2="16" y2="0" stroke="#e6b878" stroke-width="2.4"/><text x="20" y="4" fill="#cfe0f5" font-size="10">T1 Fixed</text>
              <line x1="84" y1="0" x2="100" y2="0" stroke="#38bdf8" stroke-width="2.4"/><text x="104" y="4" fill="#cfe0f5" font-size="10">T2 Speed</text>
              <line x1="170" y1="0" x2="186" y2="0" stroke="#c084fc" stroke-width="2.4"/><text x="190" y="4" fill="#cfe0f5" font-size="10">T3 RT-Adaptive</text>
            </g>
            <text x="16" y="114" transform="rotate(-90 16 114)" text-anchor="middle" fill="#9fb2cb" font-size="10.5" font-weight="600">Xác suất tích lũy (CDF)</text>
            <g v-for="t in makeTicks(0, 1, 4, 196, 32, '')" :key="'f33y'+t.val">
              <line x1="68" :y1="t.y" x2="536" :y2="t.y" stroke="#1f3047" stroke-dasharray="3 3"/>
              <text x="62" :y="t.y+4" text-anchor="end" fill="#9fb2cb" font-size="10">{{ t.label }}</text>
            </g>
            <g v-for="xt in makeXTicks(0, p3CdfMax, 4, 68, 536, '')" :key="'f33x'+xt.label">
              <line :x1="xt.x" y1="32" :x2="xt.x" y2="196" stroke="#172436"/>
              <text :x="xt.x" y="212" text-anchor="middle" fill="#9fb2cb" font-size="10">{{ xt.label }}</text>
            </g>
            <line x1="68" y1="32" x2="68" y2="196" stroke="#3b5370"/>
            <line x1="68" y1="196" x2="536" y2="196" stroke="#3b5370"/>
            <polyline v-for="c in p3CdfLines" :key="'f33_'+c.id" :points="c.points" fill="none" :stroke="c.color" stroke-width="2.4"/>
            <text x="302" y="236" text-anchor="middle" fill="#9fb2cb" font-size="10.5" font-weight="600">Độ trễ Handover (ms)</text>
          </svg>
        </div>

        <!-- 3.6 & 3.7 TTT hiệu dụng và Residence Time theo thời gian -->
        <div class="noc-panel">
          <h3>3.6 &amp; 3.7 — TTT hiệu dụng &amp; RT gateway phục vụ theo thời gian <small class="noc-quiet">(K1 · 10 m/s · T3)</small></h3>
          <svg viewBox="0 0 560 250" class="noc-svg-box">
            <g transform="translate(72,14)">
              <line x1="0" y1="0" x2="16" y2="0" stroke="#c084fc" stroke-width="2.4"/><text x="20" y="4" fill="#cfe0f5" font-size="10">TTT hiệu dụng (ms · trái)</text>
              <line x1="158" y1="0" x2="174" y2="0" stroke="#38bdf8" stroke-width="2.2" stroke-dasharray="4 3"/><text x="178" y="4" fill="#cfe0f5" font-size="10">RT phục vụ (s · phải)</text>
            </g>
            <text x="16" y="114" transform="rotate(-90 16 114)" text-anchor="middle" fill="#c084fc" font-size="10" font-weight="600">TTT hiệu dụng (ms)</text>
            <g v-for="t in makeTicks(0, 700, 4, 196, 32, '')" :key="'f35yl'+t.val">
              <line x1="68" :y1="t.y" x2="504" :y2="t.y" stroke="#1f3047" stroke-dasharray="3 3"/>
              <text x="62" :y="t.y+4" text-anchor="end" fill="#c084fc" font-size="10">{{ t.label }}</text>
            </g>
            <text x="546" y="114" transform="rotate(-90 546 114)" text-anchor="middle" fill="#38bdf8" font-size="10" font-weight="600">RT (s)</text>
            <g v-for="t in makeTicks(0, 15, 3, 196, 32, '')" :key="'f35yr'+t.val">
              <text x="510" :y="t.y+4" text-anchor="start" fill="#38bdf8" font-size="10">{{ t.label }}</text>
            </g>
            <g v-for="xt in p3TimeTicks" :key="'f35x'+xt.label">
              <line :x1="xt.x" y1="32" :x2="xt.x" y2="196" stroke="#172436"/>
              <text :x="xt.x" y="212" text-anchor="middle" fill="#9fb2cb" font-size="10">{{ xt.label }}</text>
            </g>
            <line x1="68" y1="32" x2="68" y2="196" stroke="#3b5370"/>
            <line x1="504" y1="32" x2="504" y2="196" stroke="#3b5370"/>
            <line x1="68" y1="196" x2="504" y2="196" stroke="#3b5370"/>
            <polyline :points="p3TimeSeries.ttt" fill="none" stroke="#c084fc" stroke-width="2.3"/>
            <polyline :points="p3TimeSeries.rt" fill="none" stroke="#38bdf8" stroke-width="2.1" stroke-dasharray="4 3"/>
            <text x="286" y="236" text-anchor="middle" fill="#9fb2cb" font-size="10.5" font-weight="600">Thời gian (s)</text>
          </svg>
        </div>
      </div>

      <div class="noc-panel" v-if="part3HasData">
        <h3>Bảng tổng hợp Phần 3 (SAW 3c · Mean ± CI95% · Số lượt hợp lệ)</h3>
        <div class="noc-scroll">
          <table class="noc-results-table">
            <thead>
              <tr><th>Kịch bản</th><th>Phương pháp</th><th>HO (lần)</th><th>Delay Avg (ms · valid)</th><th>Delay P95 (ms)</th><th>PP/phút</th><th>RLF (%)</th><th>Throughput/Loss</th></tr>
            </thead>
            <tbody>
              <tr v-for="r in part3TableRows" :key="r.key">
                <th scope="row">{{ r.scen }}</th>
                <td><strong :style="{color: r.color}">{{ r.label }}</strong></td>
                <td>{{ fmtCI(r.data.handovers) }}</td>
                <td>{{ fmtDelay(r.data.hoDelayMs) }}</td>
                <td>{{ r.data.hoDelayMs?.p95 !== null && r.data.hoDelayMs?.p95 !== undefined ? r.data.hoDelayMs.p95.toFixed(1) : 'N/A' }}</td>
                <td>{{ fmtCI(r.data.pingPongPerMin) }}</td>
                <td>{{ fmtCI(r.data.rlfPct) }}</td>
                <td class="noc-quiet">N/A</td>
              </tr>
            </tbody>
          </table>
        </div>
        <p style="margin-top:10px;color:#cfe0f5;font-size:13px"><b>Kết luận dựa trên số liệu:</b> {{ part3Conclusion }}</p>
      </div>
    </div>

    <!-- ==================== PHẦN 4 ==================== -->
    <div v-if="activePart===4">
      <div class="noc-panel">
        <div class="noc-toolbar">
          <h2>Phần 4 · Residence Time, Skip Handover &amp; Độ nhạy tham số (S1–S4)</h2>
          <div class="noc-actions">
            <select v-model="p4ScenarioFilter" style="font-size:12px">
              <option value="ALL">Tất cả (K3, K4, K5)</option>
              <option value="K3">Chỉ K3</option>
              <option value="K4">Chỉ K4</option>
              <option value="K5">Chỉ K5</option>
            </select>
            <button type="button" class="noc-btn" :disabled="!part4HasData" @click="exportPartCsv(4)">Xuất CSV</button>
            <button type="button" class="noc-btn" :disabled="!part4HasData" @click="exportPartJson(4)">Xuất JSON</button>
            <button type="button" class="noc-btn noc-btn-primary" :disabled="isRunning" @click="sendCmd('run_part4', { opts: { seeds: calibSeeds } })">▶▶ Chạy Phần 4 ({{ calibSeeds }} seed)</button>
          </div>
        </div>
        <p class="noc-quiet" style="margin-bottom:4px">
          <b>Mục tiêu:</b> Ablation S1–S4 với cùng H/TTT cố định. Lưu ý: S1 (RSSI + Load) là cấu hình ablation 2 tiêu chí tại cùng H/TTT, không phải SAW 2c đã tối ưu riêng. K4 và K5 sử dụng quỹ đạo K3 kết hợp tải/mất khả dụng tổng hợp.
        </p>
      </div>

      <div class="noc-study-grid" v-if="part4HasData">
        <!-- 4.1 Scatter RT -->
        <div class="noc-panel">
          <h3>4.1 — Scatter RT dự đoán vs RT quan sát <small class="noc-quiet">(y = x)</small></h3>
          <svg viewBox="0 0 560 250" class="noc-svg-box">
            <g transform="translate(72,14)">
              <circle cx="5" cy="0" r="3.5" fill="#38bdf8"/><text x="14" y="4" fill="#cfe0f5" font-size="10">Mẫu quan sát</text>
              <line x1="100" y1="0" x2="118" y2="0" stroke="#ff7b72" stroke-width="1.8" stroke-dasharray="4 3"/><text x="122" y="4" fill="#cfe0f5" font-size="10">Đường chuẩn y = x</text>
            </g>
            <text x="16" y="114" transform="rotate(-90 16 114)" text-anchor="middle" fill="#9fb2cb" font-size="10.5" font-weight="600">RT dự báo (s)</text>
            <g v-for="t in makeTicks(0, 20, 4, 196, 32, '')" :key="'f41y'+t.val">
              <line x1="68" :y1="t.y" x2="536" :y2="t.y" stroke="#1f3047" stroke-dasharray="3 3"/>
              <text x="62" :y="t.y+4" text-anchor="end" fill="#9fb2cb" font-size="10">{{ t.label }}</text>
            </g>
            <g v-for="xt in makeXTicks(0, 20, 4, 68, 536, '')" :key="'f41x'+xt.label">
              <line :x1="xt.x" y1="32" :x2="xt.x" y2="196" stroke="#172436"/>
              <text :x="xt.x" y="212" text-anchor="middle" fill="#9fb2cb" font-size="10">{{ xt.label }}</text>
            </g>
            <line x1="68" y1="32" x2="68" y2="196" stroke="#3b5370"/>
            <line x1="68" y1="196" x2="536" y2="196" stroke="#3b5370"/>
            <line x1="68" y1="196" x2="536" y2="32" stroke="#ff7b72" stroke-dasharray="4 3" stroke-width="1.6"/>
            <circle v-for="(pt, idx) in p4ScatterPts" :key="'sc'+idx" :cx="pt.x" :cy="pt.y" r="3" fill="#38bdf8" fill-opacity="0.7"/>
            <text x="302" y="236" text-anchor="middle" fill="#9fb2cb" font-size="10.5" font-weight="600">RT hình học quan sát (s)</text>
          </svg>
        </div>

        <!-- 4.2 MAE và RMSE của RT -->
        <div class="noc-panel">
          <h3>4.2 — Độ chính xác dự đoán RT (MAE, RMSE, Bias)</h3>
          <div class="noc-scroll">
            <table class="noc-results-table">
              <thead><tr><th>Trace</th><th>MAE (s)</th><th>RMSE (s)</th><th>Bias (s)</th><th>Mẫu (Censored)</th></tr></thead>
              <tbody>
                <tr v-for="(acc, key) in state.part4.rtAccuracy" :key="key">
                  <th scope="row">{{ key }}</th>
                  <td>{{ acc.mae }}</td>
                  <td>{{ acc.rmse }}</td>
                  <td>{{ acc.bias }}</td>
                  <td>{{ acc.nSamples }} ({{ acc.nCensored }})</td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>

        <!-- 4.3 Số handover K3 -->
        <div class="noc-panel">
          <h3>4.3 — Số lần Handover <small class="noc-quiet">(K3 · 2, 5, 10 m/s · S1–S4)</small></h3>
          <svg viewBox="0 0 560 250" class="noc-svg-box">
            <g transform="translate(72,14)">
              <rect x="0" y="-5" width="10" height="10" fill="#68c9a6" rx="2"/><text x="14" y="4" fill="#cfe0f5" font-size="10">S1</text>
              <rect x="44" y="-5" width="10" height="10" fill="#e6b878" rx="2"/><text x="58" y="4" fill="#cfe0f5" font-size="10">S2</text>
              <rect x="88" y="-5" width="10" height="10" fill="#38bdf8" rx="2"/><text x="102" y="4" fill="#cfe0f5" font-size="10">S3 Skip</text>
              <rect x="152" y="-5" width="10" height="10" fill="#c084fc" rx="2"/><text x="166" y="4" fill="#cfe0f5" font-size="10">S4 Load-Skip</text>
            </g>
            <text x="16" y="114" transform="rotate(-90 16 114)" text-anchor="middle" fill="#9fb2cb" font-size="10.5" font-weight="600">Số lần Handover</text>
            <g v-for="t in p4K3Chart.yTicks" :key="'f43y'+t.val">
              <line x1="68" :y1="t.y" x2="536" :y2="t.y" stroke="#1f3047" stroke-dasharray="3 3"/>
              <text x="62" :y="t.y+4" text-anchor="end" fill="#9fb2cb" font-size="10">{{ t.label }}</text>
            </g>
            <line x1="68" y1="32" x2="68" y2="196" stroke="#3b5370"/>
            <line x1="68" y1="196" x2="536" y2="196" stroke="#3b5370"/>
            <g v-for="b in p4K3Chart.bars" :key="'f43b'+b.id">
              <rect :x="b.x" :y="b.y" :width="b.w" :height="b.h" :fill="b.color" rx="2"/>
              <text :x="b.x+b.w/2" :y="b.y-4" text-anchor="middle" fill="#e5edf9" font-size="9">{{ b.val }}</text>
              <text v-if="b.groupLabel" :x="b.groupX" y="212" text-anchor="middle" fill="#cfe0f5" font-size="10.5">{{ b.groupLabel }}</text>
            </g>
            <text x="302" y="236" text-anchor="middle" fill="#9fb2cb" font-size="10.5" font-weight="600">Vận tốc UAV (m/s)</text>
          </svg>
        </div>

        <!-- 4.4 Số handover thời gian lưu trú ngắn -->
        <div class="noc-panel">
          <h3>4.4 — Số HO thời gian lưu trú ngắn (&lt; 6s) <small class="noc-quiet">(K3 · 2, 5, 10 m/s)</small></h3>
          <svg viewBox="0 0 560 250" class="noc-svg-box">
            <g transform="translate(72,14)">
              <rect x="0" y="-5" width="10" height="10" fill="#68c9a6" rx="2"/><text x="14" y="4" fill="#cfe0f5" font-size="10">S1</text>
              <rect x="44" y="-5" width="10" height="10" fill="#e6b878" rx="2"/><text x="58" y="4" fill="#cfe0f5" font-size="10">S2</text>
              <rect x="88" y="-5" width="10" height="10" fill="#38bdf8" rx="2"/><text x="102" y="4" fill="#cfe0f5" font-size="10">S3 Skip</text>
              <rect x="152" y="-5" width="10" height="10" fill="#c084fc" rx="2"/><text x="166" y="4" fill="#cfe0f5" font-size="10">S4 Load-Skip</text>
            </g>
            <text x="16" y="114" transform="rotate(-90 16 114)" text-anchor="middle" fill="#9fb2cb" font-size="10.5" font-weight="600">Short-Stay HO (lần)</text>
            <g v-for="t in p4ShortHoChart.yTicks" :key="'f4shoy'+t.val">
              <line x1="68" :y1="t.y" x2="536" :y2="t.y" stroke="#1f3047" stroke-dasharray="3 3"/>
              <text x="62" :y="t.y+4" text-anchor="end" fill="#9fb2cb" font-size="10">{{ t.label }}</text>
            </g>
            <line x1="68" y1="32" x2="68" y2="196" stroke="#3b5370"/>
            <line x1="68" y1="196" x2="536" y2="196" stroke="#3b5370"/>
            <g v-for="b in p4ShortHoChart.bars" :key="'f4shob'+b.id">
              <rect :x="b.x" :y="b.y" :width="b.w" :height="b.h" :fill="b.color" rx="2"/>
              <text :x="b.x+b.w/2" :y="b.y-4" text-anchor="middle" fill="#e5edf9" font-size="9">{{ b.val }}</text>
              <text v-if="b.groupLabel" :x="b.groupX" y="212" text-anchor="middle" fill="#cfe0f5" font-size="10.5">{{ b.groupLabel }}</text>
            </g>
            <text x="302" y="236" text-anchor="middle" fill="#9fb2cb" font-size="10.5" font-weight="600">Vận tốc UAV (m/s)</text>
          </svg>
        </div>

        <!-- 4.5 & 4.6 RLF và Unsafe Skip tại K5 -->
        <div class="noc-panel">
          <h3>4.5 &amp; 4.6 — Unsafe Skip (%) &amp; RLF (%) <small class="noc-quiet">(K5 Safety Guard · 5 m/s)</small></h3>
          <svg viewBox="0 0 560 250" class="noc-svg-box">
            <g transform="translate(72,14)">
              <rect x="0" y="-5" width="10" height="10" fill="#f59e0b" rx="2"/><text x="14" y="4" fill="#cfe0f5" font-size="10">Unsafe Skip (%)</text>
              <rect x="122" y="-5" width="10" height="10" fill="#ef4444" rx="2"/><text x="136" y="4" fill="#cfe0f5" font-size="10">RLF (%)</text>
            </g>
            <text x="16" y="114" transform="rotate(-90 16 114)" text-anchor="middle" fill="#9fb2cb" font-size="10.5" font-weight="600">Tỷ lệ (%)</text>
            <g v-for="t in makeTicks(0, 100, 4, 196, 32, '%')" :key="'f46y'+t.val">
              <line x1="68" :y1="t.y" x2="536" :y2="t.y" stroke="#1f3047" stroke-dasharray="3 3"/>
              <text x="62" :y="t.y+4" text-anchor="end" fill="#9fb2cb" font-size="10">{{ t.label }}</text>
            </g>
            <line x1="68" y1="32" x2="68" y2="196" stroke="#3b5370"/>
            <line x1="68" y1="196" x2="536" y2="196" stroke="#3b5370"/>
            <g v-for="b in p4K5Chart" :key="'f46b_'+b.id">
              <rect :x="b.x" :y="b.y" :width="b.w" :height="b.h" :fill="b.color" rx="2"/>
              <text :x="b.x+b.w/2" :y="b.y-4" text-anchor="middle" fill="#e5edf9" font-size="9">{{ b.val }}%</text>
              <text v-if="b.groupLabel" :x="b.groupX" y="212" text-anchor="middle" fill="#cfe0f5" font-size="10.5">{{ b.groupLabel }}</text>
            </g>
            <text x="302" y="236" text-anchor="middle" fill="#9fb2cb" font-size="10.5" font-weight="600">Biến thể (S1–S4)</text>
          </svg>
        </div>

        <!-- 4.7 Overload Exposure K4 Sweep -->
        <div class="noc-panel">
          <h3>4.7 — Phục vụ gateway quá tải theo tải C <small class="noc-quiet">(K4 · 5 m/s)</small></h3>
          <svg viewBox="0 0 560 250" class="noc-svg-box">
            <g transform="translate(72,14)">
              <line x1="0" y1="0" x2="14" y2="0" stroke="#68c9a6" stroke-width="2.2"/><text x="18" y="4" fill="#cfe0f5" font-size="10">S1</text>
              <line x1="48" y1="0" x2="62" y2="0" stroke="#e6b878" stroke-width="2.2"/><text x="66" y="4" fill="#cfe0f5" font-size="10">S2</text>
              <line x1="96" y1="0" x2="110" y2="0" stroke="#38bdf8" stroke-width="2.2"/><text x="114" y="4" fill="#cfe0f5" font-size="10">S3</text>
              <line x1="144" y1="0" x2="158" y2="0" stroke="#c084fc" stroke-width="2.4"/><text x="162" y="4" fill="#cfe0f5" font-size="10">S4 Load-Skip</text>
            </g>
            <text x="16" y="114" transform="rotate(-90 16 114)" text-anchor="middle" fill="#9fb2cb" font-size="10.5" font-weight="600">Overload Exposure (%)</text>
            <g v-for="t in makeTicks(0, 100, 4, 196, 32, '%')" :key="'f44y'+t.val">
              <line x1="68" :y1="t.y" x2="536" :y2="t.y" stroke="#1f3047" stroke-dasharray="3 3"/>
              <text x="62" :y="t.y+4" text-anchor="end" fill="#9fb2cb" font-size="10">{{ t.label }}</text>
            </g>
            <g v-for="xt in p4LoadTicks" :key="'f44x'+xt.label">
              <line :x1="xt.x" y1="32" :x2="xt.x" y2="196" stroke="#172436"/>
              <text :x="xt.x" y="212" text-anchor="middle" fill="#9fb2cb" font-size="10">{{ xt.label }}</text>
            </g>
            <line x1="68" y1="32" x2="68" y2="196" stroke="#3b5370"/>
            <line x1="68" y1="196" x2="536" y2="196" stroke="#3b5370"/>
            <polyline v-for="ln in p4K4SweepLines" :key="'f44_'+ln.id" :points="ln.points" fill="none" :stroke="ln.color" stroke-width="2.3"/>
            <text x="302" y="236" text-anchor="middle" fill="#9fb2cb" font-size="10.5" font-weight="600">Tải Gateway C (%)</text>
          </svg>
        </div>

        <!-- 4.8 Gateway phục vụ theo thời gian -->
        <div class="noc-panel" style="grid-column:1 / -1">
          <h3>4.8 — Gateway phục vụ theo thời gian <small class="noc-quiet">(K3 · 5 m/s · S1–S4)</small></h3>
          <svg viewBox="0 0 820 230" class="noc-svg-box">
            <g transform="translate(82,14)">
              <rect x="0" y="-5" width="10" height="10" fill="#68c9a6" rx="2"/><text x="14" y="4" fill="#cfe0f5" font-size="10">S1 SAW(2c)</text>
              <rect x="92" y="-5" width="10" height="10" fill="#e6b878" rx="2"/><text x="106" y="4" fill="#cfe0f5" font-size="10">S2 SAW+RT</text>
              <rect x="184" y="-5" width="10" height="10" fill="#38bdf8" rx="2"/><text x="198" y="4" fill="#cfe0f5" font-size="10">S3 Skip</text>
              <rect x="258" y="-5" width="10" height="10" fill="#c084fc" rx="2"/><text x="272" y="4" fill="#cfe0f5" font-size="10">S4 Load-Skip</text>
            </g>
            <text x="18" y="108" transform="rotate(-90 18 108)" text-anchor="middle" fill="#9fb2cb" font-size="10.5" font-weight="600">Gateway (A / C / B)</text>
            <g v-for="xt in p4K3TimeTicks" :key="'f42x'+xt.label">
              <line :x1="xt.x" y1="28" :x2="xt.x" y2="184" stroke="#172436"/>
              <text :x="xt.x" y="200" text-anchor="middle" fill="#9fb2cb" font-size="10">{{ xt.label }}</text>
            </g>
            <line x1="76" y1="28" x2="76" y2="184" stroke="#3b5370"/>
            <line x1="76" y1="184" x2="796" y2="184" stroke="#3b5370"/>
            <g v-for="band in p4K3Timeline" :key="'p4tl_'+band.id">
              <text x="70" :y="band.yMid" text-anchor="end" :fill="band.color" font-size="10.5" font-weight="700">{{ band.label }}</text>
              <polyline :points="band.points" fill="none" :stroke="band.color" stroke-width="2.1"/>
            </g>
            <text x="436" y="220" text-anchor="middle" fill="#9fb2cb" font-size="10.5" font-weight="600">Thời gian bay (s)</text>
          </svg>
        </div>

        <!-- 4.9 Độ nhạy tham số -->
        <div class="noc-panel" style="grid-column:1 / -1">
          <h3>4.9 — Khảo sát độ nhạy tham số (giữ cố định các tham số còn lại)</h3>
          <div class="noc-study-grid" style="grid-template-columns:repeat(3,minmax(0,1fr))">
            <div>
              <h4 style="margin:0 0 6px;color:#83b5f7">Trọng số RT (w_RT · K3 5 m/s)</h4>
              <table class="noc-results-table">
                <thead><tr><th>w_RT</th><th>HO</th><th>RLF (%)</th><th>Skip C (%)</th></tr></thead>
                <tbody>
                  <tr v-for="r in p4SensRtRows" :key="'srt'+r.k">
                    <td>{{ r.k }}</td><td>{{ r.d.handovers.mean }}</td><td>{{ r.d.rlfPct.mean }}%</td><td>{{ r.d.skippedCPct.mean }}%</td>
                  </tr>
                </tbody>
              </table>
            </div>
            <div>
              <h4 style="margin:0 0 6px;color:#83b5f7">Ngưỡng Skip (T_skip · K3 5 m/s)</h4>
              <table class="noc-results-table">
                <thead><tr><th>T_skip (s)</th><th>HO</th><th>RLF (%)</th><th>Skip C (%)</th></tr></thead>
                <tbody>
                  <tr v-for="r in p4SensSkipRows" :key="'ssk'+r.k">
                    <td>{{ r.k }} s</td><td>{{ r.d.handovers.mean }}</td><td>{{ r.d.rlfPct.mean }}%</td><td>{{ r.d.skippedCPct.mean }}%</td>
                  </tr>
                </tbody>
              </table>
            </div>
            <div>
              <h4 style="margin:0 0 6px;color:#83b5f7">Hệ số tải alpha (K4 C=85%)</h4>
              <table class="noc-results-table">
                <thead><tr><th>alpha</th><th>Overload (%)</th><th>RLF (%)</th><th>Skip C (%)</th></tr></thead>
                <tbody>
                  <tr v-for="r in p4SensAlphaRows" :key="'sal'+r.k">
                    <td>{{ r.k }}</td><td>{{ r.d.overloadPct.mean }}%</td><td>{{ r.d.rlfPct.mean }}%</td><td>{{ r.d.skippedCPct.mean }}%</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div>
        </div>
      </div>

      <div class="noc-panel" v-if="part4HasData">
        <h3>Bảng tổng hợp Phần 4 (S1–S4 · Mean ± CI95%)</h3>
        <div class="noc-scroll">
          <table class="noc-results-table">
            <thead>
              <tr><th>Kịch bản</th><th>Phương pháp</th><th>HO</th><th>Short HO</th><th>Skip C (%)</th><th>Unsafe Skip (%)</th><th>RLF (%)</th><th>Overload (%)</th></tr>
            </thead>
            <tbody>
              <tr v-for="r in part4TableRows" :key="r.key">
                <th scope="row">{{ r.scen }}</th>
                <td><strong :style="{color: r.color}">{{ r.label }}</strong></td>
                <td>{{ fmtCI(r.data.handovers) }}</td>
                <td>{{ fmtCI(r.data.shortStayHo) }}</td>
                <td>{{ fmtCI(r.data.skippedCPct) }}</td>
                <td>{{ fmtCI(r.data.unsafeSkipPct) }}</td>
                <td>{{ fmtCI(r.data.rlfPct) }}</td>
                <td>{{ fmtCI(r.data.overloadPct) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <p style="margin-top:10px;color:#cfe0f5;font-size:13px"><b>Kết luận dựa trên số liệu:</b> {{ part4Conclusion }}</p>
      </div>
    </div>

    <!-- ==================== PHẦN 5 ==================== -->
    <div v-if="activePart===5">
      <div class="noc-panel">
        <div class="noc-toolbar">
          <h2>Phần 5 · Đánh giá tổng hợp ARTS-SAW (Tập seed đánh giá 201..{{ 200 + evalSeeds }})</h2>
          <div class="noc-actions">
            <select v-model="p5ScenarioFilter" style="font-size:12px">
              <option value="ALL">Tất cả (K1–K5)</option>
              <option value="K1">Chỉ K1</option>
              <option value="K2">Chỉ K2</option>
              <option value="K3">Chỉ K3</option>
              <option value="K4">Chỉ K4</option>
              <option value="K5">Chỉ K5</option>
            </select>
            <button type="button" class="noc-btn" :disabled="!part5HasData" @click="exportPartCsv(5)">Xuất CSV</button>
            <button type="button" class="noc-btn" :disabled="!part5HasData" @click="exportPartJson(5)">Xuất JSON</button>
            <button type="button" class="noc-btn noc-btn-primary" :disabled="isRunning" @click="sendCmd('run_part5', { opts: { calibSeeds, evalSeeds } })">▶▶ Chạy Phần 5 (Hiệu chỉnh 1..{{ calibSeeds }} + Đánh giá 201..{{ 200 + evalSeeds }})</button>
          </div>
        </div>
        <p class="noc-quiet" style="margin-bottom:6px">
          <b>Mục tiêu:</b> So sánh A1 (RSSI), A2 (TOPSIS 3c), B1 (SAW 2c) — mỗi thuật toán hiệu chỉnh H/TTT độc lập trên tập 1..{{ calibSeeds }} — với chuỗi ablation B2–B5 (cùng trọng số và H/TTT cơ sở) và A3 (ARTS-TOPSIS 3c) trên tập đánh giá độc lập 201..{{ 200 + evalSeeds }}.
        </p>
        <div v-if="part5HasData && state.part5.calibratedParams" class="noc-scroll">
          <table class="noc-results-table">
            <thead><tr><th>Nhóm thuật toán</th><th>H</th><th>TTT (ms)</th><th>Trạng thái hiệu chỉnh</th><th>Lý do</th></tr></thead>
            <tbody>
              <tr v-for="(cp, id) in state.part5.calibratedParams" :key="'cp_'+id">
                <th scope="row">{{ id.toUpperCase() }}</th>
                <td>{{ cp.h }}</td>
                <td>{{ cp.ttt }}</td>
                <td><strong :class="cp.isFallback ? 'Stale' : 'Online'">{{ cp.status }}{{ cp.isFallback ? ' (Fallback)' : '' }}</strong></td>
                <td class="noc-quiet">{{ cp.reason }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <div class="noc-panel" v-if="part5HasData">
        <h3>Bảng tổng hợp Phần 5 (Tập seed đánh giá {{ state.part5.evalSeedStart }}..{{ state.part5.evalSeedEnd }})</h3>
        <div class="noc-scroll">
          <table class="noc-results-table">
            <thead>
              <tr>
                <th>Phương pháp</th>
                <th v-if="p5ScenarioFilter==='ALL'||p5ScenarioFilter==='K1'">K1·10m/s RLF</th><th v-if="p5ScenarioFilter==='ALL'||p5ScenarioFilter==='K1'">K1·10m/s Delay (valid)</th>
                <th v-if="p5ScenarioFilter==='ALL'||p5ScenarioFilter==='K2'">K2 PP/min</th>
                <th v-if="p5ScenarioFilter==='ALL'||p5ScenarioFilter==='K3'">K3·5m/s HO (Short HO)</th>
                <th v-if="p5ScenarioFilter==='ALL'||p5ScenarioFilter==='K4'">K4·5m/s Overload</th>
                <th v-if="p5ScenarioFilter==='ALL'||p5ScenarioFilter==='K5'">K5 Unsafe Skip / RLF</th>
                <th>Throughput/Loss</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="r in part5SummaryRows" :key="r.id">
                <th scope="row" :style="{color: r.color}">{{ r.label }}</th>
                <td v-if="p5ScenarioFilter==='ALL'||p5ScenarioFilter==='K1'">{{ r.k1 ? `${r.k1.rlfPct.mean.toFixed(1)}%` : '—' }}</td>
                <td v-if="p5ScenarioFilter==='ALL'||p5ScenarioFilter==='K1'">{{ r.k1 ? fmtDelay(r.k1.hoDelayMs) : '—' }}</td>
                <td v-if="p5ScenarioFilter==='ALL'||p5ScenarioFilter==='K2'">{{ r.k2 ? fmtCI(r.k2.pingPongPerMin) : '—' }}</td>
                <td v-if="p5ScenarioFilter==='ALL'||p5ScenarioFilter==='K3'">{{ r.k3 ? `${r.k3.handovers.mean.toFixed(2)} (${r.k3.shortStayHo?.mean?.toFixed(2) ?? 0})` : '—' }}</td>
                <td v-if="p5ScenarioFilter==='ALL'||p5ScenarioFilter==='K4'">{{ r.k4 ? r.k4.overloadPct.mean.toFixed(2) + '%' : '—' }}</td>
                <td v-if="p5ScenarioFilter==='ALL'||p5ScenarioFilter==='K5'">{{ r.k5 ? `${r.k5.unsafeSkipPct.mean.toFixed(1)}% / ${r.k5.rlfPct.mean.toFixed(1)}%` : '—' }}</td>
                <td class="noc-quiet">N/A</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <div class="noc-study-grid" v-if="part5HasData">
        <!-- Kiểm định thống kê -->
        <div class="noc-panel">
          <h3>Kiểm định thống kê phi tham số (ghép cặp {{ state.part5.evalSeeds }} seed)</h3>
          <div class="noc-scroll">
            <table class="noc-results-table">
              <thead><tr><th>Cặp kiểm định</th><th>Phép thử</th><th>p-value</th><th>Ý nghĩa (p &lt; 0.05)</th></tr></thead>
              <tbody>
                <tr v-for="st in part5StatRows" :key="st.name">
                  <th scope="row">{{ st.name }}</th>
                  <td>{{ st.test }}</td>
                  <td>{{ st.res?.pValue ?? '—' }}</td>
                  <td><strong :class="st.res?.significant ? 'Online' : 'Offline'">{{ st.res?.significant ? 'Có ý nghĩa' : 'Không' }}</strong></td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>

        <!-- 5.1 So sánh số handover -->
        <div class="noc-panel">
          <h3>5.1 — So sánh số Handover <small class="noc-quiet">(K3 · 5 m/s)</small></h3>
          <svg viewBox="0 0 560 250" class="noc-svg-box">
            <text x="16" y="114" transform="rotate(-90 16 114)" text-anchor="middle" fill="#9fb2cb" font-size="10.5" font-weight="600">Số Handover (lần)</text>
            <g v-for="t in p5AllHoChart.yTicks" :key="'f51ay'+t.val">
              <line x1="68" :y1="t.y" x2="536" :y2="t.y" stroke="#1f3047" stroke-dasharray="3 3"/>
              <text x="62" :y="t.y+4" text-anchor="end" fill="#9fb2cb" font-size="10">{{ t.label }}</text>
            </g>
            <line x1="68" y1="32" x2="68" y2="196" stroke="#3b5370"/>
            <line x1="68" y1="196" x2="536" y2="196" stroke="#3b5370"/>
            <g v-for="b in p5AllHoChart.bars" :key="'f51ab'+b.id">
              <rect :x="b.x" :y="b.y" :width="b.w" :height="b.h" :fill="b.color" rx="3"/>
              <text :x="b.x+b.w/2" :y="b.y-5" text-anchor="middle" fill="#e5edf9" font-size="9">{{ b.val }}</text>
              <text :x="b.x+b.w/2" y="212" text-anchor="middle" fill="#cfe0f5" font-size="9">{{ b.shortLabel }}</text>
            </g>
            <text x="302" y="236" text-anchor="middle" fill="#9fb2cb" font-size="10.5" font-weight="600">Phương pháp</text>
          </svg>
        </div>

        <!-- 5.2 So sánh RLF theo tốc độ K1 -->
        <div class="noc-panel">
          <h3>5.2 — So sánh RLF (%) theo tốc độ <small class="noc-quiet">(K1)</small></h3>
          <svg viewBox="0 0 560 250" class="noc-svg-box">
            <g transform="translate(72,14)">
              <line x1="0" y1="0" x2="14" y2="0" stroke="#68c9a6" stroke-width="2.2"/><text x="18" y="4" fill="#cfe0f5" font-size="10">A1 RSSI</text>
              <line x1="72" y1="0" x2="86" y2="0" stroke="#679de4" stroke-width="2.2"/><text x="90" y="4" fill="#cfe0f5" font-size="10">A2 TOPSIS</text>
              <line x1="154" y1="0" x2="168" y2="0" stroke="#e6b878" stroke-width="2.2"/><text x="172" y="4" fill="#cfe0f5" font-size="10">B1 SAW</text>
              <line x1="226" y1="0" x2="240" y2="0" stroke="#c084fc" stroke-width="2.4"/><text x="244" y="4" fill="#cfe0f5" font-size="10">B5 ARTS-SAW</text>
            </g>
            <text x="16" y="114" transform="rotate(-90 16 114)" text-anchor="middle" fill="#9fb2cb" font-size="10.5" font-weight="600">RLF (%)</text>
            <g v-for="t in makeTicks(0, 100, 4, 196, 32, '%')" :key="'f53y'+t.val">
              <line x1="68" :y1="t.y" x2="536" :y2="t.y" stroke="#1f3047" stroke-dasharray="3 3"/>
              <text x="62" :y="t.y+4" text-anchor="end" fill="#9fb2cb" font-size="10">{{ t.label }}</text>
            </g>
            <line x1="68" y1="32" x2="68" y2="196" stroke="#3b5370"/>
            <line x1="68" y1="196" x2="536" y2="196" stroke="#3b5370"/>
            <g v-for="ln in p5K1RlfLines" :key="'f53_'+ln.id">
              <polyline :points="ln.points" fill="none" :stroke="ln.color" stroke-width="2.3"/>
              <circle v-for="pt in ln.pts" :key="pt.sp" :cx="pt.x" :cy="pt.y" r="3.8" :fill="ln.color"/>
            </g>
            <text x="120" y="212" text-anchor="middle" fill="#cfe0f5" font-size="10.5">2 m/s</text>
            <text x="302" y="212" text-anchor="middle" fill="#cfe0f5" font-size="10.5">5 m/s</text>
            <text x="484" y="212" text-anchor="middle" fill="#cfe0f5" font-size="10.5">10 m/s</text>
            <text x="302" y="236" text-anchor="middle" fill="#9fb2cb" font-size="10.5" font-weight="600">Vận tốc UAV (m/s)</text>
          </svg>
        </div>

        <!-- 5.3 So sánh Ping-pong K2 -->
        <div class="noc-panel">
          <h3>5.3 — So sánh Ping-pong <small class="noc-quiet">(K2 · 2 m/s)</small></h3>
          <svg viewBox="0 0 560 250" class="noc-svg-box">
            <text x="16" y="114" transform="rotate(-90 16 114)" text-anchor="middle" fill="#9fb2cb" font-size="10.5" font-weight="600">Ping-pong (lần/phút)</text>
            <g v-for="t in p5K2Chart.yTicks" :key="'f52y'+t.val">
              <line x1="68" :y1="t.y" x2="536" :y2="t.y" stroke="#1f3047" stroke-dasharray="3 3"/>
              <text x="62" :y="t.y+4" text-anchor="end" fill="#9fb2cb" font-size="10">{{ t.label }}</text>
            </g>
            <line x1="68" y1="32" x2="68" y2="196" stroke="#3b5370"/>
            <line x1="68" y1="196" x2="536" y2="196" stroke="#3b5370"/>
            <g v-for="b in p5K2Chart.bars" :key="'f52b'+b.id">
              <rect :x="b.x" :y="b.y" :width="b.w" :height="b.h" :fill="b.color" rx="3"/>
              <text :x="b.x+b.w/2" :y="b.y-5" text-anchor="middle" fill="#e5edf9" font-size="9">{{ b.val }}</text>
              <text :x="b.x+b.w/2" y="212" text-anchor="middle" fill="#cfe0f5" font-size="9">{{ b.shortLabel }}</text>
            </g>
            <text x="302" y="236" text-anchor="middle" fill="#9fb2cb" font-size="10.5" font-weight="600">Thuật toán &amp; Biến thể</text>
          </svg>
        </div>

        <!-- 5.4 So sánh độ trễ handover -->
        <div class="noc-panel">
          <h3>5.4 — So sánh Độ trễ Handover <small class="noc-quiet">(K1 · 10 m/s)</small></h3>
          <svg viewBox="0 0 560 250" class="noc-svg-box">
            <text x="16" y="114" transform="rotate(-90 16 114)" text-anchor="middle" fill="#9fb2cb" font-size="10.5" font-weight="600">Độ trễ HO (ms)</text>
            <g v-for="t in p5DelayChart.yTicks" :key="'f54dy'+t.val">
              <line x1="68" :y1="t.y" x2="536" :y2="t.y" stroke="#1f3047" stroke-dasharray="3 3"/>
              <text x="62" :y="t.y+4" text-anchor="end" fill="#9fb2cb" font-size="10">{{ t.label }}</text>
            </g>
            <line x1="68" y1="32" x2="68" y2="196" stroke="#3b5370"/>
            <line x1="68" y1="196" x2="536" y2="196" stroke="#3b5370"/>
            <g v-for="b in p5DelayChart.bars" :key="'f54db'+b.id">
              <rect :x="b.x" :y="b.y" :width="b.w" :height="b.h" :fill="b.color" rx="3"/>
              <text :x="b.x+b.w/2" :y="b.y-5" text-anchor="middle" fill="#e5edf9" font-size="9">{{ b.val }}</text>
              <text :x="b.x+b.w/2" y="212" text-anchor="middle" fill="#cfe0f5" font-size="9">{{ b.shortLabel }}</text>
            </g>
            <text x="302" y="236" text-anchor="middle" fill="#9fb2cb" font-size="10.5" font-weight="600">Phương pháp</text>
          </svg>
        </div>

        <!-- 5.5 CDF độ trễ handover -->
        <div class="noc-panel">
          <h3>5.5 — CDF Độ trễ Handover <small class="noc-quiet">(K1 · 10 m/s · B1–B5)</small></h3>
          <svg viewBox="0 0 560 250" class="noc-svg-box">
            <g transform="translate(72,14)">
              <line x1="0" y1="0" x2="14" y2="0" stroke="#e6b878" stroke-width="2.2"/><text x="18" y="4" fill="#cfe0f5" font-size="10">B1</text>
              <line x1="46" y1="0" x2="60" y2="0" stroke="#f59e0b" stroke-width="2.2"/><text x="64" y="4" fill="#cfe0f5" font-size="10">B2</text>
              <line x1="92" y1="0" x2="106" y2="0" stroke="#38bdf8" stroke-width="2.2"/><text x="110" y="4" fill="#cfe0f5" font-size="10">B3</text>
              <line x1="138" y1="0" x2="152" y2="0" stroke="#a78bfa" stroke-width="2.2"/><text x="156" y="4" fill="#cfe0f5" font-size="10">B4</text>
              <line x1="184" y1="0" x2="198" y2="0" stroke="#c084fc" stroke-width="2.4"/><text x="202" y="4" fill="#cfe0f5" font-size="10">B5 ARTS-SAW</text>
            </g>
            <text x="16" y="114" transform="rotate(-90 16 114)" text-anchor="middle" fill="#9fb2cb" font-size="10.5" font-weight="600">Xác suất tích lũy</text>
            <g v-for="t in makeTicks(0, 1, 4, 196, 32, '')" :key="'f54y'+t.val">
              <line x1="68" :y1="t.y" x2="536" :y2="t.y" stroke="#1f3047" stroke-dasharray="3 3"/>
              <text x="62" :y="t.y+4" text-anchor="end" fill="#9fb2cb" font-size="10">{{ t.label }}</text>
            </g>
            <g v-for="xt in makeXTicks(0, p5CdfMax, 4, 68, 536, '')" :key="'f54x'+xt.label">
              <line :x1="xt.x" y1="32" :x2="xt.x" y2="196" stroke="#172436"/>
              <text :x="xt.x" y="212" text-anchor="middle" fill="#9fb2cb" font-size="10">{{ xt.label }}</text>
            </g>
            <line x1="68" y1="32" x2="68" y2="196" stroke="#3b5370"/>
            <line x1="68" y1="196" x2="536" y2="196" stroke="#3b5370"/>
            <polyline v-for="c in p5CdfLines" :key="'f54_'+c.id" :points="c.points" fill="none" :stroke="c.color" stroke-width="2.3"/>
            <text x="302" y="236" text-anchor="middle" fill="#9fb2cb" font-size="10.5" font-weight="600">Delay (ms)</text>
          </svg>
        </div>

        <!-- 5.6 Tỷ lệ phục vụ gateway quá tải -->
        <div class="noc-panel">
          <h3>5.6 — Phục vụ gateway quá tải <small class="noc-quiet">(K4 · C tải 85% · 5 m/s)</small></h3>
          <svg viewBox="0 0 560 250" class="noc-svg-box">
            <text x="16" y="114" transform="rotate(-90 16 114)" text-anchor="middle" fill="#9fb2cb" font-size="10.5" font-weight="600">Overload Exposure (%)</text>
            <g v-for="t in makeTicks(0, 100, 4, 196, 32, '%')" :key="'f56y'+t.val">
              <line x1="68" :y1="t.y" x2="536" :y2="t.y" stroke="#1f3047" stroke-dasharray="3 3"/>
              <text x="62" :y="t.y+4" text-anchor="end" fill="#9fb2cb" font-size="10">{{ t.label }}</text>
            </g>
            <line x1="68" y1="32" x2="68" y2="196" stroke="#3b5370"/>
            <line x1="68" y1="196" x2="536" y2="196" stroke="#3b5370"/>
            <g v-for="b in p5K4OverloadChart" :key="'f56b'+b.id">
              <rect :x="b.x" :y="b.y" :width="b.w" :height="b.h" :fill="b.color" rx="3"/>
              <text :x="b.x+b.w/2" :y="b.y-5" text-anchor="middle" fill="#e5edf9" font-size="9">{{ b.val }}%</text>
              <text :x="b.x+b.w/2" y="212" text-anchor="middle" fill="#cfe0f5" font-size="9">{{ b.shortLabel }}</text>
            </g>
            <text x="302" y="236" text-anchor="middle" fill="#9fb2cb" font-size="10.5" font-weight="600">Thuật toán</text>
          </svg>
        </div>

        <!-- 5.7 So sánh HO thời gian lưu trú ngắn -->
        <div class="noc-panel">
          <h3>5.7 — HO thời gian lưu trú ngắn (&lt; 6s) <small class="noc-quiet">(K3 · 5 m/s)</small></h3>
          <svg viewBox="0 0 560 250" class="noc-svg-box">
            <text x="16" y="114" transform="rotate(-90 16 114)" text-anchor="middle" fill="#9fb2cb" font-size="10.5" font-weight="600">Short-Stay HO (lần)</text>
            <g v-for="t in p5ShortHoChart.yTicks" :key="'f57sy'+t.val">
              <line x1="68" :y1="t.y" x2="536" :y2="t.y" stroke="#1f3047" stroke-dasharray="3 3"/>
              <text x="62" :y="t.y+4" text-anchor="end" fill="#9fb2cb" font-size="10">{{ t.label }}</text>
            </g>
            <line x1="68" y1="32" x2="68" y2="196" stroke="#3b5370"/>
            <line x1="68" y1="196" x2="536" y2="196" stroke="#3b5370"/>
            <g v-for="b in p5ShortHoChart.bars" :key="'f57sb'+b.id">
              <rect :x="b.x" :y="b.y" :width="b.w" :height="b.h" :fill="b.color" rx="3"/>
              <text :x="b.x+b.w/2" :y="b.y-5" text-anchor="middle" fill="#e5edf9" font-size="9">{{ b.val }}</text>
              <text :x="b.x+b.w/2" y="212" text-anchor="middle" fill="#cfe0f5" font-size="9">{{ b.shortLabel }}</text>
            </g>
            <text x="302" y="236" text-anchor="middle" fill="#9fb2cb" font-size="10.5" font-weight="600">Phương pháp</text>
          </svg>
        </div>

        <!-- 5.8 Biểu đồ ablation B2–B5 -->
        <div class="noc-panel">
          <h3>5.8 — Ablation B2–B5 <small class="noc-quiet">(K3 · 5 m/s · Số HO)</small></h3>
          <svg viewBox="0 0 560 250" class="noc-svg-box">
            <text x="16" y="114" transform="rotate(-90 16 114)" text-anchor="middle" fill="#9fb2cb" font-size="10.5" font-weight="600">Số lần Handover</text>
            <g v-for="t in p5K3Chart.yTicks" :key="'f51y'+t.val">
              <line x1="68" :y1="t.y" x2="536" :y2="t.y" stroke="#1f3047" stroke-dasharray="3 3"/>
              <text x="62" :y="t.y+4" text-anchor="end" fill="#9fb2cb" font-size="10">{{ t.label }}</text>
            </g>
            <line x1="68" y1="32" x2="68" y2="196" stroke="#3b5370"/>
            <line x1="68" y1="196" x2="536" y2="196" stroke="#3b5370"/>
            <g v-for="b in p5K3Chart.bars" :key="'f51b'+b.id">
              <rect :x="b.x" :y="b.y" :width="b.w" :height="b.h" :fill="b.color" rx="3"/>
              <text :x="b.x+b.w/2" :y="b.y-5" text-anchor="middle" fill="#e5edf9" font-size="9.5">{{ b.val }}</text>
              <text :x="b.x+b.w/2" y="212" text-anchor="middle" fill="#cfe0f5" font-size="10">{{ b.shortLabel }}</text>
            </g>
            <text x="302" y="236" text-anchor="middle" fill="#9fb2cb" font-size="10.5" font-weight="600">Biến thể Ablation (B2–B5)</text>
          </svg>
        </div>

        <!-- 5.9 Gateway phục vụ theo thời gian (K5) -->
        <div class="noc-panel">
          <h3>5.9 — Gateway phục vụ theo thời gian <small class="noc-quiet">(K5 · 5 m/s · ARTS-SAW)</small></h3>
          <svg viewBox="0 0 560 250" class="noc-svg-box">
            <g transform="translate(72,14)">
              <line x1="0" y1="0" x2="18" y2="0" stroke="#c084fc" stroke-width="2.5"/><text x="22" y="4" fill="#cfe0f5" font-size="10">B5 ARTS-SAW (B mất x ∈ [15,42])</text>
            </g>
            <text x="16" y="114" transform="rotate(-90 16 114)" text-anchor="middle" fill="#9fb2cb" font-size="10.5" font-weight="600">Gateway phục vụ</text>
            <g v-for="xt in p5K5TimeTicks" :key="'f58x'+xt.label">
              <line :x1="xt.x" y1="32" :x2="xt.x" y2="196" stroke="#172436"/>
              <text :x="xt.x" y="212" text-anchor="middle" fill="#9fb2cb" font-size="10">{{ xt.label }}</text>
            </g>
            <line x1="68" y1="32" x2="68" y2="196" stroke="#3b5370"/>
            <line x1="68" y1="196" x2="536" y2="196" stroke="#3b5370"/>
            <text x="62" y="44" text-anchor="end" fill="#6ba5ff" font-size="11" font-weight="700">A</text>
            <text x="62" y="90" text-anchor="end" fill="#e6b878" font-size="11" font-weight="700">C</text>
            <text x="62" y="136" text-anchor="end" fill="#65d5ab" font-size="11" font-weight="700">B</text>
            <text x="62" y="182" text-anchor="end" fill="#ff7b72" font-size="10" font-weight="700">Off</text>
            <polyline :points="p5K5Timeline" fill="none" stroke="#c084fc" stroke-width="2.5"/>
            <text x="302" y="236" text-anchor="middle" fill="#9fb2cb" font-size="10.5" font-weight="600">Thời gian (s)</text>
          </svg>
        </div>

        <!-- 5.10 Kết quả kiểm tra an toàn tại K5 -->
        <div class="noc-panel">
          <h3>5.10 — Kiểm tra an toàn tại K5 <small class="noc-quiet">(Unsafe Skip % &amp; RLF % · 5 m/s)</small></h3>
          <svg viewBox="0 0 560 250" class="noc-svg-box">
            <g transform="translate(72,14)">
              <rect x="0" y="-5" width="10" height="10" fill="#f59e0b" rx="2"/><text x="14" y="4" fill="#cfe0f5" font-size="10">Unsafe Skip (%)</text>
              <rect x="122" y="-5" width="10" height="10" fill="#ef4444" rx="2"/><text x="136" y="4" fill="#cfe0f5" font-size="10">RLF (%)</text>
            </g>
            <text x="16" y="114" transform="rotate(-90 16 114)" text-anchor="middle" fill="#9fb2cb" font-size="10.5" font-weight="600">Tỷ lệ (%)</text>
            <g v-for="t in makeTicks(0, 100, 4, 196, 32, '%')" :key="'f510y'+t.val">
              <line x1="68" :y1="t.y" x2="536" :y2="t.y" stroke="#1f3047" stroke-dasharray="3 3"/>
              <text x="62" :y="t.y+4" text-anchor="end" fill="#9fb2cb" font-size="10">{{ t.label }}</text>
            </g>
            <line x1="68" y1="32" x2="68" y2="196" stroke="#3b5370"/>
            <line x1="68" y1="196" x2="536" y2="196" stroke="#3b5370"/>
            <g v-for="b in p5K5Chart" :key="'f510b'+b.id">
              <rect :x="b.x" :y="b.y" :width="b.w" :height="b.h" :fill="b.color" rx="2"/>
              <text v-if="b.groupLabel" :x="b.groupX" y="212" text-anchor="middle" fill="#cfe0f5" font-size="9">{{ b.groupLabel }}</text>
            </g>
            <text x="302" y="236" text-anchor="middle" fill="#9fb2cb" font-size="10.5" font-weight="600">Phương pháp (A1–A3, B1–B5)</text>
          </svg>
        </div>
      </div>

      <div class="noc-panel" v-if="part5HasData">
        <p style="margin:0;color:#cfe0f5;font-size:13px"><b>Kết luận dựa trên số liệu:</b> {{ part5Conclusion }}</p>
      </div>
    </div>
  </section>
</template>

<script>
export default {
  data() {
    return {
      state: { status: 'idle', recordings: {}, zones: [], buildings: [], part1: {}, part2: {}, part3: {}, part4: {}, part5: {} },
      activePart: 1,
      mapPreview: 'K1',
      threshRlf: 20,
      threshPp: 3,
      calibSeeds: 200,
      evalSeeds: 200,
      showParams: false,
      p1ScenarioFilter: 'ALL',
      p3ScenarioFilter: 'ALL',
      p4ScenarioFilter: 'ALL',
      p5ScenarioFilter: 'ALL'
    };
  },
  watch: {
    msg(m) {
      if (m && m.payload && typeof m.payload === 'object') {
        this.state = m.payload;
      }
    }
  },
  computed: {
    isRunning() { return this.state.status === 'running'; },
    progressPct() { return Number.isFinite(this.state.percent) ? this.state.percent : 0; },
    statusText() {
      return { idle: 'Sẵn sàng', running: 'Đang đo...', completed: 'Hoàn tất', stopped: 'Đã dừng', error: 'Lỗi: ' + (this.state.error || '') }[this.state.status] || 'Sẵn sàng';
    },
    statusClass() {
      if (this.state.status === 'running') return 'Stale';
      if (this.state.status === 'completed') return 'Online';
      if (this.state.status === 'error') return 'Offline';
      return 'Unknown';
    },
    recordingList() { return Object.values(this.state.recordings || {}); },
    previewRouteSpec() {
      const specs = {
        K1: { title: 'K1 · Handover thông thường (A → B)', speeds: '2, 5, 10 m/s', waypoints: [[5, 0, 10], [55, 0, 10]], note: 'Đánh giá RLF, độ trễ HO theo tốc độ.' },
        K2: { title: 'K2 · Ping-pong tại biên x = 30 m', speeds: '2 m/s', waypoints: [[25, 0, 10], [35, 0, 10], [25, 0, 10], [35, 0, 10]], note: 'Dao động quanh biên A/B đo tỷ lệ Ping-pong.' },
        K3: { title: 'K3 · Thời gian lưu ngắn (A → C → B · 3D NLoS)', speeds: '2, 5, 10 m/s', waypoints: [[5, -15, 10], [55, -15, 10]], note: 'Lướt qua vùng phủ C với 3D Ray-AABB NLoS (-15 dB).' },
        K4: { title: 'K4 · Quỹ đạo K3 + Tải tổng hợp C (0–95%)', speeds: '5, 10 m/s', waypoints: [[5, -15, 10], [55, -15, 10]], syntheticLoad: { C: 0.85 }, note: 'Sử dụng quỹ đạo K3 kết hợp tải tổng hợp ở C (không phải lượt bay thực tế độc lập).' },
        K5: { title: 'K5 · Quỹ đạo K3 + Mất khả dụng B (Safety Guard)', speeds: '5, 10 m/s', waypoints: [[5, -15, 10], [55, -15, 10]], note: 'Sử dụng quỹ đạo K3 kết hợp sự cố B mất ở x ∈ [15, 42] m để kiểm tra an toàn Skip.' }
      };
      return specs[this.mapPreview] || specs.K1;
    },
    routeMap() {
      const zones = this.state.zones || [];
      const buildings = this.state.buildings || [];
      const spec = this.previewRouteSpec;
      const wps = spec.waypoints || [];
      const gwColors = { A: '#6ba5ff', B: '#65d5ab', C: '#e6b878' };
      const scale = 3.5;
      const ox = 215, oy = 115;
      const toX = x => ox + x * scale;
      const toY = y => oy - y * scale;
      const synthLoad = spec.syntheticLoad || {};
      const mappedZones = zones.map(g => ({
        id: g.id, cx: toX(g.antenna_position_m.x), cy: toY(g.antenna_position_m.y),
        r: g.coverage_radius_m * scale, color: gwColors[g.id] || '#6ba5ff',
        overloaded: (synthLoad[g.id] || 0) >= 0.7, label: synthLoad[g.id] ? `${g.id} (${Math.round(synthLoad[g.id]*100)}%)` : g.id
      }));
      const mappedBuildings = buildings.map(b => ({
        name: b.name, height: b.height, x: toX(b.minX), y: toY(b.maxY),
        w: Math.max(2, (b.maxX - b.minX) * scale), h: Math.max(2, (b.maxY - b.minY) * scale)
      }));
      const mappedWps = wps.map((wp, i) => ({
        idx: i + 1, wx: wp[0], wy: wp[1], wz: wp[2], x: toX(wp[0]), y: toY(wp[1]),
        isStart: i === 0, isEnd: i === wps.length - 1
      }));
      const segments = [];
      for (let i = 0; i < mappedWps.length - 1; i++) {
        segments.push({ x1: mappedWps[i].x, y1: mappedWps[i].y, x2: mappedWps[i+1].x, y2: mappedWps[i+1].y });
      }
      return { zones: mappedZones, buildings: mappedBuildings, waypoints: mappedWps, segments };
    },
    part1HasData() { return Object.keys(this.state.part1?.k1 || {}).length > 0; },
    part1TableRows() {
      const p1 = this.state.part1 || {};
      const f = this.p1ScenarioFilter;
      const out = [];
      if (f === 'ALL' || f === 'K1') {
        for (const sp of [2, 5, 10]) {
          for (const m of ['rssi', 'saw', 'topsis']) {
            if (p1.k1?.[`${m}|${sp}`]) out.push({ key: `k1_${sp}_${m}`, scen: `K1 (${sp} m/s)`, method: m, data: p1.k1[`${m}|${sp}`] });
          }
        }
      }
      if (f === 'ALL' || f === 'K2') {
        for (const m of ['rssi', 'saw', 'topsis']) {
          if (p1.k2?.[m]) out.push({ key: `k2_${m}`, scen: 'K2 (2 m/s)', method: m, data: p1.k2[m] });
        }
      }
      if (f === 'ALL' || f === 'K3') {
        for (const sp of [2, 5, 10]) {
          for (const m of ['rssi', 'saw', 'topsis']) {
            if (p1.k3?.[`${m}|${sp}`]) out.push({ key: `k3_${sp}_${m}`, scen: `K3 (${sp} m/s)`, method: m, data: p1.k3[`${m}|${sp}`] });
          }
        }
      }
      if (f === 'ALL' || f === 'K4') {
        for (const m of ['rssi', 'saw', 'topsis']) {
          if (p1.k4?.[m]) out.push({ key: `k4_${m}`, scen: 'K4 (5 m/s · C=85%)', method: m, data: p1.k4[m] });
        }
      }
      return out;
    },
    part1Conclusion() {
      const k2 = this.state.part1?.k2 || {};
      const k4 = this.state.part1?.k4 || {};
      const rr = this.state.part1?.rankReversal;
      const pp = ['rssi', 'saw', 'topsis'].map(m => `${m.toUpperCase()}=${k2[m]?.pingPongPerMin?.mean?.toFixed(2) ?? '—'}`).join(', ');
      const ov = ['rssi', 'saw', 'topsis'].map(m => `${m.toUpperCase()}=${k4[m]?.overloadPct?.mean?.toFixed(1) ?? '—'}%`).join(', ');
      const rrTxt = rr ? `Rank reversal trên K3: SAW=${rr.sawReversalPct}%, TOPSIS=${rr.topsisReversalPct}%.` : '';
      return `Khi H=0, TTT=0: Ping-pong tại K2 (${pp} lần/phút); Tỷ lệ phục vụ quá tải tại K4 C=85% (${ov}). ${rrTxt}`;
    },
    p1HoChart() {
      const p1 = this.state.part1 || {};
      const groups = [
        { map: 'k1', sp: 2, label: 'K1·2' }, { map: 'k1', sp: 5, label: 'K1·5' }, { map: 'k1', sp: 10, label: 'K1·10' },
        { map: 'k3', sp: 2, label: 'K3·2' }, { map: 'k3', sp: 5, label: 'K3·5' }, { map: 'k3', sp: 10, label: 'K3·10' }
      ];
      const vals = [];
      groups.forEach(g => ['rssi', 'saw', 'topsis'].forEach(m => vals.push(p1[g.map]?.[`${m}|${g.sp}`]?.handovers?.mean || 0)));
      const maxVal = Math.max(2, ...vals) * 1.18;
      const yTicks = this.makeTicks(0, maxVal, 4, 196, 32, '');
      const bars = [];
      groups.forEach((g, gi) => {
        ['rssi', 'saw', 'topsis'].forEach((m, mi) => {
          const val = p1[g.map]?.[`${m}|${g.sp}`]?.handovers?.mean || 0;
          const y = this.yOfRange(val, 0, maxVal, 196, 32);
          bars.push({
            id: `${g.map}_${g.sp}_${m}`, x: 76 + gi * 76 + mi * 20, w: 16, y, h: Math.max(2, 196 - y),
            color: this.methodColor(m), val: val.toFixed(1), groupLabel: mi === 1 ? g.label : null, groupX: 76 + gi * 76 + 26
          });
        });
      });
      return { yTicks, bars };
    },
    p1RlfLines() {
      const p1 = this.state.part1 || {};
      const xs = { 2: 120, 5: 302, 10: 484 };
      const out = [];
      for (const [map, dash] of [['k1', ''], ['k3', '5 4']]) {
        for (const m of ['rssi', 'saw', 'topsis']) {
          const pts = [2, 5, 10].map(sp => {
            const val = p1[map]?.[`${m}|${sp}`]?.rlfPct?.mean ?? 0;
            return { sp, x: xs[sp], y: this.yOfRange(val, 0, 100, 196, 32) };
          });
          out.push({ id: `${map}_${m}`, color: this.methodColor(m), dash, pts, points: pts.map(p => `${p.x},${p.y.toFixed(1)}`).join(' ') });
        }
      }
      return out;
    },
    p1K2Chart() {
      const k2 = this.state.part1?.k2 || {};
      const rows = ['rssi', 'saw', 'topsis'].map(m => ({ m, st: k2[m]?.pingPongPerMin || { mean: 0, ci95: 0 } }));
      const maxVal = Math.max(5, ...rows.map(r => (r.st.mean || 0) + (r.st.ci95 || 0))) * 1.22;
      const yTicks = this.makeTicks(0, maxVal, 4, 196, 32, '');
      const bars = rows.map((r, i) => {
        const y = this.yOfRange(r.st.mean, 0, maxVal, 196, 32);
        return {
          id: r.m, label: r.m.toUpperCase(), color: this.methodColor(r.m),
          x: 118 + i * 142, w: 66, y, h: Math.max(2, 196 - y), val: (r.st.mean ?? 0).toFixed(2),
          errTop: this.yOfRange((r.st.mean || 0) + (r.st.ci95 || 0), 0, maxVal, 196, 32),
          errBot: this.yOfRange(Math.max(0, (r.st.mean || 0) - (r.st.ci95 || 0)), 0, maxVal, 196, 32)
        };
      });
      return { yTicks, bars };
    },
    p1LoadTicks() { return [0, 25, 50, 75, 85, 95].map(l => ({ x: 68 + (l / 95) * 468, label: `${l}%` })); },
    p1K4SweepLines() {
      const sw = this.state.part1?.k4Sweep || {};
      const loads = [0, 25, 50, 75, 85, 95];
      return ['rssi', 'saw', 'topsis'].map(m => {
        const points = loads.map(l => {
          const x = 68 + (l / 95) * 468;
          const val = sw[`${m}|${l}`]?.overloadPct?.mean ?? 0;
          return `${x.toFixed(1)},${this.yOfRange(val, 0, 100, 196, 32).toFixed(1)}`;
        }).join(' ');
        return { id: m, color: this.methodColor(m), points };
      });
    },
    p1K3TimeTicks() { return this.traceTimeTicks(this.state.part1?.k3?.['saw|5']?.sampleTrace || [], 68, 504); },
    p1K3ScoreLines() {
      const k3 = this.state.part1?.k3 || {};
      const trSaw = k3['saw|5']?.sampleTrace || [];
      const trTop = k3['topsis|5']?.sampleTrace || [];
      const trRssi = k3['rssi|5']?.sampleTrace || trSaw;
      const toScorePts = (tr, gw) => {
        if (!tr.length) return '';
        const maxT = Math.max(1, tr[tr.length - 1].tSec);
        return tr.map(p => `${(68 + (p.tSec / maxT) * 436).toFixed(1)},${this.yOfRange(p.scores?.[gw] ?? 0, 0, 1, 196, 32).toFixed(1)}`).join(' ');
      };
      const toRssiPts = (tr) => {
        if (!tr.length) return '';
        const maxT = Math.max(1, tr[tr.length - 1].tSec);
        return tr.map(p => `${(68 + (p.tSec / maxT) * 436).toFixed(1)},${this.yOfRange(p.rssiC ?? -95, -95, -45, 196, 32).toFixed(1)}`).join(' ');
      };
      return { sawC: toScorePts(trSaw, 'C'), topsisC: toScorePts(trTop, 'C'), rssiC: toRssiPts(trRssi) };
    },
    p1K4TimeTicks() { return this.traceTimeTicks(this.state.part1?.k4?.rssi?.sampleTrace || [], 68, 536); },
    p1K4Timeline() {
      const k4 = this.state.part1?.k4 || {};
      const specs = [
        { id: 'rssi', label: 'RSSI', yTop: 36, yBot: 74 },
        { id: 'saw', label: 'SAW', yTop: 90, yBot: 128 },
        { id: 'topsis', label: 'TOPSIS', yTop: 144, yBot: 182 }
      ];
      return specs.map(sp => ({
        ...sp, yMid: (sp.yTop + sp.yBot) / 2 + 4, color: this.methodColor(sp.id),
        points: this.gwTimelinePoints(k4[sp.id]?.sampleTrace || [], 68, 536, sp.yTop, sp.yBot)
      }));
    },
    part2HasData() { return Object.keys(this.state.part2?.cells || {}).length > 0; },
    part2TableRows() { return Object.values(this.state.part2?.cells || {}); },
    part2SafeCount() { return this.part2TableRows.filter(c => c.feasible).length; },
    part2Heatmaps() {
      const cells = this.state.part2?.cells || {};
      const get = (h, t) => cells[`${h}|${t}`];
      const all = Object.values(cells);
      const maxPp = Math.max(1, ...all.map(c => c.pingPongPerMin || 0));
      const maxDel = Math.max(100, ...all.map(c => c.k1DelayMs || 0));
      const maxHo = Math.max(1, ...all.map(c => c.handovers || 0));
      return [
        {
          id: 'hm_rlf', title: '2.1 — Heatmap RLF (% · K1 xấu nhất)',
          cellText: (h, t) => get(h, t) ? get(h, t).worstRlfPct.toFixed(1) + '%' : '—',
          cellStyle: (h, t) => ({ background: this.heatColor((get(h, t)?.worstRlfPct ?? 0) / 100) })
        },
        {
          id: 'hm_pp', title: '2.2 — Heatmap Ping-pong (lần/phút · K2)',
          cellText: (h, t) => get(h, t) ? get(h, t).pingPongPerMin.toFixed(2) : '—',
          cellStyle: (h, t) => ({ background: this.heatColor((get(h, t)?.pingPongPerMin ?? 0) / maxPp) })
        },
        {
          id: 'hm_del', title: '2.3 — Heatmap Độ trễ HO (ms · K1 10 m/s)',
          cellText: (h, t) => get(h, t) ? (get(h, t).k1DelayMs !== null ? Math.round(get(h, t).k1DelayMs) : 'N/A') : '—',
          cellStyle: (h, t) => ({ background: this.heatColor((get(h, t)?.k1DelayMs ?? 0) / maxDel) })
        },
        {
          id: 'hm_ho', title: '2.4 — Heatmap Số Handover (K1 5 m/s)',
          cellText: (h, t) => get(h, t) ? (get(h, t).handovers ?? 0).toFixed(2) : '—',
          cellStyle: (h, t) => ({ background: this.heatColor((get(h, t)?.handovers ?? 0) / maxHo) })
        },
        {
          id: 'hm_ok', title: '2.5 — Heatmap Miền khả thi (Đạt / Loại)',
          cellText: (h, t) => {
            const c = get(h, t);
            if (!c) return '—';
            const sel = this.state.part2?.selected;
            const star = (sel && sel.h === h && sel.ttt === t) ? ' ★' : '';
            return (c.feasible ? 'Đạt' : 'Loại') + star;
          },
          cellStyle: (h, t) => {
            const c = get(h, t);
            if (!c) return {};
            const sel = this.state.part2?.selected;
            if (sel && sel.h === h && sel.ttt === t) return { background: 'rgba(192,132,252,0.45)', fontWeight: '700' };
            return { background: c.feasible ? 'rgba(34,197,94,0.3)' : 'rgba(239,68,68,0.18)' };
          }
        }
      ];
    },
    part3HasData() { return Object.keys(this.state.part3?.k1 || {}).length > 0; },
    part3TableRows() {
      const p3 = this.state.part3 || {};
      const f = this.p3ScenarioFilter;
      const modes = [
        { id: 't1_fixed', label: 'T1 · Fixed TTT', color: '#e6b878' },
        { id: 't2_speed', label: 'T2 · Speed-Adaptive', color: '#38bdf8' },
        { id: 't3_rt', label: 'T3 · RT-Adaptive', color: '#c084fc' }
      ];
      const out = [];
      if (f === 'ALL' || f === 'K1') {
        for (const sp of [2, 5, 10]) {
          for (const m of modes) {
            if (p3.k1?.[`${m.id}|${sp}`]) out.push({ key: `p3k1_${sp}_${m.id}`, scen: `K1 (${sp} m/s)`, ...m, data: p3.k1[`${m.id}|${sp}`] });
          }
        }
      }
      if (f === 'ALL' || f === 'K2') {
        for (const m of modes) {
          if (p3.k2?.[m.id]) out.push({ key: `p3k2_${m.id}`, scen: 'K2 (2 m/s)', ...m, data: p3.k2[m.id] });
        }
      }
      if (f === 'ALL' || f === 'K3') {
        for (const sp of [2, 5, 10]) {
          for (const m of modes) {
            if (p3.k3?.[`${m.id}|${sp}`]) out.push({ key: `p3k3_${sp}_${m.id}`, scen: `K3 (${sp} m/s)`, ...m, data: p3.k3[`${m.id}|${sp}`] });
          }
        }
      }
      return out;
    },
    part3Conclusion() {
      const p3 = this.state.part3 || {};
      const d = ['t1_fixed', 't2_speed', 't3_rt'].map(id => `${id.toUpperCase()}=${p3.k1?.[`${id}|10`]?.hoDelayMs?.mean ?? 'N/A'}ms`).join(', ');
      const rlf = ['t1_fixed', 't2_speed', 't3_rt'].map(id => `${id.toUpperCase()}=${p3.k1?.[`${id}|10`]?.rlfPct?.mean ?? 'N/A'}%`).join(', ');
      return `Tại K1 10 m/s (SAW 3c, H=${p3.hBase}, TTT_base=${p3.tttBase} ms): Độ trễ HO (${d}); RLF (${rlf}).`;
    },
    p3DelayChart() {
      const k1 = this.state.part3?.k1 || {};
      const modes = [{ id: 't1_fixed', color: '#e6b878' }, { id: 't2_speed', color: '#38bdf8' }, { id: 't3_rt', color: '#c084fc' }];
      const vals = [];
      [2, 5, 10].forEach(sp => modes.forEach(m => vals.push(k1[`${m.id}|${sp}`]?.hoDelayMs?.mean || 0)));
      const maxVal = Math.max(300, ...vals) * 1.15;
      const yTicks = this.makeTicks(0, maxVal, 4, 196, 32, '');
      const bars = [];
      [2, 5, 10].forEach((sp, gi) => {
        modes.forEach((m, mi) => {
          const val = k1[`${m.id}|${sp}`]?.hoDelayMs?.mean;
          const y = this.yOfRange(val ?? 0, 0, maxVal, 196, 32);
          bars.push({
            id: `${sp}_${m.id}`, x: 84 + gi * 154 + mi * 38, w: 30, y, h: val !== null && val !== undefined ? Math.max(2, 196 - y) : 0,
            color: m.color, val: val !== null && val !== undefined ? Math.round(val) : 'N/A', groupLabel: mi === 1 ? `${sp} m/s` : null, groupX: 84 + gi * 154 + 52
          });
        });
      });
      return { yTicks, bars };
    },
    p3RlfLines() {
      const k1 = this.state.part3?.k1 || {};
      const xs = { 2: 120, 5: 302, 10: 484 };
      return [
        { id: 't1_fixed', color: '#e6b878' },
        { id: 't2_speed', color: '#38bdf8' },
        { id: 't3_rt', color: '#c084fc' }
      ].map(m => {
        const pts = [2, 5, 10].map(sp => ({ sp, x: xs[sp], y: this.yOfRange(k1[`${m.id}|${sp}`]?.rlfPct?.mean ?? 0, 0, 100, 196, 32) }));
        return { ...m, pts, points: pts.map(p => `${p.x},${p.y.toFixed(1)}`).join(' ') };
      });
    },
    p3HoChart() {
      const p3 = this.state.part3 || {};
      const groups = [
        { map: 'k1', sp: 2, label: 'K1·2' }, { map: 'k1', sp: 5, label: 'K1·5' }, { map: 'k1', sp: 10, label: 'K1·10' },
        { map: 'k3', sp: 2, label: 'K3·2' }, { map: 'k3', sp: 5, label: 'K3·5' }, { map: 'k3', sp: 10, label: 'K3·10' }
      ];
      const modes = [{ id: 't1_fixed', color: '#e6b878' }, { id: 't2_speed', color: '#38bdf8' }, { id: 't3_rt', color: '#c084fc' }];
      const vals = [];
      groups.forEach(g => modes.forEach(m => vals.push(p3[g.map]?.[`${m.id}|${g.sp}`]?.handovers?.mean || 0)));
      const maxVal = Math.max(2, ...vals) * 1.18;
      const yTicks = this.makeTicks(0, maxVal, 4, 196, 32, '');
      const bars = [];
      groups.forEach((g, gi) => {
        modes.forEach((m, mi) => {
          const val = p3[g.map]?.[`${m.id}|${g.sp}`]?.handovers?.mean || 0;
          const y = this.yOfRange(val, 0, maxVal, 196, 32);
          bars.push({
            id: `${g.map}_${g.sp}_${m.id}`, x: 76 + gi * 76 + mi * 20, w: 16, y, h: Math.max(2, 196 - y),
            color: m.color, val: val.toFixed(1), groupLabel: mi === 1 ? g.label : null, groupX: 76 + gi * 76 + 26
          });
        });
      });
      return { yTicks, bars };
    },
    p3CdfMax() {
      const k1 = this.state.part3?.k1 || {};
      let maxX = 400;
      for (const m of ['t1_fixed', 't2_speed', 't3_rt']) {
        const cdf = k1[`${m}|10`]?.delayCdf || [];
        if (cdf.length) maxX = Math.max(maxX, cdf[cdf.length - 1].x);
      }
      return Math.round(maxX);
    },
    p3CdfLines() {
      const k1 = this.state.part3?.k1 || {};
      const maxX = Math.max(100, this.p3CdfMax);
      return [{ id: 't1_fixed', color: '#e6b878' }, { id: 't2_speed', color: '#38bdf8' }, { id: 't3_rt', color: '#c084fc' }].map(m => {
        const cdf = k1[`${m.id}|10`]?.delayCdf || [];
        return { ...m, points: cdf.map(pt => `${(68 + (pt.x / maxX) * 468).toFixed(1)},${this.yOfRange(pt.cdf, 0, 1, 196, 32).toFixed(1)}`).join(' ') };
      });
    },
    p3RlfPp() {
      const p3 = this.state.part3 || {};
      const modes = [{ id: 't1_fixed', label: 'T1', color: '#e6b878' }, { id: 't2_speed', label: 'T2', color: '#38bdf8' }, { id: 't3_rt', label: 'T3', color: '#c084fc' }];
      const maxPp = Math.max(4, ...modes.map(m => p3.k2?.[m.id]?.pingPongPerMin?.mean || 0)) * 1.15;
      const ppTicks = this.makeTicks(0, maxPp, 4, 196, 32, '');
      const ppBars = modes.map((m, i) => {
        const v = p3.k2?.[m.id]?.pingPongPerMin?.mean ?? 0;
        const y = this.yOfRange(v, 0, maxPp, 196, 32);
        return { id: m.id, label: m.label, color: m.color, x: 118 + i * 142, w: 66, y, h: Math.max(2, 196 - y), val: v.toFixed(2) };
      });
      return { ppTicks, ppBars };
    },
    p3TimeTicks() { return this.traceTimeTicks(this.state.part3?.k1?.['t3_rt|10']?.sampleTrace || [], 68, 504); },
    p3TimeSeries() {
      const tr = this.state.part3?.k1?.['t3_rt|10']?.sampleTrace || [];
      if (!tr.length) return { ttt: '', rt: '' };
      const maxT = Math.max(1, tr[tr.length - 1].tSec);
      return {
        ttt: tr.map(p => `${(68 + (p.tSec / maxT) * 436).toFixed(1)},${this.yOfRange(p.effectiveTttMs, 0, 700, 196, 32).toFixed(1)}`).join(' '),
        rt: tr.map(p => `${(68 + (p.tSec / maxT) * 436).toFixed(1)},${this.yOfRange(p.rtCurr, 0, 15, 196, 32).toFixed(1)}`).join(' ')
      };
    },
    part4HasData() { return Object.keys(this.state.part4?.k3 || {}).length > 0; },
    p4ScatterPts() {
      const acc = this.state.part4?.rtAccuracy?.K3_5ms || this.state.part4?.rtAccuracy?.K1_5ms;
      if (!acc || !acc.scatter) return [];
      return acc.scatter.map(pt => ({ x: 68 + (Math.min(20, pt.rtTrue) / 20) * 468, y: this.yOfRange(Math.min(20, pt.rtPred), 0, 20, 196, 32) }));
    },
    p4K3Chart() { return this.buildS14BarChart('handovers', 2.5); },
    p4ShortHoChart() { return this.buildS14BarChart('shortStayHo', 1.5); },
    p4LoadTicks() { return [0, 25, 50, 75, 85, 95].map(l => ({ x: 68 + (l / 95) * 468, label: `${l}%` })); },
    p4K4SweepLines() {
      const sw = this.state.part4?.k4Sweep || {};
      const loads = [0, 25, 50, 75, 85, 95];
      return [{ id: 's1', color: '#68c9a6' }, { id: 's2', color: '#e6b878' }, { id: 's3', color: '#38bdf8' }, { id: 's4', color: '#c084fc' }].map(v => ({
        ...v, points: loads.map(l => `${(68 + (l / 95) * 468).toFixed(1)},${this.yOfRange(sw[`${v.id}|${l}`]?.overloadPct?.mean ?? 0, 0, 100, 196, 32).toFixed(1)}`).join(' ')
      }));
    },
    p4K3TimeTicks() { return this.traceTimeTicks(this.state.part4?.k3?.['s1|5']?.sampleTrace || [], 76, 796); },
    p4K3Timeline() {
      const k3 = this.state.part4?.k3 || {};
      const specs = [
        { id: 's1', label: 'S1', color: '#68c9a6', yTop: 32, yBot: 60 },
        { id: 's2', label: 'S2', color: '#e6b878', yTop: 70, yBot: 98 },
        { id: 's3', label: 'S3', color: '#38bdf8', yTop: 108, yBot: 136 },
        { id: 's4', label: 'S4', color: '#c084fc', yTop: 146, yBot: 174 }
      ];
      return specs.map(sp => ({ ...sp, yMid: (sp.yTop + sp.yBot) / 2 + 4, points: this.gwTimelinePoints(k3[`${sp.id}|5`]?.sampleTrace || [], 76, 796, sp.yTop, sp.yBot) }));
    },
    p4K5Chart() {
      const k5 = this.state.part4?.k5 || {};
      const bars = [];
      ['s1', 's2', 's3', 's4'].forEach((v, vi) => {
        const d = k5[`${v}|5`] || {};
        [{ id: 'unsafe', val: d.unsafeSkipPct?.mean ?? 0, color: '#f59e0b' }, { id: 'rlf', val: d.rlfPct?.mean ?? 0, color: '#ef4444' }].forEach((it, ii) => {
          const y = this.yOfRange(it.val, 0, 100, 196, 32);
          bars.push({ id: `${v}_${it.id}`, x: 88 + vi * 112 + ii * 38, w: 32, y, h: Math.max(2, 196 - y), color: it.color, val: Math.round(it.val), groupLabel: ii === 0 ? v.toUpperCase() : null, groupX: 88 + vi * 112 + 34 });
        });
      });
      return bars;
    },
    p4SensRtRows() { return Object.entries(this.state.part4?.sensitivity?.rtWeight || {}).map(([k, d]) => ({ k, d })); },
    p4SensSkipRows() { return Object.entries(this.state.part4?.sensitivity?.tSkipSec || {}).map(([k, d]) => ({ k, d })); },
    p4SensAlphaRows() { return Object.entries(this.state.part4?.sensitivity?.loadDiscountAlpha || {}).map(([k, d]) => ({ k, d })); },
    part4TableRows() {
      const p4 = this.state.part4 || {};
      const f = this.p4ScenarioFilter;
      const vars = [
        { id: 's1', label: 'S1 · SAW (2c ablation)', color: '#68c9a6' },
        { id: 's2', label: 'S2 · SAW + RT (3c)', color: '#e6b878' },
        { id: 's3', label: 'S3 · SAW + RT + Skip', color: '#38bdf8' },
        { id: 's4', label: 'S4 · SAW + RT + Load-Skip', color: '#c084fc' }
      ];
      const out = [];
      for (const [tag, scen, mapKey, sp] of [['K3', 'K3 (5 m/s)', 'k3', 5], ['K4', 'K4 (K3 + C=85%)', 'k4', 5], ['K5', 'K5 (K3 + Mất B)', 'k5', 5]]) {
        if (f !== 'ALL' && f !== tag) continue;
        for (const v of vars) {
          const d = p4[mapKey]?.[`${v.id}|${sp}`];
          if (d) out.push({ key: `${mapKey}_${v.id}`, scen, ...v, data: d });
        }
      }
      return out;
    },
    part4Conclusion() {
      const p4 = this.state.part4 || {};
      const hoS1 = p4.k3?.['s1|5']?.handovers?.mean ?? '—';
      const hoS4 = p4.k3?.['s4|5']?.handovers?.mean ?? '—';
      const ovS3 = p4.k4?.['s3|5']?.overloadPct?.mean ?? '—';
      const ovS4 = p4.k4?.['s4|5']?.overloadPct?.mean ?? '—';
      const rlfS4 = p4.k5?.['s4|5']?.rlfPct?.mean ?? '—';
      return `Trên K3 (5 m/s): HO giảm từ ${hoS1} (S1) xuống ${hoS4} (S4). Trên K4 (C=85%): Overload giảm từ ${ovS3}% (S3) xuống ${ovS4}% (S4). Trên K5 (Safety Guard): RLF của S4 là ${rlfS4}%.`;
    },
    part5HasData() { return Object.keys(this.state.part5?.k1 || {}).length > 0; },
    part5SummaryRows() {
      const p5 = this.state.part5 || {};
      const vars = [
        { id: 'rssi', label: 'A1 · RSSI + H/TTT', short: 'A1', color: '#68c9a6' },
        { id: 'topsis', label: 'A2 · TOPSIS 3c + H/TTT', short: 'A2', color: '#679de4' },
        { id: 'b1_saw', label: 'B1 · SAW 2c + H/TTT', short: 'B1', color: '#e6b878' },
        { id: 'b2_saw_rt', label: 'B2 · SAW 3c + H/TTT', short: 'B2', color: '#f59e0b' },
        { id: 'b3_saw_attt', label: 'B3 · SAW 3c + Adaptive TTT', short: 'B3', color: '#38bdf8' },
        { id: 'b4_saw_skip', label: 'B4 · SAW 3c + H/TTT + Skip', short: 'B4', color: '#a78bfa' },
        { id: 'b5_arts_saw', label: 'B5 · ARTS-SAW (Đề xuất)', short: 'B5', color: '#c084fc' },
        { id: 'arts_topsis', label: 'A3 · ARTS-TOPSIS 3c', short: 'A3', color: '#94a3b8' }
      ];
      return vars.map(v => ({
        ...v,
        k1: p5.k1?.[`${v.id}|10`],
        k2: p5.k2?.[v.id],
        k3: p5.k3?.[`${v.id}|5`],
        k4: p5.k4?.[`${v.id}|5`],
        k5: p5.k5?.[`${v.id}|5`]
      }));
    },
    part5StatRows() {
      const st = this.state.part5?.stats || {};
      return [
        { name: 'K1 (10 m/s) RLF: ARTS-SAW vs A1 RSSI', test: "McNemar's test", res: st.k1_rlf_vs_rssi },
        { name: 'K1 (10 m/s) Delay: ARTS-SAW vs B1 SAW 2c', test: 'Wilcoxon signed-rank', res: st.k1_delay_vs_saw },
        { name: 'K2 (2 m/s) PP/min: ARTS-SAW vs A1 RSSI', test: 'Wilcoxon signed-rank', res: st.k2_pp_vs_rssi },
        { name: 'K3 (5 m/s) HO Count: ARTS-SAW vs B1 SAW 2c', test: 'Wilcoxon signed-rank', res: st.k3_ho_vs_saw },
        { name: 'K4 (5 m/s) Overload: ARTS-SAW vs A1 RSSI', test: 'Wilcoxon signed-rank', res: st.k4_overload_vs_rssi }
      ];
    },
    p5AllHoChart() { return this.buildP5BarChart('k3', 5, 'handovers', 2.5); },
    p5DelayChart() { return this.buildP5BarChart('k1', 10, 'hoDelayMs', 300); },
    p5ShortHoChart() { return this.buildP5BarChart('k3', 5, 'shortStayHo', 1.5); },
    p5K4OverloadChart() { return this.buildP5BarChart('k4', 5, 'overloadPct', 100); },
    p5K3Chart() {
      const k3 = this.state.part5?.k3 || {};
      const vars = [
        { id: 'b2_saw_rt', shortLabel: 'B2', color: '#f59e0b' },
        { id: 'b3_saw_attt', shortLabel: 'B3', color: '#38bdf8' },
        { id: 'b4_saw_skip', shortLabel: 'B4', color: '#a78bfa' },
        { id: 'b5_arts_saw', shortLabel: 'B5 ARTS-SAW', color: '#c084fc' }
      ];
      const maxVal = Math.max(2.0, ...vars.map(v => k3[`${v.id}|5`]?.handovers?.mean || 0)) * 1.15;
      const yTicks = this.makeTicks(0, maxVal, 4, 196, 32, '');
      const bars = vars.map((v, i) => {
        const val = k3[`${v.id}|5`]?.handovers?.mean || 0;
        const y = this.yOfRange(val, 0, maxVal, 196, 32);
        return { ...v, x: 96 + i * 108, w: 58, y, h: Math.max(2, 196 - y), val: val.toFixed(2) };
      });
      return { yTicks, bars };
    },
    p5K2Chart() {
      const k2 = this.state.part5?.k2 || {};
      const vars = [
        { id: 'rssi', shortLabel: 'A1', color: '#68c9a6' },
        { id: 'topsis', shortLabel: 'A2', color: '#679de4' },
        { id: 'b1_saw', shortLabel: 'B1', color: '#e6b878' },
        { id: 'b2_saw_rt', shortLabel: 'B2', color: '#f59e0b' },
        { id: 'b3_saw_attt', shortLabel: 'B3', color: '#38bdf8' },
        { id: 'b4_saw_skip', shortLabel: 'B4', color: '#a78bfa' },
        { id: 'b5_arts_saw', shortLabel: 'B5', color: '#c084fc' },
        { id: 'arts_topsis', shortLabel: 'A3', color: '#94a3b8' }
      ];
      const maxVal = Math.max(4, ...vars.map(v => k2[v.id]?.pingPongPerMin?.mean || 0)) * 1.15;
      const yTicks = this.makeTicks(0, maxVal, 4, 196, 32, '');
      const bars = vars.map((v, i) => {
        const val = k2[v.id]?.pingPongPerMin?.mean || 0;
        const y = this.yOfRange(val, 0, maxVal, 196, 32);
        return { ...v, x: 76 + i * 57, w: 36, y, h: Math.max(2, 196 - y), val: val.toFixed(2) };
      });
      return { yTicks, bars };
    },
    p5K1RlfLines() {
      const k1 = this.state.part5?.k1 || {};
      const xs = { 2: 120, 5: 302, 10: 484 };
      return [{ id: 'rssi', color: '#68c9a6' }, { id: 'topsis', color: '#679de4' }, { id: 'b1_saw', color: '#e6b878' }, { id: 'b5_arts_saw', color: '#c084fc' }].map(m => {
        const pts = [2, 5, 10].map(sp => ({ sp, x: xs[sp], y: this.yOfRange(k1[`${m.id}|${sp}`]?.rlfPct?.mean ?? 0, 0, 100, 196, 32) }));
        return { ...m, pts, points: pts.map(p => `${p.x},${p.y.toFixed(1)}`).join(' ') };
      });
    },
    p5CdfMax() {
      const k1 = this.state.part5?.k1 || {};
      let maxX = 400;
      for (const id of ['b1_saw', 'b2_saw_rt', 'b3_saw_attt', 'b4_saw_skip', 'b5_arts_saw']) {
        const cdf = k1[`${id}|10`]?.delayCdf || [];
        if (cdf.length) maxX = Math.max(maxX, cdf[cdf.length - 1].x);
      }
      return Math.round(maxX);
    },
    p5CdfLines() {
      const k1 = this.state.part5?.k1 || {};
      const vars = [
        { id: 'b1_saw', color: '#e6b878' }, { id: 'b2_saw_rt', color: '#f59e0b' },
        { id: 'b3_saw_attt', color: '#38bdf8' }, { id: 'b4_saw_skip', color: '#a78bfa' }, { id: 'b5_arts_saw', color: '#c084fc' }
      ];
      const maxX = Math.max(100, this.p5CdfMax);
      return vars.map(v => ({
        ...v, points: (k1[`${v.id}|10`]?.delayCdf || []).map(pt => `${(68 + (pt.x / maxX) * 468).toFixed(1)},${this.yOfRange(pt.cdf, 0, 1, 196, 32).toFixed(1)}`).join(' ')
      }));
    },
    p5K5TimeTicks() { return this.traceTimeTicks(this.state.part5?.k5?.['b5_arts_saw|5']?.sampleTrace || [], 68, 536); },
    p5K5Timeline() { return this.gwTimelinePoints(this.state.part5?.k5?.['b5_arts_saw|5']?.sampleTrace || [], 68, 536, 40, 180); },
    p5K5Chart() {
      const k5 = this.state.part5?.k5 || {};
      const vars = ['rssi', 'topsis', 'b1_saw', 'b2_saw_rt', 'b3_saw_attt', 'b4_saw_skip', 'b5_arts_saw', 'arts_topsis'];
      const labels = ['A1', 'A2', 'B1', 'B2', 'B3', 'B4', 'B5', 'A3'];
      const bars = [];
      vars.forEach((v, vi) => {
        const d = k5[`${v}|5`] || {};
        [{ id: 'unsafe', val: d.unsafeSkipPct?.mean ?? 0, color: '#f59e0b' }, { id: 'rlf', val: d.rlfPct?.mean ?? 0, color: '#ef4444' }].forEach((it, ii) => {
          const y = this.yOfRange(it.val, 0, 100, 196, 32);
          bars.push({ id: `${v}_${it.id}`, x: 76 + vi * 57 + ii * 18, w: 15, y, h: Math.max(2, 196 - y), color: it.color, groupLabel: ii === 0 ? labels[vi] : null, groupX: 76 + vi * 57 + 16 });
        });
      });
      return bars;
    },
    part5Conclusion() {
      const p5 = this.state.part5 || {};
      const b5 = {
        rlf: p5.k1?.['b5_arts_saw|10']?.rlfPct?.mean ?? '—',
        del: p5.k1?.['b5_arts_saw|10']?.hoDelayMs?.mean ?? '—',
        pp: p5.k2?.b5_arts_saw?.pingPongPerMin?.mean ?? '—',
        ov: p5.k4?.['b5_arts_saw|5']?.overloadPct?.mean ?? '—',
        k5: p5.k5?.['b5_arts_saw|5']?.rlfPct?.mean ?? '—'
      };
      return `Trên tập seed đánh giá (${p5.evalSeedStart}..${p5.evalSeedEnd}), ARTS-SAW (B5) đạt: K1·10m/s RLF=${b5.rlf}%, Delay=${b5.del} ms; K2 PP=${b5.pp}/phút; K4 Overload=${b5.ov}%; K5 RLF=${b5.k5}%.`;
    }
  },
  methods: {
    sendCmd(action, extra = {}) { this.send({ payload: { action, ...extra } }); },
    methodColor(id) { return { rssi: '#68c9a6', saw: '#e6b878', topsis: '#679de4' }[id] || '#679de4'; },
    fmtCI(st) { return (!st || st.mean === null || !Number.isFinite(st.mean)) ? 'N/A' : `${st.mean.toFixed(2)} ± ${st.ci95.toFixed(2)}`; },
    fmtDelay(st) {
      if (!st || st.mean === null || !Number.isFinite(st.mean)) return `N/A (n=0)`;
      return `${st.mean.toFixed(1)} ± ${st.ci95.toFixed(1)} (n=${st.validCount ?? '?'})`;
    },
    buildS14BarChart(field, minMax) {
      const k3 = this.state.part4?.k3 || {};
      const vars = [{ id: 's1', color: '#68c9a6' }, { id: 's2', color: '#e6b878' }, { id: 's3', color: '#38bdf8' }, { id: 's4', color: '#c084fc' }];
      const vals = [];
      [2, 5, 10].forEach(sp => vars.forEach(v => vals.push(k3[`${v.id}|${sp}`]?.[field]?.mean || 0)));
      const maxVal = Math.max(minMax, ...vals) * 1.15;
      const yTicks = this.makeTicks(0, maxVal, 4, 196, 32, '');
      const bars = [];
      [2, 5, 10].forEach((sp, gi) => {
        vars.forEach((v, vi) => {
          const val = k3[`${v.id}|${sp}`]?.[field]?.mean || 0;
          const y = this.yOfRange(val, 0, maxVal, 196, 32);
          bars.push({ id: `${sp}_${v.id}`, x: 80 + gi * 156 + vi * 29, w: 23, y, h: Math.max(2, 196 - y), color: v.color, val: val.toFixed(1), groupLabel: vi === 1 ? `${sp} m/s` : null, groupX: 80 + gi * 156 + 55 });
        });
      });
      return { yTicks, bars };
    },
    buildP5BarChart(mapKey, sp, field, minMax) {
      const m = this.state.part5?.[mapKey] || {};
      const vars = [
        { id: 'rssi', shortLabel: 'A1', color: '#68c9a6' }, { id: 'topsis', shortLabel: 'A2', color: '#679de4' },
        { id: 'b1_saw', shortLabel: 'B1', color: '#e6b878' }, { id: 'b2_saw_rt', shortLabel: 'B2', color: '#f59e0b' },
        { id: 'b3_saw_attt', shortLabel: 'B3', color: '#38bdf8' }, { id: 'b4_saw_skip', shortLabel: 'B4', color: '#a78bfa' },
        { id: 'b5_arts_saw', shortLabel: 'B5', color: '#c084fc' }, { id: 'arts_topsis', shortLabel: 'A3', color: '#94a3b8' }
      ];
      const maxVal = Math.max(minMax, ...vars.map(v => {
        const key = mapKey === 'k2' ? v.id : `${v.id}|${sp}`;
        return m[key]?.[field]?.mean || 0;
      })) * 1.15;
      const yTicks = this.makeTicks(0, maxVal, 4, 196, 32, '');
      const bars = vars.map((v, i) => {
        const key = mapKey === 'k2' ? v.id : `${v.id}|${sp}`;
        const val = m[key]?.[field]?.mean ?? 0;
        const y = this.yOfRange(val, 0, maxVal, 196, 32);
        return { ...v, x: 76 + i * 57, w: 36, y, h: Math.max(2, 196 - y), val: val >= 10 ? Math.round(val) : val.toFixed(2) };
      });
      return { yTicks, bars };
    },
    downloadFile(filename, content, mime) {
      const blob = new Blob([content], { type: mime });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = filename;
      a.click();
      URL.revokeObjectURL(url);
    },
    exportPartJson(partNum) {
      const payload = {
        methodologyVersion: this.state.methodologyVersion,
        gitCommit: this.state.gitCommit,
        metadata: this.state.metadata,
        data: this.state[`part${partNum}`]
      };
      this.downloadFile(`arts_saw_part${partNum}_v2.json`, JSON.stringify(payload, null, 2), 'application/json;charset=utf-8');
    },
    exportPartCsv(partNum) {
      const lines = [];
      const pushRow = (arr) => lines.push(arr.map(v => `"${String(v ?? '').replace(/"/g, '""')}"`).join(','));
      if (partNum === 1) {
        pushRow(['Scenario', 'Method', 'Seeds', 'HO_Mean', 'HO_Std', 'PP_Mean', 'RLF_Pct', 'Outage_Ms', 'Delay_Mean', 'Delay_Valid', 'Overload_Pct']);
        for (const r of this.part1TableRows) {
          const d = r.data;
          pushRow([r.scen, r.method, d.seeds, d.handovers?.mean, d.handovers?.std, d.pingPongPerMin?.mean, d.rlfPct?.mean, d.outageDurationMs?.mean, d.hoDelayMs?.mean, d.hoDelayMs?.validCount, d.overloadPct?.mean]);
        }
      } else if (partNum === 2) {
        pushRow(['H', 'TTT_ms', 'HO_K1_5ms', 'PP_K2', 'Worst_RLF_Pct', 'Delay_K1_10ms', 'Delay_Valid', 'Feasible']);
        for (const c of this.part2TableRows) {
          pushRow([c.h, c.ttt, c.handovers, c.pingPongPerMin, c.worstRlfPct, c.k1DelayMs, c.k1DelayValid, c.feasible]);
        }
      } else if (partNum === 3) {
        pushRow(['Scenario', 'Method', 'Delay_Mean', 'Delay_P95', 'Delay_Valid', 'PP_Mean', 'RLF_Pct', 'HO_Mean']);
        for (const r of this.part3TableRows) {
          const d = r.data;
          pushRow([r.scen, r.label, d.hoDelayMs?.mean, d.hoDelayMs?.p95, d.hoDelayMs?.validCount, d.pingPongPerMin?.mean, d.rlfPct?.mean, d.handovers?.mean]);
        }
      } else if (partNum === 4) {
        pushRow(['Scenario', 'Variant', 'HO_Mean', 'ShortStay_HO', 'SkipC_Pct', 'UnsafeSkip_Pct', 'RLF_Pct', 'Overload_Pct']);
        for (const r of this.part4TableRows) {
          const d = r.data;
          pushRow([r.scen, r.label, d.handovers?.mean, d.shortStayHo?.mean, d.skippedCPct?.mean, d.unsafeSkipPct?.mean, d.rlfPct?.mean, d.overloadPct?.mean]);
        }
      } else if (partNum === 5) {
        pushRow(['Variant', 'K1_10ms_RLF', 'K1_10ms_Delay', 'K1_10ms_DelayValid', 'K2_PP', 'K3_5ms_HO', 'K4_5ms_Overload', 'K5_5ms_UnsafeSkip', 'K5_5ms_RLF']);
        for (const r of this.part5SummaryRows) {
          pushRow([r.label, r.k1?.rlfPct?.mean, r.k1?.hoDelayMs?.mean, r.k1?.hoDelayMs?.validCount, r.k2?.pingPongPerMin?.mean, r.k3?.handovers?.mean, r.k4?.overloadPct?.mean, r.k5?.unsafeSkipPct?.mean, r.k5?.rlfPct?.mean]);
        }
      }
      this.downloadFile(`arts_saw_part${partNum}_v2.csv`, lines.join('\n'), 'text/csv;charset=utf-8');
    },
    yOfRange(v, minV, maxV, bottom, top) {
      const span = Math.max(0.001, maxV - minV);
      const clamped = Math.min(maxV, Math.max(minV, Number(v) || 0));
      return bottom - ((clamped - minV) / span) * (bottom - top);
    },
    makeTicks(minV, maxV, steps, bottom, top, unit = '') {
      const out = [];
      for (let i = 0; i <= steps; i++) {
        const val = minV + ((maxV - minV) * i) / steps;
        const label = (Math.abs(maxV - minV) >= 10 ? Math.round(val) : val.toFixed(1)) + unit;
        out.push({ val, y: this.yOfRange(val, minV, maxV, bottom, top), label });
      }
      return out;
    },
    makeXTicks(minV, maxV, steps, xLeft, xRight, unit = '') {
      const out = [];
      for (let i = 0; i <= steps; i++) {
        const val = minV + ((maxV - minV) * i) / steps;
        const label = (Math.abs(maxV - minV) >= 10 ? Math.round(val) : val.toFixed(1)) + unit;
        out.push({ x: xLeft + (i / steps) * (xRight - xLeft), label });
      }
      return out;
    },
    traceTimeTicks(trace, xLeft, xRight) {
      const maxT = trace && trace.length ? Math.max(1, trace[trace.length - 1].tSec || 1) : 10;
      return this.makeXTicks(0, maxT, 4, xLeft, xRight, 's');
    },
    heatColor(ratio) {
      const r = Math.max(0, Math.min(1, Number(ratio) || 0));
      if (r < 0.5) {
        const t = r * 2;
        return `rgba(${Math.round(34 + t * 200)},${Math.round(197 - t * 18)},${Math.round(94 - t * 86)},0.38)`;
      }
      const t = (r - 0.5) * 2;
      return `rgba(${Math.round(234 + t * 5)},${Math.round(179 - t * 111)},${Math.round(8 + t * 60)},0.42)`;
    },
    gwTimelinePoints(trace, xLeft, xRight, yTop, yBot) {
      if (!trace || !trace.length) return '';
      const maxT = Math.max(1, trace[trace.length - 1].tSec || 1);
      const span = yBot - yTop;
      const yOfGw = (gw) => {
        if (gw === 'A') return yTop;
        if (gw === 'C') return yTop + span * 0.36;
        if (gw === 'B') return yTop + span * 0.72;
        return yBot;
      };
      const pts = [];
      let prevY = null;
      for (const pt of trace) {
        const x = xLeft + ((pt.tSec || 0) / maxT) * (xRight - xLeft);
        const y = yOfGw(pt.serving);
        if (prevY !== null && prevY !== y) pts.push(`${x.toFixed(1)},${prevY.toFixed(1)}`);
        pts.push(`${x.toFixed(1)},${y.toFixed(1)}`);
        prevY = y;
      }
      return pts.join(' ');
    }
  }
};
</script>
