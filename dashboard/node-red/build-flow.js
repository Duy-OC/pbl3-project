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
    {id:'pbl3-research-init',type:'inject',z:tab,name:'Cập nhật kết quả đo · 1 s',props:[{p:'payload'}],
        repeat:'1',once:true,onceDelay:'0.2',payload:'',payloadType:'date',x:160,y:340,wires:[['pbl3-research-read']]},
    {id:'pbl3-research-read',type:'function',z:tab,name:'Đọc trạng thái & kết quả đo',outputs:1,x:420,y:340,wires:[[widgets[1]]],
        func:`const runner = global.get('runner');
if (!runner) {
    return {payload:{status:{running:false,message:'Khởi động Node-RED với dashboard/node-red/settings.js'}}};
}
return {payload:runner.getState()};`},
    {id:'pbl3-runner-cmd',type:'function',z:tab,name:'Điều khiển đo từ UI',outputs:1,x:420,y:410,wires:[[widgets[1]]],
        func:`const runner = global.get('runner');
if (!runner) return null;
const p = msg.payload || {};
let commandResult = {ok:false,error:'Lệnh không hợp lệ'};
if (p.action === 'run') {
    commandResult = runner.startRun(p);
} else if (p.action === 'stop') {
    commandResult = runner.stopRun();
}
const state = runner.getState();
state.commandResult = commandResult;
return {payload:state};`},
    {id:base,type:'ui-base',name:'PBL3 · Network Operations',path:'/px4-dashboard',includeClientData:false,
        acceptsClientConfig:[],showPathInSidebar:false,showPageTitle:false,navigationStyle:'fixed',titleBarStyle:'hidden',allowInstall:false},
    {id:theme,type:'ui-theme',name:'PBL3 NOC',colors:{surface:'#131e2e',primary:'#6ba5ff',bgPage:'#0b1320',
        groupBg:'#0b1320',groupOutline:'#0b1320'},sizes:{density:'default',pagePadding:'8px',groupGap:'8px',
        groupBorderRadius:'8px',widgetGap:'8px'}},
    {id:'pbl3-style',type:'ui-template',z:tab,ui:base,group:'',page:'',name:'NOC dark theme',format:read('templates/noc.css'),
        templateScope:'site:style',x:680,y:420,wires:[[]]}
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
            x:680,y:120+i*220,wires:i===1?[['pbl3-runner-cmd']]:[[]]}
    );
}
fs.writeFileSync(path.join(__dirname,'flows.json'),JSON.stringify(nodes,null,2)+'\n');
