#pragma once

#include <windows.h>

#include <algorithm>
#include <cstddef>
#include <deque>
#include <iostream>
#include <sstream>
#include <streambuf>
#include <string>
#include <utility>
#include <vector>

// Live view for an interactive Win32 console (including Wine). Pipes and files
// keep the original output as a chronological log.
class ConsoleStatus
{
public:
    ConsoleStatus()
    {
        CONSOLE_SCREEN_BUFFER_INFO info{};
        if (!GetConsoleScreenBufferInfo(console_, &info)) return;
        originalOut_ = std::cout.rdbuf(&output_);
        DWORD errorMode;
        if (GetConsoleMode(GetStdHandle(STD_ERROR_HANDLE), &errorMode))
            originalErr_ = std::cerr.rdbuf(&errors_);
    }

    ConsoleStatus(const ConsoleStatus &) = delete;
    ConsoleStatus &operator=(const ConsoleStatus &) = delete;

    ~ConsoleStatus()
    {
        if (!interactive()) return;
        std::cout.rdbuf(originalOut_);
        if (originalErr_) std::cerr.rdbuf(originalErr_);
        for (auto event = events_.end() - static_cast<std::ptrdiff_t>(unseen_); event != events_.end(); ++event)
            std::cout << *event << '\n';
        std::cout << std::flush;
    }

    bool interactive() const { return originalOut_ != nullptr; }

    void draw(const std::string &status)
    {
        if (!interactive())
        {
            std::cout << status << std::flush;
            return;
        }

        std::vector<std::string> rows;
        std::istringstream lines(status);
        for (std::string line; std::getline(lines, line);)
        {
            if (!rows.empty() || !line.empty()) rows.push_back(std::move(line));
        }
        rows.emplace_back("Su kien gan day (Ctrl+C de dung)");
        const int fullHeight = static_cast<int>(rows.size() + eventCount_);
        rows.insert(rows.end(), events_.begin(), events_.end());

        CONSOLE_SCREEN_BUFFER_INFO info{};
        if (!GetConsoleScreenBufferInfo(console_, &info)) return;
        const int wanted = std::min<int>(info.srWindow.Bottom - info.srWindow.Top, fullHeight);
        if (wanted > reservedRows_)
        {
            const std::string blankRows(wanted - reservedRows_, '\n');
            DWORD written = 0;
            if (!WriteConsoleA(console_, blankRows.data(), static_cast<DWORD>(blankRows.size()), &written, nullptr))
                return;
            reservedRows_ += static_cast<int>(written);
            if (!GetConsoleScreenBufferInfo(console_, &info)) return;
        }

        // Keep the shell cursor below the panel. Native writes update the cells
        // without moving that cursor or wrapping long ANSI sequences under Wine.
        const int top = std::max<int>(info.srWindow.Top, info.dwCursorPosition.Y - reservedRows_);
        const int available = info.dwCursorPosition.Y - top;
        const int left = info.srWindow.Left;
        const int width = info.srWindow.Right - left;
        if (available <= 0 || width <= 0) return;

        const bool redraw = top != top_ || left != left_ || width != width_ || available != static_cast<int>(previous_.size());
        rows.resize(available);
        for (int row = 0; row < available; ++row)
        {
            auto &line = rows[row];
            std::replace_if(line.begin(), line.end(), [](unsigned char c) { return c < 32 || c == 127; }, ' ');
            if (line.size() > static_cast<std::size_t>(width)) line.resize(width);

            if (redraw)
                write(line + std::string(width - line.size(), ' '), left, top + row);
            else if (line != previous_[row])
                updateLine(previous_[row], line, left, top + row);
        }

        previous_ = std::move(rows);
        top_ = top;
        left_ = left;
        width_ = width;
        unseen_ = 0;
    }

private:
    static constexpr std::size_t eventCount_ = 4;

    class EventBuffer : public std::streambuf
    {
    public:
        EventBuffer(std::deque<std::string> &events, std::size_t &unseen) : events_(events), unseen_(unseen) {}

    protected:
        int_type overflow(int_type ch) override
        {
            if (traits_type::eq_int_type(ch, traits_type::eof())) return traits_type::not_eof(ch);
            const char c = traits_type::to_char_type(ch);
            if (c != '\n')
            {
                line_ += c;
            }
            else if (!line_.empty())
            {
                if (events_.size() == eventCount_) events_.pop_front();
                events_.push_back(std::move(line_));
                unseen_ = std::min(unseen_ + 1, eventCount_);
                line_.clear();
            }
            return ch;
        }

    private:
        std::deque<std::string> &events_;
        std::size_t &unseen_;
        std::string line_;
    };

    void updateLine(const std::string &oldLine, const std::string &newLine, int column, int row) const
    {
        const auto singleColumn = [](unsigned char c) { return c < 128; };
        const bool ascii = std::all_of(oldLine.begin(), oldLine.end(), singleColumn) &&
                           std::all_of(newLine.begin(), newLine.end(), singleColumn);
        const auto first = ascii
            ? static_cast<std::size_t>(std::mismatch(oldLine.begin(), oldLine.end(), newLine.begin(), newLine.end()).first -
                                       oldLine.begin())
            : 0;
        auto end = newLine.size();
        if (ascii && newLine.size() == oldLine.size())
        {
            while (end > first && newLine[end - 1] == oldLine[end - 1]) --end;
        }
        auto changed = newLine.substr(first, end - first);
        if (oldLine.size() > newLine.size()) changed.append(oldLine.size() - newLine.size(), ' ');
        write(changed, column + static_cast<int>(first), row);
    }

    void write(const std::string &text, int column, int row) const
    {
        DWORD written;
        WriteConsoleOutputCharacterA(console_, text.data(), static_cast<DWORD>(text.size()),
                                     {static_cast<SHORT>(column), static_cast<SHORT>(row)}, &written);
    }

    HANDLE console_ = GetStdHandle(STD_OUTPUT_HANDLE);
    std::deque<std::string> events_;
    std::size_t unseen_ = 0;
    EventBuffer output_{events_, unseen_};
    EventBuffer errors_{events_, unseen_};
    std::streambuf *originalOut_ = nullptr;
    std::streambuf *originalErr_ = nullptr;
    int reservedRows_ = 0;
    int top_ = -1;
    int left_ = -1;
    int width_ = 0;
    std::vector<std::string> previous_;
};
