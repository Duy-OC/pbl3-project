#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0600
#endif

#include "../common/config_json.h"
#include "../common/envelope.h"
#include "../common/mavlink_dedup.h"
#include "../common/network.h"
#include "../common/gateway_load_csv.h"
#include "../common/console_status.h"
#include "client_manager.h"
#include "control_policy.h"
#include "gateway_manager.h"
#include "handover_manager.h"
#include "proxy_metrics_csv.h"
#include "route_table.h"
#include "saw_handover.h"
#include "topsis_handover.h"
#include "handover_trace.h"

#include <windows.h>

#include <array>
#include <chrono>
#include <cstdint>
#include <filesystem>
#include <iostream>
#include <optional>
#include <set>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

namespace
{
    volatile LONG stopping = 0;

    BOOL WINAPI onControl(DWORD event)
    {
        if (event != CTRL_C_EVENT && event != CTRL_BREAK_EVENT)
        {
            return FALSE;
        }
        InterlockedExchange(&stopping, 1);
        return TRUE;
    }

    struct SocketGuard
    {
        SOCKET value = INVALID_SOCKET;
        ~SocketGuard() { Network::closeSocket(value); }
        SocketGuard() = default;
        SocketGuard(const SocketGuard &) = delete;
        SocketGuard &operator=(const SocketGuard &) = delete;
    };

    struct CentralOptions
    {
        unsigned short udpPort = 14700;
        unsigned short tcpPort = 5760;
        std::string udpAddress = "0.0.0.0";
        std::string tcpAddress = "0.0.0.0";
        std::set<std::string> allowedGatewayIds = {"A", "B"};
        int gatewayTimeoutMs = 3000;
        std::string initialGateway = "A";
        bool autoHandover = false;
        std::optional<Saw::Config> selection;
        std::optional<Topsis::Config> topsis;
        std::map<std::string, double> syntheticLoad;
        bool selectiveDuplication = false;
        double dupDdDb = 3.0;
        double dupQOutDbm = -75.0;
        std::filesystem::path tracePath;
        std::filesystem::path metricsDirectory;
    };

    bool parseMode(const std::string &mode)
    {
        if (mode == "auto") return true;
        if (mode == "manual") return false;
        throw std::runtime_error("Invalid mode (use manual or auto): " + mode);
    }

