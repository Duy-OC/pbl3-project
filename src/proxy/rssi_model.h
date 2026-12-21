#pragma once

#include <algorithm>
#include <cmath>
#include <map>
#include <random>
#include <string>

class RssiModel
{
public:
    struct Config
    {
        bool enabled = false;
        double referenceDistanceM = 1.0;
        double referenceRssiDbm = -40.0;
        double pathLossExponent = 2.0;
        double shadowingStddevDb = 0.0;
        double shadowingCorrelationDistanceM = 5.0;
        double measurementNoiseStddevDb = 0.0;
        double roundingStepDb = 0.0;
        double l3FilterA = 1.0;
        unsigned int randomSeed = 1;
    };

    RssiModel() : rng_(config_.randomSeed) {}
    explicit RssiModel(const Config &config)
        : config_(config), rng_(config.randomSeed) {}

    void configure(const Config &config)
    {
        config_ = config;
        rng_.seed(config_.randomSeed);
        states_.clear();
    }

    bool enabled() const { return config_.enabled; }

    double estimateDbm(double distance3dM, double additionalLossDb = 0.0)
    {
        const double d0 = std::max(0.01, config_.referenceDistanceM);
        const double d = std::max(d0, distance3dM);
        double rssi = config_.referenceRssiDbm -
                      10.0 * config_.pathLossExponent * std::log10(d / d0) - additionalLossDb;
        if (config_.shadowingStddevDb > 0.0)
        {
            std::normal_distribution<double> noise(0.0, config_.shadowingStddevDb);
            rssi += noise(rng_);
        }
        return rssi;
    }

    /**
     * 10 Hz per-gateway channel sample matching 3GPP TS 38.331 L3 filtering
     * + Gudmundson spatially-correlated shadowing + measurement noise + quantization.
     */
    double sampleGatewayDbm(const std::string &gatewayId,
                            double distance3dM,
                            double stepDistM,
                            double additionalLossDb = 0.0)
    {
        const double d0 = std::max(0.01, config_.referenceDistanceM);
        const double d = std::max(d0, distance3dM);
        auto &st = states_[gatewayId];

        std::normal_distribution<double> stdNorm(0.0, 1.0);
        if (config_.shadowingStddevDb > 0.0)
        {
            const double rho = config_.shadowingCorrelationDistanceM > 0.0
                ? std::exp(-std::max(0.0, stepDistM) / config_.shadowingCorrelationDistanceM)
                : 0.0;
            const double innov = std::sqrt(std::max(0.0, 1.0 - rho * rho));
            st.shadowDb = rho * st.shadowDb + innov * config_.shadowingStddevDb * stdNorm(rng_);
        }
        else
        {
            st.shadowDb = 0.0;
        }

        const double measNoise = config_.measurementNoiseStddevDb > 0.0
            ? config_.measurementNoiseStddevDb * stdNorm(rng_)
            : 0.0;

        double raw = config_.referenceRssiDbm -
                     10.0 * config_.pathLossExponent * std::log10(d / d0) -
                     additionalLossDb + st.shadowDb + measNoise;

        if (config_.roundingStepDb > 0.0)
        {
            raw = std::round(raw / config_.roundingStepDb) * config_.roundingStepDb;
        }

        const double alpha = std::clamp(config_.l3FilterA, 0.0, 1.0);
        if (!st.hasL3)
        {
            st.l3RssiDbm = raw;
            st.hasL3 = true;
        }
        else
        {
            st.l3RssiDbm = (1.0 - alpha) * st.l3RssiDbm + alpha * raw;
        }
        return st.l3RssiDbm;
    }

private:
    struct GatewayState
    {
        double shadowDb = 0.0;
        double l3RssiDbm = -90.0;
        bool hasL3 = false;
    };

    Config config_{};
    std::mt19937 rng_;
    std::map<std::string, GatewayState> states_;
};
