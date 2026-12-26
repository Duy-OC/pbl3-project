#pragma once

#include "coordinate_transform.h"
#include "coverage_gate.h"
#include "coverage_model.h"
#include "link_monitor.h"
#include "obstacle_model.h"
#include "radio_rlf.h"
#include "rssi_model.h"
#include "../common/config_json.h"
#include <optional>
#include <set>

namespace proxy_config {

using config_json::Json;
using config_json::integer;
using config_json::readFile;
using config_json::setting;

struct Settings {
    struct GatewayEndpoint {
        std::string id = "A";
        std::string ip = "127.0.0.1";
        int port = 14550;
        bool syntheticNlos = false;
    };

    std::string bindIp = "0.0.0.0", gatewayIp = "127.0.0.1";
    std::string gatewayId = "A";
    int listenPort = 14600, gatewayPort = 14550;
    int sysid = 1, staleMs = 1000;
    CoordinateTransform transform;
    struct Zone {
        double x, y, radius;

        double distance(const WorldPosition& position) const {
            return std::hypot(position.x - x, position.y - y);
        }
    };
    std::optional<Zone> zone;
    std::vector<GatewayEndpoint> gateways;
    std::vector<GatewayZone> zones;
    CoverageGate::Policy coveragePolicy{};
    struct SelectiveDuplicationConfig {
        bool enabled = false;
        bool fullAllGateways = false;
        double ddDb = 3.0;
        double hdDb = 2.0;
    };

    RadioRlfConfig radioRlfConfig{};
    SelectiveDuplicationConfig duplication{};
    RssiModel::Config rssiConfig{};
    ObstacleModel::Config dynamicNlosConfig{};
    LinkMonitor::Config probeConfig{};
    int metricsIntervalMs = 100;
    std::string handoverMode = "manual";
    std::filesystem::path metricsDirectory;

