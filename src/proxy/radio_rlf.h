#pragma once

#include <algorithm>

struct RadioRlfConfig {
    bool signalOnly = true;
    double qOutDbm = -75.0;
    double qInDbm = -73.0;
    int n310 = 3;
    int n311 = 1;
};

class RadioRlfMonitor {
public:
    explicit RadioRlfMonitor(const RadioRlfConfig& cfg = {}) : cfg_(cfg) {
        cfg_.n310 = std::max(1, cfg_.n310);
        cfg_.n311 = std::max(1, cfg_.n311);
    }

    bool update(double l3RssiDbm) {
        if (!initialized_) {
            initialized_ = true;
            linkUp_ = (l3RssiDbm >= cfg_.qOutDbm);
            outCount_ = 0;
            inCount_ = 0;
            return linkUp_;
        }
        if (linkUp_) {
            if (l3RssiDbm < cfg_.qOutDbm) {
                if (++outCount_ >= cfg_.n310) {
                    linkUp_ = false;
                    outCount_ = 0;
                    inCount_ = 0;
                }
            } else {
                outCount_ = 0;
            }
        } else {
            if (l3RssiDbm >= cfg_.qInDbm) {
                if (++inCount_ >= cfg_.n311) {
                    linkUp_ = true;
                    inCount_ = 0;
                    outCount_ = 0;
                }
            } else {
                inCount_ = 0;
            }
        }
        return linkUp_;
    }

    bool initialized() const { return initialized_; }
    bool linkUp() const { return linkUp_; }
    int outCount() const { return outCount_; }
    int inCount() const { return inCount_; }
    const RadioRlfConfig& config() const { return cfg_; }

private:
    RadioRlfConfig cfg_{};
    bool initialized_ = false;
    bool linkUp_ = true;
    int outCount_ = 0;
    int inCount_ = 0;
};
