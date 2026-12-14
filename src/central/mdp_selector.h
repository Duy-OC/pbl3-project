#pragma once

#include "../common/config_json.h"
#include "saw_handover.h"

#include <array>
#include <cmath>
#include <filesystem>
#include <iostream>
#include <map>
#include <set>
#include <tuple>

namespace Mdp
{
    using State = std::array<int, 3>;
    inline const std::array<std::string, 3> ids{"A", "B", "C"};

    struct LoadTiebreakConfig
    {
        double qMargin;
        double minLoadGap = 0.10;
        bool mayLeaveServing = false;
        int cooldownMs = 5000;
    };

    inline std::optional<LoadTiebreakConfig> parseLoadTiebreak(const config_json::Json &mdp)
    {
        const auto &fields = std::get<config_json::Json::Object>(mdp.value);
        constexpr auto marginKey = "load_tiebreak_q_margin";
        constexpr auto gapKey = "load_tiebreak_min_load_gap";
        constexpr auto leaveKey = "load_tiebreak_may_leave_serving";
        constexpr auto cooldownKey = "load_tiebreak_cooldown_ms";
        const auto margin = fields.find(marginKey);
        if (margin == fields.end())
        {
            if (fields.count(gapKey) || fields.count(leaveKey) || fields.count(cooldownKey))
                throw std::runtime_error("MDP load tie-break settings require load_tiebreak_q_margin");
            return std::nullopt;
        }
        const auto qMargin = std::get_if<double>(&margin->second.value);
        if (!qMargin || !std::isfinite(*qMargin) || *qMargin < 0)
            throw std::runtime_error("Expected a finite nonnegative MDP load_tiebreak_q_margin");
        LoadTiebreakConfig result{*qMargin};
        if (const auto it = fields.find(gapKey); it != fields.end())
        {
            const auto gap = std::get_if<double>(&it->second.value);
            if (!gap || !(*gap >= 0 && *gap <= 1))
                throw std::runtime_error("Expected MDP load_tiebreak_min_load_gap in [0,1]");
            result.minLoadGap = *gap;
        }
        if (const auto it = fields.find(leaveKey); it != fields.end())
        {
            const auto leave = std::get_if<bool>(&it->second.value);
            if (!leave) throw std::runtime_error("Expected boolean MDP load_tiebreak_may_leave_serving");
            result.mayLeaveServing = *leave;
        }
        if (const auto it = fields.find(cooldownKey); it != fields.end())
        {
            const auto cooldown = std::get_if<double>(&it->second.value);
            if (!cooldown || !(*cooldown >= 0 && *cooldown <= 600000) || std::trunc(*cooldown) != *cooldown)
                throw std::runtime_error("Expected integer MDP load_tiebreak_cooldown_ms in [0,600000]");
            result.cooldownMs = static_cast<int>(*cooldown);
        }
        return result;
    }

    struct Config
    {
        std::filesystem::path policy;
        int freshnessMs = 1500;
        int minimumHoldMs = 3000;
        std::optional<LoadTiebreakConfig> loadTiebreak;
    };

    inline int bin(double value, const std::array<double, 2> &edges)
    {
        return static_cast<int>(value >= edges[0]) + static_cast<int>(value >= edges[1]);
    }

    inline std::optional<int> encode(const EnvelopeCodec::ProxyMetricsPayload &report,
                                     const std::array<double, 2> &signal, const std::array<double, 2> &time)
    {
        if (report.position != EnvelopeCodec::PositionStatus::Valid || !report.inRange)
            return std::nullopt;
        if (!*report.inRange) return 0;
        if (!report.rssiDbm || !report.residenceSeconds || !std::isfinite(*report.rssiDbm) ||
            !std::isfinite(*report.residenceSeconds) || *report.residenceSeconds < 0)
            return std::nullopt;
        return 1 + 3 * bin(*report.rssiDbm, signal) + bin(*report.residenceSeconds, time);
    }

    inline std::optional<int> encodeV3(const EnvelopeCodec::ProxyMetricsPayload &report,
                                       const std::array<double, 3> &signal, const std::array<double, 3> &time)
    {
        if (report.position != EnvelopeCodec::PositionStatus::Valid || !report.inRange) return std::nullopt;
        if (!*report.inRange) return 0;
        if (!report.rssiDbm || !std::isfinite(*report.rssiDbm)) return std::nullopt;
        if (report.residenceSeconds && (!std::isfinite(*report.residenceSeconds) || *report.residenceSeconds < 0))
            return std::nullopt;
        const auto index = [](const auto &edges, double value) {
            return static_cast<int>(std::upper_bound(edges.begin(), edges.end(), value) - edges.begin());
        };
        const int rt = report.residenceSeconds ? index(time, *report.residenceSeconds) : 3;
        return 1 + 4 * index(signal, *report.rssiDbm) + rt;
    }

