#pragma once

#include "gateway_manager.h"
#include "hysteresis_filter.h"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <map>
#include <optional>
#include <string>

namespace Saw
{
    inline std::optional<double> score(const EnvelopeCodec::ProxyMetricsPayload &proxy,
                                       const EnvelopeCodec::GatewayLoadPayload &gateway)
    {
        if (proxy.position != EnvelopeCodec::PositionStatus::Valid ||
            !proxy.inRange.value_or(false) || !proxy.rssiDbm ||
            !std::isfinite(*proxy.rssiDbm) || !gateway.commandCapacity ||
            gateway.commandQueued > gateway.commandCapacity) return std::nullopt;
        const double rtSec = (proxy.residenceSeconds && std::isfinite(*proxy.residenceSeconds) && *proxy.residenceSeconds >= 0)
            ? static_cast<double>(*proxy.residenceSeconds)
            : 10.0;
        const double signal = std::clamp((static_cast<double>(*proxy.rssiDbm) + 90.0) / 50.0, 0.0, 1.0);
        const double time = std::clamp(rtSec / 10.0, 0.0, 1.0);
        const double load = 1.0 - static_cast<double>(gateway.commandQueued) / gateway.commandCapacity;
        return (signal + time + load) / 3.0;
    }

    struct Config
    {
        double hysteresis = 0;
        int timeToTriggerMs = 0;
        int freshnessMs = 1500;
        bool useRssi = false;
        int minimumHoldMs = 0;
        double rssiHysteresisDb = 0.0;
        Hysteresis::SkipConfig skip;
        Hysteresis::AdaptiveTttConfig adaptiveTtt;
    };

    using Decision = Hysteresis::Decision;

    class Selector
    {
    public:
        explicit Selector(Config config)
            : config_(config),
              gate_(Hysteresis::Config{
                  config.useRssi ? config.hysteresis : config.rssiHysteresisDb,
                  config.useRssi ? 0.0 : config.hysteresis,
                  config.timeToTriggerMs,
                  config.freshnessMs,
                  config.minimumHoldMs,
                  config.skip,
                  config.adaptiveTtt}) {}

        std::optional<Decision> evaluate(const GatewayManager &gateways, std::uint8_t sysid,
                                         const std::string &current, GatewayManager::Clock::time_point now,
                                         std::uint64_t wallMs, GatewayManager::Clock::time_point switchedAt = {})
        {
            const auto *reference = gate_.selectReference(gateways, sysid, current, now, wallMs);
            if (!gate_.beginSample(sysid, reference, current, now, wallMs))
                return std::nullopt;

            std::map<std::string, double> scores;
            for (const auto &[id, gateway] : gateways.gateways())
            {
                if (!gateways.isAlive(id, now)) continue;
                const auto *link = gateways.proxyMetricsFor(id, sysid);
                if (!gate_.isFresh(link, now, wallMs) || link->sequence != reference->sequence ||
                    link->report.sourceEpoch != reference->report.sourceEpoch ||
                    link->report.unixTimeMs != reference->report.unixTimeMs ||
                    link->activeGateway != current) continue;
                if (config_.useRssi)
                {
                    if (link->report.inRange.value_or(false) && link->report.rssiDbm)
                        scores.emplace(id, *link->report.rssiDbm);
                }
                else
                {
                    const auto load = gateways.loadFor(id, now);
                    if (!load || load->unixTimeMs > wallMs || wallMs - load->unixTimeMs >
                        static_cast<std::uint64_t>(config_.freshnessMs)) continue;
                    if (auto value = score(link->report, *load)) scores.emplace(id, *value);
                }
            }

            return gate_.evaluate(gateways, sysid, current, reference, scores, now, switchedAt);
        }

    private:
        Config config_;
        Hysteresis::Gate gate_;
    };
}
