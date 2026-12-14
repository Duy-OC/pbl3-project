#pragma once

#include <chrono>
#include <filesystem>
#include <fstream>
#include <stdexcept>
#include <string>

class HandoverTrace
{
public:
    explicit HandoverTrace(const std::filesystem::path &path)
    {
        if (path.empty()) return;
        if (std::filesystem::exists(path)) throw std::runtime_error("Handover trace already exists");
        if (path.has_parent_path()) std::filesystem::create_directories(path.parent_path());
        stream_.open(path);
        if (!stream_) throw std::runtime_error("Cannot open handover trace");
        stream_ << "event,steady_us,sysid,gateway_id,handover_id\n";
    }

    void record(const char *event, unsigned sysid, const std::string &gateway, std::uint32_t id = 0)
    {
        if (!stream_.is_open()) return;
        const auto us = std::chrono::duration_cast<std::chrono::microseconds>(
            std::chrono::steady_clock::now().time_since_epoch()).count();
        stream_ << event << ',' << us << ',' << sysid << ',' << gateway << ',' << id << '\n';
        stream_.flush();
    }

private:
    std::ofstream stream_;
};
