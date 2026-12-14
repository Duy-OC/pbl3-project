<template>
  <section class="noc">
    <header class="noc-heading"><div><small>ĐỊNH TUYẾN · PHIÊN QUAN SÁT</small><h1>Handover Analysis</h1><p>Thay đổi cờ selected tại Proxy và xác nhận riêng từ Central.</p></div></header>
    <div class="noc-grid noc-four"><div class="noc-card" v-for="entry in indicators" :key="entry[0]"><small>{{entry[1]}}</small><strong>{{available(entry[0]) ? data.counts?.[entry[0]] ?? 0 : 'N/A'}}</strong></div></div>
    <div class="noc-panel"><div class="noc-toolbar"><h2>Nhật ký đang quan sát</h2><label>Nguồn <select v-model="source"><option value="">Tất cả</option><option>Proxy CSV</option><option>Central ACK</option></select></label></div>
      <p v-if="!events.length" class="noc-empty">Chưa ghi nhận sự kiện trong phiên quan sát.</p>
      <div v-else class="noc-scroll"><table><thead><tr><th>UTC</th><th>Từ</th><th>Đến</th><th>Quan sát</th><th>Căn cứ</th></tr></thead>
        <tbody><tr v-for="(event,index) in events" :key="index"><td>{{new Date(event.time).toISOString().slice(11,23)}}</td><td>{{event.from ?? 'N/A'}}</td><td>{{event.to}}</td><td>{{event.ping?'Ping-pong':event.received?'Đã xác nhận':event.uncertain?'Mẫu đầu / sau khoảng trống':event.to==='NONE'?'NONE':'Đổi lựa chọn'}}</td><td>{{event.kind}}{{event.received?' · giờ đọc log':''}}</td></tr></tbody>
      </table></div>
      <p class="noc-note">Ping-pong là A → B → A trong ≤ 5 s giữa hai lần đổi liên tiếp. Số đếm bắt đầu khi Dashboard quan sát phiên. Log ACK thiếu timestamp giao dịch và ID, nên hiện thời điểm đọc và đếm số dòng xác nhận.</p>
    </div>
  </section>
</template>
<script>
export default {
  data() { return { source:'', indicators:[['handover','ĐỔI LỰA CHỌN'],['ping','PING-PONG'],['none','VÀO NONE'],['ack','DÒNG CENTRAL XÁC NHẬN']] } },
  computed: {
    data() { return this.msg?.payload || {} },
    events() { return (this.data.events || []).filter(e=>!this.source || this.source===e.kind) }
  },
  methods: { available(key) { return key==='ack' ? this.data.ackAvailable || this.data.counts?.ack>0 : this.data.current || this.data.events?.length>0 } }
}
</script>