    void loadConfig(CentralOptions &opts, const char *path)
    {
        using config_json::integer;
        using config_json::setting;
        const auto config = config_json::readFile(path);
        const auto &gateways = config.get("gateway_transport");
        const auto &clients = config.get("clients");
        if (setting(gateways, "protocol", std::string("udp")) != "udp" ||
            setting(clients, "protocol", std::string("tcp")) != "tcp")
        {
            throw std::runtime_error("Central requires UDP gateways and TCP clients");
        }

        opts.udpPort = integer(gateways, "listen_port", opts.udpPort, 1, 65535);
        opts.tcpPort = integer(clients, "listen_port", opts.tcpPort, 1, 65535);
        opts.udpAddress = setting(gateways, "listen_address", opts.udpAddress);
        opts.tcpAddress = setting(clients, "listen_address", opts.tcpAddress);
        opts.gatewayTimeoutMs = integer(gateways, "gateway_timeout_ms", opts.gatewayTimeoutMs, 1, 600000);

        const auto &ids = std::get<config_json::Json::Array>(gateways.get("allowed_gateway_ids").value);
        opts.allowedGatewayIds.clear();
        for (const auto &entry : ids)
        {
            const auto &id = std::get<std::string>(entry.value);
            if (!EnvelopeCodec::validGatewayId(id) ||
                !opts.allowedGatewayIds.insert(id).second)
            {
                throw std::runtime_error("Invalid or duplicate allowed gateway ID: " + id);
            }
        }
        if (opts.allowedGatewayIds.empty())
        {
            throw std::runtime_error("allowed_gateway_ids must contain at least one ID");
        }

        const auto &handover = config.get("handover");
        if (!handover.empty())
        {
            Hysteresis::SkipConfig skipCfg;
            const auto &skipNode = handover.get("skip_handover");
            if (!skipNode.empty())
            {
                skipCfg.enabled = setting(skipNode, "enabled", skipCfg.enabled);
                skipCfg.minResidenceSec = setting(skipNode, "min_residence_s", skipCfg.minResidenceSec);
                skipCfg.altRtRatio = setting(skipNode, "alt_rt_ratio", skipCfg.altRtRatio);
                skipCfg.minAltResidenceSec = setting(skipNode, "min_alt_residence_s", skipCfg.minAltResidenceSec);
                skipCfg.safeStaySec = setting(skipNode, "safe_stay_s", skipCfg.safeStaySec);
                skipCfg.loadWeight = setting(skipNode, "load_weight", skipCfg.loadWeight);
                skipCfg.maxAltLoad = setting(skipNode, "max_alt_load", skipCfg.maxAltLoad);
                if (!std::isfinite(skipCfg.minResidenceSec) || skipCfg.minResidenceSec < 0 ||
                    !std::isfinite(skipCfg.altRtRatio) || skipCfg.altRtRatio < 0 || skipCfg.altRtRatio > 1 ||
                    !std::isfinite(skipCfg.minAltResidenceSec) || skipCfg.minAltResidenceSec < 0 ||
                    !std::isfinite(skipCfg.safeStaySec) || skipCfg.safeStaySec < 0 ||
                    !std::isfinite(skipCfg.loadWeight) || skipCfg.loadWeight < 0 || skipCfg.loadWeight > 1 ||
                    !std::isfinite(skipCfg.maxAltLoad) || skipCfg.maxAltLoad < 0 || skipCfg.maxAltLoad > 1)
                {
                    throw std::runtime_error("Invalid handover.skip_handover parameters");
                }
            }

            Hysteresis::AdaptiveTttConfig adaptiveTttCfg;
            const auto &atttNode = handover.get("adaptive_ttt");
            if (!atttNode.empty())
            {
                adaptiveTttCfg.enabled = setting(atttNode, "enabled", adaptiveTttCfg.enabled);
                adaptiveTttCfg.baseTttMs = integer(atttNode, "base_ttt_ms", adaptiveTttCfg.baseTttMs, 0, 600000);
                adaptiveTttCfg.minTttMs = integer(atttNode, "min_ttt_ms", adaptiveTttCfg.minTttMs, 0, 600000);
                adaptiveTttCfg.maxTttMs = integer(atttNode, "max_ttt_ms", adaptiveTttCfg.maxTttMs, 0, 600000);
                adaptiveTttCfg.refRtSec = setting(atttNode, "ref_rt_s", adaptiveTttCfg.refRtSec);
                if (adaptiveTttCfg.minTttMs > adaptiveTttCfg.maxTttMs ||
                    !std::isfinite(adaptiveTttCfg.refRtSec) || adaptiveTttCfg.refRtSec <= 0.0)
                {
                    throw std::runtime_error("Invalid handover.adaptive_ttt parameters");
                }
            }

            const auto &loadNode = handover.get("synthetic_load");
            if (!loadNode.empty())
            {
                if (const auto *obj = std::get_if<config_json::Json::Object>(&loadNode.value))
                {
                    for (const auto &[gwId, val] : *obj)
                    {
                        const double ratio = std::get<double>(val.value);
                        if (!std::isfinite(ratio) || ratio < 0.0 || ratio > 1.0)
                            throw std::runtime_error("Invalid handover.synthetic_load ratio for " + gwId);
                        opts.syntheticLoad[gwId] = ratio;
                    }
                }
            }

            const auto &dupNode = handover.get("selective_duplication");
            if (!dupNode.empty())
            {
                opts.selectiveDuplication = setting(dupNode, "enabled", false);
                opts.dupDdDb = setting(dupNode, "dd_db", 3.0);
                opts.dupQOutDbm = setting(dupNode, "q_out_dbm", -75.0);
            }

            opts.initialGateway = setting(handover, "initial_gateway", opts.initialGateway);
            const auto mode = setting(handover, "mode", std::string("manual"));
            if (mode == "saw")
            {
                const auto &configured = handover.get("saw");
                if (configured.empty())
                    throw std::runtime_error("SAW requires handover.saw configuration");
                const auto scoreMargin = setting(configured, "hysteresis_score", 0.0);
                const auto rssiMargin = setting(configured, "rssi_hysteresis_db", 0.0);
                const auto trigger = integer(configured, "time_to_trigger_ms", -1, 0, 600000);
                if (!std::isfinite(scoreMargin) || scoreMargin < 0 || scoreMargin > 1 ||
                    !std::isfinite(rssiMargin) || rssiMargin < 0 || trigger < 0)
                    throw std::runtime_error("SAW requires valid hysteresis and time_to_trigger_ms");
                Saw::Config saw{scoreMargin, trigger, 1500};
                saw.rssiHysteresisDb = rssiMargin;
                saw.minimumHoldMs = integer(configured, "minimum_hold_ms", saw.minimumHoldMs, 0, 600000);
                saw.skip = skipCfg;
                saw.adaptiveTtt = adaptiveTttCfg;
                const auto &failure = handover.get("failure_detection");
                if (!failure.empty())
                    saw.freshnessMs = integer(failure, "metrics_stale_timeout_ms", saw.freshnessMs, 1, 600000);
                opts.selection = saw;
            }
            else if (mode == "rssi")
            {
                Saw::Config rssi{5, 1000, 1500, true, 3000};
                const auto &automatic = handover.get("automatic");
                if (!automatic.empty())
                {
                    rssi.hysteresis = setting(automatic, "rssi_hysteresis_db", rssi.hysteresis);
                    rssi.timeToTriggerMs = integer(automatic, "time_to_trigger_ms", rssi.timeToTriggerMs, 0, 600000);
                    rssi.minimumHoldMs = integer(automatic, "minimum_hold_ms", rssi.minimumHoldMs, 0, 600000);
                }
                if (!std::isfinite(rssi.hysteresis) || rssi.hysteresis < 0)
                    throw std::runtime_error("RSSI hysteresis must be finite and nonnegative");
                rssi.skip = skipCfg;
                rssi.adaptiveTtt = adaptiveTttCfg;
                const auto &failure = handover.get("failure_detection");
                if (!failure.empty())
                    rssi.freshnessMs = integer(failure, "metrics_stale_timeout_ms", rssi.freshnessMs, 1, 600000);
                opts.selection = rssi;
            }
            else if (mode == "topsis")
            {
                Topsis::Config topsis;
                const auto &configured = handover.get("topsis");
                if (!configured.empty())
                {
                    topsis.hysteresis = setting(configured, "hysteresis_score", topsis.hysteresis);
                    topsis.rssiHysteresisDb = setting(configured, "rssi_hysteresis_db", topsis.rssiHysteresisDb);
                    topsis.timeToTriggerMs = integer(configured, "time_to_trigger_ms", topsis.timeToTriggerMs, 0, 600000);
                    topsis.minimumHoldMs = integer(configured, "minimum_hold_ms", topsis.minimumHoldMs, 0, 600000);
                    const auto metric = setting(configured, "distance_metric", std::string("euclidean"));
                    if (metric == "euclidean") topsis.metric = Topsis::DistanceMetric::Euclidean;
                    else if (metric == "manhattan") topsis.metric = Topsis::DistanceMetric::Manhattan;
                    else if (metric == "tchebychev") topsis.metric = Topsis::DistanceMetric::Tchebychev;
                    else throw std::runtime_error("Invalid TOPSIS distance_metric (use euclidean, manhattan, or tchebychev)");
                    if (const auto *w = std::get_if<config_json::Json::Array>(&configured.get("weights").value))
                    {
                        if (w->size() != 3)
                            throw std::runtime_error("TOPSIS weights must have 3 elements [signal, time, load]");
                        for (std::size_t i = 0; i < 3; ++i)
                        {
                            topsis.weights[i] = std::get<double>((*w)[i].value);
                            if (!std::isfinite(topsis.weights[i]) || topsis.weights[i] < 0)
                                throw std::runtime_error("TOPSIS weights must be finite and nonnegative");
                        }
                    }
                }
                if (!std::isfinite(topsis.hysteresis) || topsis.hysteresis < 0 || topsis.hysteresis > 1)
                    throw std::runtime_error("TOPSIS hysteresis_score must be in [0,1]");
                if (!std::isfinite(topsis.rssiHysteresisDb) || topsis.rssiHysteresisDb < 0)
                    throw std::runtime_error("TOPSIS rssi_hysteresis_db must be finite and nonnegative");
                topsis.skip = skipCfg;
                topsis.adaptiveTtt = adaptiveTttCfg;
                const auto &failure = handover.get("failure_detection");
                if (!failure.empty())
                    topsis.freshnessMs = integer(failure, "metrics_stale_timeout_ms", topsis.freshnessMs, 1, 600000);
                opts.topsis = topsis;
            }
            else opts.autoHandover = parseMode(mode);
        }
        const auto &logging = config.get("logging");
        if (!logging.empty())
        {
            const auto directory = setting(logging, "metrics_directory", std::string{});
            const auto trace = setting(logging, "handover_trace_file", std::string{});
            if (!trace.empty()) opts.tracePath = std::filesystem::path(path).parent_path() / trace;
            if (!directory.empty())
                opts.metricsDirectory = std::filesystem::path(path).parent_path() / directory;
        }
    }

