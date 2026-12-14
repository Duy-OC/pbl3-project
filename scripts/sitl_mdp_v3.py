"""Run isolated waypoint trials in the local PX4 SITL/Gazebo Podman container."""
import argparse
from contextlib import ExitStack
import csv
import json
import math
from pathlib import Path
import select
import socket
import subprocess
import time

from pymavlink.dialects.v20 import common as mav

ROOT = Path(__file__).resolve().parents[1]
WAYPOINTS = ((0., 60., -25.), (-51.96152423, 30., -25.), (0., 0., -25.))


def trial(args):
    args.output.mkdir(parents=True)
    instance = args.instance
    sysid = instance + 1
    base = 26000 + 20 * instance
    px4 = args.px4.resolve()
    rootfs = args.output / 'rootfs'
    rootfs.mkdir()
    (rootfs / 'etc').symlink_to(px4 / 'etc')
    (rootfs / 'gz_env.sh').write_bytes((px4 / 'rootfs/gz_env.sh').read_bytes())
    loopback = '127.0.0.1'
    downstream = loopback, base+2

    def pod(*parts):
        return ['podman', 'exec', '--user', '1000:1000', args.container, *map(str, parts)]

    def in_environment(environment, *parts):
        command = pod(*parts)
        command[4:4] = environment
        return command

    def module(name, *values, check=True):
        return subprocess.run(pod(px4/'bin'/f'px4-{name}', '--instance', instance, *values),
                              check=check, capture_output=True, timeout=8)

    with ExitStack() as stack:
        def spawn(name, command):
            log = stack.enter_context((args.output/f'{name}.log').open('wb'))
            process = subprocess.Popen(command, stdout=log, stderr=log, stdin=subprocess.DEVNULL)

            def stop():
                if process.poll() is None:
                    process.terminate()
                    try:
                        process.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait()
            stack.callback(stop)
            return process

        def program(name, config, executable):
            config['logging']['metrics_directory'] = 'metrics'
            file = args.output / f'{name}.json'
            file.write_text(json.dumps(config, indent=2))
            spawn(name, ['wine64', str(executable), '--config', 'Z:'+str(file).replace('/', '\\')])

        def load(name):
            return json.loads((ROOT/'config'/name).read_text())

        central = load('central.json')
        central['gateway_transport'].update(listen_address=loopback, listen_port=base)
        central['clients'].update(listen_address=loopback, listen_port=base+1)
        central['handover']['mode'] = args.mode
        # The matched comparison gives RSSI and MDP the same absence of a fixed hold.
        central['handover']['automatic']['minimum_hold_ms'] = 0
        central['logging']['handover_trace_file'] = 'handover.csv'
        if args.mode == 'mdp':
            central['handover']['mdp'] = {'policy_file': 'Z:'+str(args.policy.resolve()).replace('/', '\\')}
        program('central', central, args.central)
        proxy = load('proxy.json')
        proxy['px4'].update(listen_address=loopback, listen_port=base+2, expected_sysid=sysid)
        proxy['coverage']['zones_file'] = 'Z:'+str(ROOT/'config/zones.json').replace('/', '\\')
        proxy['position']['transform']['world_origin_of_ned_m'] = [0,0,0]
        proxy['handover']['mode'] = 'central'
        proxy['rssi']['random_seed'] = args.seed
        for index, gateway in enumerate('abc'):
            config = load(f'gateways/gateway_{gateway}.json')
            config['proxy_transport'].update(listen_address=loopback, listen_port=base+4+index)
            config['central'].update(address=loopback, port=base)
            proxy['gateways'][index]['port'] = base+4+index
            if args.nlos == gateway.upper():
                proxy['gateways'][index]['synthetic_channel'] = 'nlos'
            program(gateway, config, ROOT/'bin/gateway.exe')
        program('proxy', proxy, ROOT/'bin/udp_proxy.exe')

        relay = stack.enter_context(socket.socket(socket.AF_INET, socket.SOCK_DGRAM))
        relay.bind((loopback,base+3))
        shared = ['--workdir',str(rootfs),'--env',f'GZ_PARTITION=pbl3-v3-{instance}-{time.time_ns()}']
        gz = spawn('gazebo', in_environment(shared, 'bash','-c',
                   '. ./gz_env.sh; printf "%s\n" "$$" > gz.pid; '
                   'exec gz sim --seed "$1" --verbose=1 -r -s "$PX4_GZ_WORLDS/map_PBL3.sdf"',
                   'pbl3-gazebo',args.seed))

        def stop_gazebo():
            pid_file = rootfs/'gz.pid'
            if pid_file.exists() and gz.poll() is None:
                subprocess.run(pod('kill','-TERM',int(pid_file.read_text())),
                               check=False,capture_output=True,timeout=5)
        stack.callback(stop_gazebo)
        deadline = time.monotonic()+30
        while True:
            discovered = subprocess.run(in_environment(shared,'gz','topic','-l'),capture_output=True,timeout=8)
            if b'/world/map_PBL3/clock' in discovered.stdout:
                break
            if time.monotonic()>deadline or gz.poll() is not None:
                raise RuntimeError(f'Gazebo world failed to start. See {args.output}/gazebo.log')
            time.sleep(.25)

        environment = shared+['--env','HEADLESS=1','--env','PX4_GZ_STANDALONE=1',
                               '--env','PX4_SIM_MODEL=gz_x500','--env','PX4_GZ_WORLD=map_PBL3',
                               '--env','PX4_GZ_MODEL_POSE=0,0,0.3,0,0,0']
        process = spawn('px4',in_environment(environment,'bash','-c',
                        '. ./gz_env.sh; exec "$@"','pbl3-px4',px4/'bin/px4',rootfs,
                        '-d','-i',instance,'-w',rootfs))
        stack.callback(module,'shutdown',check=False)
        deadline = time.monotonic()+30
        while 'Startup script returned successfully' not in (args.output/'px4.log').read_text(errors='replace'):
            if time.monotonic() > deadline or process.poll() is not None:
                raise RuntimeError(f'PX4 startup failed. See {args.output}/px4.log')
            time.sleep(.25)
        tcp = stack.enter_context(socket.create_connection((loopback,base+1), timeout=2))
        module('param','set','MPC_XY_VEL_MAX','8')
        module('mavlink','start','-u',base+7,'-o',base+3,'-t',loopback,'-m','onboard','-r','200000')
        module('mavlink','stream','-u',base+7,'-s','LOCAL_POSITION_NED','-r','10')
        module('mavlink','stream','-u',base+7,'-s','HEARTBEAT','-r','2')
        px4_peer = loopback,base+7
        sender = mav.MAVLink(None, srcSystem=255, srcComponent=190)
        parsers = {direction:mav.MAVLink(None) for direction in ('sent','received')}
        for parser in parsers.values():
            parser.robust_parsing = True
        flying = False
        position = None
        measured = False
        endpoint = stack.enter_context((args.output/'endpoint.csv').open('w',newline=''))
        writer = csv.writer(endpoint)
        writer.writerow(['direction','steady_ns','time_boot_ms'])
        marks = stack.enter_context((args.output/'waypoints.csv').open('w',newline=''))
        markers = csv.writer(marks)
        markers.writerow(['lap','waypoint','steady_ns','time_boot_ms','north_m','east_m','down_m'])
        statuses = stack.enter_context((args.output/'flight.log').open('w', buffering=1))

        def transmit(message):
            relay.sendto(message.pack(sender),px4_peer)
            sender.seq = (sender.seq+1) % 256

        def ingest(direction, data):
            nonlocal flying, position
            for message in parsers[direction].parse_buffer(data) or ():
                if message.get_srcSystem() != sysid:
                    continue
                kind = message.get_type()
                if kind == 'LOCAL_POSITION_NED':
                    if direction == 'sent':
                        position = message
                    if measured:
                        writer.writerow([direction,time.monotonic_ns(),message.time_boot_ms])
                elif direction == 'sent' and kind == 'HEARTBEAT':
                    flying = bool(message.base_mode & mav.MAV_MODE_FLAG_SAFETY_ARMED)
                elif direction == 'sent' and kind in ('STATUSTEXT','COMMAND_ACK'):
                    print(message, file=statuses)

        def pump(target, until, condition=lambda:False, prepare=False):
            started = time.monotonic()
            next_tick = started
            next_command = started+1.5
            next_heartbeat = started
            while time.monotonic() < started+until:
                now = time.monotonic()
                if now >= next_tick:
                    transmit(mav.MAVLink_set_position_target_local_ned_message(
                        0,sysid,1,mav.MAV_FRAME_LOCAL_NED,0xDF8,*target,0,0,0,0,0,0,0,0))
                    next_tick = now+.08
                if now >= next_heartbeat:
                    transmit(mav.MAVLink_heartbeat_message(mav.MAV_TYPE_GCS,mav.MAV_AUTOPILOT_INVALID,0,0,0,3))
                    next_heartbeat = now+.75
                if prepare and now >= next_command and not flying:
                    transmit(mav.MAVLink_set_mode_message(sysid,mav.MAV_MODE_FLAG_CUSTOM_MODE_ENABLED,6 << 16))
                    transmit(mav.MAVLink_command_long_message(sysid,1,mav.MAV_CMD_COMPONENT_ARM_DISARM,
                                                              0,1,0,0,0,0,0,0))
                    next_command = now+1.
                ready,_,_ = select.select([relay,tcp],[],[],.025)
                if relay in ready:
                    packet,source = relay.recvfrom(65535)
                    if source == px4_peer:
                        relay.sendto(packet, downstream)
                        ingest('sent', packet)
                    elif source == downstream:
                        relay.sendto(packet, px4_peer)
                if tcp in ready:
                    data = tcp.recv(65535)
                    if not data:
                        raise RuntimeError('Central TCP disconnected')
                    ingest('received',data)
                if condition():
                    return True
            return False

        takeoff = (0.,0.,-25.)
        if not pump(takeoff,50,lambda: flying and position is not None and position.z < -22.,prepare=True):
            raise RuntimeError(f'SITL did not take off. See {args.output}/flight.log and px4.log')
        pump(takeoff,2.)
        measured = True
        markers.writerow([0,'START',time.monotonic_ns(),position.time_boot_ms,position.x,position.y,position.z])
        for lap in range(1,args.laps+1):
            for name,target in zip('BCA',WAYPOINTS,strict=True):
                reached = pump(target,40,lambda: position and math.dist((position.x,position.y,position.z),target) < 2.)
                if not reached:
                    raise RuntimeError(f'Waypoint {name} on lap {lap} was not reached: {position}')
                markers.writerow([lap,name,time.monotonic_ns(),position.time_boot_ms,position.x,position.y,position.z])
                marks.flush()
                endpoint.flush()
            print(f'{args.output.name}: lap {lap}/{args.laps}',flush=True)
        pump(takeoff,1)
        endpoint.flush()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output',type=lambda p:Path(p).resolve())
    parser.add_argument('--px4',type=Path,required=True,help='PX4 SITL build directory')
    parser.add_argument('--central',type=lambda p:Path(p).resolve(),required=True)
    parser.add_argument('--mode',choices=('rssi','mdp'),default='rssi')
    parser.add_argument('--policy',type=Path)
    parser.add_argument('--nlos',choices=('A','B','C'))
    parser.add_argument('--instance',type=int,default=7)
    parser.add_argument('--seed',type=int,default=1)
    parser.add_argument('--laps',type=int,required=True)
    parser.add_argument('--container',default='px4')
    args=parser.parse_args()
    if args.mode == 'mdp' and not args.policy:
        parser.error('MDP mode requires --policy')
    if not 1 <= args.instance <= 31 or args.laps < 1:
        parser.error('Use a dedicated SITL instance (1–31) and at least one lap')
    trial(args)


if __name__ == '__main__':
    main()
