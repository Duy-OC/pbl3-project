#pragma once

#include "../common/envelope.h"

#include <filesystem>
#include <fstream>
#include <iomanip>
#include <limits>
#include <locale>

class ProxyMetricsCsv
{
public:
    void open(const std::filesystem::path &path)
    {
        std::filesystem::create_directories(path.parent_path());
        file_.exceptions(std::ios::failbit | std::ios::badbit);
        file_.open(path);
        file_.imbue(std::locale::classic());
        file_ << std::setprecision(std::numeric_limits<float>::max_digits10)
              << "source_epoch,sample_seq,source_unix_ms,received_unix_ms,sysid,gateway_id,"
                 "gateway_session_id,active_gateway,position_status_code,in_range,rssi_dbm,rt_est_s,"
                 "probe_n_sent,probe_n_ok,rtt_mean_ms,probe_loss_ratio\n" << std::flush;
    }

    void write(const EnvelopeCodec::Envelope &env, const EnvelopeCodec::ProxyMetricsPayload &sample,
               std::int64_t receivedUnixMs)
    {
        file_ << sample.sourceEpoch << ',' << env.sequence << ',' << sample.unixTimeMs << ',' << receivedUnixMs
              << ',' << static_cast<unsigned>(env.sysid) << ',' << std::quoted(env.gatewayId, '"', '"')
              << ',' << env.sessionId << ',' << std::quoted(env.targetGatewayId, '"', '"')
              << ',' << static_cast<unsigned>(sample.position);
        optional(sample.inRange);
        optional(sample.rssiDbm);
        optional(sample.residenceSeconds);
        file_ << ',' << sample.resolvedProbes << ',' << sample.validReplies;
        optional(sample.meanRttMs);
        file_ << ',';
        if (sample.resolvedProbes)
            file_ << static_cast<double>(sample.resolvedProbes - sample.validReplies) / sample.resolvedProbes;
        file_ << '\n' << std::flush;
    }

private:
    template <class T>
    void optional(const std::optional<T> &value)
    {
        file_ << ',';
        if (value.has_value()) file_ << *value;
    }

    std::ofstream file_;
};