    struct PolicyRow
    {
        std::string action;
        std::map<std::string, double> scores;
    };

    class Policy
    {
    public:
        explicit Policy(const std::filesystem::path &file, bool requireScores = false)
        {
            using config_json::Json;
            const auto json = config_json::readFile(file);
            const auto &gateways = std::get<Json::Array>(json.get("gateways").value);
            const auto &metadata = json.get("parameters");
            const auto version = std::get<std::string>(json.get("version").value);
            v3 = version == "pbl3-blackout-v3";
            if (requireScores && !v3)
                throw std::runtime_error("MDP load tie-break requires a scored v3 policy");
            const double gamma = std::get<double>(metadata.get("gamma").value);
            const double penalty = std::get<double>(metadata.get(v3 ? "epsilon" : "lambda_ho").value);
            if ((!v3 && version != "pbl3-exogenous-v2") ||
                std::get<double>(json.get("step_ms").value) != 500 ||
                gateways.size() != ids.size() || !(gamma >= 0 && gamma < 1) ||
                !std::isfinite(penalty) || penalty < 0)
                throw std::runtime_error("Incompatible MDP policy");
            for (std::size_t i = 0; i < ids.size(); ++i)
                if (std::get<std::string>(gateways[i].value) != ids[i])
                    throw std::runtime_error("MDP policy requires gateway order A/B/C");
            if (v3)
            {
                const double probability = std::get<double>(metadata.get("p2").value);
                const double duration = std::get<double>(metadata.get("blackout_after_ack_ms").value);
                if (!(probability >= 0 && probability <= 1) || !(duration >= 0 && duration <= 600000) ||
                    std::trunc(duration) != duration)
                    throw std::runtime_error("Invalid MDP blackout parameters");
                blackout = std::chrono::milliseconds(static_cast<int>(duration));
                signalV3 = edges<3>(json.get("rssi_edges_dbm"));
                timeV3 = edges<3>(json.get("rt_edges_s"));
                if (signalV3.front() <= -90 || signalV3.back() >= -40 ||
                    timeV3.front() <= 0 || timeV3.back() >= 10)
                    throw std::runtime_error("MDP v3 bin edges outside normalization limits");
            }
            else
            {
                signal = edges<2>(json.get("rssi_edges_dbm"));
                time = edges<2>(json.get("rt_edges_s"));
                if (time[0] < 0) throw std::runtime_error("Negative RT bin edge");
            }
            for (const auto &row : std::get<Json::Array>(json.get("policy").value))
            {
                const auto &x = std::get<Json::Array>(row.get("x").value);
                const auto &serving = std::get<std::string>(row.get("serving").value);
                const auto &action = std::get<std::string>(row.get("action").value);
                const double blk = v3 ? std::get<double>(row.get("blk").value) : 0;
                if (x.size() != ids.size() ||
                    ((v3 || serving != "NONE") && std::find(ids.begin(), ids.end(), serving) == ids.end()) ||
                    (blk != 0 && blk != 1))
                    throw std::runtime_error("Invalid MDP state");
                State state{};
                for (std::size_t i = 0; i < x.size(); ++i)
                {
                    const double level = std::get<double>(x[i].value);
                    if (!std::isfinite(level) || level < 0 || level > (v3 ? 16 : 9) || std::trunc(level) != level)
                        throw std::runtime_error("Invalid MDP bin");
                    state[i] = static_cast<int>(level);
                }
                const auto selected = std::find(ids.begin(), ids.end(), action);
                const bool valid = state == State{} ? (v3 ? action == serving : action == "NONE")
                    : selected != ids.end() && state[selected - ids.begin()] != 0;
                if (!valid) throw std::runtime_error("Invalid MDP action");
                PolicyRow entry{action, {}};
                if (requireScores)
                {
                    const auto *values = std::get_if<Json::Object>(&row.get("action_values").value);
                    if (!values || !values->count(action))
                        throw std::runtime_error("Missing action_values in MDP v3 policy row");
                    const double best = std::get<double>(values->at(action).value);
                    for (const auto &[target, value] : *values)
                    {
                        const auto id = std::find(ids.begin(), ids.end(), target);
                        const double score = std::get<double>(value.value);
                        if (id == ids.end() || (state == State{} ? target != action : !state[id - ids.begin()]) ||
                            !std::isfinite(score) || score > best)
                            throw std::runtime_error("Invalid MDP action score");
                        entry.scores.emplace(target, score);
                    }
                    const auto count = std::count_if(state.begin(), state.end(), [](int value) { return value != 0; });
                    if (entry.scores.size() != static_cast<std::size_t>(std::max<std::ptrdiff_t>(1, count)))
                        throw std::runtime_error("Incomplete MDP action scores");
                }
                if (!actions.emplace(std::make_tuple(serving, static_cast<int>(blk), state), std::move(entry)).second)
                    throw std::runtime_error("Invalid or duplicate MDP action");
            }
            if (actions.empty()) throw std::runtime_error("Empty MDP policy");
        }

