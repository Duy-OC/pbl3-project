<template>
  <section class="noc">
    <header class="noc-heading"><div><small>PBL3 · GIÁM SÁT MÔ PHỎNG</small><h1>System Overview</h1><p>Phân hệ truyền thông đa Gateway phục vụ quan trắc môi trường diện rộng bằng UAV.</p></div><span class="noc-badge" :class="data.states?.proxy">{{ data.states?.proxy || 'Offline' }}</span></header>
    <p v-if="data.error" class="noc-alert">{{ data.error }}</p>
    <div class="noc-grid">
      <div class="noc-card"><small>TRẠM PROXY ĐANG CHỌN</small><strong>{{data.current?.serving ?? 'N/A'}}</strong><p>Định tuyến quan sát từ CSV Proxy</p></div>
      <div class="noc-card"><small>THUẬT TOÁN ĐANG CHẠY</small><strong>{{data.algorithm || 'Unknown'}}</strong><p>Nguồn xác thực là log tiến trình</p></div>
      <div class="noc-card"><small>VỊ TRÍ PX4 SITL</small><strong :class="data.states?.simulation">{{data.states?.simulation || 'Unknown'}}</strong><p>LOCAL_POSITION_NED qua Proxy</p></div>
    </div>
    <div class="noc-panel"><h2>Trạng thái thành phần</h2><div class="noc-path"><span>PX4 SITL</span><b>↔</b><span>Proxy</span><b>↔</b><span>Gateway</span><b>↔</b><span>Central</span><b>↔</b><span>QGroundControl</span></div>
      <div class="noc-status"><span v-for="key in ['proxy','central']" :key="key">{{key === 'proxy' ? 'Proxy' : 'Central'}} <em :class="data.states?.[key]">{{data.states?.[key] || 'Unknown'}}</em></span><span v-for="zone in data.zones || []" :key="zone.id">Gateway {{zone.id}} <em :class="data.states?.gateways?.[zone.id]">{{data.states?.gateways?.[zone.id] || 'Unknown'}}</em></span></div>
    </div>
    <div class="noc-panel"><h2>Nguồn và phiên</h2><dl><dt>Trạng thái vị trí</dt><dd>{{data.current?.status || 'N/A'}}</dd><dt>SYSID</dt><dd>{{data.current?.sysid ?? 'N/A'}}</dd><dt>Phiên Proxy</dt><dd>{{data.session || 'N/A'}}</dd><dt>Mẫu đồng hồ gần nhất</dt><dd>{{time(data.current?.stamp)}}</dd></dl></div>
  </section>
</template>
<script>
export default {
  computed: { data() { return this.msg?.payload || {} } },
  methods: { time(ms) { return ms == null ? 'N/A' : new Date(ms).toISOString() } }
}
</script>
