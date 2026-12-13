#include "textio.hpp"

#include <algorithm>
#include <filesystem>
#include <fstream>
#include <map>

namespace fs = std::filesystem;

namespace {
struct Batch {
    std::string filename;
    std::string office;
    std::string day;
    std::string edition;
    int expected;
    int actual;
    std::uintmax_t bytes;
    bool closed;

    Batch(): expected(0), actual(0), bytes(0), closed(false) {}

    void review(const fs::path& path)
    {
        filename = path.filename().u8string();
        bytes = fs::file_size(path);
        std::ifstream file(path, std::ios::binary);
        std::string line;
        if (!std::getline(file, line) || line.size() < 42 || line.compare(0, 2, "HD"))
            throw dp::Error("header not found in " + filename);
        office = dp::cleaned(line.substr(24, 16));
        day = line.substr(16, 8);
        edition = line.substr(40, 2);
        expected = dp::small(line.substr(2, 6));
        while (std::getline(file, line)) {
            if (!line.compare(0, 2, "DT")) {
                ++actual;
            } else if (line.size() >= 8 && !line.compare(0, 2, "ZZ")) {
                closed = dp::small(line.substr(2, 6)) == actual;
            }
        }
    }

    bool operator<(const Batch& other) const
    {
        return std::tie(day, office, filename) < std::tie(other.day, other.office, other.filename);
    }
};

void summarize(const fs::path& folder)
{
    std::vector<Batch> records;
    for (const auto& item : fs::directory_iterator(folder)) {
        if (!item.is_regular_file())
            continue;
        const auto extension = item.path().extension().string();
        if (extension != ".dps" && extension != ".DPS")
            continue;
        Batch entry;
        entry.review(item.path());
        records.push_back(entry);
    }
    std::sort(records.begin(), records.end());
    std::cout << "day\toffice\tedition\tcount\tbytes\tstatus\tfile\n";
    for (const auto& record : records) {
        const bool agrees = record.closed && record.expected == record.actual;
        std::cout << record.day << '\t' << record.office << '\t' << record.edition << '\t'
                  << record.actual << '\t' << record.bytes << '\t' << (agrees ? "ok" : "review")
                  << '\t' << record.filename << '\n';
    }
}
}

int main(int argc, char **argv)
{
    try {
        summarize(argc < 2 ? fs::current_path() : fs::path(argv[1]));
        return 0;
    } catch (const std::exception& error) {
        return dp::failure(error);
    }
}
