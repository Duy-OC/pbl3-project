#pragma once

#include "link_monitor.h"
#include "residence_time.h"

#include <cstdint>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <locale>
#include <optional>
#include <stdexcept>
#include <string>

class MetricsCsv
{
public:
    struct Sample
    {
        std::int64_t elapsedMs;
        std::int64_t unixMs;
        int sysid;
        const char *positionStatus;
        std::optional<std::uint32_t> px4BootMs;
        std::optional<std::int64_t> positionAgeMs;
        std::optional<WorldPosition> position;
        std::optional<WorldVelocity> velocity;
    };

    struct GatewaySample
    {
        const std::string &gatewayId;
        bool selected;
        bool syntheticNlos;
        double additionalLossDb;
        std::optional<CoverageModel::GatewayStatus> coverage;
        std::optional<double> rssiDbm;
        std::optional<ResidenceTime::Estimate> residence;
        LinkMonitor::LinkQuality probe;
        bool dupActive = false;
        std::uint64_t txDupTotal = 0;
        std::uint64_t txOrigTotal = 0;
        std::uint64_t txFwdTotal = 0;
        std::uint64_t txDropTotal = 0;
    };

    void open(const std::filesystem::path &path)
    {
        std::filesystem::create_directories(path.parent_path());
        if (std::filesystem::exists(path)) throw std::runtime_error("Metrics CSV already exists: " + path.string());
        stream_.open(path);
        if (!stream_) throw std::runtime_error("Cannot open metrics CSV: " + path.string());
        stream_.exceptions(std::ios::badbit | std::ios::failbit);
        stream_.imbue(std::locale::classic());
        stream_ << std::setprecision(10)
                << "elapsed_ms,unix_ms,sysid,gateway_id,selected,position_status,px4_boot_ms,position_age_ms,"
                   "world_x_m,world_y_m,world_z_m,world_vx_m_s,world_vy_m_s,world_vz_m_s,"
                   "horizontal_distance_m,distance_3d_m,in_range,synthetic_channel,additional_loss_db,rssi_dbm,"
                   "rt_est_s,u_t,probe_n_sent,probe_n_ok,rtt_mean_ms,probe_loss_ratio,dup_active,tx_dup_total,tx_orig_total,tx_fwd_total,tx_drop_total\n";
    }

    bool enabled() const { return stream_.is_open(); }

    void write(const Sample &sample, const GatewaySample &gateway)
    {
        stream_ << sample.elapsedMs;
        fields(sample.unixMs, sample.sysid, gateway.gatewayId, gateway.selected,
               sample.positionStatus, sample.px4BootMs, sample.positionAgeMs);
        fields(member(sample.position, &WorldPosition::x), member(sample.position, &WorldPosition::y),
               member(sample.position, &WorldPosition::z), member(sample.velocity, &WorldVelocity::x),
               member(sample.velocity, &WorldVelocity::y), member(sample.velocity, &WorldVelocity::z));
        fields(member(gateway.coverage, &CoverageModel::GatewayStatus::horizontalDistanceM),
               member(gateway.coverage, &CoverageModel::GatewayStatus::distance3dM),
               member(gateway.coverage, &CoverageModel::GatewayStatus::inRange),
               gateway.syntheticNlos ? "nlos" : "los", gateway.additionalLossDb, gateway.rssiDbm,
               member(gateway.residence, &ResidenceTime::Estimate::seconds),
               member(gateway.residence, &ResidenceTime::Estimate::utility),
               gateway.probe.resolvedProbes, gateway.probe.validReplies,
               gateway.probe.meanRttMs, gateway.probe.probeLossRatio,
               gateway.dupActive ? 1 : 0, gateway.txDupTotal,
               gateway.txOrigTotal, gateway.txFwdTotal, gateway.txDropTotal);
        stream_ << '\n';
    }

    void flush() { stream_.flush(); }

private:
    template <typename T, typename Value>
    static std::optional<Value> member(const std::optional<T> &value, Value T::*field)
    {
        if (!value) return std::nullopt;
        return (*value).*field;
    }

    template <typename... T>
    void fields(const T &...values)
    {
        (field(values), ...);
    }

    template <typename T>
    void field(const T &value)
    {
        stream_ << ',' << value;
    }

    template <typename T>
    void field(const std::optional<T> &value)
    {
        stream_ << ',';
        if (value) stream_ << *value;
    }

    void field(const std::string &value)
    {
        stream_ << ',' << std::quoted(value, '"', '"');
    }

    std::ofstream stream_;
};
