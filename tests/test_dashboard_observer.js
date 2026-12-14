'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const {create} = require('../dashboard/node-red/observer');

const header = 'elapsed_ms,unix_ms,sysid,gateway_id,selected,position_status,px4_boot_ms,position_age_ms,world_x_m,world_y_m,world_z_m,in_range,synthetic_channel,rssi_dbm,rt_est_s,probe_n_sent,probe_n_ok,rtt_mean_ms,probe_loss_ratio\n';
const now = Date.now();
function fixture(t) {
    const directory = fs.mkdtempSync(path.join(os.tmpdir(),'pbl3-observer-test-'));
    t.after(()=>fs.rmSync(directory,{recursive:true,force:true}));
    for (const name of ['proxy_metrics','central_metrics','dashboard-live']) {
        fs.mkdirSync(path.join(directory,name));
    }
    const file = path.join(directory,'proxy_metrics',`proxy_metrics_${now}_1.csv`);
    fs.writeFileSync(file,header);
    return {directory,file,observer:create({output:directory})};
}
function frame(stamp, elapsed, gateway) {
    return ['A','B','C'].map(id => [elapsed,stamp,1,`"${id}"`,Number(id===gateway),'VALID',100,25,2,1,8,1,
        'los',-55,5,10,9,.27,.1].join(',')).join('\n')+'\n';
}

test('old records are excluded and only new samples count towards observed handovers', t=>{
    const {file,observer}=fixture(t);
    fs.appendFileSync(file,frame(now-10000,0,'A'));
    assert.equal(observer.observe(now).current,null);
    fs.appendFileSync(file,frame(now-500,1000,'A'));
    assert.equal(observer.observe(now).current.serving,'A');
    assert.equal(observer.observe(now).counts.handover,0);
    fs.appendFileSync(file,frame(now+500,2000,'B')+frame(now+1000,2500,'A'));
    const result=observer.observe(now+1000);
    assert.deepEqual(result.current.position,[2,1,8]);
    assert.equal(result.counts.handover,2);
    assert.equal(result.counts.ping,1);
    assert.equal(result.current.links.A.rtt,.27);
    assert.equal(result.current.links.A.saw,null);
    fs.appendFileSync(file,frame(now+1500,3000,'NONE'));
    assert.equal(observer.observe(now+1500).counts.none,1);
    assert.equal(observer.observe(now+5001).states.proxy,'Stale');
    assert.equal(observer.observe(now+5001).current,null);
});

test('source joins, actual algorithm and ACK provenance',t=>{
    const {directory,file,observer}=fixture(t);
    const central=path.join(directory,'dashboard-live','central.log');
    const loadName=`central_gateway_load_${now}_2.csv`;
    const reportName=`central_proxy_metrics_${now}12.csv`;
    fs.writeFileSync(central,'[Central] Listening UDP gateways on 14700, TCP clients on 5760, mode=saw, initial_gateway=A\n'+
        'Gateway load CSV: '+loadName+'\nProxy metrics CSV: '+reportName+'\n[Central] Handover confirmed: SYSID=1 -> Gateway A\n');
    fs.writeFileSync(path.join(directory,'dashboard-live','proxy.log'),'Proxy metrics CSV: '+path.basename(file)+'\n  Handover=CENTRAL\n');
    const load=path.join(directory,'central_metrics',loadName);
    const report=path.join(directory,'central_metrics',reportName);
    fs.writeFileSync(load,`gateway_id,session_id,command_queued,command_capacity,unix_time_ms,received_unix_ms\nA,7,128,512,${now-130},${now-120}\n`);
    fs.writeFileSync(report,`gateway_id,gateway_session_id,source_unix_ms,sysid\nA,7,${now-100},1\n`);
    fs.appendFileSync(file,frame(now-100,500,'A'));
    const m=observer.observe(now+50);
    assert.equal(m.algorithm,'Central · SAW');
    assert.equal(m.current.links.A.load,.25);
    assert.ok(Math.abs(m.current.links.A.saw-.65)<1e-8);
    assert.equal(m.counts.ack,0);
    fs.appendFileSync(central,'[Central] Handover confirmed: SYSID=2 -> Gateway B\n[Central] Handover confirmed: SYSID=1 -> Gateway B\n');
    const ack=observer.observe(now+70);
    assert.equal(ack.counts.ack,1);
    assert.equal(ack.counts.handover,0);
    assert.equal(ack.events[0].from,null);
    assert.equal(ack.events[0].received,true);
    assert.equal(observer.observe(now+80).counts.ack,1);
});

