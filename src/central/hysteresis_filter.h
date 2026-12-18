#pragma once

#include "gateway_manager.h"

#include <algorithm>
#include <chrono>
#include <cstdint>
#include <map>
#include <optional>
#include <string>

namespace Hysteresis
{
    struct Config
    {
        double rssiHysteresisDb = 0.0;
        double scoreHysteresis = 0.0;
        int timeToTriggerMs = 0;
        int freshnessMs = 1500;
        int minimumHoldMs = 0;
    };

    struct Decision
    {
        std::string target;
        std::uint64_t proxyEpoch;
    };

    /**
     * Unified hysteresis + Time-To-Trigger (TTT) + minimum-hold gate
     * shared across RSSI, SAW, and TOPSIS handover selectors.
     */
    class Gate
    {
    public:
        explicit Gate(Config config) : config_(config) {}

        bool isFresh(const GatewayManager::ProxyMetrics *link,
                     GatewayManager::Clock::time_point now,
                     std::uint64_t wallMs) const
        {
            return link && now - link->receivedAt <= std::chrono::milliseconds(config_.freshnessMs) &&
                   link->report.unixTimeMs <= wallMs &&
                   wallMs - link->report.unixTimeMs <= static_cast<std::uint64_t>(config_.freshnessMs);
        }

        bool beginSample(std::uint8_t sysid,
                         const GatewayManager::ProxyMetrics *reference,
                         const std::string &current,
                         GatewayManager::Clock::time_point now,
                         std::uint64_t wallMs)
        {
            if (!isFresh(reference, now, wallMs) || reference->activeGateway != current ||
                !reference->report.inRange.has_value())
            {
                return false;
            }
            auto &state = states_[sysid];
            if (state.epoch == reference->report.sourceEpoch && state.sequence >= reference->sequence)
                return false;

            const auto stamp = reference->report.unixTimeMs;
            if (state.epoch != reference->report.sourceEpoch || state.sequence + 1 != reference->sequence ||
                state.current != current || stamp < state.lastSample ||
                stamp - state.lastSample > static_cast<std::uint64_t>(config_.freshnessMs))
            {
                state.candidate.clear();
            }
            state.epoch = reference->report.sourceEpoch;
            state.sequence = reference->sequence;
            state.lastSample = stamp;
            state.current = current;
            return true;
        }

        std::optional<Decision> evaluate(const GatewayManager &gateways,
                                         std::uint8_t sysid,
                                         const std::string &current,
                                         const GatewayManager::ProxyMetrics *reference,
                                         const std::map<std::string, double> &scores,
                                         GatewayManager::Clock::time_point now,
                                         GatewayManager::Clock::time_point switchedAt)
        {
            auto &state = states_[sysid];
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
            if (best == scores.end() || best->first == current)
            {
                state.candidate.clear();
                return std::nullopt;
            }

            if (servingAvailable)
            {
                if (serving == scores.end() || best->second <= serving->second ||
                    best->second - serving->second < config_.scoreHysteresis)
                {
                    state.candidate.clear();
                    return std::nullopt;
                }

                if (config_.rssiHysteresisDb > 0.0)
                {
                    const auto *bestLink = gateways.proxyMetricsFor(best->first, sysid);
                    const auto *currLink = gateways.proxyMetricsFor(current, sysid);
                    if (!bestLink || !currLink || !bestLink->report.rssiDbm || !currLink->report.rssiDbm)
                    {
                        state.candidate.clear();
                        return std::nullopt;
                    }
                    const double rssiDiff = static_cast<double>(*bestLink->report.rssiDbm) -
                                            static_cast<double>(*currLink->report.rssiDbm);
                    if (rssiDiff < config_.rssiHysteresisDb)
                    {
                        state.candidate.clear();
                        return std::nullopt;
                    }
                }
            }

            if (state.candidate != best->first)
            {
                state.candidate = best->first;
                state.since = reference->report.unixTimeMs;
            }
            if (!servingAvailable ||
                reference->report.unixTimeMs - state.since >= static_cast<std::uint64_t>(config_.timeToTriggerMs))
            {
                return Decision{best->first, state.epoch};
            }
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

        Config config_;
        std::map<std::uint8_t, State> states_;
    };
}
