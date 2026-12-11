#pragma once

#include "envelope.h"

#include <chrono>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <locale>
#include <optional>
#include <stdexcept>

class GatewayLoadCsv
{
public:
    struct LogSample
    {
        std::optional<std::uint32_t> sessionId;
        std::optional<std::uint32_t> sequence;
        std::int64_t elapsedMs = 0;
        std::optional<std::int64_t> receivedUnixMs;
        std::optional<bool> udpSent;
    };

    static std::int64_t unixTimeMs()
    {
        return std::chrono::duration_cast<std::chrono::milliseconds>(
            std::chrono::system_clock::now().time_since_epoch()).count();
    }

    void open(const std::filesystem::path &path)
    {
        std::filesystem::create_directories(path.parent_path());
        file_.imbue(std::locale::classic());
        file_.open(path, std::ios::out | std::ios::trunc);
        file_.exceptions(std::ios::failbit | std::ios::badbit);
        file_ << "unix_time_ms,gateway_id,command_queued,command_capacity,queue_occupancy,"
                 "sent_command_samples,mean_queue_delay_ms,mean_dispatch_processing_ms,"
                 "session_id,report_seq,elapsed_ms,received_unix_ms,udp_sent\n" << std::flush;
    }

    void write(const std::string &gatewayId, const EnvelopeCodec::GatewayLoadPayload &sample, const LogSample &log)
    {
        if (!file_.is_open()) return;
        file_ << sample.unixTimeMs << ',' << std::quoted(gatewayId, '"', '"') << ',' << sample.commandQueued << ','
              << sample.commandCapacity << ',' << std::fixed << std::setprecision(6)
              << static_cast<double>(sample.commandQueued) / sample.commandCapacity << ','
              << sample.sentCommandSamples << ',';
        if (sample.sentCommandSamples != 0)
            file_ << sample.meanQueueDelayMs << ',' << sample.meanDispatchProcessingMs;
        else
            file_ << ',';
        field(log.sessionId);
        field(log.sequence);
        file_ << ',' << log.elapsedMs;
        field(log.receivedUnixMs);
        field(log.udpSent);
        file_ << '\n' << std::flush;
    }

private:
    template <typename T>
    void field(const std::optional<T> &value)
    {
        file_ << ',';
        if (value) file_ << *value;
    }

    std::ofstream file_;
};
