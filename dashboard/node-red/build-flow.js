'use strict';

// Build self-contained Node-RED FlowFuse Dashboard flow (Monitoring-only).
const fs = require('node:fs');
const path = require('node:path');
const read = file => fs.readFileSync(path.join(__dirname, file), 'utf8');

const tab = '2644b3f343801000';
const base = '2644b3f343801005';
const theme = '2644b3f343801008';
const page = 'pbl3-page-monitoring';
const group = 'pbl3-group-monitoring';
const widget = 'pbl3-widget-monitoring';

const nodes = [
    {
        id: tab, type: 'tab', label: 'PBL3 · Live Monitoring', disabled: false,
        info: 'Giám sát trực tiếp Proxy, 3 Gateway và Central từ CSV/log.'
    },
    {
        id: 'pbl3-live-clock', type: 'inject', z: tab, name: 'Đọc nguồn hiện tại · 1 s',
        props: [{ p: 'payload' }], repeat: '1', once: true, onceDelay: '0.2',
        payload: '', payloadType: 'date', x: 160, y: 120, wires: [['pbl3-observe']]
    },
    {
        id: 'pbl3-observe', type: 'function', z: tab, name: 'Adapter CSV / log chỉ đọc',
        outputs: 1, x: 420, y: 120, wires: [[widget]],
        func: `const observer = global.get('pbl3');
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
}`
    },
    {
        id: 'pbl3-monitor-cmd', type: 'function', z: tab, name: 'Đổi thuật toán Central',
        outputs: 1, x: 420, y: 175, wires: [[widget]],
        func: `const observer = global.get('pbl3');
if (!observer || !observer.switchAlgorithm) return null;
const cmd = msg.payload || {};
if (cmd.action === 'switch_algorithm' && cmd.mode) {
    observer.switchAlgorithm(cmd.mode, cmd.adaptive)
        .then(live => node.send({payload:live}))
        .catch(error => node.send({payload:{...observer.observe(),error:error.message}}));
    return {payload:observer.observe()};
}
return null;`
    },
    {
        id: base, type: 'ui-base', name: 'PBL3 · Network Monitoring', path: '/px4-dashboard',
        includeClientData: false, acceptsClientConfig: [], showPathInSidebar: false,
        showPageTitle: false, navigationStyle: 'fixed', titleBarStyle: 'hidden', allowInstall: false
    },
    {
        id: theme, type: 'ui-theme', name: 'PBL3 NOC',
        colors: { surface: '#131e2e', primary: '#6ba5ff', bgPage: '#0b1320', groupBg: '#0b1320', groupOutline: '#0b1320' },
        sizes: { density: 'default', pagePadding: '8px', groupGap: '8px', groupBorderRadius: '8px', widgetGap: '8px' }
    },
    {
        id: 'pbl3-style', type: 'ui-template', z: tab, ui: base, group: '', page: '',
        name: 'NOC dark theme', format: read('templates/noc.css'),
        templateScope: 'site:style', x: 650, y: 240, wires: [[]]
    },
    {
        id: page, type: 'ui-page', ui: base, name: 'Network Monitoring', path: '/monitoring',
        icon: 'view-dashboard', layout: 'grid', theme, order: 1, className: '',
        breakpoints: [{ name: 'Mobile', px: 0, cols: 12 }, { name: 'Desktop', px: 1024, cols: 12 }],
        visible: 'true', disabled: 'false'
    },
    {
        id: group, type: 'ui-group', page, name: 'Network Monitoring',
        width: 12, height: 1, order: 1, showTitle: false, className: '',
        visible: 'true', disabled: 'false', groupType: 'default'
    },
    {
        id: widget, type: 'ui-template', z: tab, group, page: '', ui: '',
        name: 'Network Monitoring', order: 1, width: 12, height: 0,
        format: read('uav_view.vue'), storeOutMessages: true, passthru: false,
        resendOnRefresh: true, templateScope: 'local', x: 680, y: 120,
        wires: [['pbl3-monitor-cmd']]
    }
];

fs.writeFileSync(path.join(__dirname, 'flows.json'), JSON.stringify(nodes, null, 2) + '\n');
console.log('Generated flows.json (Monitoring-only, ' + nodes.length + ' nodes)');
