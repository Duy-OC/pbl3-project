#include "../src/central/mdp_selector.h"
#include <cassert>
#include <fstream>
#include <limits>
#include <sstream>

void testLoadFreshness(const std::filesystem::path &path)
{
    GatewayManager gateways({"A", "B", "C"});
    const auto now = GatewayManager::Clock::now();
    constexpr std::uint64_t wall = 2000;
    std::map<std::string, sockaddr_in> addresses;
    for (const auto &id : Mdp::ids)
    {
        auto &address = addresses[id];
        address.sin_family = AF_INET;
        address.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
        address.sin_port = htons(static_cast<unsigned short>(16000 + id.front()));
        bool restarted = false;
        assert(gateways.handleRegisterOrHeartbeat(id, address, 1, now, restarted));
    }
    const auto publishLinks = [&](std::uint32_t seq) {
        for (const auto &id : Mdp::ids)
        {
            EnvelopeCodec::Envelope env;
            env.gatewayId = id;
            env.targetGatewayId = "A";
            env.sessionId = 1;
            env.sysid = 1;
            env.sequence = seq;
            EnvelopeCodec::ProxyMetricsPayload report;
            report.position = EnvelopeCodec::PositionStatus::Valid;
            report.inRange = id != "C";
            report.rssiDbm = id == "A" ? -80.f : -70.f;
            report.residenceSeconds = id == "A" ? 4.f : 2.f;
            report.sourceEpoch = 1;
            report.unixTimeMs = wall;
            assert(gateways.updateProxyMetrics(env, addresses.at(id), report, now));
        }
    };
    const auto publishLoad = [&](const std::string &id, std::uint32_t seq, std::uint64_t stamp, std::uint32_t queued) {
        EnvelopeCodec::Envelope env;
        env.gatewayId = id;
        env.sessionId = 1;
        env.sequence = seq;
        EnvelopeCodec::GatewayLoadPayload load;
        load.commandCapacity = 512;
        load.commandQueued = queued;
        load.unixTimeMs = stamp;
        env.payload = EnvelopeCodec::encodeGatewayLoad(load);
        assert(gateways.updateLoad(env, addresses.at(id), now));
    };
    Mdp::Config config;
    config.policy = path;
    config.loadTiebreak = Mdp::LoadTiebreakConfig{.02, .10, false, 0};
    Mdp::Selector selector(config);
    publishLoad("A", 1, wall - 1501, 0);
    publishLoad("B", 1, wall, 256);
    publishLinks(1);
    const auto fallbackToTable = selector.evaluate(gateways, 1, "A", now, wall, now);
    assert(fallbackToTable && fallbackToTable->target == "B");
    publishLoad("A", 2, wall, 0);
    publishLinks(2);
    assert(!selector.evaluate(gateways, 1, "A", now, wall, now));
}

void testLoadParser()
{
    const auto parse = [](const char *s) { return Mdp::parseLoadTiebreak(config_json::JsonReader(s).read()); };
    assert(!parse("{}"));
    const auto defaults = parse(R"({"load_tiebreak_q_margin":0.02})");
    assert(defaults && defaults->minLoadGap == .10 && !defaults->mayLeaveServing && defaults->cooldownMs == 5000);
    const auto explicitValues = parse(R"({"load_tiebreak_q_margin":0,"load_tiebreak_min_load_gap":1,
                                         "load_tiebreak_may_leave_serving":true,"load_tiebreak_cooldown_ms":600000})");
    assert(explicitValues && explicitValues->qMargin == 0 && explicitValues->minLoadGap == 1 &&
           explicitValues->mayLeaveServing && explicitValues->cooldownMs == 600000);
    const auto invalid = [](const config_json::Json &value, const char *key) {
        try
        {
            Mdp::parseLoadTiebreak(value);
            assert(false && "Expected invalid MDP load configuration");
        }
        catch (const std::runtime_error &error)
        {
            assert(std::string(error.what()).find(key) != std::string::npos);
        }
    };
    for (const auto key : {"load_tiebreak_min_load_gap", "load_tiebreak_may_leave_serving", "load_tiebreak_cooldown_ms"})
        invalid(config_json::JsonReader(std::string("{\"") + key + "\":null}").read(), "load_tiebreak_q_margin");
    const auto badValue = [&](const std::string &field, const std::string &value) {
        const std::string margin = field == "load_tiebreak_q_margin" ? "" : "\"load_tiebreak_q_margin\":0.02,";
        invalid(config_json::JsonReader("{" + margin + "\"" + field + "\":" + value + "}").read(), field.c_str());
    };
    for (const auto value : {"-1", "true", "null"}) badValue("load_tiebreak_q_margin", value);
    for (const auto value : {"-0.01", "1.01", "\"0.1\"", "null"}) badValue("load_tiebreak_min_load_gap", value);
    for (const auto value : {"1", "\"false\"", "null"}) badValue("load_tiebreak_may_leave_serving", value);
    for (const auto value : {"-1", "600001", "1.5", "false", "null"}) badValue("load_tiebreak_cooldown_ms", value);
    for (const auto key : {"load_tiebreak_q_margin", "load_tiebreak_min_load_gap", "load_tiebreak_cooldown_ms"})
    {
        auto value = config_json::JsonReader(R"({"load_tiebreak_q_margin":0.02})").read();
        std::get<config_json::Json::Object>(value.value)[key].value = std::numeric_limits<double>::quiet_NaN();
        invalid(value, key);
    }
}

