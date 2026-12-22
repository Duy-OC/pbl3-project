'use strict';

const path = require('node:path');

module.exports = {
    uiHost: '127.0.0.1',
    uiPort: Number(process.env.PBL3_DASHBOARD_PORT || 1880),
    flowFile: path.join(__dirname, 'flows.json'),
    functionGlobalContext: { pbl3: require('./observer').create() },
    editorTheme: { projects: { enabled: false } }
};
