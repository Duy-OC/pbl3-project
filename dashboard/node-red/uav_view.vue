<template>
  <section class="noc noc-monitor">
    <header class="noc-heading">
      <div><h1>Network Monitoring</h1><p>{{ data.world || 'map_PBL3' }} · {{ data.current ? 'SYSID ' + data.current.sysid : 'Chờ telemetry từ PX4 SITL' }}</p></div>
      <div class="noc-heading-status">
        <span class="noc-badge" :class="data.states?.proxy">Proxy · {{ data.states?.proxy || 'Offline' }}</span>
        <span class="noc-quiet">Mẫu gần nhất {{ clock(data.updates?.proxy) }}</span>
      </div>
    </header>

    <p v-if="data.error" class="noc-alert">{{ data.error }}</p>
    <p v-for="warning in data.warnings || []" :key="warning" class="noc-alert">{{ warning }}</p>

    <div class="noc-grid noc-four">
      <div class="noc-card noc-algorithm">
        <small>THUẬT TOÁN CHUYỂN GIAO</small>
        <strong>{{ data.algorithm || 'Unknown' }}</strong>
        <div class="noc-algo-switch" role="group" aria-label="Chọn thuật toán Central">
          <button v-for="m in algoChoices" :key="m.id" type="button"
            :aria-pressed="activeMode===m.id"
            :disabled="switching || inFlight"
            :title="inFlight ? 'Khóa khi UAV đang bay — chỉ đổi khi đứng yên' : m.desc"
            @click="selectAlgo(m.id)">{{ m.label }}</button>
          <button type="button" class="noc-sr-btn"
            :aria-pressed="adaptiveEnabled"
            :disabled="switching || inFlight"
            :title="inFlight ? 'Khóa khi UAV đang bay' : 'Bật/tắt Adaptive TTT'"
            @click="toggleAdaptive">Adaptive: {{ adaptiveEnabled ? 'BẬT' : 'TẮT' }}</button>
        </div>
        <p class="noc-flight-lock" :class="inFlight ? 'locked' : 'unlocked'">
          {{ inFlight ? '🔒 ' : '🔓 ' }}{{ data.flight?.reason || 'Đứng yên — có thể đổi thuật toán' }}
        </p>
        <p v-if="switchNotice" class="noc-algo-status" :class="{error: switchIsError}">{{ switchNotice }}</p>
      </div>
      <div class="noc-card">
        <small>GATEWAY PROXY ĐANG CHỌN</small>
        <strong>{{ data.current?.serving ?? 'N/A' }}</strong>
        <p>Rơi gói Proxy: {{ data.txDropTotal ?? 0 }}</p>
      </div>
      <div class="noc-card"><small>HANDOVER QUAN SÁT</small><strong>{{ count('handover') }}</strong><p>Central ACK {{ count('ack') }}</p></div>
      <div class="noc-card"><small>PING-PONG</small><strong>{{ count('ping') }}</strong><p>Trong vòng 5 giây</p></div>
    </div>

    <div class="noc-components" aria-label="Trạng thái thành phần">
      <div v-for="item in components" :key="item.label" class="noc-component">
        <div><span class="noc-dot" :class="item.state"></span><b>{{ item.label }}</b><em :class="item.state">{{ item.state }}</em></div>
        <time>{{ clock(item.stamp) }}</time>
      </div>
    </div>

    <div class="noc-monitor-grid">
      <div class="noc-panel noc-map">
        <div class="noc-toolbar"><h2>Bản đồ mạng</h2><span class="noc-quiet">World ENU · m</span></div>
        <svg class="noc-map-canvas" viewBox="0 0 620 420" width="620" height="420" role="img" aria-label="Vùng phủ Gateway và vị trí UAV">
          <defs>
            <pattern id="pbl3-map-grid" width="25" height="25" patternUnits="userSpaceOnUse"><path d="M25 0H0V25" fill="none" stroke="#26374a" stroke-width="1"/></pattern>
            <clipPath id="pbl3-map-bounds"><rect width="620" height="420"/></clipPath>
          </defs>
          <rect width="620" height="420" fill="url(#pbl3-map-grid)"/>
          <g clip-path="url(#pbl3-map-bounds)">
            <g v-for="(b,idx) in buildings" :key="'b'+idx" class="noc-building">
              <rect :x="map.x+b.minX*map.scale" :y="map.y-b.maxY*map.scale"
                :width="Math.max(2,(b.maxX-b.minX)*map.scale)" :height="Math.max(2,(b.maxY-b.minY)*map.scale)"
                fill="#1d2d42" fill-opacity=".85" stroke="#47607f" stroke-width="1"/>
              <text v-if="b.height>=12" :x="map.x+(b.minX+b.maxX)*map.scale/2" :y="map.y-(b.minY+b.maxY)*map.scale/2+4"
                text-anchor="middle" fill="#8ca2bd" style="font-size:10px">{{ b.height }}m</text>
            </g>
            <g v-for="(g,i) in zones" :key="g.id" :style="{color:color(i)}" :transform="at(g.antenna_position_m.x,g.antenna_position_m.y)">
              <circle class="noc-zone" :r="g.coverage_radius_m*map.scale" fill="currentColor" fill-opacity=".055" stroke="currentColor" stroke-width="1.3" stroke-dasharray="5 4"/>
              <circle :r="g.id===data.current?.serving ? 6 : 4" fill="currentColor"/>
              <text x="9" y="-9" fill="currentColor">{{ g.id }}</text>
            </g>
            <path :d="trailPath" fill="none" stroke="#9cc8ec" stroke-width="1.6"/>
            <g v-if="position" class="noc-uav" :transform="at(position[0],position[1])">
              <circle r="9" fill="#72b2ff" fill-opacity=".25"/>
              <circle r="4.5" fill="#e4f3ff" stroke="#72b2ff" stroke-width="1"/>
              <text x="10" y="15" fill="#f0f6ff">UAV</text>
            </g>
          </g>
          <path d="M582 57V33l-5 6m5-6 5 6" stroke="#afc0d5" fill="none" stroke-width="1.5"/>
          <text x="582" y="25" text-anchor="middle" fill="#afc0d5">N</text>
        </svg>
        <div class="noc-map-footer">
          <div class="noc-coordinates"><span>Đông <b>{{ axis(0) }}</b></span><span>Bắc <b>{{ axis(1) }}</b></span><span>Cao <b>{{ axis(2) }}</b></span></div>
          <div v-if="!position" class="noc-quiet">Vị trí UAV N/A</div>
        </div>
      </div>

      <div class="noc-panel noc-links">
        <div class="noc-toolbar"><h2>Chất lượng liên kết</h2></div>
        <div class="noc-scroll"><table class="noc-link-table">
          <thead><tr><th scope="col">GW</th><th scope="col">Kênh</th><th v-for="entry in metrics" :key="entry.id" scope="col" :title="entry.title">{{ entry.name }} <small v-if="entry.unit">{{ entry.unit }}</small></th></tr></thead>
          <tbody><tr v-for="(id,i) in ids" :key="id"><th scope="row" :style="{color:color(i)}">{{ id }}</th><td><span v-if="data.links?.[id]?.los" class="noc-los-tag" :class="data.links[id].los">{{ data.links[id].los.toUpperCase() }}</span><span v-else>N/A</span></td><td v-for="entry in metrics" :key="entry.id">{{ fmt(data.links?.[id]?.[entry.id],entry.id) }}</td></tr></tbody>
        </table></div>
        <div class="noc-chart-header">
          <h3>Diễn biến theo thời gian</h3>
          <label><span class="noc-sr">Chỉ số biểu đồ</span><select v-model="metric" class="noc-live-metric"><option v-for="entry in metrics" :key="entry.id" :value="entry.id">{{ entry.name }} {{ entry.unit }}</option></select></label>
        </div>
        <p v-if="!lines.length" class="noc-empty noc-chart-empty">N/A · Chờ mẫu hợp lệ</p>
        <svg v-else class="noc-trend" viewBox="0 0 640 198" width="640" height="198" role="img" aria-label="Biểu đồ chỉ số theo thời gian của phiên">
          <g v-for="item in grid" :key="item.y"><path :d="'M55 '+item.y+'H617'" stroke="#314158"/><text x="48" :y="item.y+4" text-anchor="end" fill="#b2c2d6">{{ item.label }}</text></g>
          <g v-for="line in lines" :key="line.id" :stroke="line.color"><path :d="line.path" fill="none" stroke-width="2.4"/><circle v-for="point in line.dots" :key="point.join(',')" :cx="point[0]" :cy="point[1]" r="2" :fill="line.color"/></g>
          <text x="55" y="185" fill="#b2c2d6">−{{ span.toFixed(1) }} s</text><text x="617" y="185" text-anchor="end" fill="#b2c2d6">Mẫu mới nhất</text>
        </svg>
      </div>
    </div>

    <div class="noc-panel noc-events">
      <div class="noc-toolbar"><h2>Nhật ký chuyển giao</h2><span v-if="data.session" class="noc-quiet noc-session" :title="data.session">{{ data.session }}</span><label>Nguồn <select v-model="source" class="noc-event-source"><option value="">Tất cả</option><option>Proxy CSV</option><option>Central ACK</option></select></label></div>
      <p v-if="!events.length" class="noc-empty">Chưa ghi nhận sự kiện trong phiên quan sát.</p>
      <div v-else class="noc-scroll noc-event-scroll"><table>
        <thead><tr><th scope="col">Giờ</th><th scope="col">Từ</th><th scope="col">Đến</th><th scope="col">Quan sát</th><th scope="col">Nguồn</th></tr></thead>
        <tbody><tr v-for="(event,index) in events" :key="index"><td>{{ clock(event.time,true) }}</td><td>{{ event.from ?? 'N/A' }}</td><td>{{ event.to }}</td><td>{{ event.ping ? 'Ping-pong' : event.received ? 'Đã xác nhận' : event.uncertain ? 'Mẫu đầu / sau khoảng trống' : event.to==='NONE' ? 'NONE' : 'Đổi lựa chọn' }}</td><td>{{ event.kind }}{{ event.received ? ' · giờ đọc log' : '' }}</td></tr></tbody>
      </table></div>
    </div>
  </section>
