#pragma once

#include "../common/envelope.h"
#include "../common/network.h"

#include <chrono>
#include <cmath>
#include <map>
#include <optional>
#include <set>
#include <string>
#include <vector>

class GatewayManager
{
public:
    using Clock = std::chrono::steady_clock;

    struct GatewayLoad
    {
        EnvelopeCodec::GatewayLoadPayload report;
        std::uint32_t sequence;
        Clock::time_point receivedAt;
    };

    struct GatewayInfo
    {
        std::string id;
        sockaddr_in endpoint{};
        std::uint32_t sessionId = 0;
        Clock::time_point lastSeen{};
        bool registered = false;
        std::optional<GatewayLoad> load;
    };

    struct LinkMetrics
    {
        std::string gatewayId;
        EnvelopeCodec::LinkReportPayload report{};
        Clock::time_point updatedAt{};
    };

    struct ProxyMetrics
    {
        EnvelopeCodec::ProxyMetricsPayload report;
        std::uint32_t sequence;
        Clock::time_point receivedAt;
        std::string activeGateway;
    };

    explicit GatewayManager(std::set<std::string> allowedIds = {"A", "B"}, int timeoutMs = 3000)
        : allowedIds_(std::move(allowedIds)), timeoutMs_(timeoutMs) {}

    bool isAllowed(const std::string &id) const
    {
        return allowedIds_.empty() || allowedIds_.count(id) > 0;
    }

    bool handleRegisterOrHeartbeat(const std::string &gatewayId,
                                   const sockaddr_in &sender,
                                   std::uint32_t sessionId,
                                   Clock::time_point now,
                                   bool &restartedOut)
    {
        restartedOut = false;
        if (!isAllowed(gatewayId))
        {
            return false;
        }
        auto &info = gateways_[gatewayId];
        if (info.registered && info.sessionId != 0 && info.sessionId != sessionId)
        {
            restartedOut = true;
        }
        if (info.sessionId != sessionId || !Network::sameAddress(info.endpoint, sender))
        {
            info.load.reset();
            proxyMetrics_[gatewayId].clear();
        }
        info.id = gatewayId;
        info.endpoint = sender;
        info.sessionId = sessionId;
        info.lastSeen = now;
        info.registered = true;
        return true;
    }

    bool isRegisteredSender(const EnvelopeCodec::Envelope &env, const sockaddr_in &sender,
                            Clock::time_point now) const
    {
        if (!isAlive(env.gatewayId, now)) return false;
        const auto &info = gateways_.at(env.gatewayId);
        return info.sessionId == env.sessionId && Network::sameAddress(info.endpoint, sender);
    }

    bool updateProxyMetrics(const EnvelopeCodec::Envelope &env, const sockaddr_in &sender,
                            const EnvelopeCodec::ProxyMetricsPayload &report, Clock::time_point now)
    {
        if (!env.sysid || !env.sequence || !isRegisteredSender(env, sender, now) ||
            !isAllowed(env.targetGatewayId) || !EnvelopeCodec::validGatewayId(env.targetGatewayId)) return false;
        auto &bySysid = proxyMetrics_[env.gatewayId];
        const auto previous = bySysid.find(env.sysid);
        if (previous != bySysid.end() &&
            (report.sourceEpoch < previous->second.report.sourceEpoch ||
             (report.sourceEpoch == previous->second.report.sourceEpoch &&
              env.sequence <= previous->second.sequence))) return false;
        bySysid.insert_or_assign(env.sysid, ProxyMetrics{report, env.sequence, now, env.targetGatewayId});
        return true;
    }

    const ProxyMetrics *proxyMetricsFor(const std::string &id, std::uint8_t sysid) const
    {
        const auto gateway = proxyMetrics_.find(id);
        if (gateway == proxyMetrics_.end()) return nullptr;
        const auto entry = gateway->second.find(sysid);
        return entry == gateway->second.end() ? nullptr : &entry->second;
    }

    std::optional<EnvelopeCodec::GatewayLoadPayload> updateLoad(
        const EnvelopeCodec::Envelope &env, const sockaddr_in &sender, Clock::time_point now)
    {
        if (env.sysid != 0 || !isAlive(env.gatewayId, now)) return std::nullopt;
        auto &info = gateways_.at(env.gatewayId);
        if (env.sessionId != info.sessionId || !Network::sameAddress(info.endpoint, sender)) return std::nullopt;
        if (info.load)
        {
            const std::uint32_t advance = env.sequence - info.load->sequence;
            if (advance == 0 || advance >= 0x80000000u) return std::nullopt;
        }
        EnvelopeCodec::GatewayLoadPayload report;
        if (!EnvelopeCodec::decodeGatewayLoad(env.payload, report)) return std::nullopt;
        info.load = GatewayLoad{report, env.sequence, now};
        return report;
    }