void testLoadGuards()
{
    using Clock = GatewayManager::Clock;
    const auto now = Clock::now();
    constexpr std::uint64_t wall = 20000;
    const auto path = std::filesystem::temp_directory_path() /
        ("pbl3-load-guards-" + std::to_string(now.time_since_epoch().count()) + ".json");
    {
        std::ofstream fixture(path);
        fixture << R"({
            "version":"pbl3-blackout-v3","step_ms":500,"gateways":["A","B","C"],
            "parameters":{"gamma":0.9,"epsilon":0.2,"p2":0.4,"blackout_after_ack_ms":8},
            "rssi_edges_dbm":[-76,-66,-56],"rt_edges_s":[1,2.5,5],
            "policy":[
                {"serving":"A","blk":0,"x":[3,6,0],"action":"A","action_values":{"A":2,"B":1.99}},
                {"serving":"A","blk":0,"x":[3,6,6],"action":"B","action_values":{"A":1.95,"B":2,"C":1.99}},
                {"serving":"A","blk":0,"x":[4,6,6],"action":"B","action_values":{"A":1.99,"B":2,"C":1.985}},
                {"serving":"A","blk":0,"x":[0,6,6],"action":"B","action_values":{"B":2,"C":1.99}}
            ]})";
        assert(fixture);
    }
    const auto check = [&](const char *name, const Mdp::State &codes, const Mdp::LoadTiebreakConfig &settings,
                           const std::array<int, 3> &queued, const std::array<int, 3> &ages,
                           int switchedAgo, const std::string &wanted, const char *expectedLog) {
        GatewayManager gateways({"A", "B", "C"});
        for (std::size_t i = 0; i < Mdp::ids.size(); ++i)
        {
            const auto &id = Mdp::ids[i];
            sockaddr_in address{};
            address.sin_family = AF_INET;
            address.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
            address.sin_port = htons(static_cast<unsigned short>(16000+i));
            bool restarted = false;
            assert(gateways.handleRegisterOrHeartbeat(id, address, 1, now, restarted));
            EnvelopeCodec::Envelope env;
            env.gatewayId = id;
            env.sessionId = 1;
            env.sequence = 1;
            if (queued[i] >= 0)
            {
                EnvelopeCodec::GatewayLoadPayload load;
                load.commandCapacity = 512;
                load.commandQueued = static_cast<unsigned>(queued[i]);
                load.unixTimeMs = wall - ages[i];
                env.payload = EnvelopeCodec::encodeGatewayLoad(load);
                assert(gateways.updateLoad(env, address, now));
            }
            env.targetGatewayId = "A";
            env.sysid = 1;
            EnvelopeCodec::ProxyMetricsPayload link;
            link.position = EnvelopeCodec::PositionStatus::Valid;
            link.inRange = codes[i] != 0;
            link.sourceEpoch = 1;
            link.unixTimeMs = wall;
            link.rssiDbm = i == 0 ? -80.f : -70.f;
            link.residenceSeconds = i == 0 ? (codes[i] == 4 ? 6.f : 4.f) : 2.f;
            assert(gateways.updateProxyMetrics(env, address, link, now));
        }
        Mdp::Config config;
        config.policy = path;
        config.loadTiebreak = settings;
        Mdp::Selector selector(config);
        std::ostringstream log;
        auto *previous = std::cout.rdbuf(log.rdbuf());
        const auto decision = selector.evaluate(gateways, 1, "A", now, wall,
                                                now - std::chrono::milliseconds(switchedAgo));
        std::cout.rdbuf(previous);
        const bool valid = (decision ? decision->target : "A") == wanted &&
            log.str().find(expectedLog) != std::string::npos &&
            (std::string(expectedLog) != "reason=table" || log.str().find("load_blocked=") == std::string::npos);
        if (!valid) std::cerr << name << ": " << log.str();
        assert(valid);
    };
    const Mdp::LoadTiebreakConfig cautious{.02};
    const Mdp::LoadTiebreakConfig mayLeave{.02,.10,true,0};
    check("stay",{3,6,0},cautious,{256,0,0},{},5000,"A","load_blocked=stay");
    check("legacy opt-in",{3,6,0},mayLeave,{256,0,0},{},0,"B","reason=load_tiebreak");
    check("small gap",{3,6,6},cautious,{0,256,220},{},5000,"B","load_blocked=min_gap");
    check("large gap",{3,6,6},cautious,{0,256,100},{},5000,"C","reason=load_tiebreak");
    check("cooldown",{3,6,6},cautious,{0,256,100},{},4999,"B","load_blocked=cooldown");
    check("after cooldown",{3,6,6},cautious,{0,256,100},{},5001,"C","reason=load_tiebreak");
    check("stale",{3,6,6},cautious,{0,256,100},{0,0,1501},5000,"B","reason=table");
    check("missing",{3,6,6},cautious,{0,256,-1},{},5000,"B","reason=table");
    check("emergency",{0,6,6},cautious,{0,256,100},{},0,"C","reason=load_tiebreak");
    check("cancel departure",{4,6,6},cautious,{0,256,100},{},5000,"A","reason=load_tiebreak");
    std::filesystem::remove(path);
}

