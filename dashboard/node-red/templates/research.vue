<template>
  <section class="noc noc-research">
    <header class="noc-heading">
      <div>
        <h1>PBL3 · Khảo sát &amp; Đánh giá Thuật toán ARTS-SAW (5 Phần chuẩn IEEE)</h1>
        <p>Bước 0 (Bay SITL lấy CSV) → Phần 1 (3 tiêu chí: RSSI · SAW · TOPSIS) → Phần 2 (Heatmap H×TTT SAW) → Phần 3 (Adaptive TTT) → Phần 4 (RT &amp; Load-Aware Skip + K5) → Phần 5 (ARTS-SAW · Ablation · McNemar/Wilcoxon)</p>
      </div>
      <div class="noc-badge">Lưu tại <b>docs/ketqua/handover/study_results.json</b></div>
    </header>

    <!-- BƯỚC 0: BAY THẬT LẤY CSV -->
    <div class="noc-panel">
      <div class="noc-toolbar">
        <h2>Bước 0 · Bay PX4 SITL lấy CSV quỹ đạo gốc (200 seed Monte Carlo / cấu hình)</h2>
        <div class="noc-actions">
          <button type="button" class="noc-btn noc-btn-danger" :disabled="!isRunning" @click="sendCmd('stop')">■ Dừng</button>
          <button type="button" class="noc-btn" :disabled="isRunning" @click="sendCmd('clear_study')">Xóa KQ mô phỏng</button>
        </div>
      </div>

      <div class="noc-study-toolbar" style="margin-bottom:8px">
        <div class="noc-actions">
          <button v-for="rec in recordingList" :key="rec.key" type="button"
                  class="noc-btn" :class="{'noc-btn-primary': !rec.exists}"
                  :disabled="isRunning" @click="sendCmd('record_csv', { key: rec.key })">
            ▶ Bay lấy CSV: {{ rec.scenario }} · {{ rec.speed }} m/s
          </button>
        </div>
      </div>

      <div class="noc-scroll" style="margin-bottom:10px">
        <table class="noc-results-table">
          <thead>
            <tr>
              <th>Kịch bản</th><th>Tốc độ</th><th>Trạng thái</th><th>Số mẫu</th><th>File CSV</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="rec in recordingList" :key="'row_'+rec.key">
              <th scope="row">{{ rec.title }}</th>
              <td>{{ rec.speed }} m/s</td>
              <td><strong :class="rec.exists ? 'Online' : 'Offline'">{{ rec.exists ? 'Đã có' : 'Chưa bay' }}</strong></td>
              <td>{{ rec.rows || 0 }}</td>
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
          <button type="button" :aria-pressed="mapPreview==='K3'" @click="mapPreview='K3'">K3 · A → C → B (Skip)</button>
          <button type="button" :aria-pressed="mapPreview==='K4'" @click="mapPreview='K4'">K4 · Quá tải C=85%</button>
          <button type="button" :aria-pressed="mapPreview==='K5'" @click="mapPreview='K5'">K5 · Safety Guard</button>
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
            <line v-if="routeMap.takeoffLine" :x1="routeMap.takeoffLine.x1" :y1="routeMap.takeoffLine.y1" :x2="routeMap.takeoffLine.x2" :y2="routeMap.takeoffLine.y2" stroke="#94a3b8" stroke-width="1.4" stroke-dasharray="4 4"/>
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
        <button type="button" :aria-pressed="activePart===1" @click="activePart=1">Phần 1 · RSSI vs SAW vs TOPSIS (3c)</button>
        <button type="button" :aria-pressed="activePart===2" @click="activePart=2">Phần 2 · Heatmap H×TTT (SAW)</button>
        <button type="button" :aria-pressed="activePart===3" @click="activePart=3">Phần 3 · Adaptive TTT</button>
        <button type="button" :aria-pressed="activePart===4" @click="activePart=4">Phần 4 · RT &amp; Load-Aware Skip (K5)</button>
        <button type="button" :aria-pressed="activePart===5" @click="activePart=5">Phần 5 · ARTS-SAW &amp; Ablation</button>
      </div>
    </div>

    <!-- ==================== PHẦN 1 ==================== -->
    <div v-if="activePart===1">
      <div class="noc-panel">
        <div class="noc-toolbar">
          <h2>Phần 1 · So sánh thuật toán nền (3 tiêu chí: RSSI + RT + Load · w = 1/3 · H = 0, TTT = 0)</h2>
          <div class="noc-actions">
            <button type="button" class="noc-btn noc-btn-primary" :disabled="isRunning" @click="sendCmd('run_part1', { method: 'ALL' })">▶▶ Chạy Phần 1 (3.600 lượt · 200 seed)</button>
          </div>
        </div>
      </div>

      <div class="noc-study-grid" v-if="part1HasData">
        <!-- Fig 1.1: Throughput theo thời gian -->
        <div class="noc-panel">
          <h3>1.1 — Throughput theo thời gian <small class="noc-quiet">(K1 · 5 m/s)</small></h3>
          <svg viewBox="0 0 560 250" class="noc-svg-box">
            <g transform="translate(72,14)">
              <line x1="0" y1="0" x2="16" y2="0" stroke="#68c9a6" stroke-width="2.4"/><text x="20" y="4" fill="#cfe0f5" font-size="10">RSSI</text>
              <line x1="68" y1="0" x2="84" y2="0" stroke="#e6b878" stroke-width="2.4" stroke-dasharray="6 3"/><text x="88" y="4" fill="#cfe0f5" font-size="10">SAW</text>
              <line x1="134" y1="0" x2="150" y2="0" stroke="#679de4" stroke-width="2.4" stroke-dasharray="2 2"/><text x="154" y="4" fill="#cfe0f5" font-size="10">TOPSIS</text>
            </g>
            <text x="16" y="114" transform="rotate(-90 16 114)" text-anchor="middle" fill="#9fb2cb" font-size="10.5" font-weight="600">Telemetry (gói/s)</text>
            <g v-for="t in makeTicks(0, 60, 4, 196, 32, '')" :key="'p1f1y'+t.val">
              <line x1="68" :y1="t.y" x2="536" :y2="t.y" stroke="#1f3047" stroke-dasharray="3 3"/>
              <text x="62" :y="t.y+4" text-anchor="end" fill="#9fb2cb" font-size="10">{{ t.label }}</text>
            </g>
            <g v-for="xt in p1K1TimeTicks" :key="'p1f1x'+xt.label">
              <line :x1="xt.x" y1="32" :x2="xt.x" y2="196" stroke="#172436"/>
              <text :x="xt.x" y="212" text-anchor="middle" fill="#9fb2cb" font-size="10">{{ xt.label }}</text>
            </g>
            <line x1="68" y1="32" x2="68" y2="196" stroke="#3b5370"/>
            <line x1="68" y1="196" x2="536" y2="196" stroke="#3b5370"/>
            <polyline v-for="ln in p1K1ThroughputLines" :key="'p1r_'+ln.id" :points="ln.points" fill="none" :stroke="ln.color" stroke-width="2.2" :stroke-dasharray="ln.dash"/>
            <text x="302" y="236" text-anchor="middle" fill="#9fb2cb" font-size="10.5" font-weight="600">Thời gian (s)</text>
          </svg>
        </div>

        <!-- Fig 1.2: Ping-pong/phút -->
        <div class="noc-panel">
          <h3>1.2 — Ping-pong/phút <small class="noc-quiet">(K2 · 2 m/s · CI 95%)</small></h3>
          <svg viewBox="0 0 560 250" class="noc-svg-box">
            <g transform="translate(72,14)">
              <rect x="0" y="-5" width="10" height="10" fill="#68c9a6" rx="2"/><text x="14" y="4" fill="#cfe0f5" font-size="10">RSSI</text>
              <rect x="58" y="-5" width="10" height="10" fill="#e6b878" rx="2"/><text x="72" y="4" fill="#cfe0f5" font-size="10">SAW</text>
              <rect x="116" y="-5" width="10" height="10" fill="#679de4" rx="2"/><text x="130" y="4" fill="#cfe0f5" font-size="10">TOPSIS</text>
            </g>
            <text x="16" y="114" transform="rotate(-90 16 114)" text-anchor="middle" fill="#9fb2cb" font-size="10.5" font-weight="600">PP/phút</text>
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

        <!-- Fig 1.3: RLF vs Speed K1 -->
        <div class="noc-panel">
          <h3>Hình 1.3 · K1: Tỷ lệ mất kết nối RLF (%) theo tốc độ</h3>
          <svg viewBox="0 0 560 250" class="noc-svg-box">
            <g transform="translate(72,14)">
              <line x1="0" y1="0" x2="16" y2="0" stroke="#68c9a6" stroke-width="2.4"/><text x="20" y="4" fill="#cfe0f5" font-size="10">RSSI</text>
              <line x1="68" y1="0" x2="84" y2="0" stroke="#e6b878" stroke-width="2.4"/><text x="88" y="4" fill="#cfe0f5" font-size="10">SAW</text>
              <line x1="134" y1="0" x2="150" y2="0" stroke="#679de4" stroke-width="2.4"/><text x="154" y="4" fill="#cfe0f5" font-size="10">TOPSIS</text>
            </g>
            <text x="16" y="114" transform="rotate(-90 16 114)" text-anchor="middle" fill="#9fb2cb" font-size="10.5" font-weight="600">RLF (%)</text>
            <g v-for="t in makeTicks(0, 100, 4, 196, 32, '%')" :key="'p1k1y'+t.val">
              <line x1="68" :y1="t.y" x2="536" :y2="t.y" stroke="#1f3047" stroke-dasharray="3 3"/>
              <text x="62" :y="t.y+4" text-anchor="end" fill="#9fb2cb" font-size="10">{{ t.label }}</text>
            </g>
            <line x1="68" y1="32" x2="68" y2="196" stroke="#3b5370"/>
            <line x1="68" y1="196" x2="536" y2="196" stroke="#3b5370"/>
            <g v-for="ln in p1K1Lines" :key="'p1ln'+ln.id">
              <polyline :points="ln.points" fill="none" :stroke="ln.color" stroke-width="2.4"/>
              <circle v-for="pt in ln.pts" :key="pt.sp" :cx="pt.x" :cy="pt.y" r="4" :fill="ln.color"/>
            </g>
            <text x="120" y="212" text-anchor="middle" fill="#cfe0f5" font-size="10.5">2 m/s</text>
            <text x="302" y="212" text-anchor="middle" fill="#cfe0f5" font-size="10.5">5 m/s</text>
            <text x="484" y="212" text-anchor="middle" fill="#cfe0f5" font-size="10.5">10 m/s</text>
            <text x="302" y="236" text-anchor="middle" fill="#9fb2cb" font-size="10.5" font-weight="600">Vận tốc UAV (m/s)</text>
          </svg>
        </div>

        <!-- Fig 1.4: GW Timeline K4 -->
        <div class="noc-panel">
          <h3>Hình 1.4 · K4 (C tải 85%, 5 m/s): Trạm phục vụ theo thời gian</h3>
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
      </div>

      <div class="noc-panel" v-if="part1HasData">
        <h3>Bảng 1.7 · Kết quả tổng hợp Phần 1 (3 tiêu chí · 200 seed)</h3>
        <div class="noc-scroll">
          <table class="noc-results-table">
            <thead>
              <tr>
                <th>Kịch bản</th><th>Thuật toán</th><th>PP/phút</th><th>RLF (%)</th><th>HO Delay (ms)</th><th>Overload (%)</th><th>Loss (%)</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="r in part1TableRows" :key="r.key">
                <th scope="row">{{ r.scen }}</th>
                <td><strong :style="{color: methodColor(r.method)}">{{ r.method.toUpperCase() }}</strong></td>
                <td>{{ fmtCI(r.data.pingPongPerMin) }}</td>
                <td>{{ fmtCI(r.data.rlfPct) }}</td>
                <td>{{ fmtCI(r.data.hoDelayMs) }}</td>
                <td>{{ fmtCI(r.data.overloadPct) }}</td>
                <td>— (SITL)</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>

    <!-- ==================== PHẦN 2 ==================== -->
    <div v-if="activePart===2">
      <div class="noc-panel">
        <div class="noc-toolbar">
          <h2>Phần 2 · Heatmap Fixed Hysteresis × Fixed TTT (chỉ SAW · 42 tổ hợp × 4 kịch bản × 200 seed)</h2>
          <div class="noc-actions">
            <label style="font-size:12px;color:#cfe0f5">RLF ≤ <input v-model.number="threshRlf" type="number" min="0" max="100" style="width:46px;background:#0e1928;color:#fff;border:1px solid #293b51;border-radius:4px;padding:2px 4px">%</label>
            <label style="font-size:12px;color:#cfe0f5">PP ≤ <input v-model.number="threshPp" type="number" min="0" max="50" style="width:46px;background:#0e1928;color:#fff;border:1px solid #293b51;border-radius:4px;padding:2px 4px">/phút</label>
            <button type="button" class="noc-btn noc-btn-primary" :disabled="isRunning" @click="sendCmd('run_part2', { opts: { threshRlf, threshPp } })">▶▶ Quét 42 ô Heatmap SAW</button>
          </div>
        </div>
        <p v-if="part2HasData" class="noc-quiet" style="margin:6px 0 0">
          Vùng khả thi: <b>{{ part2SafeCount }} / 42 ô</b> · Điểm khuyến nghị: <b>H_base = {{ state.part2.recommended?.h }}, TTT_base = {{ state.part2.recommended?.ttt }} ms</b>
        </p>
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
        <h3>Bảng 2.8 · Chi tiết 42 tổ hợp H × TTT (SAW · 200 seed)</h3>
        <div class="noc-scroll" style="max-height:320px">
          <table class="noc-results-table">
            <thead>
              <tr><th>H</th><th>TTT (ms)</th><th>PP/phút (K2)</th><th>RLF xấu nhất (%)</th><th>Delay K1 10 m/s (ms)</th><th>Khả thi</th></tr>
            </thead>
            <tbody>
              <tr v-for="c in part2TableRows" :key="c.h+'_'+c.ttt">
                <td>{{ c.h.toFixed(2) }}</td>
                <td>{{ c.ttt }}</td>
                <td>{{ c.pingPongPerMin.toFixed(2) }}</td>
                <td>{{ c.worstRlfPct.toFixed(1) }}%</td>
                <td>{{ c.k1DelayMs.toFixed(1) }}</td>
                <td><strong :class="c.feasible ? 'Online' : 'Offline'">{{ c.feasible ? 'Đạt' : 'Loại' }}</strong></td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>

    <!-- ==================== PHẦN 3 ==================== -->
    <div v-if="activePart===3">
      <div class="noc-panel">
        <div class="noc-toolbar">
          <h2>Phần 3 · Khảo sát Adaptive TTT trên SAW (T1 Fixed · T2 Speed-Adaptive · T3 RT-Adaptive)</h2>
          <div class="noc-actions">
            <button type="button" class="noc-btn noc-btn-primary" :disabled="isRunning" @click="sendCmd('run_part3', {})">▶▶ Chạy Phần 3 (H={{ state.part2?.recommended?.h ?? 0.06 }}, TTT_base={{ state.part2?.recommended?.ttt ?? 300 }} ms)</button>
          </div>
        </div>
      </div>

      <div class="noc-study-grid" v-if="part3HasData">
        <!-- Fig 3.1: Formula RT vs TTT -->
        <div class="noc-panel">
          <h3>Hình 3.1 · Công thức co giãn TTT theo RT (TTT_base = {{ state.part3.tttBase }} ms)</h3>
          <svg viewBox="0 0 560 250" class="noc-svg-box">
            <g transform="translate(72,14)">
              <line x1="0" y1="0" x2="16" y2="0" stroke="#e6b878" stroke-width="2.2" stroke-dasharray="5 4"/><text x="20" y="4" fill="#cfe0f5" font-size="10">T1 · Fixed TTT</text>
              <line x1="118" y1="0" x2="134" y2="0" stroke="#c084fc" stroke-width="2.4"/><text x="138" y="4" fill="#cfe0f5" font-size="10">T3 · RT-Adaptive [100..640 ms]</text>
            </g>
            <text x="16" y="114" transform="rotate(-90 16 114)" text-anchor="middle" fill="#9fb2cb" font-size="10.5" font-weight="600">TTT hiệu dụng (ms)</text>
            <g v-for="t in makeTicks(0, 700, 5, 196, 32, '')" :key="'f31y'+t.val">
              <line x1="68" :y1="t.y" x2="536" :y2="t.y" stroke="#1f3047" stroke-dasharray="3 3"/>
              <text x="62" :y="t.y+4" text-anchor="end" fill="#9fb2cb" font-size="10">{{ t.label }}</text>
            </g>
            <g v-for="xt in makeXTicks(0, 14, 7, 68, 536, 's')" :key="'f31x'+xt.label">
              <line :x1="xt.x" y1="32" :x2="xt.x" y2="196" stroke="#172436"/>
              <text :x="xt.x" y="212" text-anchor="middle" fill="#9fb2cb" font-size="10">{{ xt.label }}</text>
            </g>
            <line x1="68" y1="32" x2="68" y2="196" stroke="#3b5370"/>
            <line x1="68" y1="196" x2="536" y2="196" stroke="#3b5370"/>
            <polyline :points="p3FormulaLines.fixed" fill="none" stroke="#e6b878" stroke-width="2.2" stroke-dasharray="5 4"/>
            <polyline :points="p3FormulaLines.rt" fill="none" stroke="#c084fc" stroke-width="2.5"/>
            <text x="302" y="236" text-anchor="middle" fill="#9fb2cb" font-size="10.5" font-weight="600">Thời gian lưu trú còn lại RT (s)</text>
          </svg>
        </div>

        <!-- Fig 3.2: Delay vs Speed -->
        <div class="noc-panel">
          <h3>Hình 3.2 · K1: Độ trễ Handover trung bình (ms) theo tốc độ</h3>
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

        <!-- Fig 3.3: CDF Delay K1 10 m/s -->
        <div class="noc-panel">
          <h3>Hình 3.3 · K1 (10 m/s): CDF Độ trễ Handover (ms)</h3>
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
            <text x="302" y="236" text-anchor="middle" fill="#9fb2cb" font-size="10.5" font-weight="600">Độ trễ Handover (ms) · Lệch trái = nhanh hơn</text>
          </svg>
        </div>

        <!-- Fig 3.4a: RLF K1 10m/s -->
        <div class="noc-panel">
          <h3>3.4a — RLF (%) <small class="noc-quiet">(K1 · 10 m/s)</small></h3>
          <svg viewBox="0 0 560 250" class="noc-svg-box">
            <g transform="translate(72,14)">
              <rect x="0" y="-5" width="10" height="10" fill="#e6b878" rx="2"/><text x="14" y="4" fill="#cfe0f5" font-size="10">T1 Fixed</text>
              <rect x="76" y="-5" width="10" height="10" fill="#38bdf8" rx="2"/><text x="90" y="4" fill="#cfe0f5" font-size="10">T2 Speed</text>
              <rect x="154" y="-5" width="10" height="10" fill="#c084fc" rx="2"/><text x="168" y="4" fill="#cfe0f5" font-size="10">T3 RT-Adaptive</text>
            </g>
            <text x="16" y="114" transform="rotate(-90 16 114)" text-anchor="middle" fill="#9fb2cb" font-size="10.5" font-weight="600">RLF (%)</text>
            <g v-for="t in makeTicks(0, 100, 4, 196, 32, '%')" :key="'f34ay'+t.val">
              <line x1="68" :y1="t.y" x2="536" :y2="t.y" stroke="#1f3047" stroke-dasharray="3 3"/>
              <text x="62" :y="t.y+4" text-anchor="end" fill="#9fb2cb" font-size="10">{{ t.label }}</text>
            </g>
            <line x1="68" y1="32" x2="68" y2="196" stroke="#3b5370"/>
            <line x1="68" y1="196" x2="536" y2="196" stroke="#3b5370"/>
            <g v-for="b in p3RlfPp.rlfBars" :key="'f34a_'+b.id">
              <rect :x="b.x" :y="b.y" :width="b.w" :height="b.h" :fill="b.color" rx="3"/>
              <text :x="b.x+b.w/2" :y="b.y-5" text-anchor="middle" fill="#e5edf9" font-size="10">{{ b.val }}%</text>
              <text :x="b.x+b.w/2" y="212" text-anchor="middle" fill="#cfe0f5" font-size="10.5">{{ b.label }}</text>
            </g>
            <text x="302" y="236" text-anchor="middle" fill="#9fb2cb" font-size="10.5" font-weight="600">Cơ chế TTT (T1 · T2 · T3)</text>
          </svg>
        </div>

        <!-- Fig 3.4b: Ping-pong K2 2m/s -->
        <div class="noc-panel">
          <h3>3.4b — Ping-pong <small class="noc-quiet">(K2 · 2 m/s)</small></h3>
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

        <!-- Fig 3.5: Time series RT & Effective TTT -->
        <div class="noc-panel">
          <h3>3.5 — RT và TTT theo thời gian <small class="noc-quiet">(K1 · 10 m/s · T3)</small></h3>
          <svg viewBox="0 0 560 250" class="noc-svg-box">
            <g transform="translate(72,14)">
              <line x1="0" y1="0" x2="16" y2="0" stroke="#c084fc" stroke-width="2.4"/><text x="20" y="4" fill="#cfe0f5" font-size="10">TTT (ms · trái)</text>
              <line x1="118" y1="0" x2="134" y2="0" stroke="#38bdf8" stroke-width="2.2" stroke-dasharray="4 3"/><text x="138" y="4" fill="#cfe0f5" font-size="10">RT (s · phải)</text>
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
        <h3>Bảng 3.8 · So sánh Fixed TTT (T1), Speed-Adaptive (T2), RT-Adaptive (T3)</h3>
        <div class="noc-scroll">
          <table class="noc-results-table">
            <thead>
              <tr><th>Kịch bản</th><th>Phương pháp</th><th>Delay Avg (ms)</th><th>Delay P95 (ms)</th><th>PP/phút</th><th>RLF (%)</th><th>Loss (%)</th></tr>
            </thead>
            <tbody>
              <tr v-for="r in part3TableRows" :key="r.key">
                <th scope="row">{{ r.scen }}</th>
                <td><strong :style="{color: r.color}">{{ r.label }}</strong></td>
                <td>{{ fmtCI(r.data.hoDelayMs) }}</td>
                <td>{{ r.data.hoDelayMs?.p95?.toFixed(1) ?? '—' }}</td>
                <td>{{ fmtCI(r.data.pingPongPerMin) }}</td>
                <td>{{ fmtCI(r.data.rlfPct) }}</td>
                <td>— (SITL)</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>

    <!-- ==================== PHẦN 4 ==================== -->
    <div v-if="activePart===4">
      <div class="noc-panel">
        <div class="noc-toolbar">
          <h2>Phần 4 · Đánh giá RT (4A) &amp; Load-Aware Skip + Safety Guard K5 (4B: S1–S4)</h2>
          <div class="noc-actions">
            <button type="button" class="noc-btn noc-btn-primary" :disabled="isRunning" @click="sendCmd('run_part4', {})">▶▶ Chạy Phần 4 (4A + K3/K4/K5 · 200 seed)</button>
          </div>
        </div>
      </div>

      <div class="noc-study-grid" v-if="part4HasData">
        <!-- 4A Table + Fig 4.1 Scatter -->
        <div class="noc-panel">
          <h3>Bảng 4.2 · Độ chính xác dự đoán Residence Time (MAE, RMSE, Bias)</h3>
          <div class="noc-scroll">
            <table class="noc-results-table">
              <thead>
                <tr><th>Trace</th><th>MAE (s)</th><th>RMSE (s)</th><th>Bias (s)</th><th>Mẫu (Censored)</th></tr>
              </thead>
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

        <div class="noc-panel">
          <h3>Hình 4.1 · Scatter RT thực tế vs RT dự báo (đường chuẩn y = x)</h3>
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
            <text x="302" y="236" text-anchor="middle" fill="#9fb2cb" font-size="10.5" font-weight="600">RT thực tế (s)</text>
          </svg>
        </div>

        <!-- Fig 4.3: HO Count K3 -->
        <div class="noc-panel">
          <h3>Hình 4.3 · K3 (2, 5, 10 m/s): Số lần Handover (S1–S4)</h3>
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

        <!-- Fig 4.2: GW Timeline K3 S1-S4 -->
        <div class="noc-panel" style="grid-column:1 / -1">
          <h3>Hình 4.2 · K3 (5 m/s): Chuỗi trạm phục vụ (A / C / B) theo thời gian (S1–S4)</h3>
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
            <text x="436" y="220" text-anchor="middle" fill="#9fb2cb" font-size="10.5" font-weight="600">Thời gian bay (s) · S1/S2 qua C (A → C → B) · S3/S4 bỏ qua C (A → B)</text>
          </svg>
        </div>

        <!-- Fig 4.4: Overload vs Load C (K4) -->
        <div class="noc-panel">
          <h3>Hình 4.4 · K4 (5 m/s): Overload Exposure (%) theo tải trạm C</h3>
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
            <text x="302" y="236" text-anchor="middle" fill="#9fb2cb" font-size="10.5" font-weight="600">Tải trạm C (%)</text>
          </svg>
        </div>

        <!-- Fig 4.5: Skip Rate & Beneficial Skip -->
        <div class="noc-panel">
          <h3>Hình 4.5 · K3 (5 &amp; 10 m/s): Tỷ lệ Skip trạm C (%) &amp; Skip có ích (%)</h3>
          <svg viewBox="0 0 560 250" class="noc-svg-box">
            <g transform="translate(72,14)">
              <rect x="0" y="-5" width="10" height="10" fill="#38bdf8" rx="2"/><text x="14" y="4" fill="#cfe0f5" font-size="9.5">S3 Skip C</text>
              <rect x="82" y="-5" width="10" height="10" fill="#68c9a6" rx="2"/><text x="96" y="4" fill="#cfe0f5" font-size="9.5">S3 Có ích</text>
              <rect x="164" y="-5" width="10" height="10" fill="#c084fc" rx="2"/><text x="178" y="4" fill="#cfe0f5" font-size="9.5">S4 Skip C</text>
              <rect x="246" y="-5" width="10" height="10" fill="#e6b878" rx="2"/><text x="260" y="4" fill="#cfe0f5" font-size="9.5">S4 Có ích</text>
            </g>
            <text x="16" y="114" transform="rotate(-90 16 114)" text-anchor="middle" fill="#9fb2cb" font-size="10.5" font-weight="600">Tỷ lệ (%)</text>
            <g v-for="t in makeTicks(0, 100, 4, 196, 32, '%')" :key="'f45y'+t.val">
              <line x1="68" :y1="t.y" x2="536" :y2="t.y" stroke="#1f3047" stroke-dasharray="3 3"/>
              <text x="62" :y="t.y+4" text-anchor="end" fill="#9fb2cb" font-size="10">{{ t.label }}</text>
            </g>
            <line x1="68" y1="32" x2="68" y2="196" stroke="#3b5370"/>
            <line x1="68" y1="196" x2="536" y2="196" stroke="#3b5370"/>
            <g v-for="b in p4SkipChart" :key="'f45b_'+b.id">
              <rect :x="b.x" :y="b.y" :width="b.w" :height="b.h" :fill="b.color" rx="2"/>
              <text :x="b.x+b.w/2" :y="b.y-4" text-anchor="middle" fill="#e5edf9" font-size="9">{{ b.val }}%</text>
              <text v-if="b.groupLabel" :x="b.groupX" y="212" text-anchor="middle" fill="#cfe0f5" font-size="10.5">{{ b.groupLabel }}</text>
            </g>
            <text x="302" y="236" text-anchor="middle" fill="#9fb2cb" font-size="10.5" font-weight="600">Kịch bản K3 theo tốc độ (5 m/s · 10 m/s)</text>
          </svg>
        </div>

        <!-- Fig 4.6: K5 Safety Guard Unsafe Skip & RLF -->
        <div class="noc-panel">
          <h3>Hình 4.6 · K5 (Safety Guard · 5 m/s): Unsafe Skip (%) &amp; RLF (%)</h3>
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
            <text x="302" y="236" text-anchor="middle" fill="#9fb2cb" font-size="10.5" font-weight="600">Biến thể thuật toán (S1–S4)</text>
          </svg>
        </div>
      </div>

      <div class="noc-panel" v-if="part4HasData">
        <h3>Bảng 4.11 · Đối chứng S1–S4 trên K3 (5 m/s), K4 (C=85%) và K5 (Safety Guard)</h3>
        <div class="noc-scroll">
          <table class="noc-results-table">
            <thead>
              <tr>
                <th>Kịch bản</th><th>Phương pháp</th><th>HO</th><th>Short HO</th><th>Skip C (%)</th><th>Unsafe Skip (%)</th><th>RLF (%)</th><th>Overload (%)</th>
              </tr>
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
      </div>
    </div>

    <!-- ==================== PHẦN 5 ==================== -->
    <div v-if="activePart===5">
      <div class="noc-panel">
        <div class="noc-toolbar">
          <h2>Phần 5 · Đánh giá ARTS-SAW hoàn chỉnh · Ablation Study · McNemar &amp; Wilcoxon</h2>
          <div class="noc-actions">
            <button type="button" class="noc-btn noc-btn-primary" :disabled="isRunning" @click="sendCmd('run_part5', {})">▶▶ Chạy Phần 5 (Ablation 8 biến thể × 200 seed)</button>
          </div>
        </div>
      </div>

      <div class="noc-panel" v-if="part5HasData">
        <h3>Bảng 5.8 · Tổng hợp &amp; Ablation Study (200 seed · 100% K1–K5)</h3>
        <div class="noc-scroll">
          <table class="noc-results-table">
            <thead>
              <tr>
                <th>Phương pháp</th>
                <th>K1·10m/s RLF</th><th>K1·10m/s Delay</th><th>K2 PP/min</th>
                <th>K3·5m/s HO (Skip C)</th><th>K4·5m/s Overload</th><th>K5 Unsafe Skip / RLF</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="r in part5SummaryRows" :key="r.id">
                <th scope="row" :style="{color: r.color}">{{ r.label }}</th>
                <td>{{ r.k1 ? r.k1.rlfPct.mean.toFixed(1) + '%' : '—' }}</td>
                <td>{{ r.k1 ? fmtCI(r.k1.hoDelayMs) + ' ms' : '—' }}</td>
                <td>{{ r.k2 ? fmtCI(r.k2.pingPongPerMin) : '—' }}</td>
                <td>{{ r.k3 ? `${r.k3.handovers.mean.toFixed(2)} (${r.k3.skippedCPct.mean.toFixed(0)}%)` : '—' }}</td>
                <td>{{ r.k4 ? r.k4.overloadPct.mean.toFixed(2) + '%' : '—' }}</td>
                <td>{{ r.k5 ? `${r.k5.unsafeSkipPct.mean.toFixed(1)}% / ${r.k5.rlfPct.mean.toFixed(1)}%` : '—' }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <div class="noc-study-grid" v-if="part5HasData">
        <!-- Statistical tests table -->
        <div class="noc-panel">
          <h3>Bảng 5.9 · Kiểm định thống kê phi tham số (200 seed ghép cặp)</h3>
          <div class="noc-scroll">
            <table class="noc-results-table">
              <thead>
                <tr><th>Cặp kiểm định</th><th>Phép thử</th><th>p-value</th><th>Ý nghĩa (p &lt; 0.05)</th></tr>
              </thead>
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

        <!-- Fig 5.1: Ablation HO K3 -->
        <div class="noc-panel">
          <h3>Hình 5.1 · Ablation K3 (5 m/s): Số lần Handover (B1–B5)</h3>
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
            <text x="302" y="236" text-anchor="middle" fill="#9fb2cb" font-size="10.5" font-weight="600">Biến thể Ablation (B1–B5)</text>
          </svg>
        </div>

        <!-- Fig 5.2: Ping-pong K2 -->
        <div class="noc-panel">
          <h3>Hình 5.2 · K2 (2 m/s): Tỷ lệ Ping-pong (lần/phút)</h3>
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
              <text :x="b.x+b.w/2" y="212" text-anchor="middle" fill="#cfe0f5" font-size="9.5">{{ b.shortLabel }}</text>
            </g>
            <text x="302" y="236" text-anchor="middle" fill="#9fb2cb" font-size="10.5" font-weight="600">Thuật toán &amp; Biến thể</text>
          </svg>
        </div>

        <!-- Fig 5.3: RLF vs Speed K1 -->
        <div class="noc-panel">
          <h3>Hình 5.3 · K1: Tỷ lệ mất kết nối RLF (%) theo tốc độ</h3>
          <svg viewBox="0 0 560 250" class="noc-svg-box">
            <g transform="translate(72,14)">
              <line x1="0" y1="0" x2="14" y2="0" stroke="#68c9a6" stroke-width="2.2"/><text x="18" y="4" fill="#cfe0f5" font-size="10">RSSI</text>
              <line x1="62" y1="0" x2="76" y2="0" stroke="#679de4" stroke-width="2.2"/><text x="80" y="4" fill="#cfe0f5" font-size="10">TOPSIS</text>
              <line x1="136" y1="0" x2="150" y2="0" stroke="#e6b878" stroke-width="2.2"/><text x="154" y="4" fill="#cfe0f5" font-size="10">B1 SAW</text>
              <line x1="210" y1="0" x2="224" y2="0" stroke="#c084fc" stroke-width="2.4"/><text x="228" y="4" fill="#cfe0f5" font-size="10">B5 ARTS-SAW</text>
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

        <!-- Fig 5.4: CDF Delay K1 10 m/s -->
        <div class="noc-panel">
          <h3>5.4 — CDF Delay <small class="noc-quiet">(K1 · 10 m/s · B1–B5)</small></h3>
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

        <!-- Fig 5.5: Packet Loss (ước lượng từ RLF/HO outage) -->
        <div class="noc-panel">
          <h3>5.5 — Packet Loss <small class="noc-quiet">(K1 · 10 m/s · ước lượng từ RLF/HO)</small></h3>
          <svg viewBox="0 0 560 250" class="noc-svg-box">
            <g transform="translate(72,14)">
              <rect x="0" y="-5" width="10" height="10" fill="#68c9a6" rx="2"/><text x="14" y="4" fill="#cfe0f5" font-size="9.5">RSSI</text>
              <rect x="52" y="-5" width="10" height="10" fill="#679de4" rx="2"/><text x="66" y="4" fill="#cfe0f5" font-size="9.5">TOPSIS</text>
              <rect x="116" y="-5" width="10" height="10" fill="#e6b878" rx="2"/><text x="130" y="4" fill="#cfe0f5" font-size="9.5">B1–B4</text>
              <rect x="176" y="-5" width="10" height="10" fill="#c084fc" rx="2"/><text x="190" y="4" fill="#cfe0f5" font-size="9.5">B5 ARTS-SAW</text>
            </g>
            <text x="16" y="114" transform="rotate(-90 16 114)" text-anchor="middle" fill="#9fb2cb" font-size="10.5" font-weight="600">Packet Loss (%)</text>
            <g v-for="t in makeTicks(0, 100, 4, 196, 32, '%')" :key="'f55y'+t.val">
              <line x1="68" :y1="t.y" x2="536" :y2="t.y" stroke="#1f3047" stroke-dasharray="3 3"/>
              <text x="62" :y="t.y+4" text-anchor="end" fill="#9fb2cb" font-size="10">{{ t.label }}</text>
            </g>
            <line x1="68" y1="32" x2="68" y2="196" stroke="#3b5370"/>
            <line x1="68" y1="196" x2="536" y2="196" stroke="#3b5370"/>
            <g v-for="b in p5LossChart" :key="'f55b'+b.id">
              <rect :x="b.x" :y="b.y" :width="b.w" :height="b.h" :fill="b.color" rx="3"/>
              <text :x="b.x+b.w/2" :y="b.y-5" text-anchor="middle" fill="#e5edf9" font-size="9">{{ b.val }}%</text>
              <text :x="b.x+b.w/2" y="212" text-anchor="middle" fill="#cfe0f5" font-size="9.5">{{ b.shortLabel }}</text>
            </g>
            <text x="302" y="236" text-anchor="middle" fill="#9fb2cb" font-size="10.5" font-weight="600">Thuật toán</text>
          </svg>
        </div>

        <!-- Fig 5.6: Overload Exposure K4 C=85% -->
        <div class="noc-panel">
          <h3>5.6 — Overload Exposure <small class="noc-quiet">(K4 · C tải 85% · 5 m/s)</small></h3>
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
              <text :x="b.x+b.w/2" y="212" text-anchor="middle" fill="#cfe0f5" font-size="9.5">{{ b.shortLabel }}</text>
            </g>
            <text x="302" y="236" text-anchor="middle" fill="#9fb2cb" font-size="10.5" font-weight="600">Thuật toán</text>
          </svg>
        </div>

        <!-- Fig 5.7: Throughput SITL -->
        <div class="noc-panel">
          <h3>5.7 — Throughput SITL <small class="noc-quiet">(K1 · 10 m/s · B1 vs ARTS-SAW)</small></h3>
          <svg viewBox="0 0 560 250" class="noc-svg-box">
            <g transform="translate(72,14)">
              <line x1="0" y1="0" x2="16" y2="0" stroke="#e6b878" stroke-width="2.2"/><text x="20" y="4" fill="#cfe0f5" font-size="10">Baseline (B1 SAW)</text>
              <line x1="138" y1="0" x2="154" y2="0" stroke="#c084fc" stroke-width="2.4"/><text x="158" y="4" fill="#cfe0f5" font-size="10">ARTS-SAW (B5)</text>
            </g>
            <text x="16" y="114" transform="rotate(-90 16 114)" text-anchor="middle" fill="#9fb2cb" font-size="10.5" font-weight="600">Telemetry (gói/s)</text>
            <g v-for="t in makeTicks(0, 60, 4, 196, 32, '')" :key="'f57y'+t.val">
              <line x1="68" :y1="t.y" x2="536" :y2="t.y" stroke="#1f3047" stroke-dasharray="3 3"/>
              <text x="62" :y="t.y+4" text-anchor="end" fill="#9fb2cb" font-size="10">{{ t.label }}</text>
            </g>
            <g v-for="xt in p5RssiTimeTicks" :key="'f57x'+xt.label">
              <line :x1="xt.x" y1="32" :x2="xt.x" y2="196" stroke="#172436"/>
              <text :x="xt.x" y="212" text-anchor="middle" fill="#9fb2cb" font-size="10">{{ xt.label }}</text>
            </g>
            <line x1="68" y1="32" x2="68" y2="196" stroke="#3b5370"/>
            <line x1="68" y1="196" x2="536" y2="196" stroke="#3b5370"/>
            <polyline v-for="ln in p5TelemetryLines" :key="'f57_'+ln.id" :points="ln.points" fill="none" :stroke="ln.color" stroke-width="2.2"/>
            <text x="302" y="236" text-anchor="middle" fill="#9fb2cb" font-size="10.5" font-weight="600">Thời gian (s)</text>
          </svg>
        </div>

        <!-- Fig 5.8: GW Timeline K5 -->
        <div class="noc-panel">
          <h3>5.8 — Gateway timeline <small class="noc-quiet">(K5 · Safety Guard · 5 m/s)</small></h3>
          <svg viewBox="0 0 560 250" class="noc-svg-box">
            <g transform="translate(72,14)">
              <line x1="0" y1="0" x2="18" y2="0" stroke="#c084fc" stroke-width="2.5"/><text x="22" y="4" fill="#cfe0f5" font-size="10">ARTS-SAW (B mất x ∈ [15,42], giữ C → 0% RLF)</text>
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
      threshPp: 3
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
        K4: { title: 'K4 · Trạm C quá tải 85% (A → B)', speeds: '5, 10 m/s', waypoints: [[5, -15, 10], [55, -15, 10]], syntheticLoad: { C: 0.85 }, note: 'C chịu tải 85%; Load-Aware Skip tránh nghẽn.' },
        K5: { title: 'K5 · Safety Guard (B mất ở giữa, chỉ còn C)', speeds: '5, 10 m/s', waypoints: [[5, -15, 10], [55, -15, 10]], note: 'Trong x ∈ [15, 42], trạm B mất kết nối; khi A sắp ra khỏi biên (~37,1 m), Safety Guard buộc kết nối C để tránh RLF.' }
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
      return { zones: mappedZones, buildings: mappedBuildings, waypoints: mappedWps, segments, takeoffLine: null };
    },
    part1HasData() { return Object.keys(this.state.part1?.k1 || {}).length > 0; },
    part1TableRows() {
      const p1 = this.state.part1 || {};
      const out = [];
      for (const sp of [2, 5, 10]) {
        for (const m of ['rssi', 'saw', 'topsis']) {
          if (p1.k1?.[`${m}|${sp}`]) out.push({ key: `k1_${sp}_${m}`, scen: `K1 (${sp} m/s)`, method: m, data: p1.k1[`${m}|${sp}`] });
        }
      }
      for (const m of ['rssi', 'saw', 'topsis']) {
        if (p1.k2?.[m]) out.push({ key: `k2_${m}`, scen: 'K2 (2 m/s)', method: m, data: p1.k2[m] });
        if (p1.k3?.[m]) out.push({ key: `k3_${m}`, scen: 'K3 (5 m/s)', method: m, data: p1.k3[m] });
        if (p1.k4?.[m]) out.push({ key: `k4_${m}`, scen: 'K4 (C=85%)', method: m, data: p1.k4[m] });
      }
      return out;
    },
    p1K1ThroughputLines() {
      const k1 = this.state.part1?.k1 || {};
      const dashes = { rssi: '', saw: '6 3', topsis: '2 2' };
      return ['rssi', 'saw', 'topsis'].map(m => {
        const tr = k1[`${m}|5`]?.sampleTrace || [];
        return { id: m, color: this.methodColor(m), dash: dashes[m], points: this.telemetryPoints(tr, 68, 536, 196, 32) };
      });
    },
    p1K1TimeTicks() { return this.traceTimeTicks(this.state.part1?.k1?.['rssi|5']?.sampleTrace || [], 68, 536); },
    p1K4TimeTicks() { return this.traceTimeTicks(this.state.part1?.k4?.rssi?.sampleTrace || [], 68, 536); },
    p1K2Chart() {
      const k2 = this.state.part1?.k2 || {};
      const rows = ['rssi', 'saw', 'topsis'].map(m => ({ m, st: k2[m]?.pingPongPerMin || { mean: 0, ci95: 0 } }));
      const maxVal = Math.max(5, ...rows.map(r => r.st.mean + r.st.ci95)) * 1.22;
      const yTicks = this.makeTicks(0, maxVal, 4, 196, 32, '');
      const bars = rows.map((r, i) => {
        const y = this.yOfRange(r.st.mean, 0, maxVal, 196, 32);
        return {
          id: r.m, label: r.m.toUpperCase(), color: this.methodColor(r.m),
          x: 118 + i * 142, w: 66, y, h: Math.max(2, 196 - y), val: r.st.mean.toFixed(2),
          errTop: this.yOfRange(r.st.mean + r.st.ci95, 0, maxVal, 196, 32),
          errBot: this.yOfRange(Math.max(0, r.st.mean - r.st.ci95), 0, maxVal, 196, 32)
        };
      });
      return { yTicks, bars };
    },
    p1K1Lines() {
      const k1 = this.state.part1?.k1 || {};
      const xs = { 2: 120, 5: 302, 10: 484 };
      return ['rssi', 'saw', 'topsis'].map(m => {
        const pts = [2, 5, 10].map(sp => {
          const val = k1[`${m}|${sp}`]?.rlfPct?.mean ?? 0;
          return { sp, x: xs[sp], y: this.yOfRange(val, 0, 100, 196, 32) };
        });
        return { id: m, color: this.methodColor(m), pts, points: pts.map(p => `${p.x},${p.y.toFixed(1)}`).join(' ') };
      });
    },
    p1K4Timeline() {
      const k4 = this.state.part1?.k4 || {};
      const specs = [
        { id: 'rssi', label: 'RSSI', yTop: 36, yBot: 74 },
        { id: 'saw', label: 'SAW', yTop: 90, yBot: 128 },
        { id: 'topsis', label: 'TOPSIS', yTop: 144, yBot: 182 }
      ];
      return specs.map(sp => {
        const tr = k4[sp.id]?.sampleTrace || [];
        return {
          ...sp, yMid: (sp.yTop + sp.yBot) / 2 + 4, color: this.methodColor(sp.id),
          points: this.gwTimelinePoints(tr, 68, 536, sp.yTop, sp.yBot)
        };
      });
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
      return [
        {
          id: 'hm_pp', title: '2.1 — Ping-pong (lần/phút · K2 2 m/s)',
          cellText: (h, t) => get(h, t) ? get(h, t).pingPongPerMin.toFixed(2) : '—',
          cellStyle: (h, t) => ({ background: this.heatColor((get(h, t)?.pingPongPerMin ?? 0) / maxPp) })
        },
        {
          id: 'hm_rlf', title: '2.2 — Heatmap RLF (% · K1 xấu nhất)',
          cellText: (h, t) => get(h, t) ? get(h, t).worstRlfPct.toFixed(1) + '%' : '—',
          cellStyle: (h, t) => ({ background: this.heatColor((get(h, t)?.worstRlfPct ?? 0) / 100) })
        },
        {
          id: 'hm_del', title: '2.3 — Heatmap Delay (ms · K1 10 m/s)',
          cellText: (h, t) => get(h, t) ? Math.round(get(h, t).k1DelayMs) : '—',
          cellStyle: (h, t) => ({ background: this.heatColor((get(h, t)?.k1DelayMs ?? 0) / maxDel) })
        },
        {
          id: 'hm_ok', title: '2.4 — Heatmap khả thi (Đạt / Loại)',
          cellText: (h, t) => {
            const c = get(h, t);
            if (!c) return '—';
            const rec = this.state.part2?.recommended || {};
            const star = (rec.h === h && rec.ttt === t) ? ' ★' : '';
            return (c.feasible ? 'Đạt' : 'Loại') + star;
          },
          cellStyle: (h, t) => {
            const c = get(h, t);
            if (!c) return {};
            const rec = this.state.part2?.recommended || {};
            if (rec.h === h && rec.ttt === t) return { background: 'rgba(192,132,252,0.45)', fontWeight: '700' };
            return { background: c.feasible ? 'rgba(34,197,94,0.3)' : 'rgba(239,68,68,0.18)' };
          }
        }
      ];
    },
    part3HasData() { return Object.keys(this.state.part3?.k1 || {}).length > 0; },
    part3TableRows() {
      const p3 = this.state.part3 || {};
      const modes = [
        { id: 't1_fixed', label: 'T1 · Fixed TTT', color: '#e6b878' },
        { id: 't2_speed', label: 'T2 · Speed-Adaptive', color: '#38bdf8' },
        { id: 't3_rt', label: 'T3 · RT-Adaptive', color: '#c084fc' }
      ];
      const out = [];
      for (const sp of [2, 5, 10]) {
        for (const m of modes) {
          if (p3.k1?.[`${m.id}|${sp}`]) out.push({ key: `p3k1_${sp}_${m.id}`, scen: `K1 (${sp} m/s)`, ...m, data: p3.k1[`${m.id}|${sp}`] });
        }
      }
      for (const m of modes) {
        if (p3.k2?.[m.id]) out.push({ key: `p3k2_${m.id}`, scen: 'K2 (2 m/s)', ...m, data: p3.k2[m.id] });
        if (p3.k3?.[m.id]) out.push({ key: `p3k3_${m.id}`, scen: 'K3 (10 m/s)', ...m, data: p3.k3[m.id] });
      }
      return out;
    },
    p3FormulaLines() {
      const base = this.state.part3?.tttBase || 300;
      const ptsFixed = [], ptsRt = [];
      for (let rt = 0; rt <= 14; rt += 0.5) {
        const x = 68 + (rt / 14) * 468;
        const tRt = Math.max(100, Math.min(640, base * (rt / 6.0)));
        ptsFixed.push(`${x.toFixed(1)},${this.yOfRange(base, 0, 700, 196, 32).toFixed(1)}`);
        ptsRt.push(`${x.toFixed(1)},${this.yOfRange(tRt, 0, 700, 196, 32).toFixed(1)}`);
      }
      return { fixed: ptsFixed.join(' '), rt: ptsRt.join(' ') };
    },
    p3DelayChart() {
      const k1 = this.state.part3?.k1 || {};
      const modes = [
        { id: 't1_fixed', color: '#e6b878' },
        { id: 't2_speed', color: '#38bdf8' },
        { id: 't3_rt', color: '#c084fc' }
      ];
      const vals = [];
      [2, 5, 10].forEach(sp => modes.forEach(m => vals.push(k1[`${m.id}|${sp}`]?.hoDelayMs?.mean || 0)));
      const maxVal = Math.max(300, ...vals) * 1.15;
      const yTicks = this.makeTicks(0, maxVal, 4, 196, 32, '');
      const bars = [];
      [2, 5, 10].forEach((sp, gi) => {
        modes.forEach((m, mi) => {
          const val = k1[`${m.id}|${sp}`]?.hoDelayMs?.mean || 0;
          const y = this.yOfRange(val, 0, maxVal, 196, 32);
          bars.push({
            id: `${sp}_${m.id}`, x: 84 + gi * 154 + mi * 38, w: 30, y, h: Math.max(2, 196 - y),
            color: m.color, val: Math.round(val), groupLabel: mi === 1 ? `${sp} m/s` : null, groupX: 84 + gi * 154 + 52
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
      return [
        { id: 't1_fixed', color: '#e6b878' },
        { id: 't2_speed', color: '#38bdf8' },
        { id: 't3_rt', color: '#c084fc' }
      ].map(m => {
        const cdf = k1[`${m.id}|10`]?.delayCdf || [];
        const points = cdf.map(pt => `${(68 + (pt.x / maxX) * 468).toFixed(1)},${this.yOfRange(pt.cdf, 0, 1, 196, 32).toFixed(1)}`).join(' ');
        return { ...m, points };
      });
    },
    p3RlfPp() {
      const p3 = this.state.part3 || {};
      const modes = [
        { id: 't1_fixed', label: 'T1', color: '#e6b878' },
        { id: 't2_speed', label: 'T2', color: '#38bdf8' },
        { id: 't3_rt', label: 'T3', color: '#c084fc' }
      ];
      const maxPp = Math.max(4, ...modes.map(m => p3.k2?.[m.id]?.pingPongPerMin?.mean || 0)) * 1.15;
      const ppTicks = this.makeTicks(0, maxPp, 4, 196, 32, '');
      const rlfBars = modes.map((m, i) => {
        const v = p3.k1?.[`${m.id}|10`]?.rlfPct?.mean ?? 0;
        const y = this.yOfRange(v, 0, 100, 196, 32);
        return { id: m.id, label: m.label, color: m.color, x: 118 + i * 142, w: 66, y, h: Math.max(2, 196 - y), val: v.toFixed(1) };
      });
      const ppBars = modes.map((m, i) => {
        const v = p3.k2?.[m.id]?.pingPongPerMin?.mean ?? 0;
        const y = this.yOfRange(v, 0, maxPp, 196, 32);
        return { id: m.id, label: m.label, color: m.color, x: 118 + i * 142, w: 66, y, h: Math.max(2, 196 - y), val: v.toFixed(2) };
      });
      return { ppTicks, rlfBars, ppBars };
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
      return acc.scatter.map(pt => ({
        x: 68 + (Math.min(20, pt.rtTrue) / 20) * 468,
        y: this.yOfRange(Math.min(20, pt.rtPred), 0, 20, 196, 32)
      }));
    },
    p4K3Chart() {
      const k3 = this.state.part4?.k3 || {};
      const vars = [
        { id: 's1', color: '#68c9a6' },
        { id: 's2', color: '#e6b878' },
        { id: 's3', color: '#38bdf8' },
        { id: 's4', color: '#c084fc' }
      ];
      const vals = [];
      [2, 5, 10].forEach(sp => vars.forEach(v => vals.push(k3[`${v.id}|${sp}`]?.handovers?.mean || 0)));
      const maxVal = Math.max(2.5, ...vals) * 1.15;
      const yTicks = this.makeTicks(0, maxVal, 4, 196, 32, '');
      const bars = [];
      [2, 5, 10].forEach((sp, gi) => {
        vars.forEach((v, vi) => {
          const val = k3[`${v.id}|${sp}`]?.handovers?.mean || 0;
          const y = this.yOfRange(val, 0, maxVal, 196, 32);
          bars.push({
            id: `${sp}_${v.id}`, x: 80 + gi * 156 + vi * 29, w: 23, y, h: Math.max(2, 196 - y),
            color: v.color, val: val.toFixed(1), groupLabel: vi === 1 ? `${sp} m/s` : null, groupX: 80 + gi * 156 + 55
          });
        });
      });
      return { yTicks, bars };
    },
    p4LoadTicks() { return [0, 25, 50, 75, 85, 95].map(l => ({ x: 68 + (l / 95) * 468, label: `${l}%` })); },
    p4K4SweepLines() {
      const sw = this.state.part4?.k4Sweep || {};
      const loads = [0, 25, 50, 75, 85, 95];
      return [
        { id: 's1', color: '#68c9a6' },
        { id: 's2', color: '#e6b878' },
        { id: 's3', color: '#38bdf8' },
        { id: 's4', color: '#c084fc' }
      ].map(v => {
        const points = loads.map(l => {
          const x = 68 + (l / 95) * 468;
          const val = sw[`${v.id}|${l}`]?.overloadPct?.mean ?? 0;
          return `${x.toFixed(1)},${this.yOfRange(val, 0, 100, 196, 32).toFixed(1)}`;
        }).join(' ');
        return { ...v, points };
      });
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
      return specs.map(sp => {
        const tr = k3[`${sp.id}|5`]?.sampleTrace || [];
        return { ...sp, yMid: (sp.yTop + sp.yBot) / 2 + 4, points: this.gwTimelinePoints(tr, 76, 796, sp.yTop, sp.yBot) };
      });
    },
    p4SkipChart() {
      const k3 = this.state.part4?.k3 || {};
      const groups = [
        { sp: 5, label: 'K3 · 5 m/s' },
        { sp: 10, label: 'K3 · 10 m/s' }
      ];
      const bars = [];
      groups.forEach((g, gi) => {
        const items = [
          { id: 's3_skip', v: k3[`s3|${g.sp}`]?.skippedCPct?.mean ?? 0, color: '#38bdf8' },
          { id: 's3_ben', v: k3[`s3|${g.sp}`]?.beneficialSkipPct?.mean ?? 0, color: '#68c9a6' },
          { id: 's4_skip', v: k3[`s4|${g.sp}`]?.skippedCPct?.mean ?? 0, color: '#c084fc' },
          { id: 's4_ben', v: k3[`s4|${g.sp}`]?.beneficialSkipPct?.mean ?? 0, color: '#e6b878' }
        ];
        items.forEach((it, ii) => {
          const y = this.yOfRange(it.v, 0, 100, 196, 32);
          bars.push({
            id: `${g.sp}_${it.id}`, x: 94 + gi * 224 + ii * 44, w: 34, y, h: Math.max(2, 196 - y),
            color: it.color, val: Math.round(it.v), groupLabel: ii === 1 ? g.label : null, groupX: 94 + gi * 224 + 82
          });
        });
      });
      return bars;
    },
    p4K5Chart() {
      const k5 = this.state.part4?.k5 || {};
      const vars = ['s1', 's2', 's3', 's4'];
      const bars = [];
      vars.forEach((v, vi) => {
        const d = k5[`${v}|5`] || {};
        const items = [
          { id: 'unsafe', val: d.unsafeSkipPct?.mean ?? 0, color: '#f59e0b' },
          { id: 'rlf', val: d.rlfPct?.mean ?? 0, color: '#ef4444' }
        ];
        items.forEach((it, ii) => {
          const y = this.yOfRange(it.val, 0, 100, 196, 32);
          bars.push({
            id: `${v}_${it.id}`, x: 88 + vi * 112 + ii * 38, w: 32, y, h: Math.max(2, 196 - y),
            color: it.color, val: Math.round(it.val), groupLabel: ii === 0 ? v.toUpperCase() : null, groupX: 88 + vi * 112 + 34
          });
        });
      });
      return bars;
    },
    part4TableRows() {
      const p4 = this.state.part4 || {};
      const vars = [
        { id: 's1', label: 'S1 · SAW (2c)', color: '#68c9a6' },
        { id: 's2', label: 'S2 · SAW + RT', color: '#e6b878' },
        { id: 's3', label: 'S3 · SAW + RT + Skip', color: '#38bdf8' },
        { id: 's4', label: 'S4 · SAW + RT + Load-Skip', color: '#c084fc' }
      ];
      const out = [];
      for (const [scen, mapKey, sp] of [['K3 (5 m/s)', 'k3', 5], ['K4 (C=85%)', 'k4', 5], ['K5 (Safety)', 'k5', 5]]) {
        for (const v of vars) {
          const d = p4[mapKey]?.[`${v.id}|${sp}`];
          if (d) out.push({ key: `${mapKey}_${v.id}`, scen, ...v, data: d });
        }
      }
      return out;
    },
    part5HasData() { return Object.keys(this.state.part5?.k1 || {}).length > 0; },
    part5SummaryRows() {
      const p5 = this.state.part5 || {};
      const vars = [
        { id: 'rssi', label: 'A1 · RSSI (Tuned)', color: '#68c9a6' },
        { id: 'topsis', label: 'A2 · TOPSIS (Tuned)', color: '#679de4' },
        { id: 'b1_saw', label: 'B1 · SAW (Tuned)', color: '#e6b878' },
        { id: 'b2_saw_rt', label: 'B2 · SAW + RT', color: '#f59e0b' },
        { id: 'b3_saw_attt', label: 'B3 · SAW + RT + Adaptive TTT', color: '#38bdf8' },
        { id: 'b4_saw_skip', label: 'B4 · SAW + RT + Load-Skip', color: '#a78bfa' },
        { id: 'b5_arts_saw', label: 'B5 · ARTS-SAW (Đề xuất)', color: '#c084fc' },
        { id: 'arts_topsis', label: 'ARTS-TOPSIS (Đối chứng)', color: '#94a3b8' }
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
        { name: 'K1 (10 m/s) RLF: ARTS-SAW vs RSSI', test: "McNemar's test", res: st.k1_rlf_vs_rssi },
        { name: 'K1 (10 m/s) Delay: ARTS-SAW vs SAW tuned', test: 'Wilcoxon signed-rank', res: st.k1_delay_vs_saw },
        { name: 'K2 (2 m/s) PP/min: ARTS-SAW vs RSSI', test: 'Wilcoxon signed-rank', res: st.k2_pp_vs_rssi },
        { name: 'K3 (5 m/s) HO Count: ARTS-SAW vs SAW tuned', test: 'Wilcoxon signed-rank', res: st.k3_ho_vs_saw },
        { name: 'K4 (5 m/s) Overload: ARTS-SAW vs RSSI', test: 'Wilcoxon signed-rank', res: st.k4_overload_vs_rssi }
      ];
    },
    p5K3Chart() {
      const k3 = this.state.part5?.k3 || {};
      const vars = [
        { id: 'b1_saw', shortLabel: 'B1', color: '#e6b878' },
        { id: 'b2_saw_rt', shortLabel: 'B2', color: '#f59e0b' },
        { id: 'b3_saw_attt', shortLabel: 'B3', color: '#38bdf8' },
        { id: 'b4_saw_skip', shortLabel: 'B4', color: '#a78bfa' },
        { id: 'b5_arts_saw', shortLabel: 'ARTS-SAW', color: '#c084fc' }
      ];
      const maxVal = Math.max(2.0, ...vars.map(v => k3[`${v.id}|5`]?.handovers?.mean || 0)) * 1.15;
      const yTicks = this.makeTicks(0, maxVal, 4, 196, 32, '');
      const bars = vars.map((v, i) => {
        const val = k3[`${v.id}|5`]?.handovers?.mean || 0;
        const y = this.yOfRange(val, 0, maxVal, 196, 32);
        return { ...v, x: 86 + i * 90, w: 52, y, h: Math.max(2, 196 - y), val: val.toFixed(2) };
      });
      return { yTicks, bars };
    },
    p5K2Chart() {
      const k2 = this.state.part5?.k2 || {};
      const vars = [
        { id: 'rssi', shortLabel: 'RSSI', color: '#68c9a6' },
        { id: 'topsis', shortLabel: 'TOPSIS', color: '#679de4' },
        { id: 'b1_saw', shortLabel: 'B1', color: '#e6b878' },
        { id: 'b2_saw_rt', shortLabel: 'B2', color: '#f59e0b' },
        { id: 'b3_saw_attt', shortLabel: 'B3', color: '#38bdf8' },
        { id: 'b4_saw_skip', shortLabel: 'B4', color: '#a78bfa' },
        { id: 'b5_arts_saw', shortLabel: 'B5', color: '#c084fc' }
      ];
      const maxVal = Math.max(4, ...vars.map(v => k2[v.id]?.pingPongPerMin?.mean || 0)) * 1.15;
      const yTicks = this.makeTicks(0, maxVal, 4, 196, 32, '');
      const bars = vars.map((v, i) => {
        const val = k2[v.id]?.pingPongPerMin?.mean || 0;
        const y = this.yOfRange(val, 0, maxVal, 196, 32);
        return { ...v, x: 78 + i * 65, w: 40, y, h: Math.max(2, 196 - y), val: val.toFixed(2) };
      });
      return { yTicks, bars };
    },
    p5K1RlfLines() {
      const k1 = this.state.part5?.k1 || {};
      const xs = { 2: 120, 5: 302, 10: 484 };
      return [
        { id: 'rssi', color: '#68c9a6' },
        { id: 'topsis', color: '#679de4' },
        { id: 'b1_saw', color: '#e6b878' },
        { id: 'b5_arts_saw', color: '#c084fc' }
      ].map(m => {
        const pts = [2, 5, 10].map(sp => {
          const val = k1[`${m.id}|${sp}`]?.rlfPct?.mean ?? 0;
          return { sp, x: xs[sp], y: this.yOfRange(val, 0, 100, 196, 32) };
        });
        return { ...m, pts, points: pts.map(p => `${p.x},${p.y.toFixed(1)}`).join(' ') };
      });
    },
    p5LossChart() {
      const k1 = this.state.part5?.k1 || {};
      const vars = [
        { id: 'rssi', shortLabel: 'RSSI', color: '#68c9a6' },
        { id: 'topsis', shortLabel: 'TOPSIS', color: '#679de4' },
        { id: 'b1_saw', shortLabel: 'B1', color: '#e6b878' },
        { id: 'b2_saw_rt', shortLabel: 'B2', color: '#f59e0b' },
        { id: 'b3_saw_attt', shortLabel: 'B3', color: '#38bdf8' },
        { id: 'b4_saw_skip', shortLabel: 'B4', color: '#a78bfa' },
        { id: 'b5_arts_saw', shortLabel: 'B5', color: '#c084fc' }
      ];
      return vars.map((v, i) => {
        const val = k1[`${v.id}|10`]?.rlfPct?.mean ?? 0;
        const y = this.yOfRange(val, 0, 100, 196, 32);
        return { ...v, x: 78 + i * 65, w: 40, y, h: Math.max(2, 196 - y), val: val.toFixed(1) };
      });
    },
    p5K4OverloadChart() {
      const k4 = this.state.part5?.k4 || {};
      const vars = [
        { id: 'rssi', shortLabel: 'RSSI', color: '#68c9a6' },
        { id: 'topsis', shortLabel: 'TOPSIS', color: '#679de4' },
        { id: 'b1_saw', shortLabel: 'B1', color: '#e6b878' },
        { id: 'b3_saw_attt', shortLabel: 'B3', color: '#38bdf8' },
        { id: 'b4_saw_skip', shortLabel: 'B4', color: '#a78bfa' },
        { id: 'b5_arts_saw', shortLabel: 'B5', color: '#c084fc' }
      ];
      return vars.map((v, i) => {
        const val = k4[`${v.id}|5`]?.overloadPct?.mean ?? 0;
        const y = this.yOfRange(val, 0, 100, 196, 32);
        return { ...v, x: 82 + i * 74, w: 46, y, h: Math.max(2, 196 - y), val: val.toFixed(1) };
      });
    },
    p5RssiTimeTicks() { return this.traceTimeTicks(this.state.part5?.k1?.['b5_arts_saw|10']?.sampleTrace || [], 68, 536); },
    p5TelemetryLines() {
      const k1 = this.state.part5?.k1 || {};
      return [
        { id: 'b1_saw', color: '#e6b878' },
        { id: 'b5_arts_saw', color: '#c084fc' }
      ].map(m => ({
        ...m, points: this.telemetryPoints(k1[`${m.id}|10`]?.sampleTrace || [], 68, 536, 196, 32)
      }));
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
        { id: 'b1_saw', color: '#e6b878' },
        { id: 'b2_saw_rt', color: '#f59e0b' },
        { id: 'b3_saw_attt', color: '#38bdf8' },
        { id: 'b4_saw_skip', color: '#a78bfa' },
        { id: 'b5_arts_saw', color: '#c084fc' }
      ];
      const maxX = Math.max(100, this.p5CdfMax);
      return vars.map(v => {
        const cdf = k1[`${v.id}|10`]?.delayCdf || [];
        const points = cdf.map(pt => `${(68 + (pt.x / maxX) * 468).toFixed(1)},${this.yOfRange(pt.cdf, 0, 1, 196, 32).toFixed(1)}`).join(' ');
        return { ...v, points };
      });
    },
    p5K5TimeTicks() { return this.traceTimeTicks(this.state.part5?.k5?.['b5_arts_saw|5']?.sampleTrace || [], 68, 536); },
    p5K5Timeline() {
      const tr = this.state.part5?.k5?.['b5_arts_saw|5']?.sampleTrace || [];
      return this.gwTimelinePoints(tr, 68, 536, 40, 180);
    }
  },
  methods: {
    sendCmd(action, extra = {}) { this.send({ payload: { action, ...extra } }); },
    methodColor(id) { return { rssi: '#68c9a6', saw: '#e6b878', topsis: '#679de4' }[id] || '#679de4'; },
    fmtCI(st) { return (!st || !Number.isFinite(st.mean)) ? '—' : `${st.mean.toFixed(2)} ± ${st.ci95.toFixed(2)}`; },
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
    telemetryPoints(trace, xLeft, xRight, yBot, yTop) {
      if (!trace || !trace.length) return '';
      const maxT = Math.max(1, trace[trace.length - 1].tSec || 1);
      return trace.map(pt => {
        const x = xLeft + ((pt.tSec || 0) / maxT) * (xRight - xLeft);
        let rate = 0;
        if (pt.serving && !pt.switched) {
          const rssi = pt.serving === 'A' ? pt.rssiA : pt.serving === 'B' ? pt.rssiB : pt.rssiC;
          rate = rssi >= -75 ? 50 : Math.max(10, Math.round(50 + (rssi + 75) * 2.5));
        }
        return `${x.toFixed(1)},${this.yOfRange(rate, 0, 60, yBot, yTop).toFixed(1)}`;
      }).join(' ');
    },
    servingRssiPoints(trace, xLeft, xRight, yBot, yTop) {
      if (!trace || !trace.length) return '';
      const maxT = Math.max(1, trace[trace.length - 1].tSec || 1);
      return trace.map(pt => {
        const x = xLeft + ((pt.tSec || 0) / maxT) * (xRight - xLeft);
        const rssi = pt.serving === 'A' ? pt.rssiA : pt.serving === 'B' ? pt.rssiB : pt.serving === 'C' ? pt.rssiC : -85;
        return `${x.toFixed(1)},${this.yOfRange(rssi, -85, -40, yBot, yTop).toFixed(1)}`;
      }).join(' ');
    },
    gwTimelinePoints(trace, xLeft, xRight, yTop, yBot) {
      if (!trace || !trace.length) return '';
      const maxT = Math.max(1, trace[trace.length - 1].tSec || 1);
      const span = yBot - yTop;
      const yOfGw = (gw) => {
        if (gw === 'A') return yTop;
        if (gw === 'C') return yTop + span * 0.36;
        if (gw === 'B') return yTop + span * 0.72;
        return yBot; // Disconnected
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
