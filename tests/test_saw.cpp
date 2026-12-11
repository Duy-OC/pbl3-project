#include "../src/central/saw_handover.h"

#include <cassert>
#include <cmath>
#include <iostream>

int main()
{
    EnvelopeCodec::ProxyMetricsPayload proxy;
    proxy.position = EnvelopeCodec::PositionStatus::Valid;
    proxy.inRange = true;
    proxy.rssiDbm = -65;
    proxy.residenceSeconds = 5;
    proxy.sourceEpoch = 10;
    proxy.unixTimeMs = 1000;
    EnvelopeCodec::GatewayLoadPayload load;
    load.commandQueued = 128;
    load.commandCapacity = 512;
    assert(std::abs(*Saw::score(proxy, load) - (0.5 + 0.5 + 0.75) / 3) < 1e-12);
    const auto original = *Saw::score(proxy, load);
    proxy.meanRttMs = 10;
    proxy.validReplies = 1;
    proxy.resolvedProbes = 3;
    assert(*Saw::score(proxy, load) == original);
    EnvelopeCodec::ProxyMetricsPayload decoded;
    const auto wire = EnvelopeCodec::encodeProxyMetrics(proxy);
    assert(EnvelopeCodec::decodeProxyMetrics(wire, decoded));
    assert(decoded.meanRttMs == 10 && decoded.resolvedProbes == 3 && decoded.validReplies == 1);
    proxy.residenceSeconds.reset();
    assert(!Saw::score(proxy, load));
    proxy.position = EnvelopeCodec::PositionStatus::Stale;
    assert(!EnvelopeCodec::decodeProxyMetrics(EnvelopeCodec::encodeProxyMetrics(proxy), decoded));

    using Clock = GatewayManager::Clock;
    const auto start = Clock::time_point{} + std::chrono::seconds(1);
    GatewayManager gateways({"A", "B"});
    sockaddr_in a{}, b{};
    a.sin_port = 1;
    b.sin_port = 2;
    bool restarted = false;
    assert(gateways.handleRegisterOrHeartbeat("A", a, 1, start, restarted));
    assert(gateways.handleRegisterOrHeartbeat("B", b, 1, start, restarted));
    Saw::Selector selector({0.1, 1000, 1500});

    const auto sample = [&](std::uint32_t seq, std::uint64_t stamp, float rssiB, bool complete = true)
    {
        const auto now = start + std::chrono::milliseconds(stamp - 1000);
        for (const auto &id : {"A", "B"})
        {
            const bool isA = std::string(id) == "A";
            const auto &sender = isA ? a : b;
            bool restarted = false;
            assert(gateways.handleRegisterOrHeartbeat(id, sender, 1, now, restarted));
            EnvelopeCodec::Envelope env;
            env.gatewayId = id;
            env.sessionId = 1;
            env.sequence = seq;
            load.unixTimeMs = stamp;
            env.payload = EnvelopeCodec::encodeGatewayLoad(load);
            assert(gateways.updateLoad(env, sender, now));
            env.sysid = 1;
            env.targetGatewayId = "A";
            EnvelopeCodec::ProxyMetricsPayload report;
            report.sourceEpoch = 10;
            report.unixTimeMs = stamp;
            report.position = EnvelopeCodec::PositionStatus::Valid;
            report.inRange = true;
            report.rssiDbm = isA ? -80 : rssiB;
            if (complete || isA) report.residenceSeconds = 5;
            assert(gateways.updateProxyMetrics(env, sender, report, now));
        }
        return selector.evaluate(gateways, 1, "A", now, stamp);
    };
    assert(!sample(1, 1000, -75));            // Positive gain below hysteresis.
    assert(!sample(2, 1500, -40));            // Starts TTT.
    assert(!sample(3, 2000, -40, false));     // Missing sample cancels TTT.
    assert(!sample(4, 2500, -40));
    assert(!sample(5, 3000, -40));
    const auto selected = sample(6, 3500, -40);
    assert(selected && selected->target == "B" && selected->proxyEpoch == 10);
    assert(!selector.evaluate(gateways, 1, "A", start + std::chrono::milliseconds(2500), 3500));
    std::cout << "PASS: v1.1 SAW normalization, missing data, metrics wire, hysteresis and TTT\n";
}
