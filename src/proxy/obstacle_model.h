#pragma once

#include "coordinate_transform.h"

#include <algorithm>
#include <cmath>
#include <filesystem>
#include <fstream>
#include <regex>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

class ObstacleModel
{
public:
    struct Config
    {
        bool enabled = false;
        std::filesystem::path worldFile;
        double nlosLossDb = 15.0;
    };

    struct Box
    {
        std::string name;
        double minX = 0.0, maxX = 0.0;
        double minY = 0.0, maxY = 0.0;
        double minZ = 0.0, maxZ = 0.0;
    };

    void configure(const Config &config)
    {
        config_ = config;
        boxes_.clear();
        if (!config_.enabled) return;
        if (config_.worldFile.empty())
            throw std::runtime_error("dynamic_nlos requires rssi.dynamic_nlos.world_file");
        loadFromSdf(config_.worldFile);
    }

    bool enabled() const { return config_.enabled; }
    double nlosLossDb() const { return config_.nlosLossDb; }
    const std::vector<Box> &boxes() const { return boxes_; }

    // 3D Slab Ray-AABB intersection (Kay-Kajiya / Williams) for segment [p0, p1].
    static bool segmentIntersectsBox(const WorldPosition &p0, const WorldPosition &p1, const Box &box)
    {
        const double origin[3] = {p0.x, p0.y, p0.z};
        const double dir[3] = {p1.x - p0.x, p1.y - p0.y, p1.z - p0.z};
        const double lo[3] = {box.minX, box.minY, box.minZ};
        const double hi[3] = {box.maxX, box.maxY, box.maxZ};

        double tMin = 0.0;
        double tMax = 1.0;
        for (int axis = 0; axis < 3; ++axis)
        {
            if (std::abs(dir[axis]) < 1e-12)
            {
                if (origin[axis] < lo[axis] || origin[axis] > hi[axis])
                    return false;
            }
            else
            {
                double t1 = (lo[axis] - origin[axis]) / dir[axis];
                double t2 = (hi[axis] - origin[axis]) / dir[axis];
                if (t1 > t2) std::swap(t1, t2);
                tMin = std::max(tMin, t1);
                tMax = std::min(tMax, t2);
                if (tMin > tMax)
                    return false;
            }
        }
        return true;
    }

    bool isObstructed(const WorldPosition &uav, const WorldPosition &antenna) const
    {
        if (!config_.enabled || boxes_.empty()) return false;
        for (const auto &box : boxes_)
        {
            if (segmentIntersectsBox(uav, antenna, box))
                return true;
        }
        return false;
    }

private:
    static bool parseVec3(const std::string &text, double &x, double &y, double &z)
    {
        std::istringstream in(text);
        return static_cast<bool>(in >> x >> y >> z);
    }

    static std::string extractTag(const std::string &block, const std::string &tag)
    {
        const std::string open = "<" + tag + ">";
        const std::string close = "</" + tag + ">";
        const auto start = block.find(open);
        if (start == std::string::npos) return {};
        const auto contentStart = start + open.size();
        const auto end = block.find(close, contentStart);
        if (end == std::string::npos) return {};
        return block.substr(contentStart, end - contentStart);
    }

    void loadFromSdf(const std::filesystem::path &path)
    {
        std::ifstream file(path);
        if (!file)
            throw std::runtime_error("Cannot open SDF world file for dynamic NLoS: " + path.string());
        std::ostringstream buffer;
        buffer << file.rdbuf();
        const std::string content = buffer.str();

        std::size_t pos = 0;
        while ((pos = content.find("<model ", pos)) != std::string::npos)
        {
            const auto tagEnd = content.find('>', pos);
            if (tagEnd == std::string::npos) break;
            const auto modelEnd = content.find("</model>", tagEnd);
            if (modelEnd == std::string::npos) break;

            const std::string header = content.substr(pos, tagEnd - pos + 1);
            const std::string body = content.substr(tagEnd + 1, modelEnd - tagEnd - 1);
            pos = modelEnd + 8;

            // Extract model name="..."
            const auto nameKey = header.find("name=\"");
            if (nameKey == std::string::npos) continue;
            const auto nameStart = nameKey + 6;
            const auto nameEnd = header.find('"', nameStart);
            if (nameEnd == std::string::npos) continue;
            const std::string modelName = header.substr(nameStart, nameEnd - nameStart);
            if (modelName.rfind("building_", 0) != 0) continue;

            // Model pose appears before <link
            const auto linkPos = body.find("<link");
            const std::string modelHeaderBody = linkPos == std::string::npos ? body : body.substr(0, linkPos);
            double px = 0.0, py = 0.0, pz = 0.0;
            parseVec3(extractTag(modelHeaderBody, "pose"), px, py, pz);

            // Parse <collision ...>...</collision> box size & local pose
            const auto collPos = body.find("<collision");
            const auto collEnd = collPos == std::string::npos ? std::string::npos : body.find("</collision>", collPos);
            if (collPos == std::string::npos || collEnd == std::string::npos) continue;
            const std::string collBody = body.substr(collPos, collEnd - collPos);

            double lx = 0.0, ly = 0.0, lz = 0.0;
            parseVec3(extractTag(collBody, "pose"), lx, ly, lz);
            double sx = 0.0, sy = 0.0, sz = 0.0;
            if (!parseVec3(extractTag(collBody, "size"), sx, sy, sz) || sx <= 0 || sy <= 0 || sz <= 0)
                continue;

            const double cx = px + lx;
            const double cy = py + ly;
            const double cz = pz + lz;
            boxes_.push_back(Box{
                modelName,
                cx - sx * 0.5, cx + sx * 0.5,
                cy - sy * 0.5, cy + sy * 0.5,
                cz - sz * 0.5, cz + sz * 0.5
            });
        }
    }

    Config config_{};
    std::vector<Box> boxes_;
};
