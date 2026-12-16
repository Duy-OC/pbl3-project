'use strict';

module.exports = {
    uiHost: '127.0.0.1',
    uiPort: Number(process.env.PBL3_DASHBOARD_PORT || 1880),
    functionGlobalContext: {
        pbl3: require('./observer').create(),
        runner: require('./runner'),
    },
    editorTheme: { projects: { enabled: false } }
};
