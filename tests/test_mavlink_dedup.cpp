#include "../src/common/mavlink_dedup.h"

#include <cassert>
#include <chrono>
#include <cstdint>
#include <iostream>
#include <vector>

static std::vector<std::uint8_t> makeMav2(std::uint8_t seq, std::uint32_t msgid, std::uint8_t payloadVal)
{
    std::vector<std::uint8_t> f(16, 0);
    f[0] = 0xFD;
    f[1] = 4;
    f[4] = seq;
    f[5] = 1;
    f[6] = 1;
    f[7] = static_cast<std::uint8_t>(msgid & 0xFF);
    f[8] = static_cast<std::uint8_t>((msgid >> 8) & 0xFF);
    f[9] = static_cast<std::uint8_t>((msgid >> 16) & 0xFF);
    f[10] = payloadVal;
    f[14] = 0xAA;
    f[15] = 0x55;
    return f;
}

int main()
{
    using Clock = MavlinkDeduplicator::Clock;
    const auto t0 = Clock::now();

    // DUP-01: 100 exact duplicate copies suppressed within TTL
    {
        MavlinkDeduplicator dedup(256, std::chrono::milliseconds(2000));
        int uniqueCnt = 0, dupCnt = 0;
        for (int i = 0; i < 100; ++i)
        {
            const auto pkt = makeMav2(static_cast<std::uint8_t>(i), 32, static_cast<std::uint8_t>(i));
            const auto t = t0 + std::chrono::milliseconds(i * 15);
            if (!dedup.isDuplicate(pkt.data(), pkt.size(), t)) ++uniqueCnt;
            if (dedup.isDuplicate(pkt.data(), pkt.size(), t + std::chrono::milliseconds(2))) ++dupCnt;
        }
        assert(uniqueCnt == 100);
        assert(dupCnt == 100);
    }

    // DUP-03 / DUP-04: Identical frame bytes after 256-frame wrap (>2.0 s TTL) NOT falsely dropped!
    {
        MavlinkDeduplicator dedup(256, std::chrono::milliseconds(2000));
        const auto pkt = makeMav2(42, 0, 7);
        assert(!dedup.isDuplicate(pkt.data(), pkt.size(), t0));
        assert(dedup.isDuplicate(pkt.data(), pkt.size(), t0 + std::chrono::milliseconds(500)));
        // After 2001 ms TTL expiry (e.g., 4.1 s wrap at 62.5 Hz), same bytes are accepted as fresh
        assert(!dedup.isDuplicate(pkt.data(), pkt.size(), t0 + std::chrono::milliseconds(2100)));
    }

    // Capacity eviction test: >maxEntries pushes out oldest
    {
        MavlinkDeduplicator dedup(4, std::chrono::milliseconds(5000));
        const auto p0 = makeMav2(0, 32, 0);
        assert(!dedup.isDuplicate(p0.data(), p0.size(), t0));
        for (int i = 1; i <= 4; ++i)
        {
            const auto pi = makeMav2(static_cast<std::uint8_t>(i), 32, static_cast<std::uint8_t>(i));
            assert(!dedup.isDuplicate(pi.data(), pi.size(), t0 + std::chrono::milliseconds(i)));
        }
        // p0 was evicted because capacity is 4
        assert(!dedup.isDuplicate(p0.data(), p0.size(), t0 + std::chrono::milliseconds(10)));
    }

    // Six-tuple FNV-1a-64 test: same (sysid, compid, seq, msgid, len) with different payload MUST NOT be dropped
    {
        MavlinkDeduplicator dedup(256, std::chrono::milliseconds(2000));
        const auto pA = makeMav2(7, 32, 0x11);
        const auto pB = makeMav2(7, 32, 0x22);
        assert(!dedup.isDuplicate(pA.data(), pA.size(), t0));
        assert(!dedup.isDuplicate(pB.data(), pB.size(), t0 + std::chrono::milliseconds(5)));
        assert(dedup.isDuplicate(pA.data(), pA.size(), t0 + std::chrono::milliseconds(10)));
    }

    std::cout << "[PASS] C++ MavlinkDeduplicator audit tests (DUP-01, DUP-03, DUP-04, capacity, 6-tuple hash)\n";
    return 0;
}