    unsigned short parsePort(const char *text)
    {
        const std::string value(text);
        if (value.empty() || value.find_first_not_of("0123456789") != std::string::npos)
        {
            throw std::runtime_error("Invalid port: " + value);
        }
        const unsigned long number = std::stoul(value);
        if (number == 0 || number > 65535)
        {
            throw std::runtime_error("Port out of range: " + value);
        }
        return static_cast<unsigned short>(number);
    }

    CentralOptions parseArgs(int argc, char **argv)
    {
        CentralOptions opts;
        const bool hasConfig = argc > 1 && std::string(argv[1]) == "--config";
        if (hasConfig)
        {
            if (argc < 3) throw std::runtime_error("--config requires a JSON file");
            loadConfig(opts, argv[2]);
        }
        for (int i = hasConfig ? 3 : 1; i < argc; ++i)
        {
            const std::string key(argv[i]);
            if (key == "--help")
            {
                std::cout << "Usage: central.exe [--config FILE] [--udp-port 14700] [--tcp-port 5760] "
                             "[--initial-gateway A] [--mode manual|auto]\n";
                std::exit(0);
            }
            if (i + 1 >= argc)
            {
                throw std::runtime_error("Missing value for " + key);
            }
            const std::string val(argv[++i]);
            if (key == "--udp-port")
            {
                opts.udpPort = parsePort(val.c_str());
            }
            else if (key == "--tcp-port")
            {
                opts.tcpPort = parsePort(val.c_str());
            }
            else if (key == "--initial-gateway")
            {
                opts.initialGateway = val;
            }
            else if (key == "--mode")
            {
                opts.autoHandover = parseMode(val);
                opts.selection.reset();
                opts.topsis.reset();
            }
            else
            {
                throw std::runtime_error("Unknown option: " + key);
            }
        }
        if (hasConfig && !opts.allowedGatewayIds.count(opts.initialGateway))
        {
            throw std::runtime_error("Initial gateway is not in allowed_gateway_ids: " + opts.initialGateway);
        }
        return opts;
    }

