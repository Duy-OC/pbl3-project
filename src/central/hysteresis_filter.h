#pragma once

#include "gateway_manager.h"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <iostream>
#include <map>
#include <optional>
#include <string>

namespace Hysteresis
{
    struct SkipConfig
    {
        bool enabled = false;
        double minResidenceSec = 6.0;     // T_skip: minimum effective dwell time (s) to justify handover
        double altRtRatio = 0.6;          // alpha: skip candidate if RT_eff(cand) < alpha * RT(alt)
        double minAltResidenceSec = 6.0;  // T_min_alt: minimum dwell time (s) required at alternative target
        double safeStaySec = 0.8;         // T_safe_stay: minimum serving RT (s) to hold serving while skipping
        double loadWeight = 0.5;          // beta: RT_eff = RT * (1 - beta * load)
        double maxAltLoad = 0.85;         // L_max: skip-to-alt rejected if alternative queue load exceeds this
    };

    struct AdaptiveTttConfig
    {
        bool enabled = false;
        int baseTttMs = 400;              // TTT_base at reference residence time
        int minTttMs = 100;               // TTT_min when approaching cell edge / high speed
        int maxTttMs = 640;               // TTT_max when deep in cell / low speed
        double refRtSec = 6.0;            // RT_ref (s) normalization point
    };

    struct Config
    {
        double rssiHysteresisDb = 0.0;
        double scoreHysteresis = 0.0;
        int timeToTriggerMs = 0;
        int freshnessMs = 1500;
        int minimumHoldMs = 0;
        SkipConfig skip;
        AdaptiveTttConfig adaptiveTtt;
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

