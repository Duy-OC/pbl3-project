#pragma once

#include "gateway_manager.h"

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
            !proxy.inRange.value_or(false) || !proxy.rssiDbm || !proxy.residenceSeconds ||
            !std::isfinite(*proxy.rssiDbm) || !std::isfinite(*proxy.residenceSeconds) ||
            *proxy.residenceSeconds < 0 || !gateway.commandCapacity ||
            gateway.commandQueued > gateway.commandCapacity) return std::nullopt;
        const double signal = std::clamp((static_cast<double>(*proxy.rssiDbm) + 90.0) / 50.0, 0.0, 1.0);
        const double time = std::clamp(static_cast<double>(*proxy.residenceSeconds) / 10.0, 0.0, 1.0);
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
    };

    struct Decision
    {
        std::string target;
        std::uint64_t proxyEpoch;
    };

    class Selector
    {
    public:
        explicit Selector(Config config) : config_(config) {}

        std::optional<Decision> evaluate(const GatewayManager &gateways, std::uint8_t sysid,
                                         const std::string &current, GatewayManager::Clock::time_point now,
                                         std::uint64_t wallMs, GatewayManager::Clock::time_point switchedAt = {})
        {
            const auto *reference = gateways.proxyMetricsFor(current, sysid);
            // Require evidence about the serving link before selecting another.
            if (!fresh(reference, now, wallMs) || reference->activeGateway != current ||
                !reference->report.inRange.has_value()) return std::nullopt;
            auto &state = states_[sysid];
            if (state.epoch == reference->report.sourceEpoch && state.sequence >= reference->sequence)
                return std::nullopt;

            std::map<std::string, double> scores;
            for (const auto &[id, gateway] : gateways.gateways())
            {
                if (!gateways.isAlive(id, now)) continue;
                const auto *link = gateways.proxyMetricsFor(id, sysid);
                if (!fresh(link, now, wallMs) || link->sequence != reference->sequence ||
                    link->report.sourceEpoch != reference->report.sourceEpoch ||
                    link->report.unixTimeMs != reference->report.unixTimeMs ||
                    link->activeGateway != current) return std::nullopt;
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

            const auto stamp = reference->report.unixTimeMs;
            if (state.epoch != reference->report.sourceEpoch || state.sequence + 1 != reference->sequence ||
                state.current != current || stamp < state.lastSample ||
                stamp - state.lastSample > static_cast<std::uint64_t>(config_.freshnessMs))
                state.candidate.clear();
            state.epoch = reference->report.sourceEpoch;
            state.sequence = reference->sequence;
            state.lastSample = stamp;
            state.current = current;

            const bool servingAvailable = *reference->report.inRange && gateways.isAlive(current, now);
            if (servingAvailable && now - switchedAt < std::chrono::milliseconds(config_.minimumHoldMs))
            {
                state.candidate.clear();
                return std::nullopt;
            }
            const auto serving = scores.find(current);
            const auto best = std::max_element(scores.begin(), scores.end(), [](const auto &a, const auto &b) {
                return a.second < b.second;
            });
            if (best == scores.end() || best->first == current ||
                (servingAvailable && (serving == scores.end() || best->second <= serving->second ||
                    best->second - serving->second < config_.hysteresis)))
            {
                state.candidate.clear();
                return std::nullopt;
            }
            if (state.candidate != best->first)
            {
                state.candidate = best->first;
                state.since = stamp;
            }
            if (!servingAvailable || stamp - state.since >= static_cast<std::uint64_t>(config_.timeToTriggerMs))
                return Decision{best->first, state.epoch};
            return std::nullopt;
        }

    private:
        struct State
        {
            std::uint64_t epoch = 0;
            std::uint32_t sequence = 0;
            std::uint64_t lastSample = 0;
            std::string current;
            std::string candidate;
            std::uint64_t since = 0;
        };

        bool fresh(const GatewayManager::ProxyMetrics *link, GatewayManager::Clock::time_point now,
                   std::uint64_t wallMs) const
        {
            return link && now - link->receivedAt <= std::chrono::milliseconds(config_.freshnessMs) &&
                   link->report.unixTimeMs <= wallMs &&
                   wallMs - link->report.unixTimeMs <= static_cast<std::uint64_t>(config_.freshnessMs);
        }

        Config config_;
        std::map<std::uint8_t, State> states_;
    };
}