test('invalid CSV produces a schema error',t=>{
    const {file,observer}=fixture(t);
    fs.writeFileSync(file,'now,label\n1,TEST\n');
    assert.throws(()=>observer.observe(now),/Schema CSV/);
});

test('the configured Central MDP mode is reported from the live logs',t=>{
    const {directory,file,observer}=fixture(t);
    fs.appendFileSync(file,frame(now-100,500,'A'));
    fs.writeFileSync(path.join(directory,'dashboard-live','proxy.log'),
        'Proxy metrics CSV: '+path.basename(file)+'\n  Handover=CENTRAL\n');
    fs.writeFileSync(path.join(directory,'dashboard-live','central.log'),
        '[Central] Listening UDP gateways on 14700, TCP clients on 5760, mode=mdp, initial_gateway=A\n');
    const state=observer.observe(now+50);
    assert.equal(state.algorithm,'Central · MDP');
    assert.equal(state.ackAvailable,true);
});

test('fresh Central status marks every Gateway and identifies the observed MDP version',t=>{
    const {directory,file,observer}=fixture(t);
    fs.appendFileSync(file,frame(now-100,500,'A'));
    fs.writeFileSync(path.join(directory,'dashboard-live','proxy.log'),
        'Proxy metrics CSV: '+path.basename(file)+'\n  Handover=CENTRAL\n');
    fs.writeFileSync(path.join(directory,'dashboard-live','central.log'),
        '[Central] Listening UDP gateways on 14700, mode=mdp, initial_gateway=A\n'+
        '\x1b[2K[Central STATS] clients=0 gwA=UP gwB=DOWN gwC=UP\n'+
        '[MDP v2] sysid=2 action=A\n[MDP v3] sysid=1 action=A\n');
    const state=observer.observe(now+100);
    assert.equal(state.algorithm,'Central · MDP v3');
    assert.equal(state.states.central,'Online');
    assert.deepEqual({...state.states.gateways},{A:'Online',B:'Offline',C:'Online'});
    assert.ok(state.updates.gateways.A>0);
    assert.equal(state.links.B.load,null);
});

test('Central CSV can show live load without a redirected log but cannot prove the algorithm',t=>{
    const {directory,file,observer}=fixture(t);
    const load=path.join(directory,'central_metrics',`central_gateway_load_${now}_2.csv`);
    fs.writeFileSync(load,'gateway_id,session_id,command_queued,command_capacity,unix_time_ms,received_unix_ms\n'+
        `B,7,128,512,${now-80},${now-60}\n`);
    fs.appendFileSync(file,frame(now-100,500,'A'));
    const state=observer.observe(now+50);
    assert.equal(state.states.central,'Online');
    assert.equal(state.states.gateways.B,'Online');
    assert.equal(state.links.B.load,.25);
    assert.equal(state.links.B.saw,null);
    assert.equal(state.algorithm,'Unknown');
    const stale=observer.observe(now+1600);
    assert.equal(stale.states.gateways.B,'Stale');
    assert.equal(stale.links.B.load,null);
});

test('an archived Central CSV with a new file mtime stays stale',t=>{
    const {directory,observer}=fixture(t);
    fs.writeFileSync(path.join(directory,'central_metrics',`central_gateway_load_${now-30000}_2.csv`),
        'gateway_id,session_id,command_queued,command_capacity,unix_time_ms,received_unix_ms\n'+
        `A,7,128,512,${now-30000},${now-29980}\n`);
    const state=observer.observe(now+50);
    assert.equal(state.current,null);
    assert.equal(state.links.A.load,null);
    assert.equal(state.states.central,'Stale');
    assert.equal(state.states.gateways.A,'Stale');
});

test('research payload matches published benchmark statistics and saved SITL results',t=>{
    const {observer}=fixture(t);
    const benchmark=require('../docs/research/mdp_v3/results.json');
    const sitl=require('../docs/research/mdp_v3/sitl/summary.json');
    assert.deepEqual(observer.research.means,benchmark.means);
    assert.deepEqual(observer.research.paired,benchmark.paired);
    assert.deepEqual(observer.research.group_sizes,benchmark.group_sizes);
    for (const id of ['rssi','mdp']) {
        assert.deepEqual(observer.research.sitl[id],{laps:sitl[id].lap_count,...sitl[id].total});
    }
    assert.equal(observer.observe(now).current,null);
});