</template>
<script>
export default {
  data() { return { metric:'rssi', source:'', colors:['#6ba5ff','#65d5ab','#e6b878','#bf9aeb'],
    algoChoices:[
      {id:'rssi',label:'RSSI',desc:'Chuyển giao theo ngưỡng RSSI (Hysteresis + TTT)'},
      {id:'saw',label:'SAW',desc:'Đa tiêu chí Simple Additive Weighting'},
      {id:'topsis',label:'TOPSIS',desc:'Đa tiêu chí TOPSIS'}
    ],
    metrics:[
    {id:'rssi',name:'RSSI',unit:'dBm'},{id:'rt',name:'RT',unit:'s',title:'Residence Time · Thời gian lưu trú'},{id:'load',name:'Tải',unit:'%'},
    {id:'rtt',name:'RTT',unit:'ms'},{id:'loss',name:'Probe Loss',unit:'%'},{id:'saw',name:'SAW',unit:''}
  ] } },
  computed:{
    data() { return this.msg?.payload || {} },
    activeMode() { return this.data.activeMode || 'rssi' },
    adaptiveEnabled() { return Boolean(this.data.adaptiveEnabled) },
    inFlight() { return Boolean(this.data.flight?.inFlight) },
    buildings() { return this.data.buildings || [] },
    switching() { return Boolean(this.data.switchState?.busy) },
    switchIsError() { return Boolean(this.data.switchState?.error) },
    switchNotice() {
      const s = this.data.switchState;
      if (!s) return '';
      if (s.error) return s.error;
      if (s.busy) return s.message || 'Đang chuyển thuật toán...';
      if (s.message && s.at && this.data.now && this.data.now - s.at < 8000) return s.message;
      return '';
    },
    zones() { return this.data.zones || [] },
    ids() { return this.zones.map(g=>g.id) },
    position() { return this.data.current?.position },
    history() { return this.data.chart || [] },
    components() {
      const states=this.data.states || {}, updates=this.data.updates || {};
      return [
        {label:'PX4 SITL',state:states.simulation || 'Unknown',stamp:updates.simulation},
        {label:'Proxy',state:states.proxy || 'Offline',stamp:updates.proxy},
        {label:'Central',state:states.central || 'Unknown',stamp:updates.central},
        ...this.ids.map(id=>({label:'Gateway '+id,state:states.gateways?.[id] || 'Unknown',stamp:updates.gateways?.[id]}))
      ];
    },
    map() {
      if (!this.zones.length) return {scale:1,x:310,y:210};
      const xs=[],ys=[];
      for (const g of this.zones) {
        const p=g.antenna_position_m, r=g.coverage_radius_m;
        xs.push(p.x-r,p.x+r);
        ys.push(p.y-r,p.y+r);
      }
      if (this.position) { xs.push(this.position[0]); ys.push(this.position[1]); }
      const left=Math.min(...xs), right=Math.max(...xs), south=Math.min(...ys), north=Math.max(...ys);
      const scale=Math.min(530/Math.max(1,right-left),366/Math.max(1,north-south));
      return {scale,x:310-(left+right)*scale/2,y:210+(south+north)*scale/2};
    },
    trailPath() {
      let path='', previous=null;
      for (const frame of this.history) {
        const point=frame.position;
        if (point) {
          path += (previous!==null && frame.stamp-previous<=1500 ? ' L' : ' M')
            +(this.map.x+point[0]*this.map.scale)+' '+(this.map.y-point[1]*this.map.scale);
        }
        previous=point ? frame.stamp : null;
      }
      return path;
    },
    span() { return ((this.history.at(-1)?.stamp ?? 0)-(this.history[0]?.stamp ?? 0))/1000 },
    limits() {
      const numbers=this.history.flatMap(f=>this.ids.map(id=>f.links[id]?.[this.metric])).filter(Number.isFinite);
      if (!numbers.length) return null;
      const low=Math.min(...numbers), high=Math.max(...numbers);
      const pad = low===high ? (Math.abs(low)*.05 || .05) : 0;
      return [low-pad,high+pad];
    },
    grid() {
      if (!this.limits) return [];
      const [low,high]=this.limits;
      return [0,1,2,3,4].map(i=>({y:17+i*35,label:this.fmt(high-(high-low)*i/4,this.metric)}));
    },
    lines() {
      if (!this.limits) return [];
      const [low,high]=this.limits;
      return this.ids.map((id,index)=>{
        let path='', previous=null;
        const dots=[];
        for (const frame of this.history) {
          const value=frame.links[id]?.[this.metric];
          if (!Number.isFinite(value)) { previous=null; continue; }
          const x=617-562*(this.history.at(-1).stamp-frame.stamp)/Math.max(500,this.span*1000);
          const y=157-140*(value-low)/(high-low);
          if (previous!==null && frame.stamp-previous<=1500) path+=' L'+x+' '+y;
          else { path+=' M'+x+' '+y; dots.push([x,y]); }
          previous=frame.stamp;
        }
        return {id,color:this.color(index),path,dots};
      }).filter(line=>line.path);
    },
    events() { return (this.data.events || []).filter(e=>!this.source || e.kind===this.source) }
  },
  methods:{
    selectAlgo(mode) {
      if (this.switching || this.inFlight) return;
      this.send({ payload: { action: 'switch_algorithm', mode, adaptive: this.adaptiveEnabled } });
    },
    toggleAdaptive() {
      if (this.switching || this.inFlight) return;
      this.send({ payload: { action: 'switch_algorithm', mode: this.activeMode, adaptive: !this.adaptiveEnabled } });
    },
    color(i) { return this.colors[i%this.colors.length] },
    at(x,y) { return 'translate('+(this.map.x+x*this.map.scale)+' '+(this.map.y-y*this.map.scale)+')' },
    axis(i) { return this.position ? this.position[i].toFixed(2)+' m' : 'N/A' },
    clock(stamp, detail=false) {
      return Number.isFinite(stamp) ? new Date(stamp).toLocaleTimeString('vi-VN',detail?{hour:'2-digit',minute:'2-digit',second:'2-digit',fractionalSecondDigits:3}:undefined) : 'N/A';
    },
    count(key) {
      const seen=key==='ack' ? this.data.ackAvailable || this.data.counts?.ack>0 : this.data.current || this.data.events?.length;
      return seen ? this.data.counts?.[key] ?? 0 : 'N/A';
    },
    fmt(value,id) {
      if (!Number.isFinite(value)) return 'N/A';
      return (['load','loss'].includes(id)?value*100:value).toFixed(id==='saw'?3:2);
    }
  }
}
</script>
