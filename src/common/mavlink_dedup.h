#pragma once

#include <chrono>
#include <cstddef>
#include <cstdint>
#include <deque>

// Lightweight MAVLink v2/v1 frame deduplicator for Selective Packet Duplication (A3-SR).
// Keys each frame by the six-tuple (sysid, compid, seq, msgid, len, FNV-1a-64(frame)) within a sliding TTL window
// so 8-bit MAVLink sequence wraparound never causes false drops while dual-path copies are
// eliminated cleanly in O(1) amortized memory.
class MavlinkDeduplicator
{
public:
    using Clock = std::chrono::steady_clock;

    explicit MavlinkDeduplicator(std::size_t maxEntries = 256,
                                 std::chrono::milliseconds ttl = std::chrono::milliseconds(2000))
        : maxEntries_(maxEntries), ttl_(ttl) {}

    bool isDuplicate(const void *data, std::size_t len, Clock::time_point now)
    {
        if (!data || len < 8) return false;
        const auto *b = static_cast<const std::uint8_t *>(data);
        FrameKey key{};
        if (b[0] == 0xFD && len >= 12)
        {
            // MAVLink v2 header: [0]=0xFD, [1]=len, [2]=incompat, [3]=compat, [4]=seq, [5]=sysid, [6]=compid, [7..9]=msgid
            key.seq = b[4];
            key.sysid = b[5];
            key.compid = b[6];
            key.msgid = static_cast<std::uint32_t>(b[7]) |
                        (static_cast<std::uint32_t>(b[8]) << 8) |
                        (static_cast<std::uint32_t>(b[9]) << 16);
        }
        else if (b[0] == 0xFE && len >= 8)
        {
            // MAVLink v1 header: [0]=0xFE, [1]=len, [2]=seq, [3]=sysid, [4]=compid, [5]=msgid
            key.seq = b[2];
            key.sysid = b[3];
            key.compid = b[4];
            key.msgid = b[5];
        }
        else
        {
            key.seq = 0;
            key.sysid = 0;
            key.compid = 0;
            key.msgid = 0xFFFFFFFFu;
        }
        key.length = static_cast<std::uint32_t>(len);
        key.hash = fnv1a64(b, len);

        // Evict expired entries
        while (!window_.empty() && (now - window_.front().at) > ttl_)
        {
            window_.pop_front();
        }
        for (const auto &entry : window_)
        {
            if (entry.key == key)
            {
                return true;
            }
        }
        window_.push_back({key, now});
        while (window_.size() > maxEntries_)
        {
            window_.pop_front();
        }
        return false;
    }

private:
    struct FrameKey
    {
        std::uint8_t sysid = 0;
        std::uint8_t compid = 0;
        std::uint8_t seq = 0;
        std::uint32_t msgid = 0;
        std::uint32_t length = 0;
        std::uint64_t hash = 0;

        bool operator==(const FrameKey &o) const
        {
            return sysid == o.sysid && compid == o.compid && seq == o.seq &&
                   msgid == o.msgid && length == o.length && hash == o.hash;
        }
    };

    struct Entry
    {
        FrameKey key;
        Clock::time_point at;
    };

    static std::uint64_t fnv1a64(const std::uint8_t *data, std::size_t len)
    {
        std::uint64_t h = 14695981039346656037ull;
        for (std::size_t i = 0; i < len; ++i)
        {
            h ^= static_cast<std::uint64_t>(data[i]);
            h *= 1099511628211ull;
        }
        return h;
    }

    std::size_t maxEntries_;
    std::chrono::milliseconds ttl_;
    std::deque<Entry> window_;
};