    bool sendEnvelopeTo(SOCKET udpSocket,
                        const sockaddr_in &target,
                        const EnvelopeCodec::Envelope &env)
    {
        const auto wire = EnvelopeCodec::encode(env);
        const int sent = ::sendto(udpSocket,
                                  reinterpret_cast<const char *>(wire.data()),
                                  static_cast<int>(wire.size()),
                                  0,
                                  reinterpret_cast<const sockaddr *>(&target),
                                  sizeof(target));
        return sent == static_cast<int>(wire.size());
    }
} // namespace

int main(int argc, char **argv)
{
    try
    {
        const CentralOptions opts = parseArgs(argc, argv);

        Network::Runtime runtime;
        if (runtime.error() != 0)
        {
            throw std::runtime_error("WSAStartup failed: " + std::to_string(runtime.error()));
        }

        SocketGuard udpSocket;
        udpSocket.value = Network::createBoundSocket(SOCK_DGRAM, opts.udpPort, opts.udpAddress.c_str());
        if (udpSocket.value == INVALID_SOCKET || !Network::setNonblocking(udpSocket.value))
        {
            throw std::runtime_error("Cannot open Central UDP socket on port " + std::to_string(opts.udpPort));
        }

        SocketGuard tcpListener;
        tcpListener.value = Network::createBoundSocket(SOCK_STREAM, opts.tcpPort, opts.tcpAddress.c_str());
        if (tcpListener.value == INVALID_SOCKET ||
            ::listen(tcpListener.value, SOMAXCONN) == SOCKET_ERROR ||
            !Network::setNonblocking(tcpListener.value))
        {
            throw std::runtime_error("Cannot open Central TCP listener on port " + std::to_string(opts.tcpPort));
        }

        if (!SetConsoleCtrlHandler(onControl, TRUE))
        {
            throw std::runtime_error("Cannot install Ctrl+C handler");
        }

        GatewayManager gateways(opts.allowedGatewayIds, opts.gatewayTimeoutMs);
        gateways.setSyntheticLoad(opts.syntheticLoad);
        RouteTable routes(opts.initialGateway, 3000, true);
        HandoverManager::Config hoConfig;
        hoConfig.automatic = opts.autoHandover;
        HandoverManager handover(hoConfig);
        std::optional<Saw::Selector> selector;
        if (opts.selection) selector.emplace(*opts.selection);
        std::optional<Topsis::Selector> topsis;
        if (opts.topsis) topsis.emplace(*opts.topsis);
        HandoverTrace trace(opts.tracePath);
        const char *method = topsis ? "TOPSIS" : opts.selection && opts.selection->useRssi ? "RSSI" : "SAW";
        const auto centralEpoch = static_cast<std::uint64_t>(std::chrono::duration_cast<std::chrono::microseconds>(
            std::chrono::system_clock::now().time_since_epoch()).count());
        CentralClientManager clients(10, 1048576);
        ControlPolicy controlPolicy(true);

        const bool skipOn = (opts.topsis && opts.topsis->skip.enabled) ||
                            (opts.selection && opts.selection->skip.enabled);
        const bool atttOn = (opts.topsis && opts.topsis->adaptiveTtt.enabled) ||
                            (opts.selection && opts.selection->adaptiveTtt.enabled);
        std::cout << "[Central] Listening UDP gateways on " << opts.udpPort
                  << ", TCP clients on " << opts.tcpPort
                  << ", mode=" << (topsis ? "topsis" : selector ? (opts.selection->useRssi ? "rssi" : "saw") :
                                              opts.autoHandover ? "auto" : "manual")
                  << ", skip=" << (skipOn ? "on" : "off")
                  << ", attt=" << (atttOn ? "on" : "off")
                  << ", sel_dup=" << (opts.selectiveDuplication ? "on" : "off")
                  << ", initial_gateway=" << opts.initialGateway << '\n'
                  << std::flush;
        std::optional<GatewayLoadCsv> loadCsv;
        std::optional<ProxyMetricsCsv> proxyCsv;
        if (!opts.metricsDirectory.empty())
        {
            const auto path = opts.metricsDirectory /
                ("central_gateway_load_" + std::to_string(GatewayLoadCsv::unixTimeMs()) +
                 "_" + std::to_string(GetCurrentProcessId()) + ".csv");
            try
            {
                loadCsv.emplace().open(path);
                std::cout << "[Central] Gateway load CSV: " << path.string() << '\n' << std::flush;
            }
            catch (const std::exception &error)
            {
                loadCsv.reset();
                std::cerr << "[Central] Gateway load CSV: " << error.what() << '\n';
            }
            try
            {
                const auto proxyPath = opts.metricsDirectory /
                    ("central_proxy_metrics_" + std::to_string(centralEpoch) + ".csv");
                proxyCsv.emplace().open(proxyPath);
                std::cout << "[Central] Proxy metrics CSV: " << proxyPath.string() << '\n' << std::flush;
            }
            catch (const std::exception &error)
            {
                proxyCsv.reset();
                std::cerr << "[Central] Proxy metrics CSV: " << error.what() << '\n';
            }
        }
        ConsoleStatus console;

        using Clock = std::chrono::steady_clock;
        const auto started = Clock::now();
        std::uint32_t commandSeq = 0;
        std::array<char, 65535> udpBuffer{};

        std::uint64_t rxTelemetryPkts = 0;
        std::uint64_t txTelemetryBytes = 0;
        std::uint64_t rxClientCmds = 0;
        std::uint64_t txGatewayCmds = 0;
        std::uint64_t droppedCmdsNoCtrl = 0;
        std::uint64_t droppedCmdsNoRoute = 0;
        std::uint64_t rxLinkReports = 0;
        std::uint64_t handoverAcks = 0;
        std::uint64_t dedupDroppedTelemetry = 0;
        std::uint64_t dupUplinkCmds = 0;
        MavlinkDeduplicator telemetryDedup(256, std::chrono::milliseconds(2000));
        auto nextStatsLog = Clock::now() + (console.interactive() ? std::chrono::seconds(0) : std::chrono::seconds(3));

        const auto onDisconnect = [&](unsigned int clientId)
        {
            const bool wasCtrl = controlPolicy.controllerId() && *controlPolicy.controllerId() == clientId;
            controlPolicy.onClientDisconnect(clientId);
            if (wasCtrl)
            {
                std::cout << "[Central] Client #" << clientId << " released controller lock (disconnected)\n";
            }
        };

        const auto onClientMavlink = [&](unsigned int clientId,
                                         const mavlink_message_t &msg,
                                         const std::vector<std::uint8_t> &rawBytes)
        {
            ++rxClientCmds;
            const auto prevCtrl = controlPolicy.controllerId();
            if (!controlPolicy.canForward(clientId, msg))
            {
                ++droppedCmdsNoCtrl;
                return;
            }
            if (!prevCtrl && controlPolicy.controllerId() && *controlPolicy.controllerId() == clientId)
            {
                std::cout << "[Central] Client #" << clientId << " acquired controller lock\n";
            }
            const auto now = Clock::now();
            const int parsedTarget = getTargetSystem(msg);
            const std::uint8_t targetSysid = parsedTarget > 0 ? static_cast<std::uint8_t>(parsedTarget) : 1;
            const auto routeGw = routes.resolveForCommand(targetSysid, now);
            if (!routeGw)
            {
                ++droppedCmdsNoRoute;
                return;
            }
            const auto endpoint = gateways.endpointOf(*routeGw, now);
            if (!endpoint)
            {
                ++droppedCmdsNoRoute;
                return;
            }
            EnvelopeCodec::Envelope cmd;
            cmd.type = EnvelopeCodec::MessageType::CommandForward;
            cmd.sysid = targetSysid;
            cmd.gatewayId = *routeGw;
            cmd.sequence = ++commandSeq;
            cmd.payload = rawBytes;
            if (sendEnvelopeTo(udpSocket.value, *endpoint, cmd))
            {
                ++txGatewayCmds;
            }
            // Selective Uplink Duplication: mirror command to best alive backup gateway when serving RSSI is near outage
            if (opts.selectiveDuplication)
            {
                const auto *servPm = gateways.proxyMetricsFor(*routeGw, targetSysid);
                const bool nearEdge = !servPm || !servPm->report.rssiDbm ||
                                      (*servPm->report.rssiDbm < opts.dupQOutDbm + opts.dupDdDb) ||
                                      !(servPm->report.inRange.value_or(true));
                if (nearEdge)
                {
                    std::string bestBackup;
                    double bestBackupRssi = -1e9;
                    for (const auto &gwId : opts.allowedGatewayIds)
                    {
                        if (gwId == *routeGw) continue;
                        if (!gateways.endpointOf(gwId, now)) continue;
                        const auto *pm = gateways.proxyMetricsFor(gwId, targetSysid);
                        const double r = (pm && pm->report.rssiDbm) ? static_cast<double>(*pm->report.rssiDbm) : -120.0;
                        if (r > bestBackupRssi)
                        {
                            bestBackupRssi = r;
                            bestBackup = gwId;
                        }
                    }
                    if (!bestBackup.empty())
                    {
                        if (const auto bakEp = gateways.endpointOf(bestBackup, now))
                        {
                            EnvelopeCodec::Envelope dupCmd = cmd;
                            dupCmd.gatewayId = bestBackup;
                            dupCmd.sequence = ++commandSeq;
                            if (sendEnvelopeTo(udpSocket.value, *bakEp, dupCmd))
                            {
                                ++dupUplinkCmds;
                            }
                        }
                    }
                }
            }
        };

        while (InterlockedCompareExchange(&stopping, 0, 0) == 0)
        {
            fd_set reads, writes;
            FD_ZERO(&reads);
            FD_ZERO(&writes);
            FD_SET(udpSocket.value, &reads);
            FD_SET(tcpListener.value, &reads);
            clients.prepareSets(reads, writes);

            timeval timeout{0, 50000};
            if (::select(0, &reads, &writes, nullptr, &timeout) == SOCKET_ERROR)
            {
                throw std::runtime_error("select failed: " + std::to_string(WSAGetLastError()));
            }

            const auto now = Clock::now();

            if (FD_ISSET(tcpListener.value, &reads))
            {
                clients.acceptOne(tcpListener.value);
            }

            clients.serviceClients(reads, writes, onClientMavlink, onDisconnect);

            if (FD_ISSET(udpSocket.value, &reads))
            {
                for (;;)
                {
                    sockaddr_in sender{};
                    int senderLen = sizeof(sender);
                    const int count = ::recvfrom(udpSocket.value,
                                                 udpBuffer.data(),
                                                 static_cast<int>(udpBuffer.size()),
                                                 0,
                                                 reinterpret_cast<sockaddr *>(&sender),
                                                 &senderLen);
                    if (count == SOCKET_ERROR)
                    {
                        break;
                    }
                    if (count <= 0)
                    {
                        continue;
                    }
                    const auto receivedAt = Clock::now();
                    EnvelopeCodec::Envelope env;
                    if (!EnvelopeCodec::decode(udpBuffer.data(), static_cast<std::size_t>(count), env))
                    {
                        continue;
                    }
                    if (env.type == EnvelopeCodec::MessageType::GatewayLoadReport)
                    {
                        const auto report = gateways.updateLoad(env, sender, receivedAt);
                        const auto effective = report ? gateways.loadFor(env.gatewayId, receivedAt) : std::nullopt;
                        if (effective && loadCsv)
                        {
                            const GatewayLoadCsv::LogSample log{
                                env.sessionId, env.sequence,
                                std::chrono::duration_cast<std::chrono::milliseconds>(receivedAt - started).count(),
                                GatewayLoadCsv::unixTimeMs(), std::nullopt};
                            try { loadCsv->write(env.gatewayId, *effective, log); }
                            catch (const std::exception &error)
                            {
                                loadCsv.reset();
                                std::cerr << "[Central] Gateway load CSV stopped: " << error.what() << '\n';
                            }
                        }
                        continue;
                    }
                    if (env.type == EnvelopeCodec::MessageType::ProxyMetricsReport)
                    {
                        EnvelopeCodec::ProxyMetricsPayload report;
                        if (EnvelopeCodec::decodeProxyMetrics(env.payload, report) &&
                            gateways.updateProxyMetrics(env, sender, report, receivedAt))
                        {
                            ++rxLinkReports;
                            if (proxyCsv)
                            {
                                try { proxyCsv->write(env, report, GatewayLoadCsv::unixTimeMs()); }
                                catch (const std::exception &error)
                                {
                                    proxyCsv.reset();
                                    std::cerr << "[Central] Proxy metrics CSV stopped: " << error.what() << '\n';
                                }
                            }
                            if ((selector || topsis) && report.position == EnvelopeCodec::PositionStatus::Valid)
                                routes.seedRoute(env.sysid, env.targetGatewayId, receivedAt);
                        }
                        continue;
                    }
                    if (env.type != EnvelopeCodec::MessageType::GatewayRegister &&
                        env.type != EnvelopeCodec::MessageType::GatewayHeartbeat &&
                        !gateways.isRegisteredSender(env, sender, receivedAt))
                    {
                        continue;
                    }
                    bool restarted = false;
                    if (!gateways.handleRegisterOrHeartbeat(env.gatewayId, sender, env.sessionId, now, restarted))
                    {
                        continue;
                    }
                    if (restarted)
                    {
                        std::cout << "[Central] Gateway " << env.gatewayId << " restarted (new session)\n";
                    }

                    switch (env.type)
                    {
                    case EnvelopeCodec::MessageType::GatewayRegister:
                    case EnvelopeCodec::MessageType::GatewayHeartbeat:
                    {
                        if (env.type == EnvelopeCodec::MessageType::GatewayRegister)
                        {
                            std::cout << "[Central] Gateway " << env.gatewayId << " registered\n";
                        }
                        EnvelopeCodec::Envelope ack;
                        ack.type = EnvelopeCodec::MessageType::GatewayHeartbeat;
                        ack.gatewayId = env.gatewayId;
                        ack.sessionId = env.sessionId;
                        ack.sequence = env.sequence;
                        sendEnvelopeTo(udpSocket.value, sender, ack);
                        break;
                    }
                    case EnvelopeCodec::MessageType::TelemetryForward:
                    {
                        ++rxTelemetryPkts;
                        routes.recordTelemetry(env.sysid, env.gatewayId, now);
                        if (!env.payload.empty())
                        {
                            if (opts.selectiveDuplication)
                            {
                                if (telemetryDedup.isDuplicate(env.payload.data(), env.payload.size(), now))
                                {
                                    ++dedupDroppedTelemetry;
                                }
                                else
                                {
                                    if (clients.size()) trace.record("telemetry", env.sysid, env.gatewayId);
                                    txTelemetryBytes += env.payload.size() * clients.size();
                                    clients.broadcastTelemetry(env.payload.data(), env.payload.size(), onDisconnect);
                                }
                            }
                            else if (routes.shouldAcceptTelemetry(env.sysid, env.gatewayId))
                            {
                                if (clients.size()) trace.record("telemetry", env.sysid, env.gatewayId);
                                txTelemetryBytes += env.payload.size() * clients.size();
                                clients.broadcastTelemetry(env.payload.data(), env.payload.size(), onDisconnect);
                            }
                        }
                        break;
                    }
                    case EnvelopeCodec::MessageType::LinkReport:
                    {
                        ++rxLinkReports;
                        EnvelopeCodec::LinkReportPayload report;
                        if (EnvelopeCodec::decodeLinkReport(env.payload, report))
                        {
                            gateways.updateLinkReport(env.sysid, env.gatewayId, report, now);
                        }
                        break;
                    }
                    case EnvelopeCodec::MessageType::HandoverAck:
                    {
                        ++handoverAcks;
                        EnvelopeCodec::HandoverPayload ack;
                        if (EnvelopeCodec::decodeHandover(env.payload, ack))
                        {
                            if ((selector || topsis) && (ack.centralEpoch != centralEpoch || env.targetGatewayId != env.gatewayId))
                                break;
                            const bool confirmed =
                                (ack.handoverId == 0 && ack.status == EnvelopeCodec::HandoverStatus::Accepted)
                                    ? (routes.confirmRoute(env.sysid, env.targetGatewayId, now), true)
                                    : handover.onAck(env.sysid, env.targetGatewayId, ack, routes, now);
                            if (confirmed)
                            {
                                trace.record("confirmed", env.sysid, env.targetGatewayId, ack.handoverId);
                                std::cout << "[Central] Handover confirmed: SYSID="
                                          << static_cast<unsigned>(env.sysid)
                                          << " -> Gateway " << env.targetGatewayId << '\n';
                            }
                        }
                        break;
                    }
                    default:
                        break;
                    }
                }
            }

            const auto decisionTime = Clock::now();
            auto pendingSwitches = handover.evaluate(gateways, routes, decisionTime);
            if (selector || topsis)
            {
                const auto wall = GatewayLoadCsv::unixTimeMs();
                for (const auto &[sysid, route] : routes.entries())
                {
                    const auto choice = topsis ? topsis->evaluate(gateways, sysid, route.gatewayId, decisionTime,
                                                                  wall, route.lastSwitchedAt)
                                               : selector->evaluate(gateways, sysid, route.gatewayId, decisionTime,
                                                                    wall, route.lastSwitchedAt);
                    if (choice)
                    {
                        if (auto sw = handover.requestManualSwitch(sysid, choice->target, decisionTime, choice->proxyEpoch))
                        {
                            std::cout << "[Central] " << method << " requested: SYSID=" << static_cast<unsigned>(sysid)
                                      << " -> Gateway " << choice->target << '\n';
                            pendingSwitches.push_back(*sw);
                        }
                    }
                }
            }
            for (const auto &sw : pendingSwitches)
            {
                const auto endpoint = gateways.endpointOf(sw.targetGatewayId, now);
                if (!endpoint)
                {
                    continue;
                }
                EnvelopeCodec::Envelope req;
                req.type = EnvelopeCodec::MessageType::HandoverRequest;
                req.sysid = sw.sysid;
                req.gatewayId = sw.targetGatewayId;
                req.targetGatewayId = sw.targetGatewayId;
                if (sw.proxyEpoch)
                {
                    req.sessionId = static_cast<std::uint32_t>(sw.proxyEpoch >> 32);
                    req.sequence = static_cast<std::uint32_t>(sw.proxyEpoch);
                }
                req.payload = EnvelopeCodec::encodeHandover(
                    {sw.handoverId, EnvelopeCodec::HandoverStatus::Accepted, sw.proxyEpoch ? centralEpoch : 0});
                trace.record("request", sw.sysid, sw.targetGatewayId, sw.handoverId);
                sendEnvelopeTo(udpSocket.value, *endpoint, req);
            }

            if (now >= nextStatsLog)
            {
                nextStatsLog = now + std::chrono::seconds(3);
                std::ostringstream stats;
                const char section = console.interactive() ? '\n' : ' ';
                stats << "[Central STATS]" << section
                      << "clients=" << clients.size()
                      << " controller=" << (controlPolicy.controllerId()
                                                ? ("#" + std::to_string(*controlPolicy.controllerId()))
                                                : "none");
                std::size_t gatewayIndex = 0;
                for (const auto &gatewayId : opts.allowedGatewayIds)
                {
                    stats << (gatewayIndex++ % 5 == 0 ? section : ' ')
                          << "gw" << gatewayId << '=' << (gateways.isAlive(gatewayId, now) ? "UP" : "DOWN");
                }
                stats << section << "telemetry_rx=" << rxTelemetryPkts
                      << " dedup_drop_tel=" << dedupDroppedTelemetry
                      << " client_tx_bytes=" << txTelemetryBytes
                      << section << "cmd_rx=" << rxClientCmds
                      << " cmd_tx_gw=" << txGatewayCmds
                      << " dup_cmd_tx=" << dupUplinkCmds
                      << section << "cmd_drop_no_ctrl=" << droppedCmdsNoCtrl
                      << " cmd_drop_no_route=" << droppedCmdsNoRoute
                      << section << "link_reports=" << rxLinkReports
                      << " ho_acks=" << handoverAcks;
                for (const auto &[sysid, entry] : routes.entries())
                {
                    stats << section << "route[" << static_cast<unsigned>(sysid) << "]=" << entry.gatewayId;
                }
                for (const auto &gatewayId : opts.allowedGatewayIds)
                {
                    stats << section << "queue[" << gatewayId << "]=";
                    const auto load = gateways.loadFor(gatewayId, now);
                    if (load) stats << load->commandQueued << '/' << load->commandCapacity;
                    else stats << '-';
                }
                stats << '\n';
                console.draw(stats.str());
            }
        }

        SetConsoleCtrlHandler(onControl, FALSE);
        return 0;
    }
    catch (const std::exception &error)
    {
        std::cerr << "[Central] Fatal: " << error.what() << '\n';
        return 1;
    }
}
