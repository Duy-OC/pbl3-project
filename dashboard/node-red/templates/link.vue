<template>
  <section class="noc">
    <header class="noc-heading"><div><small>TELEMETRY · PHIÊN HIỆN TẠI</small><h1>Link Quality</h1><p>RSSI và RT là mô hình. RTT và Probe Loss đến từ probe Proxy. Tải lấy từ báo cáo Central.</p></div><span class="noc-badge" :class="data.states?.proxy">{{data.states?.proxy || 'Offline'}}</span></header>
    <div class="noc-panel"><h2>Snapshot theo Gateway</h2><div class="noc-scroll"><table><thead><tr><th>Gateway</th><th v-for="entry in metrics" :key="entry.id">{{entry.name}}</th></tr></thead>
      <tbody><tr v-for="(id,i) in ids" :key="id"><th :style="{color:colors[i%colors.length]}">{{id}}</th><td v-for="entry in metrics" :key="entry.id">{{fmt(data.current?.links?.[id]?.[entry.id],entry.id)}}</td></tr></tbody>
    </table></div><p class="noc-note">SAW v1.1 chỉ hiện khi đủ RSSI, RT và q/Q ghép được theo phiên. N/A là thiếu đầu vào.</p></div>
    <div class="noc-panel"><div class="noc-toolbar"><h2>Chuỗi thời gian trực tiếp</h2><label>Chỉ số <select v-model="metric"><option v-for="entry in metrics" :key="entry.id" :value="entry.id">{{entry.name}}</option></select></label></div>
      <p v-if="!lines.length" class="noc-empty">N/A · Chờ mẫu hợp lệ</p>
      <svg v-else viewBox="0 0 720 236" role="img" aria-label="Chuỗi metric theo thời gian trong phiên">
        <g v-for="item in grid" :key="item.y"><path :d="'M63 '+item.y+'H700'" stroke="#314158"/><text x="52" :y="item.y+4" text-anchor="end" fill="#b2c2d6">{{item.label}}</text></g>
        <g v-for="line in lines" :key="line.id" :stroke="line.color"><path :d="line.path" fill="none" stroke-width="2.4"/><circle v-for="point in line.dots" :key="point.join(',')" :cx="point[0]" :cy="point[1]" r="2" :fill="line.color"/></g>
        <text x="63" y="225" fill="#b2c2d6">−{{span.toFixed(1)}} s</text><text x="700" y="225" text-anchor="end" fill="#b2c2d6">Mẫu mới nhất</text>
      </svg>
    </div>
  </section>
</template>
<script>
export default {
  data() { return { metric:'rssi', colors:['#6ba5ff','#65d5ab','#e6b878','#bf9aeb'], metrics:[
    {id:'rssi',name:'RSSI · dBm'},{id:'rt',name:'RT · s'},{id:'load',name:'Tải · %'},
    {id:'rtt',name:'RTT · ms'},{id:'loss',name:'Probe Loss · %'},{id:'saw',name:'SAW'}
  ] } },
  computed: {
    data() { return this.msg?.payload || {} },
    ids() { return this.data.current?.ids || this.data.zones?.map(g=>g.id) || [] },
    history() { return this.data.chart || [] },
    span() { return ((this.history.at(-1)?.stamp ?? 0)-(this.history[0]?.stamp ?? 0))/1000 },
    limits() {
      const numbers = this.history.flatMap(f=>this.ids.map(id=>f.links[id]?.[this.metric])).filter(Number.isFinite);
      const low = Math.min(...numbers), high = Math.max(...numbers);
      const pad = high === low ? (Math.abs(low)*.05 || .05) : 0;
      return [low-pad,high+pad];
    },
    grid() { return [0,1,2,3,4].map(i=>({y:20+i*45,label:this.fmt(this.limits[1]-(this.limits[1]-this.limits[0])*i/4,this.metric)})) },
    lines() {
      const [low,high] = this.limits;
      if (!Number.isFinite(low)) return [];
      return this.ids.map((id,index)=>{
        let path = '', previous = null;
        const dots = [];
        for (const frame of this.history) {
          const v = frame.links[id]?.[this.metric];
          if (!Number.isFinite(v)) { previous=null; continue; }
          const x = 700-637*(this.history.at(-1).stamp-frame.stamp)/Math.max(500,this.span*1000);
          const y = 200-180*(v-low)/(high-low);
          if (previous !== null && frame.stamp-previous <= 1500) path += ' L'+x+' '+y;
          else { path += ' M'+x+' '+y; dots.push([x,y]); }
          previous = frame.stamp;
        }
        return {id,color:this.colors[index%this.colors.length],path,dots};
      }).filter(line=>line.path);
    }
  },
  methods: {
    fmt(value,id) {
      if (!Number.isFinite(value)) return 'N/A';
      return (['load','loss'].includes(id)?value*100:value).toFixed(id==='saw'?3:2);
    }
  }
}
</script>
