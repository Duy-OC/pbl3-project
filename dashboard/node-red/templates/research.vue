<template>
  <section class="noc noc-research">
    <header class="noc-heading">
      <div><h1>Algorithm Comparison</h1><p>Kết quả đã nghiệm thu · MDP v3</p></div>
    </header>

    <div class="noc-study-toolbar">
      <div class="noc-segments" role="group" aria-label="Nguồn kết quả">
        <button type="button" :aria-pressed="dataset==='benchmark'" @click="dataset='benchmark'">Benchmark ngoại tuyến</button>
        <button type="button" :aria-pressed="dataset==='sitl'" @click="dataset='sitl'">SITL đã lưu</button>
      </div>
      <div class="noc-toolbar noc-study-filters">
        <label v-if="dataset==='benchmark'">Nhóm <select v-model="group" class="noc-study-group"><option value="all">Toàn bộ</option><option value="clean">Kênh sạch</option><option value="nlos">NLoS</option></select></label>
        <label>Chỉ số <select v-model="metric" class="noc-study-metric"><option v-for="m in choices" :key="m.id" :value="m.id">{{ m.label }}</option></select></label>
      </div>
    </div>

    <template v-if="dataset==='benchmark'">
      <div class="noc-study-grid">
        <div class="noc-panel noc-bars">
          <div class="noc-toolbar"><h2>{{ measure.label }}</h2><span class="noc-quiet">{{ research.group_sizes?.[group] ?? 'N/A' }} lượt</span></div>
          <div v-for="row in benchmarkRows" :key="row.id" class="noc-bar-row">
            <span>{{ row.name }}</span><div class="noc-bar-track"><div class="noc-bar" :style="{width:width(row.metrics[metric],benchmarkRows)+'%',background:row.color}"></div></div><b>{{ format(row.metrics[metric],measure) }}</b>
          </div>
          <p class="noc-note">Giá trị trung bình mỗi lượt trên tập đánh giá độc lập.</p>
        </div>
        <div class="noc-panel noc-intervals">
          <div class="noc-toolbar"><h2>Chênh lệch và CI 95%</h2><span class="noc-quiet">MDP v3 trừ đối chứng</span></div>
          <div v-if="!intervalRows.length" class="noc-empty">N/A</div>
          <div v-for="row in intervalRows" :key="row.id" class="noc-ci-row">
            <div><span>{{ row.name }}</span><b>{{ signed(row.delta) }}</b></div>
            <svg viewBox="0 0 300 15" width="300" height="15" role="img" :aria-label="'CI 95% '+signed(row.low)+' đến '+signed(row.high)">
              <line x1="5" x2="295" y1="7.5" y2="7.5" stroke="#293b51"/>
              <line :x1="ciX(0)" :x2="ciX(0)" y1="1.5" y2="13.5" stroke="#8ea2ba"/>
              <line :x1="ciX(row.low)" :x2="ciX(row.high)" y1="7.5" y2="7.5" :stroke="row.color" stroke-width="3" stroke-linecap="round"/>
              <circle :cx="ciX(row.delta)" cy="7.5" r="3.9" :fill="row.color"/>
            </svg>
            <small>[{{ signed(row.low) }}, {{ signed(row.high) }}]</small>
          </div>
          <p class="noc-note">Bootstrap ghép cặp 10.000 mẫu. Vạch đứng đánh dấu Δ = 0.</p>
        </div>
      </div>

      <div class="noc-panel">
        <div class="noc-toolbar"><h2>Tổng hợp benchmark</h2></div>
        <div class="noc-scroll"><table class="noc-results-table">
          <thead><tr><th scope="col">Phương pháp</th><th v-for="m in benchmarkMetrics" :key="m.id" scope="col">{{ m.label }}</th></tr></thead>
          <tbody><tr v-for="row in benchmarkRows" :key="row.id" :class="{'noc-emphasis':row.id==='mdp'}"><th scope="row">{{ row.name }}</th><td v-for="m in benchmarkMetrics" :key="m.id">{{ format(row.metrics[m.id],m) }}</td></tr></tbody>
        </table></div>
      </div>
    </template>

    <template v-else>
      <div class="noc-panel noc-bars">
        <div class="noc-toolbar"><h2>{{ measure.label }}</h2><span class="noc-quiet">PX4 SITL/Gazebo · dữ liệu đã lưu</span></div>
        <div v-for="row in sitlRows" :key="row.id" class="noc-bar-row">
          <span>{{ row.name }}</span><div class="noc-bar-track"><div class="noc-bar" :style="{width:width(row.metrics[metric],sitlRows)+'%',background:row.color}"></div></div><b>{{ format(row.metrics[metric],measure) }}</b>
        </div>
        <p class="noc-note">Tuyến A → B → C → A, kênh sạch. Báo cáo SITL có dữ liệu cho RSSI và MDP v3.</p>
      </div>
      <div class="noc-panel">
        <div class="noc-toolbar"><h2>Tổng hợp SITL</h2></div>
        <div class="noc-scroll"><table class="noc-results-table noc-sitl-table">
          <thead><tr><th scope="col">Chỉ số</th><th v-for="row in sitlRows" :key="row.id" scope="col">{{ row.name }}</th></tr></thead>
          <tbody><tr v-for="m in sitlSummary" :key="m.id"><th scope="row">{{ m.label }}</th><td v-for="row in sitlRows" :key="row.id">{{ format(row.metrics[m.id],m) }}</td></tr></tbody>
        </table></div>
        <p class="noc-note">J, chất lượng nhận, tổng thời gian mất kết nối và CI 95% là N/A trong bảng nghiệm thu SITL.</p>
      </div>
    </template>
  </section>
