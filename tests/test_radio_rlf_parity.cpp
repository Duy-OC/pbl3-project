#include "../src/proxy/radio_rlf.h"
#include "../src/proxy/residence_time.h"
#include <cassert>
#include <cmath>
#include <iostream>
#include <vector>

int main() {
    // Test 0: ResidenceTime parity outside 40 m radius & stationary inside radius
    GatewayZone zA{"A", 0.0, 0.0, 3.6, 40.0};
    auto rtOut = ResidenceTime::estimate(zA, WorldPosition{45.0, 0.0, 10.0}, WorldVelocity{5.0, 0.0, 0.0});
    assert(rtOut.has_value() && rtOut->seconds == 0.0 && rtOut->utility == 0.0);
    auto rtStat = ResidenceTime::estimate(zA, WorldPosition{10.0, 0.0, 10.0}, WorldVelocity{0.0, 0.0, 0.0});
    assert(rtStat.has_value() && rtStat->seconds == 10.0 && rtStat->utility == 1.0);

    // Test 1: deterministic drop -> hysteresis band -> recovery -> transient dip immunity
    RadioRlfConfig cfg;
    cfg.signalOnly = true;
    cfg.qOutDbm = -75.0;
    cfg.qInDbm = -73.0;
    cfg.n310 = 3;
    cfg.n311 = 1;

    RadioRlfMonitor mon(cfg);
    // Start above Q_out -> UP
    assert(mon.update(-70.0) == true);
    // 2 transient dips below Q_out should NOT drop link
    assert(mon.update(-76.0) == true);
    assert(mon.update(-78.0) == true);
    assert(mon.update(-74.5) == true); // resets outCount
    assert(mon.outCount() == 0);
    // 3 consecutive ticks below Q_out -> MUST drop link
    assert(mon.update(-75.1) == true);
    assert(mon.update(-76.0) == true);
    assert(mon.update(-80.0) == false); // RLF triggered on 3rd tick!
    // Hysteresis deadband [-75, -73) -> MUST stay DOWN
    assert(mon.update(-74.9) == false);
    assert(mon.update(-73.1) == false);
    // Recovery >= Q_in (-73.0) -> MUST recover UP!
    assert(mon.update(-73.0) == true);

    // Test 2: Emit 1000-tick deterministic sequence for cross-language JS parity check
    RadioRlfMonitor mon2(cfg);
    unsigned int s = 123456789u;
    for (int i = 0; i < 1000; ++i) {
        s = (1664525u * s + 1013904223u);
        double u = static_cast<double>(s & 0xFFFFu) / 65535.0;
        // Oscillate between -84 dBm and -66 dBm with periodic NLoS dips
        double rssi = -75.0 + 9.0 * std::sin(i * 0.07) + (u - 0.5) * 6.0;
        if (i % 97 >= 40 && i % 97 <= 47) rssi -= 15.0;
        bool up = mon2.update(rssi);
        std::cout << i << "," << rssi << "," << (up ? 1 : 0) << "\n";
    }
    return 0;
}