        const PolicyRow *lookup(const std::string &serving, const State &state, int blk) const
        {
            const auto it = actions.find({serving, blk, state});
            return it == actions.end() ? nullptr : &it->second;
        }

        std::array<double, 2> signal{}, time{};
        std::array<double, 3> signalV3{}, timeV3{};
        bool v3 = false;
        std::chrono::milliseconds blackout{0};

    private:
        template <std::size_t Count>
        static std::array<double, Count> edges(const config_json::Json &json)
        {
            const auto &array = std::get<config_json::Json::Array>(json.value);
            if (array.size() != Count) throw std::runtime_error("Wrong MDP bin edge count");
            std::array<double, Count> result{};
            for (std::size_t i = 0; i < Count; ++i)
            {
                result[i] = std::get<double>(array[i].value);
                if (!std::isfinite(result[i]) || (i && !(result[i-1] < result[i])))
                    throw std::runtime_error("Invalid MDP bin edges");
            }
            return result;
        }

        std::map<std::tuple<std::string, int, State>, PolicyRow> actions;
    };

    class Selector
    {
    public:
        explicit Selector(const Config &config) : config_(config), policy_(config.policy, config.loadTiebreak.has_value()) {}

        bool usesBlackout() const { return policy_.v3; }
        const char *method() const { return usesBlackout() ? "MDP v3" : "MDP v2"; }

        void confirmed(std::uint8_t sysid, const std::string &gateway, GatewayManager::Clock::time_point now)
        {
            if (usesBlackout()) lastAck_[sysid] = {gateway, now};
        }

        std::optional<Saw::Decision> evaluate(const GatewayManager &gateways, std::uint8_t sysid,
                                              const std::string &current, GatewayManager::Clock::time_point now,
                                              std::uint64_t wallMs, GatewayManager::Clock::time_point switchedAt)
        {
            const auto *reference = gateways.proxyMetricsFor(current, sysid);
            if (!fresh(reference, now, wallMs) || reference->activeGateway != current)
                return std::nullopt;
            auto &last = samples_[sysid];
            const auto epoch = reference->report.sourceEpoch;
            const auto seq = reference->sequence;
            if (last.first == epoch && last.second >= seq) return std::nullopt;

            State state{};
            bool validState = true;
            std::map<std::string, double> eligible;
            for (std::size_t i = 0; i < ids.size(); ++i)
            {
                const auto &id = ids[i];
                const auto *link = gateways.proxyMetricsFor(id, sysid);
                if (!fresh(link, now, wallMs) || link->sequence != seq ||
                    link->report.sourceEpoch != epoch || link->report.unixTimeMs != reference->report.unixTimeMs ||
                    link->activeGateway != current) return std::nullopt;
                const auto value = usesBlackout() ? encodeV3(link->report, policy_.signalV3, policy_.timeV3)
                                                  : encode(link->report, policy_.signal, policy_.time);
                if (!value)
                {
                    validState = false;
                    continue;
                }
                state[i] = *value;
                if (*value && gateways.isAlive(id, now))
                    eligible.emplace(id, *link->report.rssiDbm);
            }
            last = {epoch, seq};
            const auto ack = lastAck_.find(sysid);
            const int blk = ack != lastAck_.end() && ack->second.first == current &&
                            now - ack->second.second < policy_.blackout;
            const auto strongest = [&]() {
                return std::max_element(eligible.begin(), eligible.end(), [&](const auto &a, const auto &b) {
                    return std::make_pair(a.second, a.first == current) < std::make_pair(b.second, b.first == current);
                })->first;
            };
            if (!validState)
            {
                const bool emergency = usesBlackout() && reference->report.position == EnvelopeCodec::PositionStatus::Valid &&
                    reference->report.inRange == false && !eligible.empty();
                const std::string action = emergency ? strongest() : "hold";
                if (emergency) ++fallback_;
                std::cout << '[' << method() << "] sysid=" << static_cast<unsigned>(sysid)
                          << " epoch=" << epoch << " seq=" << seq << " serving=" << current
                          << " x=unknown action=" << action
                          << " reason=" << (emergency ? "rssi_emergency" : "incomplete_metrics")
                          << " fallback_total=" << fallback_ << '\n';
                if (emergency) return Saw::Decision{action, epoch};
                return std::nullopt;
            }
            const auto *row = policy_.lookup(current, state, blk);
            std::string action;
            LoadDecision loadDecision;
            const char *reason = "table";
            if (eligible.empty())
            {
                action = "NONE";
                reason = state == State{} ? "no_coverage" : "no_live_target";
            }
            else if (!usesBlackout() && now - switchedAt < std::chrono::milliseconds(config_.minimumHoldMs))
            {
                action = current;
                reason = "minimum_hold";
            }
            else if (!row || !eligible.count(row->action))
            {
                action = strongest();
                ++fallback_;
                reason = "rssi_fallback";
            }
            else
            {
                action = row->action;
                if (config_.loadTiebreak && eligible.size() > 1)
                {
                    const bool cooldown = reference->report.inRange.value_or(false) &&
                        now - switchedAt < std::chrono::milliseconds(config_.loadTiebreak->cooldownMs);
                    loadDecision = chooseByLoad(*row, eligible, gateways, now, wallMs, current, cooldown);
                    if (loadDecision.choice)
                    {
                        action = loadDecision.choice->target;
                        reason = "load_tiebreak";
                    }
                }
            }
            std::cout << '[' << method() << "] sysid=" << static_cast<unsigned>(sysid)
                      << " epoch=" << epoch << " seq=" << seq << " serving=" << current;
            if (usesBlackout()) std::cout << " blk=" << blk;
            std::cout << " x=" << state[0] << ',' << state[1] << ',' << state[2]
                      << " action=" << action << " reason=" << reason << " fallback_total=" << fallback_;
            if (const auto &choice = loadDecision.choice)
                std::cout << " table_action=" << row->action << " q_gap=" << choice->gap
                          << " table_load=" << choice->originalLoad << " selected_load=" << choice->load;
            if (loadDecision.blocked) std::cout << " load_blocked=" << loadDecision.blocked;
            std::cout << '\n';
            // NONE is an observation in Central; the wire protocol only switches to actual gateways.
            if (action == "NONE" || action == current) return std::nullopt;
            return Saw::Decision{action, epoch};
        }

