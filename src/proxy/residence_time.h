#pragma once

#include "coverage_model.h"

#include <algorithm>
#include <cmath>
#include <optional>

class ResidenceTime
{
public:
    struct Estimate
    {
        double seconds;
        double utility;
    };

    static std::optional<Estimate> estimate(const GatewayZone &zone,
                                            const WorldPosition &position,
                                            const WorldVelocity &velocity)
    {
        const double a = velocity.x * velocity.x + velocity.y * velocity.y;
        const double distance = zone.horizontalDistance(position);
        if (!std::isfinite(distance) || !std::isfinite(a))
            return std::nullopt;
        if (distance > zone.radius)
            return Estimate{0.0, 0.0};
        if (!(a > 1e-6))
            return Estimate{10.0, 1.0};

        const double dx = position.x - zone.x;
        const double dy = position.y - zone.y;
        const double b = 2.0 * (dx * velocity.x + dy * velocity.y);
        const double c = (distance - zone.radius) * (distance + zone.radius);
        const double root = std::sqrt(b * b - 4.0 * a * c);
        // Algebraically equivalent form of the larger quadratic root when b is positive.
        const double seconds = b > 0 ? (-2.0 * c) / (b + root) : (-b + root) / (2.0 * a);
        if (!std::isfinite(seconds))
            return std::nullopt;
        const double clampedSeconds = std::clamp(seconds, 0.0, 60.0);
        return Estimate{clampedSeconds, std::clamp(clampedSeconds / 10.0, 0.0, 1.0)};
    }
};
