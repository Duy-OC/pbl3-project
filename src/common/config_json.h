#pragma once

#include <cmath>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <limits>
#include <locale>
#include <map>
#include <regex>
#include <sstream>
#include <stdexcept>
#include <string>
#include <variant>
#include <utility>
#include <vector>

namespace config_json {

// Read the JSON types used by the application configuration without a runtime dependency.
struct Json {
    using Object = std::map<std::string, Json>;
    using Array = std::vector<Json>;
    std::variant<std::monostate, bool, double, std::string, Object, Array> value;

    const Json& get(const std::string& key) const {
        const auto& object = std::get<Object>(value);
        const auto found = object.find(key);
        static const Json missing{};
        return found == object.end() ? missing : found->second;
    }
    bool empty() const { return std::holds_alternative<std::monostate>(value); }
};

class JsonReader {
public:
    explicit JsonReader(std::string input) : input_(std::move(input)) {}

    Json read() {
        Json result = value(0);
        space();
        if (offset_ != input_.size()) fail();
        return result;
    }

private:
    [[noreturn]] void fail() const {
        throw std::runtime_error("Invalid JSON at byte " + std::to_string(offset_));
    }

    void space() {
        offset_ = input_.find_first_not_of(" \t\r\n", offset_);
        if (offset_ == std::string::npos) offset_ = input_.size();
    }

    bool take(char token) {
        space();
        if (offset_ == input_.size() || input_[offset_] != token) return false;
        ++offset_;
        return true;
    }

    void expect(char token) {
        if (!take(token)) fail();
    }

    std::string string() {
        expect('"');
        std::string result;
        while (offset_ < input_.size()) {
            const auto ch = static_cast<unsigned char>(input_[offset_++]);
            if (ch == '"') return result;
            if (ch < 32) fail();
            if (ch != '\\') {
                result += static_cast<char>(ch);
                continue;
            }
            if (offset_ == input_.size()) fail();
            const char escaped = input_[offset_++];
            const std::string escapes = "\"\\/bfnrt";
            const auto index = escapes.find(escaped);
            if (index != std::string::npos) {
                result += "\"\\/\b\f\n\r\t"[index];
            } else if (escaped == 'u') {
                const auto hex = input_.substr(offset_, 4);
                if (hex.size() != 4 || hex.find_first_not_of("0123456789abcdefABCDEF") != std::string::npos)
                    fail();
                const auto code = std::stoul(hex, nullptr, 16);
                offset_ += 4;
                if (code < 0x80) result += static_cast<char>(code);
                else if (code < 0x800) {
                    result += static_cast<char>(0xc0 | (code >> 6));
                    result += static_cast<char>(0x80 | (code & 63));
                } else {
                    result += static_cast<char>(0xe0 | (code >> 12));
                    result += static_cast<char>(0x80 | ((code >> 6) & 63));
                    result += static_cast<char>(0x80 | (code & 63));
                }
            } else fail();
        }
        fail();
    }

    Json value(unsigned depth) {
        space();
        if (depth >= 32 || offset_ == input_.size()) fail();
        if (take('{')) {
            Json::Object object;
            if (take('}')) return {std::move(object)};
            do {
                auto key = string();
                expect(':');
                if (!object.emplace(std::move(key), value(depth + 1)).second) fail();
            } while (take(','));
            expect('}');
            return {std::move(object)};
        }
        if (take('[')) {
            Json::Array array;
            if (take(']')) return {std::move(array)};
            do {
                array.push_back(value(depth + 1));
            } while (take(','));
            expect(']');
            return {std::move(array)};
        }
        if (input_[offset_] == '"') return {string()};
        if (input_.compare(offset_, 4, "null") == 0) { offset_ += 4; return {}; }
        if (input_.compare(offset_, 4, "true") == 0) { offset_ += 4; return {true}; }
        if (input_.compare(offset_, 5, "false") == 0) { offset_ += 5; return {false}; }

        static const std::regex number(R"(-?(0|[1-9][0-9]*)(\.[0-9]+)?([eE][+-]?[0-9]+)?)");
        std::smatch match;
        if (!std::regex_search(input_.cbegin() + offset_, input_.cend(), match, number,
                               std::regex_constants::match_continuous)) fail();
        offset_ += match.length();
        std::istringstream stream(match.str());
        stream.imbue(std::locale::classic());
        double result;
        if (!(stream >> result)) result = std::numeric_limits<double>::quiet_NaN();
        return {result};
    }

    std::string input_;
    std::size_t offset_ = 0;
};

inline int integer(const Json& object, const char* key, int fallback, int minimum, int maximum) {
    const auto& field = object.get(key);
    if (field.empty()) return fallback;
    const auto* value = std::get_if<double>(&field.value);
    if (!value || !std::isfinite(*value) || *value < minimum || *value > maximum ||
        std::floor(*value) != *value)
        throw std::runtime_error(std::string("Invalid config integer: ") + key);
    return static_cast<int>(*value);
}

template <typename T>
T setting(const Json& object, const char* key, T fallback) {
    const auto& field = object.get(key);
    return field.empty() ? fallback : std::get<T>(field.value);
}

inline Json readFile(const std::filesystem::path& path) {
    std::ifstream file(path, std::ios::binary);
    if (!file) throw std::runtime_error("Cannot open config: " + path.string());
    std::string source((std::istreambuf_iterator<char>(file)), {});
    if (source.compare(0, 3, "\xef\xbb\xbf") == 0) source.erase(0, 3);
    return JsonReader(std::move(source)).read();
}

} // namespace config_json