int main(int argc, char **argv)
{
    const std::array<double, 2> signal{-90+50.0/3,-90+100.0/3};
    const std::array<double, 2> time{10.0/3,20.0/3};
    for (int i=0; i<2; ++i)
    {
        assert(Mdp::bin(signal[i], signal) == i+1);
        assert(Mdp::bin(signal[i]-1e-6, signal) == i);
        assert(Mdp::bin(time[i], time) == i+1);
    }
    EnvelopeCodec::ProxyMetricsPayload row;
    row.position = EnvelopeCodec::PositionStatus::Valid;
    row.inRange = false;
    assert(Mdp::encode(row, signal, time) == 0);
    row.inRange = true;
    assert(!Mdp::encode(row, signal, time));
    row.rssiDbm = -60.f;
    row.residenceSeconds = 3.2f;
    assert(Mdp::encode(row, signal, time) == 4);
    row.residenceSeconds = 8.f;
    assert(Mdp::encode(row, signal, time) == 6);
    row.residenceSeconds = -1.f;
    assert(!Mdp::encode(row, signal, time));

    const std::array<double, 3> rssiV3{-76,-66,-56}, rtV3{1,2.5,5};
    for (int i=0; i<3; ++i)
    {
        row.rssiDbm = static_cast<float>(rssiV3[i]);
        row.residenceSeconds = 0.f;
        assert(Mdp::encodeV3(row, rssiV3, rtV3) == 5+4*i);
        row.rssiDbm = -80.f;
        row.residenceSeconds = static_cast<float>(rtV3[i]);
        assert(Mdp::encodeV3(row, rssiV3, rtV3) == 2+i);
    }
    row.rssiDbm = -70.f;
    row.residenceSeconds.reset();
    assert(Mdp::encodeV3(row, rssiV3, rtV3) == 8);
    testLoadParser();
    testLoadGuards();
    if (argc == 2) testLoadFreshness(argv[1]);
}