        const GatewayManager::ProxyMetrics *selectReference(const GatewayManager &gateways,
                                                            std::uint8_t sysid,
                                                            const std::string &current,
                                                            GatewayManager::Clock::time_point now,
                                                            std::uint64_t wallMs) const
        {
            if (gateways.isAlive(current, now))
            {
                const auto *cur = gateways.proxyMetricsFor(current, sysid);
                if (isFresh(cur, now, wallMs))
                {
                    return (cur->activeGateway == current) ? cur : nullptr;
                }
            }
            const GatewayManager::ProxyMetrics *best = nullptr;
            for (const auto &[id, gw] : gateways.gateways())
            {
                if (id == current || !gateways.isAlive(id, now)) continue;
                const auto *link = gateways.proxyMetricsFor(id, sysid);
                if (!isFresh(link, now, wallMs) || link->activeGateway != current) continue;
                if (!best || link->report.sourceEpoch > best->report.sourceEpoch ||
                    (link->report.sourceEpoch == best->report.sourceEpoch && link->sequence > best->sequence))
                {
                    best = link;
                }
            }
            return best;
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
            if (state.epoch != reference->report.sourceEpoch ||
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
            const auto *curLink = gateways.isAlive(current, now) ? gateways.proxyMetricsFor(current, sysid) : nullptr;
            const bool servingAvailable = curLink && curLink->report.inRange.value_or(false) &&
                                          curLink->sequence == reference->sequence &&
                                          (now - curLink->receivedAt <= std::chrono::milliseconds(config_.freshnessMs));
            if (servingAvailable && now - switchedAt < std::chrono::milliseconds(config_.minimumHoldMs))
            {
                state.candidate.clear();
                return std::nullopt;
            }

            const auto serving = scores.find(current);
            std::map<std::string, double> effectiveScores = scores;

            // PBL3-Skip (Addali 2019/2020 + Arshad 2016/2017 + CASH 2025):
            // Skip short-dwell / high-load intermediate gateway when a longer-dwell
            // alternative is already in range (or serving still has safe dwell time).
            if (config_.skip.enabled && !effectiveScores.empty())
            {
                const auto rawBest = std::max_element(
                    effectiveScores.begin(), effectiveScores.end(),
                    [](const auto &a, const auto &b) { return a.second < b.second; });
                if (rawBest != effectiveScores.end() && rawBest->first != current)
                {
                    const std::string &cand = rawBest->first;
                    const auto rtOf = [&](const std::string &id) -> std::optional<double> {
                        const auto *link = gateways.proxyMetricsFor(id, sysid);
                        if (!link || !link->report.residenceSeconds ||
                            !std::isfinite(*link->report.residenceSeconds) ||
                            *link->report.residenceSeconds < 0.0)
                            return std::nullopt;
                        return static_cast<double>(*link->report.residenceSeconds);
                    };
                    const auto loadOf = [&](const std::string &id) -> double {
                        const auto load = gateways.loadFor(id, now);
                        if (!load || !load->commandCapacity || load->commandQueued > load->commandCapacity)
                            return 0.0;
                        return static_cast<double>(load->commandQueued) / static_cast<double>(load->commandCapacity);
                    };

                    const auto rtCand = rtOf(cand);
                    if (rtCand)
                    {
                        const double loadCand = loadOf(cand);
                        const double rtEffCand = *rtCand * std::max(0.0, 1.0 - config_.skip.loadWeight * loadCand);
                        const auto rtCurr = servingAvailable ? rtOf(current) : std::nullopt;

                        std::optional<std::string> bestAlt;
                        double bestAltScore = -1e300;
                        double bestAltRt = 0.0;
                        for (const auto &[id, sc] : effectiveScores)
                        {
                            if (id == current || id == cand) continue;
                            const auto rtAlt = rtOf(id);
                            if (!rtAlt || *rtAlt < config_.skip.minAltResidenceSec) continue;
                            if (loadOf(id) > config_.skip.maxAltLoad) continue;
                            if (!bestAlt || sc > bestAltScore)
                            {
                                bestAlt = id;
                                bestAltScore = sc;
                                bestAltRt = *rtAlt;
                            }
                        }

                        const bool shortDwell =
                            (rtEffCand < config_.skip.minResidenceSec) ||
                            (bestAlt && rtEffCand < config_.skip.altRtRatio * bestAltRt);

                        if (shortDwell)
                        {
                            if (bestAlt)
                            {
                                effectiveScores.erase(cand);
                                const std::string key = "alt:" + cand + "->" + *bestAlt;
                                if (state.lastSkipKey != key)
                                {
                                    state.lastSkipKey = key;
                                    std::cout << "[Central] SKIP skip_to_alt: SYSID="
                                              << static_cast<unsigned>(sysid)
                                              << " skip=" << cand << " (rt=" << *rtCand
                                              << "s,load=" << loadCand << ") -> alt=" << *bestAlt
                                              << " (rt=" << bestAltRt << "s)\n" << std::flush;
                                }
                            }
                            else if (servingAvailable && rtCurr && *rtCurr >= config_.skip.safeStaySec)
                            {
                                state.candidate.clear();
                                const std::string key = "hold:" + cand + ":" + current;
                                if (state.lastSkipKey != key)
                                {
                                    state.lastSkipKey = key;
                                    std::cout << "[Central] SKIP hold_and_skip: SYSID="
                                              << static_cast<unsigned>(sysid)
                                              << " skip=" << cand << " (rt=" << *rtCand
                                              << "s,load=" << loadCand << ") stay=" << current
                                              << " (rt=" << *rtCurr << "s)\n" << std::flush;
                                }
                                return std::nullopt;
                            }
                        }
                        else
                        {
                            state.lastSkipKey.clear();
                        }
                    }
                }
            }

            const auto best = std::max_element(effectiveScores.begin(), effectiveScores.end(), [](const auto &a, const auto &b) {
                return a.second < b.second;
            });
            if (best == effectiveScores.end() || best->first == current)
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
            int effectiveTttMs = config_.timeToTriggerMs;
            if (config_.adaptiveTtt.enabled && servingAvailable &&
                reference->report.residenceSeconds &&
                std::isfinite(*reference->report.residenceSeconds) &&
                *reference->report.residenceSeconds >= 0.0 &&
                config_.adaptiveTtt.refRtSec > 0.0)
            {
                const double scaled = static_cast<double>(config_.adaptiveTtt.baseTttMs) *
                                      (static_cast<double>(*reference->report.residenceSeconds) /
                                       config_.adaptiveTtt.refRtSec);
                effectiveTttMs = static_cast<int>(std::lround(std::clamp(
                    scaled,
                    static_cast<double>(config_.adaptiveTtt.minTttMs),
                    static_cast<double>(config_.adaptiveTtt.maxTttMs))));
            }
            if (!servingAvailable ||
                reference->report.unixTimeMs - state.since >= static_cast<std::uint64_t>(effectiveTttMs))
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
            std::string lastSkipKey;
            std::uint64_t since = 0;
        };

        Config config_;
        std::map<std::uint8_t, State> states_;
    };
}
