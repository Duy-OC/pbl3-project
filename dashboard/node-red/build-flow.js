'use strict';

// Keep Vue sources editable while distributing a self-contained editor import.
const fs = require('node:fs');
const path = require('node:path');
const read = file => fs.readFileSync(path.join(__dirname,file),'utf8');
const tab = '2644b3f343801000';
const base = '2644b3f343801005';
const theme = '2644b3f343801008';
const pages = [
    ['monitoring','Network Monitoring','view-dashboard','uav_view.vue'],
    ['research','Algorithm Comparison','chart-bar','templates/research.vue']
];
const widgets = pages.map(([slug]) => 'pbl3-widget-'+slug);
const nodes = [
    {id:tab,type:'tab',label:'PBL3 · Live Monitoring',disabled:false,info:'Đọc CSV và log trên máy SITL.'},
    {id:'pbl3-live-clock',type:'inject',z:tab,name:'Đọc nguồn hiện tại · 1 s',props:[{p:'payload'}],
        repeat:'1',once:true,onceDelay:'0.2',payload:'',payloadType:'date',x:160,y:120,wires:[['pbl3-observe']]},
    {id:'pbl3-observe',type:'function',z:tab,name:'Adapter CSV / log chỉ đọc',outputs:1,x:420,y:120,wires:[[widgets[0]]],
        func:`const observer = global.get('pbl3');
if (!observer) {
    node.status({fill:'red',shape:'ring',text:'Khởi động với dashboard/node-red/settings.js'});
    return {payload:{error:'Khởi động Node-RED với settings.js của PBL3.'}};
}
try {
    const live = observer.observe();
    node.status({fill:live.current?'green':'grey',shape:'dot',text:live.states.proxy});
    return {payload:live};
} catch (error) {
    node.warn(error.message);
    return {payload:{error:error.message}};
}`},
    {id:'pbl3-monitor-cmd',type:'function',z:tab,name:'Đổi thuật toán Central',outputs:1,x:420,y:175,wires:[[widgets[0]]],
        func:`const observer = global.get('pbl3');
if (!observer || !observer.switchAlgorithm) return null;
const cmd = msg.payload || {};
if (cmd.action === 'switch_algorithm' && cmd.mode) {
    observer.switchAlgorithm(cmd.mode, cmd.skip, cmd.adaptiveTtt)
        .then(live => node.send({payload:live}))
        .catch(error => node.send({payload:{...observer.observe(),error:error.message}}));
    return {payload:observer.observe()};
}
return null;`},
    {id:'pbl3-research-init',type:'inject',z:tab,name:'Cập nhật tiến độ đo · 0.5 s',props:[{p:'payload'}],
        repeat:'0.5',once:true,onceDelay:'0.2',payload:'',payloadType:'date',x:160,y:370,wires:[['pbl3-research-read']]},
    {id:'pbl3-research-read',type:'function',z:tab,name:'Trạng thái & kết quả Handover',outputs:1,x:420,y:370,wires:[[widgets[1]]],
        func:`const observer = global.get('pbl3');
if (!observer || !observer.experiment) return null;
return {payload:observer.experiment.snapshot()};`},
    {id:'pbl3-research-cmd',type:'function',z:tab,name:'Điều khiển đo tự động & mô phỏng 200 seed',outputs:1,x:420,y:430,wires:[[widgets[1]]],
        func:`const observer = global.get('pbl3');
if (!observer || !observer.experiment) return null;
const exp = observer.experiment;
const cmd = msg.payload || {};
if (cmd.action === 'record_csv') return {payload:exp.recordCsv(cmd.key)};
if (cmd.action === 'run_part1') return {payload:exp.runPart1(cmd.method || 'ALL')};
if (cmd.action === 'run_part2_baseline') return {payload:exp.runPart2Baseline()};
if (cmd.action === 'run_sweep_h') return {payload:exp.runSweepH()};
if (cmd.action === 'run_sweep_ttt') return {payload:exp.runSweepTTT()};
if (cmd.action === 'run_heatmap') return {payload:exp.runHeatmap(cmd.opts || {})};
if (cmd.action === 'run_part3') return {payload:exp.runPart3(cmd.configs || {})};
if (cmd.action === 'run_part4') return {payload:exp.runPart4(cmd.configs || {})};
if (cmd.action === 'stop') return {payload:exp.stop()};
if (cmd.action === 'clear_study') return {payload:exp.clearStudy()};
if (cmd.action === 'reload') { exp.loadSaved(); return {payload:exp.snapshot()}; }
return {payload:exp.snapshot()};`},
    {id:'pbl3-csv-in',type:'http in',z:tab,name:'Tải CSV bay thật',url:'/px4-dashboard/recordings/:file',method:'get',upload:false,x:160,y:500,wires:[['pbl3-csv-read']]},
    {id:'pbl3-csv-read',type:'function',z:tab,name:'Đọc file CSV recordings',outputs:1,x:410,y:500,wires:[['pbl3-csv-out']],
        func:`const observer = global.get('pbl3');
const file = msg.req && msg.req.params && msg.req.params.file;
const csv = observer && observer.experiment ? observer.experiment.readRecordingCsv(file) : null;
if (!csv) { msg.statusCode = 404; msg.payload = 'Not found'; return msg; }
msg.statusCode = 200;
msg.headers = {'Content-Type':'text/csv; charset=utf-8','Content-Disposition':'inline; filename="'+file+'"'};
msg.payload = csv;
return msg;`},
    {id:'pbl3-csv-out',type:'http response',z:tab,name:'Trả CSV',statusCode:'',headers:{},x:640,y:500,wires:[]},
    {id:base,type:'ui-base',name:'PBL3 · Network Operations',path:'/px4-dashboard',includeClientData:false,
        acceptsClientConfig:[],showPathInSidebar:false,showPageTitle:false,navigationStyle:'fixed',titleBarStyle:'hidden',allowInstall:false},
    {id:theme,type:'ui-theme',name:'PBL3 NOC',colors:{surface:'#131e2e',primary:'#6ba5ff',bgPage:'#0b1320',
        groupBg:'#0b1320',groupOutline:'#0b1320'},sizes:{density:'default',pagePadding:'8px',groupGap:'8px',
        groupBorderRadius:'8px',widgetGap:'8px'}},
    {id:'pbl3-style',type:'ui-template',z:tab,ui:base,group:'',page:'',name:'NOC dark theme',format:read('templates/noc.css'),
        templateScope:'site:style',x:650,y:420,wires:[[]]}
];
for (const [i,[slug,name,icon,file]] of pages.entries()) {
    const page = 'pbl3-page-'+slug;
    const group = 'pbl3-group-'+slug;
    nodes.push(
        {id:page,type:'ui-page',ui:base,name,path:'/'+slug,icon,layout:'grid',theme,order:i+1,className:'',
            breakpoints:[{name:'Mobile',px:0,cols:12},{name:'Desktop',px:1024,cols:12}],visible:'true',disabled:'false'},
        {id:group,type:'ui-group',page,name,width:12,height:1,order:1,showTitle:false,className:'',
            visible:'true',disabled:'false',groupType:'default'},
        {id:widgets[i],type:'ui-template',z:tab,group,page:'',ui:'',name,order:1,width:12,height:0,
            format:read(file),storeOutMessages:true,passthru:false,resendOnRefresh:true,templateScope:'local',
            x:680,y:120+i*55,wires:i===0?[['pbl3-monitor-cmd']]:i===1?[['pbl3-research-cmd']]:[[]]}
    );
}
fs.writeFileSync(path.join(__dirname,'flows.json'),JSON.stringify(nodes,null,2)+'\n');