    void setSyntheticLoad(std::map<std::string, double> ratios)
    {
        syntheticLoad_ = std::move(ratios);
    }

    std::optional<EnvelopeCodec::GatewayLoadPayload> loadFor(const std::string &gatewayId, Clock::time_point now) const
    {
        if (isAlive(gatewayId, now))
        {
            const auto &load = gateways_.at(gatewayId).load;
            if (load && now - load->receivedAt <= std::chrono::milliseconds(timeoutMs_))
            {
                auto report = load->report;
                const auto it = syntheticLoad_.find(gatewayId);
                if (it != syntheticLoad_.end() && report.commandCapacity > 0)
                {
                    const auto syntheticQueued = static_cast<std::uint32_t>(
                        std::lround(it->second * static_cast<double>(report.commandCapacity)));
                    if (syntheticQueued > report.commandQueued)
                    {
                        report.commandQueued = std::min(syntheticQueued, report.commandCapacity);
                    }
                }
                return report;
            }
        }
        return std::nullopt;
    }

    void updateLinkReport(std::uint8_t sysid,
                          const std::string &gatewayId,
                          const EnvelopeCodec::LinkReportPayload &report,
                          Clock::time_point now)
    {
        if (!isAllowed(gatewayId))
        {
            return;
        }
        auto &entry = linkReports_[sysid][gatewayId];
        entry.gatewayId = gatewayId;
        entry.report = report;
        entry.updatedAt = now;
    }

    bool isAlive(const std::string &gatewayId, Clock::time_point now) const
    {
        const auto it = gateways_.find(gatewayId);
        if (it == gateways_.end() || !it->second.registered)
        {
            return false;
        }
        const auto age = std::chrono::duration_cast<std::chrono::milliseconds>(now - it->second.lastSeen);
        return age.count() <= timeoutMs_;
    }

    std::optional<sockaddr_in> endpointOf(const std::string &gatewayId, Clock::time_point now) const
    {
        if (!isAlive(gatewayId, now))
        {
            return std::nullopt;
        }
        return gateways_.at(gatewayId).endpoint;
    }

    std::vector<LinkMetrics> freshCandidates(std::uint8_t sysid,
                                             Clock::time_point now,
                                             int metricsStaleTimeoutMs) const
    {
        std::vector<LinkMetrics> result;
        const auto uavIt = linkReports_.find(sysid);
        if (uavIt == linkReports_.end())
        {
            return result;
        }
        for (const auto &[gwId, metrics] : uavIt->second)
        {
            if (!isAlive(gwId, now))
            {
                continue;
            }
            const auto age = std::chrono::duration_cast<std::chrono::milliseconds>(now - metrics.updatedAt);
            if (age.count() <= metricsStaleTimeoutMs)
            {
                result.push_back(metrics);
            }
        }
        return result;
    }

    std::optional<LinkMetrics> metricsFor(std::uint8_t sysid,
                                          const std::string &gatewayId,
                                          Clock::time_point now,
                                          int metricsStaleTimeoutMs) const
    {
        const auto uavIt = linkReports_.find(sysid);
        if (uavIt == linkReports_.end())
        {
            return std::nullopt;
        }
        const auto gwIt = uavIt->second.find(gatewayId);
        if (gwIt == uavIt->second.end())
        {
            return std::nullopt;
        }
        const auto age = std::chrono::duration_cast<std::chrono::milliseconds>(now - gwIt->second.updatedAt);
        if (age.count() > metricsStaleTimeoutMs)
        {
            return std::nullopt;
        }
        return gwIt->second;
    }

    const std::map<std::string, GatewayInfo> &gateways() const { return gateways_; }

private:
    std::set<std::string> allowedIds_;
    int timeoutMs_ = 3000;
    std::map<std::string, GatewayInfo> gateways_;
    std::map<std::uint8_t, std::map<std::string, LinkMetrics>> linkReports_;
    std::map<std::string, std::map<std::uint8_t, ProxyMetrics>> proxyMetrics_;
    std::map<std::string, double> syntheticLoad_;
};
