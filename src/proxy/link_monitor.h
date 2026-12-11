#pragma once

#include "../common/envelope.h"

#include <chrono>
#include <cstdint>
#include <deque>
#include <map>
#include <optional>
#include <string>
#include <vector>

class LinkMonitor
{
public:
    using Clock = std::chrono::steady_clock;

    struct Config
    {
        bool enabled = false;
        int intervalMs = 100;
        int timeoutMs = 500;
        int statisticsWindowMs = 2000;
    };

    struct LinkQuality
    {
        std::optional<double> lastRttMs;
        std::optional<double> meanRttMs;
        std::optional<double> probeLossRatio;
        std::uint32_t consecutiveTimeouts = 0;
        std::size_t resolvedProbes = 0;
        std::size_t validReplies = 0;
    };

    LinkMonitor() = default;
    explicit LinkMonitor(const Config &config) : config_(config) {}

    void configure(const Config &config) { config_ = config; }
    bool enabled() const { return config_.enabled; }

    std::vector<EnvelopeCodec::Envelope> tickGateway(const std::string &gatewayId,
                                                     std::uint8_t sysid,
                                                     bool allowProbe,
                                                     Clock::time_point now)
    {
        std::vector<EnvelopeCodec::Envelope> outgoing;
        auto &state = gateways_[gatewayId];

        // Check timeouts on pending probes.
        for (auto it = state.pending.begin(); it != state.pending.end();)
        {
            if (now - it->second >= std::chrono::milliseconds(config_.timeoutMs))
            {
                state.history.push_back({now, std::nullopt});
                ++state.consecutiveTimeouts;
                it = state.pending.erase(it);
            }
            else
            {
                ++it;
            }
        }

        pruneWindow(state, now);

        if (!config_.enabled || !allowProbe)
        {
            return outgoing;
        }

        const auto sinceLastMs = std::chrono::duration_cast<std::chrono::milliseconds>(now - state.lastSent).count();
        if (state.lastSent == Clock::time_point{} || sinceLastMs >= config_.intervalMs)
        {
            state.lastSent = now;
            const std::uint32_t seq = ++state.nextSeq;
            state.pending[seq] = now;

            EnvelopeCodec::Envelope ping;
            ping.type = EnvelopeCodec::MessageType::ProbePing;
            ping.sysid = sysid;
            ping.gatewayId = gatewayId;
            ping.sequence = seq;
            ping.payload = EnvelopeCodec::encodeProbe({timestampUs(now), seq});
            outgoing.push_back(std::move(ping));
        }

        return outgoing;
    }

    void discardUnsent(const EnvelopeCodec::Envelope &ping)
    {
        const auto it = gateways_.find(ping.gatewayId);
        if (it != gateways_.end()) it->second.pending.erase(ping.sequence);
    }

    bool onPong(const EnvelopeCodec::Envelope &pong, Clock::time_point now)
    {
        if (pong.type != EnvelopeCodec::MessageType::ProbePong)
        {
            return false;
        }
        EnvelopeCodec::ProbePayload payload;
        if (!EnvelopeCodec::decodeProbe(pong.payload, payload))
        {
            return false;
        }
        auto it = gateways_.find(pong.gatewayId);
        if (it == gateways_.end())
        {
            return false;
        }
        auto &state = it->second;
        const auto pendingIt = state.pending.find(payload.probeSeq);
        if (pendingIt == state.pending.end() || pong.sequence != payload.probeSeq ||
            payload.timestampUs != timestampUs(pendingIt->second) || now < pendingIt->second ||
            now - pendingIt->second >= std::chrono::milliseconds(config_.timeoutMs))
            return false;

        const double rttMs = std::chrono::duration<double, std::milli>(now - pendingIt->second).count();
        state.pending.erase(pendingIt);
        state.lastRttMs = rttMs;
        state.consecutiveTimeouts = 0;
        state.history.push_back({now, rttMs});
        pruneWindow(state, now);
        return true;
    }

    LinkQuality qualityFor(const std::string &gatewayId) const
    {
        const auto it = gateways_.find(gatewayId);
        if (it == gateways_.end()) return {};
        const auto &state = it->second;
        LinkQuality quality;
        quality.lastRttMs = state.lastRttMs;
        quality.consecutiveTimeouts = state.consecutiveTimeouts;
        quality.resolvedProbes = state.history.size();
        double totalRttMs = 0;
        for (const auto &sample : state.history)
        {
            if (!sample.rttMs) continue;
            totalRttMs += *sample.rttMs;
            ++quality.validReplies;
        }
        if (quality.validReplies > 0)
            quality.meanRttMs = totalRttMs / quality.validReplies;
        if (quality.resolvedProbes > 0)
            quality.probeLossRatio =
                static_cast<double>(quality.resolvedProbes - quality.validReplies) / quality.resolvedProbes;
        return quality;
    }

private:
    struct Sample
    {
        Clock::time_point time;
        std::optional<double> rttMs;
    };

    struct GatewayState
    {
        std::uint32_t nextSeq = 0;
        Clock::time_point lastSent{};
        std::map<std::uint32_t, Clock::time_point> pending;
        std::deque<Sample> history;
        std::optional<double> lastRttMs;
        std::uint32_t consecutiveTimeouts = 0;
    };

    void pruneWindow(GatewayState &state, Clock::time_point now) const
    {
        while (!state.history.empty())
        {
            const auto ageMs = std::chrono::duration_cast<std::chrono::milliseconds>(
                                   now - state.history.front().time)
                                   .count();
            if (ageMs > config_.statisticsWindowMs)
            {
                state.history.pop_front();
            }
            else
            {
                break;
            }
        }
    }

    static std::uint64_t timestampUs(Clock::time_point time)
    {
        return static_cast<std::uint64_t>(
            std::chrono::duration_cast<std::chrono::microseconds>(time.time_since_epoch()).count());
    }

    Config config_{};
    std::map<std::string, GatewayState> gateways_;
};