    private:
        struct LoadChoice
        {
            std::string target;
            double gap;
            double originalLoad;
            double load;
        };

        struct LoadDecision
        {
            std::optional<LoadChoice> choice;
            const char *blocked = nullptr;
        };

        LoadDecision chooseByLoad(const PolicyRow &row, const std::map<std::string, double> &eligible,
                                  const GatewayManager &gateways, GatewayManager::Clock::time_point now,
                                  std::uint64_t wallMs, const std::string &current, bool cooldown) const
        {
            const auto occupancy = [&](const std::string &id) -> std::optional<double> {
                const auto load = gateways.loadFor(id, now);
                if (!load || load->unixTimeMs > wallMs || wallMs - load->unixTimeMs > std::uint64_t(config_.freshnessMs) ||
                    !load->commandCapacity || load->commandQueued > load->commandCapacity)
                    return std::nullopt;
                return static_cast<double>(load->commandQueued) / load->commandCapacity;
            };
            const auto original = occupancy(row.action);
            if (!original) return {};
            const auto &settings = *config_.loadTiebreak;
            const double bestQ = row.scores.at(row.action);
            LoadDecision result;
            for (const auto &[id, q] : row.scores)
            {
                const double gap = bestQ - q;
                if (id == row.action || !eligible.count(id) || gap > settings.qMargin) continue;
                const auto load = occupancy(id);
                if (!load) continue;
                if (cooldown) return {std::nullopt, "cooldown"};
                if (!settings.mayLeaveServing && row.action == current) return {std::nullopt, "stay"};
                if (*load >= *original || *load > *original - settings.minLoadGap)
                {
                    result.blocked = "min_gap";
                    continue;
                }
                if (!result.choice || std::make_pair(*load, gap) < std::make_pair(result.choice->load, result.choice->gap))
                    result.choice = LoadChoice{id, gap, *original, *load};
            }
            if (result.choice) result.blocked = nullptr;
            return result;
        }

        bool fresh(const GatewayManager::ProxyMetrics *link, GatewayManager::Clock::time_point now,
                   std::uint64_t wall) const
        {
            return link && now - link->receivedAt <= std::chrono::milliseconds(config_.freshnessMs) &&
                   link->report.unixTimeMs <= wall &&
                   wall - link->report.unixTimeMs <= static_cast<std::uint64_t>(config_.freshnessMs);
        }

        Config config_;
        Policy policy_;
        std::uint64_t fallback_ = 0;
        std::map<std::uint8_t, std::pair<std::uint64_t, std::uint32_t>> samples_;
        std::map<std::uint8_t, std::pair<std::string, GatewayManager::Clock::time_point>> lastAck_;
    };
}