</template>
<script>
export default {
  data() { return {
    dataset:'benchmark',group:'all',metric:'J',
    methods:[
      {id:'rssi',name:'RSSI + Hysteresis + TTT',color:'#68c9a6'},
      {id:'saw',name:'SAW + Hysteresis + TTT',color:'#e6b878'},
      {id:'greedy',name:'Reward tức thời',color:'#bf9aeb'},
      {id:'mdp',name:'MDP v3',color:'#679de4'}
    ],
    benchmarkMetrics:[
      {id:'J',label:'Reward chiết khấu (J)',digits:5},
      {id:'quality',label:'Chất lượng nhận',digits:5},
      {id:'handover',label:'Handover / lượt',digits:3},
      {id:'ping_pong',label:'Ping-pong / lượt',digits:3},
      {id:'outage_s',label:'Mất kết nối (s/lượt)',digits:3}
    ],
    sitlMetrics:[
      {id:'handover',label:'Handover có ACK',digits:0},{id:'ping_pong',label:'Ping-pong',digits:0},
      {id:'plr',label:'PLR (%)',digits:2,scale:100},
      {id:'median_central_gap_ms',label:'Gap Central, trung vị (ms)',digits:2},
      {id:'median_receive_gap_ms',label:'Gap NED, trung vị (ms)',digits:2},
      {id:'max_receive_gap_ms',label:'Gap NED, lớn nhất (ms)',digits:2}
    ]
  } },
  watch:{ dataset(next) { this.metric=next==='benchmark' ? 'J' : 'plr'; } },
  computed:{
    research() { return this.msg?.payload || {} },
    choices() { return this.dataset==='benchmark' ? this.benchmarkMetrics : this.sitlMetrics },
    measure() { return this.choices.find(item=>item.id===this.metric) || this.choices[0] },
    benchmarkRows() {
      return this.methods.map(m=>({...m,metrics:this.research.means?.[this.group]?.[m.id] || {}}));
    },
    intervalRows() {
      return this.methods.slice(0,3).flatMap(m=>{
        const comparison=this.research.paired?.[this.group]?.[m.id]?.[this.metric];
        return Number.isFinite(comparison?.delta) && comparison.ci95?.length===2 && comparison.ci95.every(Number.isFinite)
          ? [{...m,delta:comparison.delta,low:comparison.ci95[0],high:comparison.ci95[1]}] : [];
      });
    },
    ciDomain() {
      const values=[0,...this.intervalRows.flatMap(r=>[r.low,r.high,r.delta])];
      const low=Math.min(...values),high=Math.max(...values);
      const padding=(high-low)*.07 || 1;
      return [low-padding,high+padding];
    },
    sitlRows() {
      return [this.methods[0],this.methods[3]].map(m=>{
        const row=this.research.sitl?.[m.id] || {};
        return {...m,metrics:{...row,ned:Number.isFinite(row.sent) && Number.isFinite(row.received)
          ? row.sent.toLocaleString('vi-VN')+' / '+row.received.toLocaleString('vi-VN') : null}};
      });
    },
    sitlSummary() {
      return [{id:'laps',label:'Vòng hoàn thành',digits:0},...this.sitlMetrics.slice(0,2),
        {id:'ned',label:'NED phát / nhận trong 1 s'},...this.sitlMetrics.slice(2)];
    }
  },
  methods:{
    format(value,m) {
      if (m.id==='ned' && typeof value==='string') return value;
      return Number.isFinite(value) ? (value*(m.scale || 1)).toFixed(m.digits) : 'N/A';
    },
    signed(value) {
      if (!Number.isFinite(value)) return 'N/A';
      const absolute=Math.abs(value);
      if (value===0) return '0';
      const shown=absolute < .0001 ? absolute.toExponential(2) : absolute.toFixed(this.measure.id==='quality'?5:4);
      return (value>0?'+':'−')+shown;
    },
    width(value,rows) {
      const max=Math.max(0,...rows.map(r=>r.metrics[this.metric]).filter(Number.isFinite));
      return max && Number.isFinite(value) ? value/max*100 : 0;
    },
    ciX(value) { return 5+290*(value-this.ciDomain[0])/(this.ciDomain[1]-this.ciDomain[0]) }
  }
}
</script>
