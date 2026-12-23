#pragma once

#include "hysteresis_filter.h"
#include "saw_handover.h"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <map>
#include <optional>
#include <string>
#include <vector>

namespace Topsis
{
    enum class DistanceMetric
    {
        Euclidean,
        Manhattan,
        Tchebychev
    };

    struct Config
    {
        double hysteresis = 0.0;
        int timeToTriggerMs = 1000;
        int freshnessMs = 1500;
        int minimumHoldMs = 0;
        DistanceMetric metric = DistanceMetric::Euclidean;
        std::array<double, 3> weights{1.0 / 3.0, 1.0 / 3.0, 1.0 / 3.0};
        double rssiHysteresisDb = 0.0;
        Hysteresis::SkipConfig skip;
        Hysteresis::AdaptiveTttConfig adaptiveTtt;
    };

    struct CriteriaRow
    {
        std::string id;
        std::array<double, 3> x{};
    };

    inline std::optional<std::array<double, 3>> extractCriteria(const EnvelopeCodec::ProxyMetricsPayload &proxy,
                                                                const EnvelopeCodec::GatewayLoadPayload &gateway)
    {
        if (proxy.position != EnvelopeCodec::PositionStatus::Valid ||
            !proxy.inRange.value_or(false) || !proxy.rssiDbm ||
            !std::isfinite(*proxy.rssiDbm) || !gateway.commandCapacity ||
            gateway.commandQueued > gateway.commandCapacity)
        {
            return std::nullopt;
        }
        const double rtSec = (proxy.residenceSeconds && std::isfinite(*proxy.residenceSeconds) && *proxy.residenceSeconds >= 0)
            ? static_cast<double>(*proxy.residenceSeconds)
            : 10.0;
        const double signal = std::clamp((static_cast<double>(*proxy.rssiDbm) + 90.0) / 50.0, 0.0, 1.0);
        const double time = std::clamp(rtSec / 10.0, 0.0, 1.0);
        const double load = 1.0 - static_cast<double>(gateway.commandQueued) / gateway.commandCapacity;
        return std::array<double, 3>{signal, time, load};
    }

    /**
     * Rank alternatives using TOPSIS (Ciardiello & Genovese, 2023):
     * 1) Vector normalization: r_ij = x_ij / sqrt(sum_k x_kj^2)
     * 2) Weighted normalized matrix: v_ij = w_j * r_ij
     * 3) PIS (v*_j = max_i v_ij) and NIS (v**_j = min_i v_ij) for positive criteria
     * 4) Separation S*_i, S**_i under Euclidean, Manhattan, or Tchebychev distance
     * 5) Closeness score U(i) = S**_i / (S**_i + S*_i) in [0, 1]
     */
    inline std::map<std::string, double> rank(const std::vector<CriteriaRow> &rows,
                                              const std::array<double, 3> &rawWeights,
                                              DistanceMetric metric = DistanceMetric::Euclidean)
    {
        std::map<std::string, double> scores;
        if (rows.empty())
            return scores;
        if (rows.size() == 1)
        {
            scores.emplace(rows.front().id, 1.0);
            return scores;
        }

        std::array<double, 3> weights = rawWeights;
        const double weightSum = weights[0] + weights[1] + weights[2];
        if (weightSum > 0.0)
        {
            for (double &w : weights) w /= weightSum;
        }
        else
        {
            weights = {1.0 / 3.0, 1.0 / 3.0, 1.0 / 3.0};
        }

        std::array<double, 3> norms{0.0, 0.0, 0.0};
        for (const auto &row : rows)
        {
            for (std::size_t j = 0; j < 3; ++j)
            {
                norms[j] += row.x[j] * row.x[j];
            }
        }
        for (std::size_t j = 0; j < 3; ++j)
        {
            norms[j] = std::sqrt(norms[j]);
        }

        std::vector<std::array<double, 3>> v(rows.size());
        std::array<double, 3> pis{};
        std::array<double, 3> nis{};
        for (std::size_t i = 0; i < rows.size(); ++i)
        {
            for (std::size_t j = 0; j < 3; ++j)
            {
                const double r = norms[j] > 0.0 ? (rows[i].x[j] / norms[j]) : 0.0;
                v[i][j] = weights[j] * r;
                if (i == 0)
                {
                    pis[j] = v[i][j];
                    nis[j] = v[i][j];
                }
                else
                {
                    pis[j] = std::max(pis[j], v[i][j]);
                    nis[j] = std::min(nis[j], v[i][j]);
                }
            }
        }

        for (std::size_t i = 0; i < rows.size(); ++i)
        {
            double sPos = 0.0;
            double sNeg = 0.0;
            for (std::size_t j = 0; j < 3; ++j)
            {
                const double dPos = std::abs(pis[j] - v[i][j]);
                const double dNeg = std::abs(v[i][j] - nis[j]);
                switch (metric)
                {
                case DistanceMetric::Euclidean:
                    sPos += dPos * dPos;
                    sNeg += dNeg * dNeg;
                    break;
                case DistanceMetric::Manhattan:
                    sPos += dPos;
                    sNeg += dNeg;
                    break;
                case DistanceMetric::Tchebychev:
                    sPos = std::max(sPos, dPos);
                    sNeg = std::max(sNeg, dNeg);
                    break;
                }
            }
            if (metric == DistanceMetric::Euclidean)
            {
                sPos = std::sqrt(sPos);
                sNeg = std::sqrt(sNeg);
            }
            const double denom = sNeg + sPos;
            const double closeness = denom > 0.0 ? (sNeg / denom) : 1.0;
            scores.emplace(rows[i].id, closeness);
        }
        return scores;
    }

    class Selector
    {
    public:
        explicit Selector(Config config)
            : config_(config),
              gate_(Hysteresis::Config{
                  config.rssiHysteresisDb,
                  config.hysteresis,
                  config.timeToTriggerMs,
                  config.freshnessMs,
                  config.minimumHoldMs,
                  config.skip,
                  config.adaptiveTtt}) {}

        std::optional<Saw::Decision> evaluate(const GatewayManager &gateways, std::uint8_t sysid,
                                              const std::string &current, GatewayManager::Clock::time_point now,
                                              std::uint64_t wallMs, GatewayManager::Clock::time_point switchedAt = {})
        {
            const auto *reference = gate_.selectReference(gateways, sysid, current, now, wallMs);
            if (!gate_.beginSample(sysid, reference, current, now, wallMs))
                return std::nullopt;

            std::vector<CriteriaRow> rows;
            for (const auto &[id, gateway] : gateways.gateways())
            {
                if (!gateways.isAlive(id, now)) continue;
                const auto *link = gateways.proxyMetricsFor(id, sysid);
                if (!gate_.isFresh(link, now, wallMs) || link->sequence != reference->sequence ||
                    link->report.sourceEpoch != reference->report.sourceEpoch ||
                    link->report.unixTimeMs != reference->report.unixTimeMs ||
                    link->activeGateway != current)
                    continue;
                const auto load = gateways.loadFor(id, now);
                if (!load || load->unixTimeMs > wallMs ||
                    wallMs - load->unixTimeMs > static_cast<std::uint64_t>(config_.freshnessMs))
                    continue;
                if (auto criteria = extractCriteria(link->report, *load))
                    rows.push_back(CriteriaRow{id, *criteria});
            }

            const auto scores = rank(rows, config_.weights, config_.metric);
            return gate_.evaluate(gateways, sysid, current, reference, scores, now, switchedAt);
        }

    private:
        Config config_;
        Hysteresis::Gate gate_;
    };
}
