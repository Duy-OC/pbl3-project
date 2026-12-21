<template>
  <section class="noc noc-research">
    <header class="noc-heading">
      <div>
        <h1>PBL3 · Đo &amp; Đánh giá Handover (RSSI · SAW · TOPSIS · ARTS-SAW)</h1>
        <p>Bay SITL lấy CSV quỹ đạo gốc → Mô phỏng công bằng 200 seed (đồng bộ 3 tiêu chí C++) → Quét H &amp; TTT → Ablation Study ARTS-SAW (Skip + Adaptive TTT + 3D NLoS)</p>
      </div>
      <div class="noc-badge">Lưu tại <b>docs/ketqua/handover/study_results.json</b></div>
    </header>

    <!-- BƯỚC 0: BAY THẬT LẤY 4 FILE CSV -->
    <div class="noc-panel">
      <div class="noc-toolbar">
        <h2>Bước 0 · Bay PX4 SITL lấy CSV quỹ đạo gốc (Không áp dụng handover, H=0, TTT=0)</h2>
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
              <th>Kịch bản</th><th>Tốc độ</th><th>Trạng thái</th><th>Số mẫu</th><th>File CSV (Link mở/tải)</th>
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
        <div class="noc-segments" role="group" aria-label="Chọn lộ trình xem trên bản đồ">
          <button type="button" :aria-pressed="mapPreview==='K1'" @click="mapPreview='K1'">K1 · A → B</button>
          <button type="button" :aria-pressed="mapPreview==='K2'" @click="mapPreview='K2'">K2 · Dao động x=30</button>
          <button type="button" :aria-pressed="mapPreview==='K3'" @click="mapPreview='K3'">K3 · A → C → B (Skip)</button>
          <button type="button" :aria-pressed="mapPreview==='K4'" @click="mapPreview='K4'">K4 · Quá tải C=85%</button>
        </div>
      </div>
      <div class="noc-study-grid" style="grid-template-columns:minmax(0,1.45fr) minmax(0,1fr);align-items:start">
        <div>
          <svg viewBox="0 0 640 370" class="noc-svg-box" role="img" :aria-label="'Bản đồ lộ trình ' + mapPreview">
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
            <g v-if="routeMap.origin">
              <circle :cx="routeMap.origin.x" :cy="routeMap.origin.y" r="4" fill="#cbd5e1" stroke="#0b1320" stroke-width="1.2"/>
              <text :x="routeMap.origin.x - 10" :y="routeMap.origin.y + 15" fill="#cbd5e1" font-size="9.5">Home (0,0)</text>
            </g>
            <line v-for="(seg, si) in routeMap.segments" :key="'seg'+si" :x1="seg.x1" :y1="seg.y1" :x2="seg.x2" :y2="seg.y2" stroke="#38bdf8" stroke-width="2.5" marker-end="url(#pbl3-arrow)"/>
            <g v-for="wp in routeMap.waypoints" :key="'wp'+wp.idx">
              <circle :cx="wp.x" :cy="wp.y" r="8.2" :fill="wp.isStart ? '#22c55e' : wp.isEnd ? '#f59e0b' : '#1d4ed8'" stroke="#e5edf9" stroke-width="1.3">
                <title>WP{{ wp.idx }}: ({{ wp.wx }}, {{ wp.wy }}, {{ wp.wz }} m)</title>
              </circle>
              <text :x="wp.x" :y="wp.y + 3.5" text-anchor="middle" fill="#fff" font-size="9.5" font-weight="700">{{ wp.idx }}</text>
            </g>
            <path d="M608 46V22l-5 6m5-6 5 6" stroke="#afc0d5" fill="none" stroke-width="1.5"/>
            <text x="608" y="16" text-anchor="middle" fill="#afc0d5" font-size="11" font-weight="600">N (+Y)</text>
          </svg>
          <div style="display:flex;flex-wrap:wrap;gap:12px;margin-top:6px;font-size:11.5px;color:#b2c2d6">
            <span><b style="color:#22c55e">●</b> WP1 bắt đầu</span>
            <span><b style="color:#38bdf8">➔</b> Hướng bay</span>
            <span><b style="color:#f59e0b">●</b> Điểm cuối</span>
            <span><b style="color:#f3b6c4">■</b> {{ mapBuildings.length }} tòa nhà 3D (NLoS -15 dB)</span>
            <span><b style="color:#cbd5e1">┅</b> Cất cánh Home (0,0)</span>
          </div>
        </div>
        <div style="font-size:12.5px;line-height:1.55;color:#cfe0f5">
          <div style="background:#0e1928;border:1px solid #293b51;border-radius:7px;padding:9px 11px;margin-bottom:9px">
            <small style="display:block;color:#83b5f7;margin-bottom:4px">WAYPOINT (WORLD ENU · M) · {{ previewRouteSpec.speeds }}</small>
            <div v-for="wp in routeMap.waypoints" :key="'wpl_'+wp.idx" style="font-family:monospace;font-size:12px;color:#dbe7f5">
              WP{{ wp.idx }}: ({{ wp.wx }}, {{ wp.wy }}, {{ wp.wz }} m)
              <span v-if="wp.isStart" style="color:#6ad8ab"> · Bắt đầu</span>
              <span v-else-if="wp.isEnd" style="color:#f2c374"> · Kết thúc</span>
            </div>
          </div>
          <p class="noc-quiet" style="margin:0">{{ previewRouteSpec.note }}</p>
        </div>
      </div>
    </div>

    <!-- CHỌN 4 PHẦN CHÍNH -->
    <div class="noc-study-toolbar">
      <div class="noc-segments" role="group">
        <button type="button" :aria-pressed="activePart===1" @click="activePart=1">Phần 1 · So sánh 3 thuật toán (H=0, TTT=0)</button>
        <button type="button" :aria-pressed="activePart===2" @click="activePart=2">Phần 2 · Quét H &amp; TTT + Vùng an toàn</button>
        <button type="button" :aria-pressed="activePart===3" @click="activePart=3">Phần 3 · Điểm khuyến nghị</button>
        <button type="button" :aria-pressed="activePart===4" @click="activePart=4">Phần 4 · Đề xuất ARTS-SAW &amp; Ablation</button>
      </div>
      <div style="display:flex;flex-wrap:wrap;gap:14px;font-size:12px;color:#cfe0f5;align-items:center">
        <span style="display:inline-flex;align-items:center;gap:5px"><i style="width:12px;height:12px;background:#68c9a6;display:inline-block;border-radius:2px"></i><b>RSSI</b></span>
        <span style="display:inline-flex;align-items:center;gap:5px"><i style="width:12px;height:12px;background:#e6b878;display:inline-block;border-radius:2px"></i><b>SAW</b></span>
        <span style="display:inline-flex;align-items:center;gap:5px"><i style="width:12px;height:12px;background:#679de4;display:inline-block;border-radius:2px"></i><b>TOPSIS</b></span>
        <span style="display:inline-flex;align-items:center;gap:5px"><i style="width:12px;height:12px;background:#c084fc;display:inline-block;border-radius:2px"></i><b>ARTS-SAW</b></span>
        <span style="display:inline-flex;align-items:center;gap:5px"><i style="width:16px;height:2px;border-top:2px dashed #ff7b72;display:inline-block"></i><b>Ngưỡng / Mốc x = 30 m</b></span>
      </div>
    </div>

    <!-- ==================== PHẦN 1 ==================== -->
    <div v-if="activePart===1">
      <div class="noc-panel">
        <div class="noc-study-toolbar" style="margin-bottom:0">
          <div class="noc-actions">
            <button type="button" class="noc-btn" :disabled="isRunning" @click="sendCmd('run_part1', { method: 'rssi' })">▶ Đo RSSI (200 seed)</button>
            <button type="button" class="noc-btn" :disabled="isRunning" @click="sendCmd('run_part1', { method: 'saw' })">▶ Đo SAW (200 seed)</button>
            <button type="button" class="noc-btn" :disabled="isRunning" @click="sendCmd('run_part1', { method: 'topsis' })">▶ Đo TOPSIS (200 seed)</button>
            <button type="button" class="noc-btn noc-btn-primary" :disabled="isRunning" @click="sendCmd('run_part1', { method: 'ALL' })">▶▶ Đo cả 3 thuật toán</button>
          </div>
        </div>
      </div>

      <!-- 4 Hình chính thức Phần 1: K1 (S1, S3) & K2 (S5, K2-a) -->
      <div class="noc-study-grid" v-if="part1K1Rows.length || part1K2Rows.length">
        <!-- Hình 1: S1 -->
        <div class="noc-panel" v-if="part1K1Rows.length">
          <h3>S1 · K1: Lỗi mất kết nối (%) theo tốc độ (CI 95%)</h3>
          <svg viewBox="0 0 560 260" class="noc-svg-box">
            <g v-for="t in s1Chart.yTicks" :key="'s1y'+t.val">
              <line x1="56" :y1="t.y" x2="536" :y2="t.y" stroke="#1f3047" stroke-dasharray="3 3" />
              <text x="50" :y="t.y+4" text-anchor="end" fill="#9fb2cb" font-size="10">{{ t.label }}%</text>
            </g>
            <line x1="56" y1="24" x2="56" y2="202" stroke="#3b5370" />
            <line x1="56" y1="202" x2="536" y2="202" stroke="#3b5370" />
            <g v-for="b in s1Chart.bars" :key="'s1'+b.id">
              <rect :x="b.x" :y="b.y" :width="b.w" :height="b.h" :fill="b.color" rx="3" />
              <line :x1="b.x+b.w/2" :y1="b.errTop" :x2="b.x+b.w/2" :y2="b.errBot" stroke="#fff" stroke-width="1.4" />
              <text :x="b.x+b.w/2" :y="b.y-6" text-anchor="middle" fill="#e5edf9" font-size="10">{{ b.val }}%</text>
              <text v-if="b.groupLabel" :x="b.groupX" y="220" text-anchor="middle" fill="#cfe0f5" font-size="11">{{ b.groupLabel }}</text>
            </g>
            <text x="14" y="114" text-anchor="middle" transform="rotate(-90 14 114)" fill="#a6b7ce" font-size="11">Lỗi mất kết nối (%)</text>
            <text x="296" y="244" text-anchor="middle" fill="#a6b7ce" font-size="11">Tốc độ bay K1 (m/s)</text>
          </svg>
        </div>

        <!-- Hình 2: S3 -->
        <div class="noc-panel" v-if="part1K1Rows.length">
          <h3>S3 · K1: Box plot vị trí x chuyển cell (5 m/s, vạch x = 30 m)</h3>
          <svg viewBox="0 0 560 260" class="noc-svg-box">
            <g v-for="t in makeTicks(15, 45, 5, 202, 24, ' m')" :key="'s3y'+t.val">
              <line x1="56" :y1="t.y" x2="536" :y2="t.y" stroke="#1f3047" stroke-dasharray="3 3" />
              <text x="50" :y="t.y+4" text-anchor="end" fill="#9fb2cb" font-size="10">{{ t.label }}</text>
            </g>
            <line x1="56" y1="24" x2="56" y2="202" stroke="#3b5370" />
            <line x1="56" y1="202" x2="536" y2="202" stroke="#3b5370" />
            <line x1="56" :y1="yOfRange(30, 15, 45, 202, 24)" x2="536" :y2="yOfRange(30, 15, 45, 202, 24)" stroke="#ff7b72" stroke-dasharray="4 3" stroke-width="1.5" />
            <text x="64" :y="yOfRange(30, 15, 45, 202, 24) - 5" fill="#ff7b72" font-size="10">x = 30 m</text>
            <g v-for="bx in s3BoxPlots" :key="'s3'+bx.method">
              <line :x1="bx.cx" :y1="bx.yMin" :x2="bx.cx" :y2="bx.yMax" :stroke="bx.color" stroke-width="1.8" />
              <rect :x="bx.cx-24" :y="bx.yQ3" width="48" :height="Math.max(4, bx.yQ1 - bx.yQ3)" :fill="bx.color" fill-opacity="0.45" :stroke="bx.color" stroke-width="1.8" />
              <line :x1="bx.cx-24" :y1="bx.yMed" :x2="bx.cx+24" :y2="bx.yMed" stroke="#fff" stroke-width="2.2" />
              <text :x="bx.cx" :y="bx.yQ3 - 6" text-anchor="middle" fill="#e5edf9" font-size="10">Med={{ bx.medVal }}m</text>
              <text :x="bx.cx" y="220" text-anchor="middle" fill="#cfe0f5" font-size="11">{{ methodName(bx.method) }}</text>
            </g>
            <text x="14" y="114" text-anchor="middle" transform="rotate(-90 14 114)" fill="#a6b7ce" font-size="11">Vị trí x (m)</text>
            <text x="296" y="244" text-anchor="middle" fill="#a6b7ce" font-size="11">Thuật toán</text>
          </svg>
        </div>

        <!-- Hình 3: S5 -->
        <div class="noc-panel" v-if="part1K2Rows.length">
          <h3>S5 · K2: Ping-pong (lần/phút, CI 95%)</h3>
          <svg viewBox="0 0 560 260" class="noc-svg-box">
            <g v-for="t in s5Chart.yTicks" :key="'s5y'+t.val">
              <line x1="56" :y1="t.y" x2="536" :y2="t.y" stroke="#1f3047" stroke-dasharray="3 3" />
              <text x="50" :y="t.y+4" text-anchor="end" fill="#9fb2cb" font-size="10">{{ t.label }}</text>
            </g>
            <line x1="56" y1="24" x2="56" y2="202" stroke="#3b5370" />
            <line x1="56" y1="202" x2="536" y2="202" stroke="#3b5370" />
            <g v-for="b in s5Chart.bars" :key="'s5'+b.method">
              <rect :x="b.x" :y="b.y" :width="b.w" :height="b.h" :fill="b.color" rx="4" />
              <line :x1="b.x+b.w/2" :y1="b.errTop" :x2="b.x+b.w/2" :y2="b.errBot" stroke="#fff" stroke-width="1.6" />
              <text :x="b.x+b.w/2" :y="b.y-6" text-anchor="middle" fill="#e5edf9" font-size="11">{{ b.val }}</text>
              <text :x="b.x+b.w/2" y="220" text-anchor="middle" fill="#cfe0f5" font-size="11">{{ methodName(b.method) }}</text>
            </g>
            <text x="14" y="114" text-anchor="middle" transform="rotate(-90 14 114)" fill="#a6b7ce" font-size="11">Ping-pong (lần/phút)</text>
            <text x="296" y="244" text-anchor="middle" fill="#a6b7ce" font-size="11">Thuật toán</text>
          </svg>
        </div>

        <!-- Hình 4: K2-a (3 thuật toán xếp chồng trong 1 hình) -->
        <div class="noc-panel" v-if="part1K2Rows.length">
          <h3>K2-a · K2: Vị trí x dao động &amp; Cell phục vụ 3 thuật toán (1 seed)</h3>
          <svg viewBox="0 0 560 280" class="noc-svg-box">
            <!-- Khung trên: Vị trí x (23..37 m) -->
            <g v-for="t in makeTicks(23, 37, 2, 102, 22, 'm')" :key="'k2xy'+t.val">
              <line x1="56" :y1="t.y" x2="536" :y2="t.y" stroke="#1f3047" stroke-dasharray="3 3" />
              <text x="50" :y="t.y+4" text-anchor="end" fill="#9fb2cb" font-size="9">{{ t.label }}</text>
            </g>
            <line x1="56" :y1="yOfRange(30, 23, 37, 102, 22)" x2="536" :y2="yOfRange(30, 23, 37, 102, 22)" stroke="#ff7b72" stroke-dasharray="4 3" stroke-width="1.2" />
            <polyline :points="traceSeries(k2AnySample, 'x', 23, 37, 102, 22)" fill="none" stroke="#9ecbff" stroke-width="1.6" />
            <text x="60" y="16" fill="#9ecbff" font-size="10">― Vị trí x (m) · Đường đứt đỏ: x = 30 m</text>

            <!-- 3 dải bậc thang xếp chồng: RSSI, SAW, TOPSIS -->
            <g v-for="band in k2StackedBands" :key="'band_'+band.method">
              <line x1="56" :y1="band.yB" x2="536" :y2="band.yB" stroke="#18263a" />
              <line x1="56" :y1="band.yA" x2="536" :y2="band.yA" stroke="#23364f" />
              <text x="50" :y="band.yMid" text-anchor="end" :fill="band.color" font-size="10" font-weight="600">{{ methodName(band.method) }}</text>
              <text x="540" :y="band.yB+4" fill="#9fb2cb" font-size="9">B</text>
              <text x="540" :y="band.yA+3" fill="#9fb2cb" font-size="9">A</text>
              <polyline :points="band.points" fill="none" :stroke="band.color" stroke-width="2" />
            </g>

            <line x1="56" y1="22" x2="56" y2="248" stroke="#3b5370" />
            <line x1="56" y1="248" x2="536" y2="248" stroke="#3b5370" />
            <text x="296" y="268" text-anchor="middle" fill="#a6b7ce" font-size="11">Thời gian chuyến bay K2 (s) — dưới = Cell A, trên = Cell B</text>
          </svg>
        </div>
      </div>

      <!-- Bảng chung K1 & K2 -->
      <div class="noc-panel">
        <div class="noc-toolbar">
          <h2>Tổng hợp Phần 1 · Bảng chung K1 (Mean ± CI95% qua 200 seed)</h2>
        </div>
        <div class="noc-scroll">
          <table class="noc-results-table">
            <thead>
              <tr>
                <th>Thuật toán</th><th>Tốc độ</th><th>Lỗi mất kết nối (%)</th><th>Thời gian HO (ms)</th>
                <th>Vị trí x (m)</th><th>Số HO / chuyến</th><th>Thông lượng (kbps)</th><th>Mất gói (%)</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="r in part1K1Rows" :key="'p1k1_'+r.method+'_'+r.speed">
                <th scope="row">{{ methodName(r.method) }}</th>
                <td>{{ r.speed }} m/s</td>
                <td>{{ fmtCI(r.rlfPct) }}</td>
                <td>{{ fmtCI(r.hoDelayMs) }}</td>
                <td>{{ fmtCI(r.hoX) }}</td>
                <td>{{ fmtCI(r.handovers) }}</td>
                <td>{{ fmtCI(r.throughputKbps) }}</td>
                <td>{{ fmtCI(r.plrPct) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <div class="noc-panel">
        <div class="noc-toolbar">
          <h2>Tổng hợp Phần 1 · Bảng chung K2 (2 m/s, biên độ ±5 m, Mean ± CI95% qua 200 seed)</h2>
        </div>
        <div class="noc-scroll">
          <table class="noc-results-table">
            <thead>
              <tr>
                <th>Thuật toán</th><th>Ping-pong (lần/phút)</th><th>Tổng HO (lần/phút)</th>
                <th>Gap lớn nhất (ms)</th><th>Số gap &gt; 500 ms</th><th>Gián đoạn (% thời gian)</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="r in part1K2Rows" :key="'p1k2_'+r.method">
                <th scope="row">{{ methodName(r.method) }}</th>
                <td>{{ fmtCI(r.pingPongPerMin) }}</td>
                <td>{{ fmtCI(r.handoversPerMin) }}</td>
                <td>{{ fmtCI(r.maxGapMs) }}</td>
                <td>{{ fmtCI(r.gapsOver500ms) }}</td>
                <td>{{ fmtCI(r.outagePct) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>

    <!-- ==================== PHẦN 2 ==================== -->
    <div v-if="activePart===2">
      <!-- GĐ1 Baseline -->
      <div class="noc-panel">
        <div class="noc-toolbar">
          <h2>Giai đoạn 1 · Baseline (H = 0, TTT = 0, 200 seed)</h2>
          <button type="button" class="noc-btn noc-btn-primary" :disabled="isRunning" @click="sendCmd('run_part2_baseline')">▶ Chạy Baseline (H=0, TTT=0)</button>
        </div>
        <div v-if="part2BaselineK2Rows.length" class="noc-scroll">
          <table class="noc-results-table">
            <thead>
              <tr><th>Thuật toán</th><th>RLF xấu nhất (%)</th><th>Ping-pong K2 (/phút)</th><th>Tổng HO K2 (/phút)</th><th>Gap max K2 (ms)</th></tr>
            </thead>
            <tbody>
              <tr v-for="r in part2BaselineK2Rows" :key="'p2b'+r.method">
                <th scope="row">{{ methodName(r.method) }}</th>
                <td>{{ fmtCI(r.rlfWorst) }}</td>
                <td>{{ fmtCI(r.pingPongPerMin) }}</td>
                <td>{{ fmtCI(r.handoversPerMin) }}</td>
                <td>{{ fmtCI(r.maxGapMs) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <!-- GĐ2 Quét H (Chỉ vẽ 2 hình: H3 & H1) -->
      <div class="noc-panel">
        <div class="noc-toolbar">
          <h2>Giai đoạn 2 · Quét riêng H (TTT = 0; H = 0..6 dB, 200 seed)</h2>
          <div class="noc-actions">
            <label style="font-size:12px">Ngưỡng lỗi RLF (%): <input v-model.number="threshRlf" type="number" min="0" max="100" step="1" class="noc-input-sm" /></label>
            <label style="font-size:12px">Ngưỡng Ping-pong (/phút): <input v-model.number="threshPingPong" type="number" min="0" max="100" step="0.5" class="noc-input-sm" /></label>
            <button type="button" class="noc-btn noc-btn-primary" :disabled="isRunning" @click="sendCmd('run_sweep_h')">▶ Quét H (TTT = 0)</button>
          </div>
        </div>

        <div v-if="hasSweepH" class="noc-study-grid">
          <div v-for="cfg in hChartsConfig" :key="cfg.id" class="noc-panel">
            <h3>{{ cfg.title }}</h3>
            <svg viewBox="0 0 560 255" class="noc-svg-box">
              <g v-for="t in makeTicks(cfg.minY, cfg.maxY, 4, 198, 24, cfg.unit)" :key="cfg.id+'y'+t.val">
                <line x1="56" :y1="t.y" x2="536" :y2="t.y" stroke="#1f3047" stroke-dasharray="3 3" />
                <text x="50" :y="t.y+4" text-anchor="end" fill="#9fb2cb" font-size="10">{{ t.label }}</text>
              </g>
              <g v-for="h in [0,1,2,3,4,5,6]" :key="cfg.id+'x'+h">
                <line :x1="66 + (h/6)*458" y1="24" :x2="66 + (h/6)*458" y2="198" stroke="#18263a" />
                <text :x="66 + (h/6)*458" y="216" text-anchor="middle" fill="#cfe0f5" font-size="10">{{ h }} dB</text>
              </g>
              <line x1="56" y1="24" x2="56" y2="198" stroke="#3b5370" />
              <line x1="56" y1="198" x2="536" y2="198" stroke="#3b5370" />
              <line v-if="cfg.thresh !== null" x1="56" :y1="yOfRange(cfg.thresh, cfg.minY, cfg.maxY, 198, 24)" x2="536" :y2="yOfRange(cfg.thresh, cfg.minY, cfg.maxY, 198, 24)" stroke="#ff7b72" stroke-dasharray="5 3" stroke-width="1.5" />
              <g v-for="s in sweepHLineSeries(cfg.key, cfg.minY, cfg.maxY)" :key="cfg.id+s.method">
                <polyline :points="s.points" fill="none" :stroke="s.color" stroke-width="2.2" />
                <circle v-for="p in s.pts" :key="cfg.id+'p'+s.method+p.xVal" :cx="p.x" :cy="p.y" r="3.6" :fill="s.color">
                  <title>{{ methodName(s.method) }} H={{ p.xVal }}dB: {{ p.val }}</title>
                </circle>
              </g>
              <text x="14" y="112" text-anchor="middle" transform="rotate(-90 14 112)" fill="#a6b7ce" font-size="11">{{ cfg.yLabel }}</text>
              <text x="296" y="240" text-anchor="middle" fill="#a6b7ce" font-size="11">Hysteresis H (dB)</text>
            </svg>
          </div>
        </div>
        <p v-if="hasSweepH" class="noc-note" style="margin-top:8px">{{ hRangeSummary }}</p>
      </div>

      <!-- GĐ3 Quét TTT (Chỉ vẽ 2 hình: T3 & T1) -->
      <div class="noc-panel">
        <div class="noc-toolbar">
          <h2>Giai đoạn 3 · Quét riêng TTT (H = 0; TTT = 0..500 ms, 200 seed)</h2>
          <button type="button" class="noc-btn noc-btn-primary" :disabled="isRunning" @click="sendCmd('run_sweep_ttt')">▶ Quét TTT (H = 0)</button>
        </div>

        <div v-if="hasSweepTTT" class="noc-study-grid">
          <div v-for="cfg in tttChartsConfig" :key="cfg.id" class="noc-panel">
            <h3>{{ cfg.title }}</h3>
            <svg viewBox="0 0 560 255" class="noc-svg-box">
              <g v-for="t in makeTicks(cfg.minY, cfg.maxY, 4, 198, 24, cfg.unit)" :key="cfg.id+'y'+t.val">
                <line x1="56" :y1="t.y" x2="536" :y2="t.y" stroke="#1f3047" stroke-dasharray="3 3" />
                <text x="50" :y="t.y+4" text-anchor="end" fill="#9fb2cb" font-size="10">{{ t.label }}</text>
              </g>
              <g v-for="tv in [0,100,200,300,400,500]" :key="cfg.id+'x'+tv">
                <line :x1="66 + (tv/500)*458" y1="24" :x2="66 + (tv/500)*458" y2="198" stroke="#18263a" />
                <text :x="66 + (tv/500)*458" y="216" text-anchor="middle" fill="#cfe0f5" font-size="10">{{ tv }}</text>
              </g>
              <line x1="56" y1="24" x2="56" y2="198" stroke="#3b5370" />
              <line x1="56" y1="198" x2="536" y2="198" stroke="#3b5370" />
              <line v-if="cfg.thresh !== null" x1="56" :y1="yOfRange(cfg.thresh, cfg.minY, cfg.maxY, 198, 24)" x2="536" :y2="yOfRange(cfg.thresh, cfg.minY, cfg.maxY, 198, 24)" stroke="#ff7b72" stroke-dasharray="5 3" stroke-width="1.5" />
              <g v-for="s in sweepTTTLineSeries(cfg.key, cfg.minY, cfg.maxY)" :key="cfg.id+s.method">
                <polyline :points="s.points" fill="none" :stroke="s.color" stroke-width="2.2" />
                <circle v-for="p in s.pts" :key="cfg.id+'p'+s.method+p.xVal" :cx="p.x" :cy="p.y" r="3.6" :fill="s.color">
                  <title>{{ methodName(s.method) }} TTT={{ p.xVal }}ms: {{ p.val }}</title>
                </circle>
              </g>
              <text x="14" y="112" text-anchor="middle" transform="rotate(-90 14 112)" fill="#a6b7ce" font-size="11">{{ cfg.yLabel }}</text>
              <text x="296" y="240" text-anchor="middle" fill="#a6b7ce" font-size="11">Time-To-Trigger TTT (ms)</text>
            </svg>
          </div>
        </div>
        <p v-if="hasSweepTTT" class="noc-note" style="margin-top:8px">{{ tttRangeSummary }}</p>
      </div>

      <!-- GĐ4 Heatmap H x TTT (Chỉ vẽ 2 hình chính thức: Heatmap vùng an toàn & Cột diện tích vùng an toàn) -->
      <div class="noc-panel">
        <div class="noc-toolbar">
          <h2>Giai đoạn 4 · Lưới H × TTT &amp; Vùng an toàn (200 seed / ô)</h2>
          <div class="noc-actions">
            <label style="font-size:12px">H từ <input v-model.number="hmHMin" type="number" min="0" max="6" class="noc-input-sm" /></label>
            <label style="font-size:12px">đến <input v-model.number="hmHMax" type="number" min="0" max="6" class="noc-input-sm" /></label>
            <label style="font-size:12px">TTT từ <input v-model.number="hmTMin" type="number" min="0" max="500" step="100" class="noc-input-sm" /></label>
            <label style="font-size:12px">đến <input v-model.number="hmTMax" type="number" min="0" max="500" step="100" class="noc-input-sm" /></label>
            <button type="button" class="noc-btn noc-btn-primary" :disabled="isRunning" @click="sendCmd('run_heatmap', { opts: { hMin: hmHMin, hMax: hmHMax, tttMin: hmTMin, tttMax: hmTMax } })">
              ▶ Chạy Heatmap (H × TTT)
            </button>
          </div>
        </div>

        <div v-if="hasHeatmap">
          <!-- Điều chỉnh ngưỡng vùng an toàn trực tiếp trên Heatmap -->
          <div class="noc-study-toolbar" style="margin:8px 0 10px;padding:8px 10px;background:#0f1926;border:1px solid #22344d;border-radius:6px">
            <div class="noc-actions">
              <strong style="font-size:12px;color:#cfe0f5">Điều chỉnh ngưỡng vùng an toàn:</strong>
              <label style="font-size:12px">Ngưỡng Ping-pong (/phút): <input v-model.number="threshPingPong" type="number" min="0" max="100" step="0.5" class="noc-input-sm" /></label>
              <label style="font-size:12px">Ngưỡng lỗi RLF (%): <input v-model.number="threshRlf" type="number" min="0" max="100" step="1" class="noc-input-sm" /></label>
            </div>
            <div class="noc-actions">
              <button type="button" class="noc-btn" @click="threshPingPong=3; threshRlf=20">Mặc định (3 / 20%)</button>
              <button type="button" class="noc-btn" @click="threshPingPong=2; threshRlf=10">Chặt (2 / 10%)</button>
              <button type="button" class="noc-btn" @click="threshPingPong=1; threshRlf=0">Rất chặt (1 / 0%)</button>
            </div>
          </div>

          <!-- Hình 9: Heatmap vùng an toàn (3 thuật toán cạnh nhau) -->
          <h3 style="margin:10px 0 4px">Heatmap Vùng an toàn (Cột ngang X: TTT [ms] · Hàng dọc Y: H [dB])</h3>
          <p class="noc-quiet" style="margin:0 0 8px">
            <strong style="color:#68c9a6">Ô Xanh (OK):</strong> đạt cả 2 ngưỡng (Ping-pong ≤ {{ threshPingPong }}/phút và RLF ≤ {{ threshRlf }}%) ·
            <strong style="color:#ff7b72">Ô Đỏ (X):</strong> vượt ngưỡng ·
            <strong style="color:#fff">★:</strong> Điểm khuyến nghị ở giữa vùng xanh.
          </p>
          <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:10px">
            <div v-for="m in ['rssi','saw','topsis']" :key="'hmsafe'+m" class="noc-panel">
              <div class="noc-toolbar" style="margin-bottom:6px">
                <strong>{{ methodName(m) }}</strong>
                <span class="noc-quiet">★ ({{ recommendedConfigs[m].h }} dB, {{ recommendedConfigs[m].ttt }} ms)</span>
              </div>
              <div class="noc-scroll">
                <table class="noc-hm-table">
                  <thead>
                    <tr><th>H \ TTT</th><th v-for="t in hmTVals" :key="'ht'+t">{{ t }}ms</th></tr>
                  </thead>
                  <tbody>
                    <tr v-for="h in hmHVals" :key="'hh'+h">
                      <th>{{ h }} dB</th>
                      <td v-for="t in hmTVals" :key="'hc'+h+'_'+t"
                          :style="{background: hmSafeCell(m, h, t).bg, outline: hmSafeCell(m, h, t).isStar ? '2px solid #fff' : 'none'}">
                        {{ hmSafeCell(m, h, t).isStar ? '★' : hmSafeCell(m, h, t).text }}
                      </td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </div>
          </div>

          <!-- Hình 10: Cột diện tích vùng an toàn -->
          <div class="noc-panel" style="margin-top:12px;max-width:600px">
            <h3>Diện tích vùng an toàn (Số ô xanh đạt chuẩn mỗi thuật toán)</h3>
            <svg viewBox="0 0 560 250" class="noc-svg-box">
              <g v-for="t in makeTicks(0, Math.max(5, ...safeAreaBars.map(b=>b.count)), 4, 195, 24, ' ô')" :key="'say'+t.val">
                <line x1="56" :y1="t.y" x2="536" :y2="t.y" stroke="#1f3047" stroke-dasharray="3 3" />
                <text x="50" :y="t.y+4" text-anchor="end" fill="#9fb2cb" font-size="10">{{ t.label }}</text>
              </g>
              <line x1="56" y1="24" x2="56" y2="195" stroke="#3b5370" />
              <line x1="56" y1="195" x2="536" y2="195" stroke="#3b5370" />
              <g v-for="b in safeAreaBars" :key="'sa'+b.method">
                <rect :x="b.x" :y="b.y" :width="b.w" :height="b.h" :fill="b.color" rx="4" />
                <text :x="b.x+b.w/2" :y="b.y-6" text-anchor="middle" fill="#e5edf9" font-size="11">{{ b.count }} ô</text>
                <text :x="b.x+b.w/2" y="214" text-anchor="middle" fill="#cfe0f5" font-size="11">{{ methodName(b.method) }}</text>
              </g>
              <text x="14" y="110" text-anchor="middle" transform="rotate(-90 14 110)" fill="#a6b7ce" font-size="11">Số ô xanh (ô)</text>
              <text x="296" y="238" text-anchor="middle" fill="#a6b7ce" font-size="11">Thuật toán</text>
            </svg>
          </div>
        </div>
      </div>
    </div>

    <!-- ==================== PHẦN 3 ==================== -->
    <div v-if="activePart===3">
      <div class="noc-panel">
        <div class="noc-toolbar">
          <h2>Phần 3 · Chạy lại đối chứng với điểm khuyến nghị (H*, TTT*) của từng thuật toán</h2>
          <button type="button" class="noc-btn noc-btn-primary" :disabled="isRunning" @click="sendCmd('run_part3', { configs: recommendedConfigs })">
            ▶ Chạy lại Phần 3 (200 seed)
          </button>
        </div>
        <div class="noc-study-toolbar" style="margin-bottom:0">
          <span v-for="m in ['rssi','saw','topsis']" :key="'rec'+m" style="font-size:13px">
            <strong>{{ methodName(m) }}:</strong> H = {{ recommendedConfigs[m].h }} dB, TTT = {{ recommendedConfigs[m].ttt }} ms
          </span>
        </div>
      </div>

      <div class="noc-panel" v-if="part3K1Rows.length">
        <h3>Bảng so sánh cuối cùng tại điểm khuyến nghị · K1 (Mean ± CI95%)</h3>
        <div class="noc-scroll">
          <table class="noc-results-table">
            <thead>
              <tr>
                <th>Thuật toán</th><th>Tốc độ</th><th>Lỗi mất kết nối (%)</th><th>Thời gian HO (ms)</th>
                <th>Vị trí x (m)</th><th>Thông lượng (kbps)</th><th>Mất gói (%)</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="r in part3K1Rows" :key="'p3k1_'+r.method+'_'+r.speed">
                <th scope="row">{{ methodName(r.method) }}</th>
                <td>{{ r.speed }} m/s</td>
                <td>{{ fmtCI(r.rlfPct) }}</td>
                <td>{{ fmtCI(r.hoDelayMs) }}</td>
                <td>{{ fmtCI(r.hoX) }}</td>
                <td>{{ fmtCI(r.throughputKbps) }}</td>
                <td>{{ fmtCI(r.plrPct) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <div class="noc-panel" v-if="part3K2Rows.length">
        <h3>Bảng so sánh cuối cùng tại điểm khuyến nghị · K2 (2 m/s, biên độ ±5 m, Mean ± CI95%)</h3>
        <div class="noc-scroll">
          <table class="noc-results-table">
            <thead>
              <tr>
                <th>Thuật toán</th><th>Ping-pong (lần/phút)</th><th>Tổng HO (lần/phút)</th>
                <th>Gap lớn nhất (ms)</th><th>Số gap &gt; 500 ms</th><th>Gián đoạn (%)</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="r in part3K2Rows" :key="'p3k2_'+r.method">
                <th scope="row">{{ methodName(r.method) }}</th>
                <td>{{ fmtCI(r.pingPongPerMin) }}</td>
                <td>{{ fmtCI(r.handoversPerMin) }}</td>
                <td>{{ fmtCI(r.maxGapMs) }}</td>
                <td>{{ fmtCI(r.gapsOver500ms) }}</td>
                <td>{{ fmtCI(r.outagePct) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <!-- 2 biểu đồ cột Phần 3: Độ an toàn & Độ trễ -->
      <div class="noc-study-grid" v-if="part3K1Rows.length && part3K2Rows.length">
        <!-- Hình 1: Độ an toàn -->
        <div class="noc-panel">
          <h3>Phần 3 · Hình 1: Độ an toàn tại điểm khuyến nghị (CI 95% nét đứt)</h3>
          <svg viewBox="0 0 560 270" class="noc-svg-box">
            <g v-for="t in part3SafetyChart.yTicks" :key="'p3sy'+t.val">
              <line x1="56" :y1="t.y" x2="536" :y2="t.y" stroke="#1f3047" stroke-dasharray="3 3" />
              <text x="50" :y="t.y+4" text-anchor="end" fill="#9fb2cb" font-size="10">{{ t.label }}</text>
            </g>
            <line x1="56" y1="24" x2="56" y2="202" stroke="#3b5370" />
            <line x1="56" y1="202" x2="536" y2="202" stroke="#3b5370" />
            <g v-for="b in part3SafetyChart.bars" :key="'p3s_'+b.id">
              <rect :x="b.x" :y="b.y" :width="b.w" :height="b.h" :fill="b.color" rx="3" />
              <line :x1="b.x+b.w/2" :y1="b.errTop" :x2="b.x+b.w/2" :y2="b.errBot" stroke="#fff" stroke-width="1.5" stroke-dasharray="3 2" />
              <line :x1="b.x+b.w/2-5" :y1="b.errTop" :x2="b.x+b.w/2+5" :y2="b.errTop" stroke="#fff" stroke-width="1.4" />
              <line :x1="b.x+b.w/2-5" :y1="b.errBot" :x2="b.x+b.w/2+5" :y2="b.errBot" stroke="#fff" stroke-width="1.4" />
              <text :x="b.x+b.w/2" :y="Math.min(b.y, b.errTop)-5" text-anchor="middle" fill="#e5edf9" font-size="10">{{ b.valText }}</text>
              <text :x="b.x+b.w/2" y="216" text-anchor="middle" :fill="b.color" font-size="9">{{ b.cfgLabel }}</text>
              <text v-if="b.groupLabel" :x="b.groupX" y="236" text-anchor="middle" fill="#cfe0f5" font-size="11" font-weight="600">{{ b.groupLabel }}</text>
            </g>
            <text x="14" y="114" text-anchor="middle" transform="rotate(-90 14 114)" fill="#a6b7ce" font-size="11">Tỉ lệ (%) / Lần/phút</text>
            <text x="296" y="256" text-anchor="middle" fill="#a6b7ce" font-size="11">Chỉ số lỗi an toàn (Điểm khuyến nghị H, TTT)</text>
          </svg>
        </div>

        <!-- Hình 2: Độ trễ -->
        <div class="noc-panel">
          <h3>Phần 3 · Hình 2: Độ trễ tại điểm khuyến nghị (Vạch Timeout proxy 500 ms)</h3>
          <svg viewBox="0 0 560 270" class="noc-svg-box">
            <g v-for="t in part3LatencyChart.yTicks" :key="'p3ly'+t.val">
              <line x1="56" :y1="t.y" x2="536" :y2="t.y" stroke="#1f3047" stroke-dasharray="3 3" />
              <text x="50" :y="t.y+4" text-anchor="end" fill="#9fb2cb" font-size="10">{{ t.label }}</text>
            </g>
            <line x1="56" y1="24" x2="56" y2="202" stroke="#3b5370" />
            <line x1="56" y1="202" x2="536" y2="202" stroke="#3b5370" />
            <line x1="56" :y1="part3LatencyChart.timeoutY" x2="536" :y2="part3LatencyChart.timeoutY" stroke="#ff7b72" stroke-dasharray="5 3" stroke-width="1.6" />
            <text x="64" :y="part3LatencyChart.timeoutY - 5" fill="#ff7b72" font-size="10">Timeout proxy = 500 ms</text>
            <g v-for="b in part3LatencyChart.bars" :key="'p3l_'+b.id">
              <rect :x="b.x" :y="b.y" :width="b.w" :height="b.h" :fill="b.color" rx="3" />
              <line :x1="b.x+b.w/2" :y1="b.errTop" :x2="b.x+b.w/2" :y2="b.errBot" stroke="#fff" stroke-width="1.5" stroke-dasharray="3 2" />
              <line :x1="b.x+b.w/2-5" :y1="b.errTop" :x2="b.x+b.w/2+5" :y2="b.errTop" stroke="#fff" stroke-width="1.4" />
              <line :x1="b.x+b.w/2-5" :y1="b.errBot" :x2="b.x+b.w/2+5" :y2="b.errBot" stroke="#fff" stroke-width="1.4" />
              <text :x="b.x+b.w/2" :y="Math.min(b.y, b.errTop)-5" text-anchor="middle" fill="#e5edf9" font-size="10">{{ b.valText }}</text>
              <text :x="b.x+b.w/2" y="216" text-anchor="middle" :fill="b.color" font-size="9">{{ b.cfgLabel }}</text>
              <text v-if="b.groupLabel" :x="b.groupX" y="236" text-anchor="middle" fill="#cfe0f5" font-size="11" font-weight="600">{{ b.groupLabel }}</text>
            </g>
            <text x="14" y="114" text-anchor="middle" transform="rotate(-90 14 114)" fill="#a6b7ce" font-size="11">Thời gian (ms)</text>
            <text x="296" y="256" text-anchor="middle" fill="#a6b7ce" font-size="11">Chỉ số độ trễ (Điểm khuyến nghị H, TTT)</text>
          </svg>
        </div>
      </div>
    </div>

    <!-- ==================== PHẦN 4: ĐỀ XUẤT ARTS-SAW & ABLATION STUDY ==================== -->
    <div v-if="activePart===4">
      <div class="noc-panel">
        <div class="noc-study-toolbar" style="margin-bottom:8px">
          <div>
            <h2>Phần 4 · Đề xuất ARTS-SAW (SAW + Load-Aware Skip + RT-Adaptive TTT) &amp; Ablation Study</h2>
            <p class="noc-quiet">So sánh công bằng 5 cấu hình (cùng 3 tiêu chí RSSI, RT, Load · w = 1/3 y hệt C++) qua 200 seed (Mean ± CI95%) trên K1 (10 m/s), K2 (2 m/s), K3 (A→C→B · 3D NLoS), K4 (C=85% · 3D NLoS).</p>
          </div>
          <button type="button" class="noc-btn noc-btn-primary" :disabled="isRunning"
                  @click="sendCmd('run_part4', { configs: recommendedConfigs })">
            ▶▶ Chạy Ablation Study (200 seed)
          </button>
        </div>
        <div v-if="state.part4 && state.part4.sources && state.part4.sources.k3_5ms" class="noc-quiet">
          Nguồn quỹ đạo: <b>K1/K2</b>: CSV SITL thật · <b>K3</b>: {{ state.part4.sources.k3_5ms }} · <b>K4</b>: {{ state.part4.sources.k4_5ms }}
        </div>
      </div>

      <div class="noc-study-grid" v-if="part4HasData">
        <!-- Biểu đồ K3: Số Handover/chuyến & Tỷ lệ Skip trạm C -->
        <div class="noc-panel">
          <h3>K3 (A → C → B · 5 m/s · 3D NLoS): Số Handover / chuyến (CI 95%)</h3>
          <svg viewBox="0 0 560 265" class="noc-svg-box">
            <g v-for="t in part4K3Chart.yTicks" :key="'p4k3y'+t.val">
              <line x1="56" :y1="t.y" x2="536" :y2="t.y" stroke="#1f3047" stroke-dasharray="3 3" />
              <text x="50" :y="t.y+4" text-anchor="end" fill="#9fb2cb" font-size="10">{{ t.label }}</text>
            </g>
            <line x1="56" y1="24" x2="56" y2="202" stroke="#3b5370" />
            <line x1="56" y1="202" x2="536" y2="202" stroke="#3b5370" />
            <g v-for="b in part4K3Chart.bars" :key="'p4k3_'+b.id">
              <rect :x="b.x" :y="b.y" :width="b.w" :height="b.h" :fill="b.color" rx="3" />
              <line :x1="b.x+b.w/2" :y1="b.errTop" :x2="b.x+b.w/2" :y2="b.errBot" stroke="#fff" stroke-width="1.5" />
              <text :x="b.x+b.w/2" :y="Math.min(b.y, b.errTop)-6" text-anchor="middle" fill="#e5edf9" font-size="10">{{ b.val }}</text>
              <text :x="b.x+b.w/2" y="218" text-anchor="middle" fill="#cfe0f5" font-size="9.5">{{ b.shortLabel }}</text>
              <text :x="b.x+b.w/2" y="232" text-anchor="middle" fill="#6ad8ab" font-size="9">Skip C: {{ b.skipPct }}%</text>
            </g>
            <text x="14" y="114" text-anchor="middle" transform="rotate(-90 14 114)" fill="#a6b7ce" font-size="11">Handover / chuyến</text>
            <text x="296" y="253" text-anchor="middle" fill="#a6b7ce" font-size="11">Cấu hình Ablation (200 seed)</text>
          </svg>
        </div>

        <!-- Biểu đồ K4: Thời gian ở trạm quá tải C=85% (%) -->
        <div class="noc-panel">
          <h3>K4 (Quá tải C = 85% · 5 m/s · 3D NLoS): Thời gian ở trạm nghẽn (%)</h3>
          <svg viewBox="0 0 560 265" class="noc-svg-box">
            <g v-for="t in part4K4Chart.yTicks" :key="'p4k4y'+t.val">
              <line x1="56" :y1="t.y" x2="536" :y2="t.y" stroke="#1f3047" stroke-dasharray="3 3" />
              <text x="50" :y="t.y+4" text-anchor="end" fill="#9fb2cb" font-size="10">{{ t.label }}%</text>
            </g>
            <line x1="56" y1="24" x2="56" y2="202" stroke="#3b5370" />
            <line x1="56" y1="202" x2="536" y2="202" stroke="#3b5370" />
            <g v-for="b in part4K4Chart.bars" :key="'p4k4_'+b.id">
              <rect :x="b.x" :y="b.y" :width="b.w" :height="b.h" :fill="b.color" rx="3" />
              <line :x1="b.x+b.w/2" :y1="b.errTop" :x2="b.x+b.w/2" :y2="b.errBot" stroke="#fff" stroke-width="1.5" />
              <text :x="b.x+b.w/2" :y="Math.min(b.y, b.errTop)-6" text-anchor="middle" fill="#e5edf9" font-size="10">{{ b.val }}%</text>
              <text :x="b.x+b.w/2" y="218" text-anchor="middle" fill="#cfe0f5" font-size="9.5">{{ b.shortLabel }}</text>
              <text :x="b.x+b.w/2" y="232" text-anchor="middle" fill="#9fb2cb" font-size="9">HO: {{ b.hoVal }}</text>
            </g>
            <text x="14" y="114" text-anchor="middle" transform="rotate(-90 14 114)" fill="#a6b7ce" font-size="11">Ở trạm nghẽn (%)</text>
            <text x="296" y="253" text-anchor="middle" fill="#a6b7ce" font-size="11">Cấu hình Ablation (200 seed)</text>
          </svg>
        </div>
      </div>

      <div class="noc-panel" v-if="part4HasData">
        <div class="noc-toolbar">
          <h2>Bảng Ablation Study tổng hợp · 5 cấu hình × 4 kịch bản (Mean ± CI95%, 200 seed)</h2>
        </div>
        <div class="noc-scroll">
          <table class="noc-results-table">
            <thead>
              <tr>
                <th>Phương pháp</th>
                <th>K1 · 10 m/s<br/>RLF (%)</th>
                <th>K1 · 10 m/s<br/>Trễ HO (ms)</th>
                <th>K2 · 2 m/s<br/>PP (/phút)</th>
                <th>K3 · 5 m/s<br/>HO / chuyến</th>
                <th>K3 · 5 m/s<br/>Skip C (%)</th>
                <th>K4 · C=85%<br/>RLF (%)</th>
                <th>K4 · C=85%<br/>Nghẽn (%)</th>
                <th>K4 · C=85%<br/>Chuỗi mẫu</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="row in part4TableRows" :key="'p4row_'+row.id" :class="{'noc-emphasis': row.id==='arts_saw'}">
                <th scope="row">{{ row.label }}</th>
                <td>{{ fmtCI(row.k1?.rlfPct) }}</td>
                <td>{{ fmtCI(row.k1?.hoDelayMs) }}</td>
                <td>{{ fmtCI(row.k2?.pingPongPerMin) }}</td>
                <td>{{ fmtCI(row.k3?.handovers) }}</td>
                <td>{{ fmtCI(row.k3?.skippedCPct) }}</td>
                <td>{{ fmtCI(row.k4?.rlfPct) }}</td>
                <td>{{ fmtCI(row.k4?.overloadPct) }}</td>
                <td style="text-align:left;font-family:monospace;font-size:11.5px">{{ row.k4?.sampleRouteChain || '—' }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <p v-if="part4PValueSummary" class="noc-quiet" style="margin-top:8px">
          <b>Kiểm định thống kê phi tham số (McNemar / Wilcoxon · 200 seed):</b> {{ part4PValueSummary }}
        </p>
      </div>
      <p v-else class="noc-empty">Chưa có dữ liệu Phần 4. Nhấn "▶▶ Chạy Ablation Study (200 seed)" để tạo bảng &amp; đồ thị so sánh ARTS-SAW.</p>
    </div>
  </section>
</template>

<script>
export default {
  data() {
    return {
      activePart: 1,
      mapPreview: 'K3',
      threshRlf: 20,
      threshPingPong: 3,
      hmHMin: 0,
      hmHMax: 6,
      hmTMin: 0,
      hmTMax: 500
    };
  },
  computed: {
    state() { return this.msg?.payload || {}; },
    isRunning() { return this.state.status === 'running'; },
    recordingList() {
      const r = this.state.recordings || {};
      const keys = ['K1_2ms', 'K1_5ms', 'K1_10ms', 'K2_2ms', 'K3_2ms', 'K3_5ms', 'K3_10ms'];
      return keys.map(k => r[k] || { key: k, scenario: k.slice(0, 2), speed: k.includes('10') ? 10 : k.includes('5') ? 5 : 2, title: k, exists: false });
    },
    mapZones() {
      return this.state.zones || [
        { id: 'A', antenna_position_m: { x: 0, y: 0, z: 3.6 }, coverage_radius_m: 40 },
        { id: 'B', antenna_position_m: { x: 60, y: 0, z: 3.6 }, coverage_radius_m: 40 },
        { id: 'C', antenna_position_m: { x: 30, y: -51.9615, z: 3.6 }, coverage_radius_m: 40 }
      ];
    },
    mapBuildings() {
      return this.state.buildings || [];
    },
    previewRouteSpec() {
      const specs = {
        K1: {
          title: 'K1 · Xuyên vùng giao A → B',
          speeds: '2, 5, 10 m/s',
          waypoints: [[5, 10, 10], [55, -8, 10]],
          syntheticLoad: {},
          note: 'Bay thẳng từ vùng phủ Gateway A sang Gateway B để đánh giá RLF theo tốc độ và vị trí chuyển cell x.'
        },
        K2: {
          title: 'K2 · Dao động quanh x = 30 m (±5 m)',
          speeds: '2 m/s',
          waypoints: [[25, 0, 10], [35, 0, 10], [25, 0, 10], [35, 0, 10], [25, 0, 10], [35, 0, 10]],
          syntheticLoad: {},
          note: 'Dao động qua lại đường trung trực x = 30 m giữa A và B để đo ping-pong (lần/phút) và quét H, TTT.'
        },
        K3: {
          title: 'K3 · Lướt giao 3 trạm A → C → B (y = -15 m · Skip + 3D NLoS)',
          speeds: '2, 5, 10 m/s',
          waypoints: [[5, -15, 10], [55, -15, 10]],
          syntheticLoad: {},
          note: 'Bay thẳng ngang y = -15 m lướt qua chỏm vùng phủ C (cách 2 tòa nhà trung tâm 4.5–7.5 m, 0 va chạm). ARTS-SAW bỏ qua C, nhảy thẳng A → B.'
        },
        K4: {
          title: 'K4 · Quỹ đạo K3 (y = -15 m) + Trạm C quá tải 85% (3D NLoS)',
          speeds: '5 m/s',
          waypoints: [[5, -15, 10], [55, -15, 10]],
          syntheticLoad: { A: 0.05, B: 0.05, C: 0.85 },
          note: 'Trạm C chịu tải 85% (tô đỏ). Đánh giá khả năng né trạm nghẽn nhờ SAW + Load-Aware Skip Handover.'
        }
      };
      return specs[this.mapPreview] || specs.K3;
    },
    routeMap() {
      const zones = this.mapZones;
      const buildings = this.mapBuildings;
      const spec = this.previewRouteSpec;
      const wps = spec.waypoints || [];
      const gwColors = { A: '#6ba5ff', B: '#65d5ab', C: '#e6b878' };
      const xs = [-42, 102];
      const ys = [-94, 44];
      for (const g of zones) {
        const p = g.antenna_position_m, r = g.coverage_radius_m;
        xs.push(p.x - r, p.x + r);
        ys.push(p.y - r, p.y + r);
      }
      const left = Math.min(...xs), right = Math.max(...xs);
      const south = Math.min(...ys), north = Math.max(...ys);
      const scale = Math.min(580 / Math.max(1, right - left), 330 / Math.max(1, north - south));
      const ox = 320 - ((left + right) * scale) / 2;
      const oy = 185 + ((south + north) * scale) / 2;
      const toX = x => ox + x * scale;
      const toY = y => oy - y * scale;
      const synthLoad = spec.syntheticLoad || {};
      const mappedZones = zones.map(g => {
        const load = synthLoad[g.id];
        const overloaded = typeof load === 'number' && load >= 0.7;
        return {
          id: g.id, cx: toX(g.antenna_position_m.x), cy: toY(g.antenna_position_m.y),
          r: g.coverage_radius_m * scale, color: gwColors[g.id] || '#6ba5ff',
          overloaded, label: overloaded ? `${g.id} (${Math.round(load * 100)}%)` : g.id
        };
      });
      const mappedBuildings = buildings.map(b => ({
        name: b.name, height: b.height,
        x: toX(b.minX), y: toY(b.maxY),
        w: Math.max(2, (b.maxX - b.minX) * scale), h: Math.max(2, (b.maxY - b.minY) * scale)
      }));
      const mappedWps = wps.map((wp, i) => {
        const dupCount = wps.slice(0, i).filter(p => p[0] === wp[0] && p[1] === wp[1]).length;
        return {
          idx: i + 1, wx: wp[0], wy: wp[1], wz: wp[2],
          x: toX(wp[0]) + dupCount * 10, y: toY(wp[1]) - dupCount * 6,
          isStart: i === 0, isEnd: i === wps.length - 1
        };
      });
      const segments = [];
      for (let i = 0; i < mappedWps.length - 1; i++) {
        const a = mappedWps[i], b = mappedWps[i + 1];
        const dx = b.x - a.x, dy = b.y - a.y, len = Math.hypot(dx, dy) || 1;
        const pad = Math.min(11, len * 0.25);
        segments.push({ x1: a.x + (dx / len) * 8, y1: a.y + (dy / len) * 8, x2: b.x - (dx / len) * pad, y2: b.y - (dy / len) * pad });
      }
      const origin = { x: toX(0), y: toY(0) };
      const takeoffLine = mappedWps.length ? { x1: origin.x, y1: origin.y, x2: mappedWps[0].x, y2: mappedWps[0].y } : null;
      return { zones: mappedZones, buildings: mappedBuildings, waypoints: mappedWps, segments, origin, takeoffLine };
    },
    part4Specs() {
      return [
        { id: 'rssi', label: 'RSSI (Cố định)', shortLabel: 'RSSI', color: '#68c9a6' },
        { id: 'topsis', label: 'TOPSIS (Tuned)', shortLabel: 'TOPSIS', color: '#679de4' },
        { id: 'arts_topsis', label: 'ARTS-TOPSIS', shortLabel: 'A-TOPSIS', color: '#818cf8' },
        { id: 'saw', label: 'SAW (Cố định)', shortLabel: 'SAW', color: '#e6b878' },
        { id: 'saw_skip', label: 'SAW + Skip', shortLabel: 'SAW+Skip', color: '#38bdf8' },
        { id: 'arts_saw', label: 'ARTS-SAW (Đề xuất)', shortLabel: 'ARTS-SAW', color: '#c084fc' }
      ];
    },
    part4PValueSummary() {
      const pv = this.state.part4?.pValues;
      if (!pv) return '';
      const f = (v) => (v === null || v === undefined) ? '—' : String(v);
      return `McNemar RLF K1 (vs RSSI): p ${f(pv.artsVsRssi_k1Rlf)} · McNemar RLF K4 (vs TOPSIS): p ${f(pv.artsVsTopsis_k4Rlf)} · Wilcoxon Trễ HO K1 (vs SAW): p ${f(pv.artsVsSaw_k1Delay)} · Wilcoxon HO K3 (vs SAW): p ${f(pv.artsVsSaw_k3HO)} · Wilcoxon Nghẽn K4 (vs RSSI): p ${f(pv.artsVsRssi_k4Ov)}`;
    },
    part4HasData() {
      return Object.keys(this.state.part4?.k3 || {}).length > 0;
    },
    part4TableRows() {
      const p4 = this.state.part4 || {};
      return this.part4Specs.map(sp => ({
        ...sp,
        k1: p4.k1?.[sp.id],
        k2: p4.k2?.[sp.id],
        k3: p4.k3?.[sp.id],
        k4: p4.k4?.[sp.id]
      })).filter(r => r.k3 || r.k4 || r.k1);
    },
    part4K3Chart() {
      const rows = this.part4TableRows.filter(r => r.k3);
      const maxVal = Math.max(2.5, ...rows.map(r => (r.k3.handovers?.mean || 0) + (r.k3.handovers?.ci95 || 0))) * 1.18;
      const yTicks = this.makeTicks(0, maxVal, 4, 202, 24, '');
      const bars = rows.map((r, i) => {
        const st = r.k3.handovers || { mean: 0, ci95: 0 };
        const y = this.yOfRange(st.mean, 0, maxVal, 202, 24);
        return {
          id: r.id, shortLabel: r.shortLabel, color: r.color,
          x: 68 + i * 78, w: 46, y, h: Math.max(2, 202 - y),
          val: st.mean.toFixed(2),
          skipPct: Math.round(r.k3.skippedCPct?.mean || 0),
          errTop: this.yOfRange(st.mean + st.ci95, 0, maxVal, 202, 24),
          errBot: this.yOfRange(Math.max(0, st.mean - st.ci95), 0, maxVal, 202, 24)
        };
      });
      return { yTicks, bars };
    },
    part4K4Chart() {
      const rows = this.part4TableRows.filter(r => r.k4);
      const maxVal = Math.max(10, ...rows.map(r => (r.k4.overloadPct?.mean || 0) + (r.k4.overloadPct?.ci95 || 0))) * 1.18;
      const yTicks = this.makeTicks(0, maxVal, 4, 202, 24, '');
      const bars = rows.map((r, i) => {
        const st = r.k4.overloadPct || { mean: 0, ci95: 0 };
        const y = this.yOfRange(st.mean, 0, maxVal, 202, 24);
        return {
          id: r.id, shortLabel: r.shortLabel, color: r.color,
          x: 68 + i * 78, w: 46, y, h: Math.max(2, 202 - y),
          val: st.mean.toFixed(1),
          hoVal: (r.k4.handovers?.mean || 0).toFixed(2),
          errTop: this.yOfRange(st.mean + st.ci95, 0, maxVal, 202, 24),
          errBot: this.yOfRange(Math.max(0, st.mean - st.ci95), 0, maxVal, 202, 24)
        };
      });
      return { yTicks, bars };
    },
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
    part1K1Rows() {
      const k1 = this.state.part1?.k1 || {};
      const out = [];
      for (const m of ['rssi', 'saw', 'topsis']) {
        for (const sp of [2, 5, 10]) if (k1[`${m}|${sp}`]) out.push({ ...k1[`${m}|${sp}`], speed: sp });
      }
      return out;
    },
    part1K2Rows() {
      const k2 = this.state.part1?.k2 || {};
      return ['rssi', 'saw', 'topsis'].map(m => k2[m]).filter(Boolean);
    },
    k2AnySample() {
      const k2 = this.state.part1?.k2 || {};
      return k2.rssi?.sampleTrace || k2.saw?.sampleTrace || k2.topsis?.sampleTrace || [];
    },
    k2StackedBands() {
      const k2 = this.state.part1?.k2 || {};
      const specs = [
        { method: 'rssi', yB: 122, yA: 148 },
        { method: 'saw', yB: 164, yA: 190 },
        { method: 'topsis', yB: 206, yA: 232 }
      ];
      return specs.map(sp => {
        const trace = k2[sp.method]?.sampleTrace || [];
        return {
          ...sp,
          yMid: (sp.yB + sp.yA) / 2 + 4,
          color: this.methodColor(sp.method),
          points: this.traceStepPoints(trace, sp.yA, sp.yB)
        };
      });
    },
    part2BaselineK2Rows() {
      const b = this.state.part2?.baseline || {};
      return ['rssi', 'saw', 'topsis'].map(m => {
        if (!b.k2?.[m]) return null;
        const rlfVals = [2, 5, 10].map(sp => b.k1?.[`${m}|${sp}`]?.rlfPct).filter(Boolean);
        const rlfWorst = rlfVals.length ? rlfVals.reduce((a, c) => (c.mean > a.mean ? c : a)) : null;
        return { ...b.k2[m], rlfWorst };
      }).filter(Boolean);
    },
    part3K1Rows() {
      const k1 = this.state.part3?.k1 || {};
      const out = [];
      for (const m of ['rssi', 'saw', 'topsis']) {
        for (const sp of [2, 5, 10]) if (k1[`${m}|${sp}`]) out.push({ ...k1[`${m}|${sp}`], speed: sp });
      }
      return out;
    },
    part3K2Rows() {
      const k2 = this.state.part3?.k2 || {};
      return ['rssi', 'saw', 'topsis'].map(m => k2[m]).filter(Boolean);
    },
    part3SafetyChart() {
      const k1 = this.state.part3?.k1 || {};
      const k2 = this.state.part3?.k2 || {};
      const cfgs = this.state.part3?.configs || this.recommendedConfigs;
      const items = [];
      ['rssi', 'saw', 'topsis'].forEach((m, mi) => {
        const pp = k2[m]?.pingPongPerMin || { mean: 0, ci95: 0 };
        const cfg = cfgs[m] || this.recommendedConfigs[m];
        const cfgLabel = `${cfg.h},${cfg.ttt}`;
        items.push({ gi: 0, mi, m, st: pp, valText: pp.mean.toFixed(2), cfgLabel, groupLabel: mi === 1 ? 'Ping-pong K2 (/phút)' : null });
        const rlfVals = [2, 5, 10].map(sp => k1[`${m}|${sp}`]?.rlfPct).filter(Boolean);
        const rlfWorst = rlfVals.length ? rlfVals.reduce((a, c) => (c.mean > a.mean ? c : a)) : { mean: 0, ci95: 0 };
        items.push({ gi: 1, mi, m, st: rlfWorst, valText: `${rlfWorst.mean.toFixed(1)}%`, cfgLabel, groupLabel: mi === 1 ? 'Mất kết nối K1 (%)' : null });
      });
      const maxVal = Math.max(10, ...items.map(it => (it.st.mean || 0) + (it.st.ci95 || 0))) * 1.18;
      const yTicks = this.makeTicks(0, maxVal, 4, 202, 24, '');
      const bars = items.map(it => {
        const x = 90 + it.gi * 224 + it.mi * 58;
        const y = this.yOfRange(it.st.mean, 0, maxVal, 202, 24);
        return {
          id: `${it.gi}_${it.m}`,
          x, w: 42, y, h: Math.max(2, 202 - y),
          color: this.methodColor(it.m),
          valText: it.valText,
          cfgLabel: it.cfgLabel,
          errTop: this.yOfRange((it.st.mean || 0) + (it.st.ci95 || 0), 0, maxVal, 202, 24),
          errBot: this.yOfRange(Math.max(0, (it.st.mean || 0) - (it.st.ci95 || 0)), 0, maxVal, 202, 24),
          groupLabel: it.groupLabel,
          groupX: 90 + it.gi * 224 + 79
        };
      });
      return { yTicks, bars };
    },
    part3LatencyChart() {
      const k1 = this.state.part3?.k1 || {};
      const k2 = this.state.part3?.k2 || {};
      const cfgs = this.state.part3?.configs || this.recommendedConfigs;
      const items = [];
      ['rssi', 'saw', 'topsis'].forEach((m, mi) => {
        const cfg = cfgs[m] || this.recommendedConfigs[m];
        const cfgLabel = `${cfg.h},${cfg.ttt}`;
        const hoVals = [2, 5, 10].map(sp => k1[`${m}|${sp}`]?.hoDelayMs).filter(Boolean);
        const hoWorst = hoVals.length ? hoVals.reduce((a, c) => (c.mean > a.mean ? c : a)) : { mean: 0, ci95: 0 };
        items.push({ gi: 0, mi, m, st: hoWorst, valText: `${Math.round(hoWorst.mean)}ms`, cfgLabel, groupLabel: mi === 1 ? 'Thời gian HO K1 (ms)' : null });
        const gap = k2[m]?.maxGapMs || { mean: 0, ci95: 0 };
        items.push({ gi: 1, mi, m, st: gap, valText: `${Math.round(gap.mean)}ms`, cfgLabel, groupLabel: mi === 1 ? 'Khoảng trống K2 (ms)' : null });
      });
      const maxVal = Math.max(560, ...items.map(it => (it.st.mean || 0) + (it.st.ci95 || 0))) * 1.12;
      const yTicks = this.makeTicks(0, maxVal, 4, 202, 24, '');
      const timeoutY = this.yOfRange(500, 0, maxVal, 202, 24);
      const bars = items.map(it => {
        const x = 90 + it.gi * 224 + it.mi * 58;
        const y = this.yOfRange(it.st.mean, 0, maxVal, 202, 24);
        return {
          id: `${it.gi}_${it.m}`,
          x, w: 42, y, h: Math.max(2, 202 - y),
          color: this.methodColor(it.m),
          valText: it.valText,
          cfgLabel: it.cfgLabel,
          errTop: this.yOfRange((it.st.mean || 0) + (it.st.ci95 || 0), 0, maxVal, 202, 24),
          errBot: this.yOfRange(Math.max(0, (it.st.mean || 0) - (it.st.ci95 || 0)), 0, maxVal, 202, 24),
          groupLabel: it.groupLabel,
          groupX: 90 + it.gi * 224 + 79
        };
      });
      return { yTicks, timeoutY, bars };
    },
    s1Chart() { return this.groupedBars(this.part1K1Rows, 'rlfPct', 10); },
    s3BoxPlots() {
      const k1 = this.state.part1?.k1 || {};
      return ['rssi', 'saw', 'topsis'].map((m, i) => {
        const r = k1[`${m}|5`]?.hoX || { min: 30, q1: 30, median: 30, q3: 30, max: 30 };
        const yOf = x => this.yOfRange(x, 15, 45, 202, 24);
        return { method: m, color: this.methodColor(m), cx: 140 + i * 155, medVal: r.median.toFixed(1), yMin: yOf(r.min), yQ1: yOf(r.q1), yMed: yOf(r.median), yQ3: yOf(r.q3), yMax: yOf(r.max) };
      });
    },
    s5Chart() { return this.singleMethodBars(this.part1K2Rows, 'pingPongPerMin'); },
    hasSweepH() { return Object.keys(this.state.part2?.sweepH?.k2 || {}).length > 0; },
    hasSweepTTT() { return Object.keys(this.state.part2?.sweepTTT?.k2 || {}).length > 0; },
    hasHeatmap() { return Object.keys(this.state.part2?.heatmap?.cells || {}).length > 0; },
    maxSweepHPP() {
      const vals = Object.values(this.state.part2?.sweepH?.k2 || {}).map(r => r.pingPongPerMin?.mean || 0);
      return Math.max(10, ...vals) * 1.1;
    },
    maxSweepTTTPP() {
      const vals = Object.values(this.state.part2?.sweepTTT?.k2 || {}).map(r => r.pingPongPerMin?.mean || 0);
      return Math.max(10, ...vals) * 1.1;
    },
    hChartsConfig() {
      return [
        { id: 'h3', title: `H3 · K2: Ping-pong (lần/phút) theo H → đọc H_min (ngưỡng ${this.threshPingPong})`, key: 'pp', minY: 0, maxY: this.maxSweepHPP, unit: '', thresh: this.threshPingPong, yLabel: 'Ping-pong (/phút)' },
        { id: 'h1', title: `H1 · K1: Lỗi mất kết nối xấu nhất (%) theo H → đọc H_max (ngưỡng ${this.threshRlf}%)`, key: 'rlfWorst', minY: 0, maxY: 100, unit: '%', thresh: this.threshRlf, yLabel: 'RLF xấu nhất (%)' }
      ];
    },
    tttChartsConfig() {
      return [
        { id: 't3', title: `T3 · K2: Ping-pong (lần/phút) theo TTT → đọc TTT_min (ngưỡng ${this.threshPingPong})`, key: 'pp', minY: 0, maxY: this.maxSweepTTTPP, unit: '', thresh: this.threshPingPong, yLabel: 'Ping-pong (/phút)' },
        { id: 't1', title: `T1 · K1: Lỗi mất kết nối xấu nhất (%) theo TTT → đọc TTT_max (ngưỡng ${this.threshRlf}%)`, key: 'rlfWorst', minY: 0, maxY: 100, unit: '%', thresh: this.threshRlf, yLabel: 'RLF xấu nhất (%)' }
      ];
    },
    hRangeSummary() {
      const sH = this.state.part2?.sweepH || {};
      return ['rssi', 'saw', 'topsis'].map(m => {
        const safe = [0,1,2,3,4,5,6].filter(h => {
          const pp = sH.k2?.[`${m}|${h}`]?.pingPongPerMin?.mean ?? 999;
          const rlf = Math.max(...[2,5,10].map(sp => sH.k1?.[`${m}|${h}|${sp}`]?.rlfPct?.mean ?? 100));
          return pp <= this.threshPingPong && rlf <= this.threshRlf;
        });
        return `${this.methodName(m)}: ${safe.length ? `H ∈ [${safe[0]}, ${safe[safe.length - 1]}] dB` : 'Chưa đạt đồng thời'}`;
      }).join(' | ');
    },
    tttRangeSummary() {
      const sT = this.state.part2?.sweepTTT || {};
      return ['rssi', 'saw', 'topsis'].map(m => {
        const safe = [0,100,200,300,400,500].filter(t => {
          const pp = sT.k2?.[`${m}|${t}`]?.pingPongPerMin?.mean ?? 999;
          const rlf = Math.max(...[2,5,10].map(sp => sT.k1?.[`${m}|${t}|${sp}`]?.rlfPct?.mean ?? 100));
          return pp <= this.threshPingPong && rlf <= this.threshRlf;
        });
        return `${this.methodName(m)}: ${safe.length ? `TTT ∈ [${safe[0]}, ${safe[safe.length - 1]}] ms` : 'Chưa đạt đồng thời'}`;
      }).join(' | ');
    },
    hmHVals() { return this.state.part2?.heatmap?.hVals || []; },
    hmTVals() { return this.state.part2?.heatmap?.tttVals || []; },
    recommendedConfigs() {
      const cells = this.state.part2?.heatmap?.cells || {};
      const out = {};
      for (const m of ['rssi', 'saw', 'topsis']) {
        const safe = Object.values(cells).filter(c => c.method === m && c.pingPongPerMin <= this.threshPingPong && c.worstRlfPct <= this.threshRlf);
        if (safe.length) {
          const avgH = safe.reduce((s, c) => s + c.h, 0) / safe.length;
          const avgT = safe.reduce((s, c) => s + c.ttt, 0) / safe.length;
          safe.sort((a, b) => (Math.abs(a.h - avgH) + Math.abs(a.ttt - avgT) / 100) - (Math.abs(b.h - avgH) + Math.abs(b.ttt - avgT) / 100));
          out[m] = { h: safe[0].h, ttt: safe[0].ttt };
        } else {
          out[m] = { h: 2, ttt: 400 };
        }
      }
      return out;
    },
    safeAreaBars() {
      const cells = this.state.part2?.heatmap?.cells || {};
      const counts = ['rssi', 'saw', 'topsis'].map(m => ({
        method: m,
        count: Object.values(cells).filter(c => c.method === m && c.pingPongPerMin <= this.threshPingPong && c.worstRlfPct <= this.threshRlf).length
      }));
      const maxC = Math.max(5, ...counts.map(c => c.count));
      return counts.map((c, i) => {
        const y = this.yOfRange(c.count, 0, maxC, 195, 24);
        return { ...c, x: 105 + i * 145, y, w: 72, h: Math.max(2, 195 - y), color: this.methodColor(c.method) };
      });
    }
  },
  methods: {
    sendCmd(action, extra = {}) { this.send({ payload: { action, ...extra } }); },
    methodName(id) { return { rssi: 'RSSI', saw: 'SAW', topsis: 'TOPSIS' }[id] || id; },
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
    traceSeries(trace, field, lo, hi, bottom, top) {
      if (!trace || !trace.length) return '';
      const maxT = Math.max(1, trace[trace.length - 1].tSec || 1);
      return trace.map(pt => {
        const x = 56 + ((pt.tSec || 0) / maxT) * 480;
        const y = this.yOfRange(pt[field] ?? lo, lo, hi, bottom, top);
        return `${x.toFixed(1)},${y.toFixed(1)}`;
      }).join(' ');
    },
    traceStepPoints(trace, yA, yB) {
      if (!trace || !trace.length) return '';
      const maxT = Math.max(1, trace[trace.length - 1].tSec || 1);
      const pts = [];
      let prevY = null;
      for (const pt of trace) {
        const x = 56 + ((pt.tSec || 0) / maxT) * 480;
        const y = pt.serving === 'B' ? yB : yA;
        if (prevY !== null && prevY !== y) {
          pts.push(`${x.toFixed(1)},${prevY.toFixed(1)}`);
        }
        pts.push(`${x.toFixed(1)},${y.toFixed(1)}`);
        prevY = y;
      }
      return pts.join(' ');
    },
    groupedBars(rows, field, minMax) {
      const maxVal = Math.max(minMax, ...rows.map(r => (r[field]?.mean || 0) + (r[field]?.ci95 || 0))) * 1.15;
      const yTicks = this.makeTicks(0, maxVal, 4, 202, 24, '');
      const bars = [];
      [2, 5, 10].forEach((sp, gi) => {
        ['rssi', 'saw', 'topsis'].forEach((m, mi) => {
          const r = rows.find(x => x.method === m && x.speed === sp);
          if (!r) return;
          const st = r[field] || { mean: 0, ci95: 0 };
          const y = this.yOfRange(st.mean, 0, maxVal, 202, 24);
          bars.push({
            id: `${sp}_${m}`,
            x: 74 + gi * 158 + mi * 38,
            y, w: 30, h: Math.max(2, 202 - y),
            color: this.methodColor(m),
            val: st.mean.toFixed(1),
            errTop: this.yOfRange(st.mean + st.ci95, 0, maxVal, 202, 24),
            errBot: this.yOfRange(Math.max(0, st.mean - st.ci95), 0, maxVal, 202, 24),
            groupLabel: mi === 1 ? `${sp} m/s` : null,
            groupX: 74 + gi * 158 + 52
          });
        });
      });
      return { yTicks, bars };
    },
    singleMethodBars(rows, field) {
      const maxVal = Math.max(5, ...rows.map(r => (r[field]?.mean || 0) + (r[field]?.ci95 || 0))) * 1.15;
      const yTicks = this.makeTicks(0, maxVal, 4, 202, 24, '');
      const bars = rows.map((r, i) => {
        const st = r[field] || { mean: 0, ci95: 0 };
        const y = this.yOfRange(st.mean, 0, maxVal, 202, 24);
        return {
          method: r.method,
          x: 105 + i * 145,
          y, w: 72, h: Math.max(2, 202 - y),
          color: this.methodColor(r.method),
          val: st.mean.toFixed(1),
          errTop: this.yOfRange(st.mean + st.ci95, 0, maxVal, 202, 24),
          errBot: this.yOfRange(Math.max(0, st.mean - st.ci95), 0, maxVal, 202, 24)
        };
      });
      return { yTicks, bars };
    },
    sweepHLineSeries(metricKey, minY, maxY) {
      const sH = this.state.part2?.sweepH || {};
      return ['rssi', 'saw', 'topsis'].map(m => {
        const pts = [0,1,2,3,4,5,6].map(h => {
          let v = 0;
          if (metricKey === 'rlfWorst') v = Math.max(...[2,5,10].map(sp => sH.k1?.[`${m}|${h}|${sp}`]?.rlfPct?.mean ?? 0));
          else if (metricKey === 'pp') v = sH.k2?.[`${m}|${h}`]?.pingPongPerMin?.mean ?? 0;
          return { xVal: h, val: v.toFixed(2), x: 66 + (h / 6) * 458, y: this.yOfRange(v, minY, maxY, 198, 24) };
        });
        return { method: m, color: this.methodColor(m), pts, points: pts.map(p => `${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(' ') };
      });
    },
    sweepTTTLineSeries(metricKey, minY, maxY) {
      const sT = this.state.part2?.sweepTTT || {};
      return ['rssi', 'saw', 'topsis'].map(m => {
        const pts = [0,100,200,300,400,500].map(t => {
          let v = 0;
          if (metricKey === 'rlfWorst') v = Math.max(...[2,5,10].map(sp => sT.k1?.[`${m}|${t}|${sp}`]?.rlfPct?.mean ?? 0));
          else if (metricKey === 'pp') v = sT.k2?.[`${m}|${t}`]?.pingPongPerMin?.mean ?? 0;
          return { xVal: t, val: v.toFixed(2), x: 66 + (t / 500) * 458, y: this.yOfRange(v, minY, maxY, 198, 24) };
        });
        return { method: m, color: this.methodColor(m), pts, points: pts.map(p => `${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(' ') };
      });
    },
    hmSafeCell(m, h, t) {
      const c = this.state.part2?.heatmap?.cells?.[`${m}|${h}|${t}`];
      if (!c) return { bg: '#131e2e', text: '—', isStar: false };
      const safe = c.pingPongPerMin <= this.threshPingPong && c.worstRlfPct <= this.threshRlf;
      const rec = this.recommendedConfigs[m];
      const isStar = safe && rec && rec.h === h && rec.ttt === t;
      return {
        bg: safe ? 'rgba(56, 175, 110, 0.78)' : 'rgba(195, 65, 65, 0.72)',
        text: safe ? 'OK' : 'X',
        isStar
      };
    }
  }
};
</script>
