#ifndef DP_DATES_HPP
#define DP_DATES_HPP

#include "textio.hpp"
#include <algorithm>
#include <iomanip>
#include <string>

namespace dp {
class Day {
public:
    explicit Day(const std::string& label)
    {
        std::string digits;
        for (size_t i = 0; i < label.size(); ++i) {
            const char ch = label[i];
            if (ch == '-' || ch == '/')
                continue;
            if (ch < '0' || ch > '9')
                throw Error("calendar date expected: " + label);
            digits += ch;
        }
        if (digits.size() != 8)
            throw Error("expected YYYY-MM-DD: " + label);
        year_ = small(digits.substr(0, 4));
        month_ = small(digits.substr(4, 2));
        day_ = small(digits.substr(6, 2));
        if (!year_ || month_ < 1 || month_ > 12 || day_ < 1 || day_ > days_in_month())
            throw Error("not a valid date: " + label);
    }

    int key() const
    {
        return year_ * 10000 + month_ * 100 + day_;
    }

    bool leap() const
    {
        return year_ % 4 == 0 && (year_ % 100 != 0 || year_ % 400 == 0);
    }

    int days_in_month() const
    {
        static const int days[] = {31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31};
        return days[month_ - 1] + (month_ == 2 && leap());
    }

    int weekday() const
    {
        static const int month_add[] = {0, 3, 2, 5, 0, 3, 5, 1, 4, 6, 2, 4};
        const int year = month_ <= 2 ? year_ - 1 : year_;
        return (year + year / 4 - year / 100 + year / 400 + month_add[month_ - 1] + day_) % 7;
    }

    Day& next()
    {
        if (++day_ <= days_in_month())
            return *this;
        day_ = 1;
        if (++month_ <= 12)
            return *this;
        if (year_ == 9999)
            throw Error("date outside the ledger year");
        ++year_;
        month_ = 1;
        return *this;
    }

    Day& month_end()
    {
        day_ = days_in_month();
        return *this;
    }

    Day& advance(int count)
    {
        if (count < 0)
            throw Error("payment days must be non-negative");
        while (count) {
            const int left = days_in_month() - day_;
            if (left >= count) {
                day_ += count;
                return *this;
            }
            day_ += left;
            next();
            count -= left + 1;
        }
        return *this;
    }

    std::string display() const
    {
        std::ostringstream out;
        out << std::setfill('0') << std::setw(4) << year_ << '-'
            << std::setw(2) << month_ << '-' << std::setw(2) << day_;
        return out.str();
    }

private:
    int year_;
    int month_;
    int day_;
};
} // namespace dp
#endif
