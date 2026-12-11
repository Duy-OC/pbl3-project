#include "../src/proxy/link_monitor.h"
#include "../src/proxy/residence_time.h"
#include "../src/proxy/rssi_model.h"

#include <chrono>
#include <cmath>
#include <iostream>
#include <stdexcept>

using namespace std::chrono_literals;

static void check(bool condition, const char *message)
{
    if (!condition) throw std::runtime_error(message);
}

static bool near(double actual, double expected)
{
    return std::abs(actual - expected) < 1e-9;
}

static void checkGeometry()
{
    const CoordinateTransform transform({10, 20, 30}, std::acos(-1.0) / 2, 4);
    const auto position = transform.apply(1, 2, 3).value();
    const auto velocity = transform.applyVelocity(1, 2, 3).value();
    check(near(position.x, 12) && near(position.y, 21) && near(position.z, 31), "Position ENU");
    check(near(velocity.x, 2) && near(velocity.y, 1) && near(velocity.z, -3), "Velocity ENU");
    const GatewayZone zone{"A", 0, 0, 0, 40};
    const auto boundary = CoverageModel::evaluateOne(zone, WorldPosition{40, 0, 30});
    check(boundary.inRange && near(boundary.horizontalDistanceM, 40) &&
          near(boundary.distance3dM, 50), "Inclusive horizontal coverage and 3D distance");

    const auto rssi = RssiModel::Config{};
    RssiModel model(rssi);
    check(near(model.estimateDbm(0), -40), "Minimum reference distance");
    check(near(model.estimateDbm(10), -60) && near(model.estimateDbm(10, 15), -75), "LoS/NLoS");

    const auto outward = ResidenceTime::estimate(zone, {10, 0, 100}, {5, 0, 2}).value();
    check(near(outward.seconds, 6) && near(outward.utility, 0.6), "RT and u_T");
    check(near(ResidenceTime::estimate(zone, {0, 0, 0}, {3, 4, 0})->seconds, 8), "Diagonal RT");
    check(near(ResidenceTime::estimate(zone, {40, 0, 0}, {1, 0, 0})->seconds, 0), "Boundary outward");
    const auto inward = ResidenceTime::estimate(zone, {40, 0, 0}, {-2, 0, 0}).value();
    check(near(inward.seconds, 40) && near(inward.utility, 1), "Boundary inward and clipping");
    check(!ResidenceTime::estimate(zone, {0, 0, 0}, {0, 0, 3}), "Hover RT is missing");
    check(!ResidenceTime::estimate(zone, {41, 0, 0}, {-1, 0, 0}), "Outside RT is missing");
}

static void checkProbes()
{
    LinkMonitor monitor({true, 100, 500, 2000});
    const auto start = LinkMonitor::Clock::time_point{} + 10s;
    const auto send = [&](const char *id, auto delta) {
        return monitor.tickGateway(id, 1, true, start + delta).at(0);
    };
    const auto reply = [&](EnvelopeCodec::Envelope ping, auto delta) {
        ping.type = EnvelopeCodec::MessageType::ProbePong;
        return monitor.onPong(ping, start + delta);
    };

    const auto first = send("A", 0ms);
    check(!monitor.qualityFor("A").probeLossRatio, "Pending is not loss");
    check(reply(first, 20ms), "Valid pong");
    check(!reply(first, 21ms), "Duplicate pong");
    const auto late = send("A", 100ms);
    auto wrong = late;
    wrong.sequence++;
    check(!reply(wrong, 110ms), "Incorrect sequence");
    const auto other = send("B", 120ms);
    check(reply(other, 133ms), "Independent gateway B");
    const auto third = send("A", 250ms);
    check(reply(third, 280ms), "Second valid sample");
    check(!reply(late, 600ms), "Pong at timeout is late");
    monitor.tickGateway("A", 1, false, start + 600ms);
    const auto a = monitor.qualityFor("A");
    check(a.resolvedProbes == 3 && a.validReplies == 2 && near(a.meanRttMs.value(), 25) &&
          near(a.probeLossRatio.value(), 1.0 / 3.0), "RTT mean and loss ratio");
    check(near(monitor.qualityFor("B").meanRttMs.value(), 13), "Gateway B series");

    send("C", 600ms);
    monitor.tickGateway("C", 1, false, start + 1100ms);
    const auto c = monitor.qualityFor("C");
    check(!c.meanRttMs && near(c.probeLossRatio.value(), 1), "All probes lost");
    const auto unsent = send("C", 1110ms);
    monitor.discardUnsent(unsent);
    monitor.tickGateway("C", 1, false, start + 1700ms);
    check(monitor.qualityFor("C").resolvedProbes == 1, "Failed send is not counted");
    monitor.tickGateway("A", 1, false, start + 2601ms);
    check(!monitor.qualityFor("A").meanRttMs && !monitor.qualityFor("A").probeLossRatio, "Window expired");
}

int main()
{
    try
    {
        checkGeometry();
        checkProbes();
        std::cout << "PASS: v1.1 geometry, synthetic RSSI, RT, RTT and probe loss\n";
    }
    catch (const std::exception &error)
    {
        std::cerr << "FAIL: " << error.what() << '\n';
        return 1;
    }
}