    void load(const std::string& path, const std::string& selectedGateway) {
        gatewayId = selectedGateway;
        gateways.clear();
        zones.clear();
        zone.reset();
        metricsDirectory.clear();
        const Json config = readFile(path);
        const auto& px4 = config.get("px4");
        if (!px4.empty()) {
            bindIp = setting(px4, "listen_address", bindIp);
            listenPort = integer(px4, "listen_port", listenPort, 1, 65535);
            sysid = integer(px4, "expected_sysid", sysid, 1, 255);
        }
        const auto& gwList = config.get("gateways");
        bool found = false;
        if (!gwList.empty()) {
            std::set<std::string> ids;
            for (const auto& gateway : std::get<Json::Array>(gwList.value)) {
                GatewayEndpoint ep;
                ep.id = setting(gateway, "id", std::string{});
                if (!EnvelopeCodec::validGatewayId(ep.id) || !ids.insert(ep.id).second)
                    throw std::runtime_error("Invalid or duplicate gateway ID: " + ep.id);
                ep.ip = setting(gateway, "address", std::string("127.0.0.1"));
                ep.port = integer(gateway, "port", 14550, 1, 65535);
                const auto channel = setting(gateway, "synthetic_channel", std::string("los"));
                if (channel != "los" && channel != "nlos")
                    throw std::runtime_error("Invalid synthetic_channel for gateway " + ep.id);
                ep.syntheticNlos = channel == "nlos";
                gateways.push_back(ep);
                if (ep.id != gatewayId) continue;
                found = true;
                gatewayIp = ep.ip;
                gatewayPort = ep.port;
            }
        }
        const auto& position = config.get("position");
        if (!position.empty()) {
            staleMs = integer(position, "stale_timeout_ms", staleMs, 1, 600000);
            readTransform(position.get("transform"));
        }
        const auto& coverage = config.get("coverage");
        if (!coverage.empty()) {
            coveragePolicy.enabled = setting(coverage, "enabled", false);
            coveragePolicy.blockBothDirections = setting(coverage, "block_both_directions", true);
            coveragePolicy.applyToProbes = setting(coverage, "apply_to_probes", true);
            const auto rlfMode = setting(coverage, "rlf_mode", std::string("signal"));
            if (rlfMode != "signal" && rlfMode != "geometric")
                throw std::runtime_error("Invalid coverage.rlf_mode: " + rlfMode);
            radioRlfConfig.signalOnly = (rlfMode == "signal");
            radioRlfConfig.qOutDbm = setting(coverage, "q_out_dbm", -75.0);
            radioRlfConfig.qInDbm = setting(coverage, "q_in_dbm", -73.0);
            if (!std::isfinite(radioRlfConfig.qOutDbm) || !std::isfinite(radioRlfConfig.qInDbm) ||
                radioRlfConfig.qInDbm < radioRlfConfig.qOutDbm)
                throw std::runtime_error("Invalid coverage RLF thresholds: require finite q_in_dbm >= q_out_dbm");
            radioRlfConfig.n310 = integer(coverage, "n310", 3, 1, 50);
            radioRlfConfig.n311 = integer(coverage, "n311", 1, 1, 50);
        }
        if (coveragePolicy.enabled) {
            if (!found) throw std::runtime_error("Missing configured endpoint for gateway " + gatewayId);
            const auto zonesPath = std::filesystem::path(path).parent_path() /
                setting(coverage, "zones_file", std::string("zones.json"));
            readZones(zonesPath);
        } else if (!found && (!gwList.empty() || gatewayId != "A")) {
            throw std::runtime_error("Unknown gateway ID: " + gatewayId);
        }

        const auto& rssi = config.get("rssi");
        if (!rssi.empty()) {
            rssiConfig.enabled = setting(rssi, "enabled", false);
            rssiConfig.referenceDistanceM = setting(rssi, "reference_distance_m", 1.0);
            rssiConfig.referenceRssiDbm = setting(rssi, "reference_rssi_dbm", -40.0);
            rssiConfig.pathLossExponent = setting(rssi, "path_loss_exponent", 2.0);
            rssiConfig.shadowingStddevDb = setting(rssi, "shadowing_stddev_db", 0.0);
            rssiConfig.shadowingCorrelationDistanceM = setting(rssi, "shadowing_correlation_distance_m", 5.0);
            rssiConfig.measurementNoiseStddevDb = setting(rssi, "measurement_noise_stddev_db", 0.0);
            rssiConfig.roundingStepDb = setting(rssi, "rounding_step_db", 0.0);
            rssiConfig.l3FilterA = setting(rssi, "l3_filter_a", 1.0);
            rssiConfig.randomSeed = static_cast<unsigned int>(integer(rssi, "random_seed", 1, 0, 2000000000));
            const auto& dynNlos = rssi.get("dynamic_nlos");
            if (!dynNlos.empty()) {
                dynamicNlosConfig.enabled = setting(dynNlos, "enabled", false);
                dynamicNlosConfig.nlosLossDb = setting(dynNlos, "nlos_loss_db", 15.0);
                if (!std::isfinite(dynamicNlosConfig.nlosLossDb) || dynamicNlosConfig.nlosLossDb < 0.0)
                    throw std::runtime_error("Invalid rssi.dynamic_nlos.nlos_loss_db");
                const auto worldRel = setting(dynNlos, "world_file", std::string{});
                if (!worldRel.empty())
                    dynamicNlosConfig.worldFile = std::filesystem::path(path).parent_path() / worldRel;
            }
        }

        const auto& probe = config.get("probe");
        if (!probe.empty()) {
            probeConfig.enabled = setting(probe, "enabled", false);
            probeConfig.intervalMs = integer(probe, "interval_ms", 100, 10, 60000);
            probeConfig.timeoutMs = integer(probe, "timeout_ms", 500, 10, 60000);
            probeConfig.statisticsWindowMs = integer(probe, "statistics_window_ms", 2000, 100, 600000);
            metricsIntervalMs = probeConfig.intervalMs;
        }

        const auto& handover = config.get("handover");
        if (!handover.empty()) {
            handoverMode = setting(handover, "mode", std::string("manual"));
            if (handoverMode != "manual" && handoverMode != "rssi" && handoverMode != "auto" &&
                handoverMode != "central") throw std::runtime_error("Unknown Proxy handover mode");
            if (handoverMode == "central" && (!coveragePolicy.enabled || !rssiConfig.enabled))
                throw std::runtime_error("Central handover requires Proxy coverage and RSSI");
        }
        const auto& dup = config.get("duplication");
        if (!dup.empty()) {
            duplication.enabled = setting(dup, "enabled", false);
            duplication.fullAllGateways = setting(dup, "full_all_gateways", false);
            duplication.ddDb = setting(dup, "dd_db", 3.0);
            duplication.hdDb = setting(dup, "hd_db", 2.0);
            if (!std::isfinite(duplication.ddDb) || !std::isfinite(duplication.hdDb) || duplication.hdDb < 0.0)
                throw std::runtime_error("Invalid duplication parameters");
        }

        const auto& logging = config.get("logging");
        if (!logging.empty()) {
            const auto directory = setting(logging, "metrics_directory", std::string{});
            if (!directory.empty())
                metricsDirectory = std::filesystem::path(path).parent_path() / directory;
        }
    }

private:
    void readZones(const std::filesystem::path& path) {
        const Json zonesJson = readFile(path);
        std::set<std::string> ids;
        for (const auto& entry : std::get<Json::Array>(zonesJson.get("gateways").value)) {
            const auto id = setting(entry, "id", std::string{});
            if (!EnvelopeCodec::validGatewayId(id) || !ids.insert(id).second)
                throw std::runtime_error("Invalid or duplicate coverage zone ID: " + id);
            const auto& antenna = entry.get("antenna_position_m");
            const auto nan = std::numeric_limits<double>::quiet_NaN();
            const double x = setting(antenna, "x", nan);
            const double y = setting(antenna, "y", nan);
            const double z = setting(antenna, "z", 0.0);
            const double radius = setting(entry, "coverage_radius_m", nan);
            if (!std::isfinite(x) || !std::isfinite(y) || !std::isfinite(z) ||
                !std::isfinite(radius) || radius <= 0)
                throw std::runtime_error("Invalid coverage geometry for gateway " + id);
            zones.push_back(GatewayZone{id, x, y, z, radius});
            if (id != gatewayId) continue;
            zone = Zone{x, y, radius};
        }
        if (!zone) throw std::runtime_error("Missing coverage zone for gateway " + gatewayId);
    }

    void readTransform(const Json& config) {
        if (!std::holds_alternative<Json::Object>(config.value)) return;
        const auto* type = std::get_if<std::string>(&config.get("type").value);
        const auto* origin = std::get_if<Json::Array>(&config.get("world_origin_of_ned_m").value);
        const auto* yaw = std::get_if<double>(&config.get("world_yaw_of_ned_rad").value);
        const auto& offsetField = config.get("altitude_offset_m");
        const double zero = 0;
        const auto* offset = offsetField.empty() ? &zero : std::get_if<double>(&offsetField.value);
        if (!type || *type != "configured_ned_to_world" || !origin || origin->size() != 3 ||
            !yaw || !offset || !std::isfinite(*yaw) || !std::isfinite(*offset)) return;
        double xyz[3];
        for (std::size_t i = 0; i < origin->size(); ++i) {
            const auto* axis = std::get_if<double>(&(*origin)[i].value);
            if (!axis || !std::isfinite(*axis)) return;
            xyz[i] = *axis;
        }
        if (!std::isfinite(xyz[2] + *offset)) return;
        transform = CoordinateTransform({xyz[0], xyz[1], xyz[2]}, *yaw, *offset);
    }
};

} // namespace proxy_config
