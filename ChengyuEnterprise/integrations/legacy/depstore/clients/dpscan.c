#include "dpstore.h"

#include <stdio.h>
#include <string.h>

#if defined(_WIN32)
#include <io.h>
#include <fcntl.h>
#endif

static int diagnose(DP_STATUS code, int line)
{
    fprintf(stderr, "DPStore record %d: %s\n", line, dp_text(code));
    return 2;
}

static void show(const DP_ROW *record)
{
    printf("%d\t%s\t%lld\t%lld\t%lld\t%lld\t%lld\n",
           record->serial, record->counter,
           (long long)record->till.sales, (long long)record->till.refunds,
           (long long)record->result.net, (long long)record->result.commission,
           (long long)record->result.payable);
}

static int scan(FILE *file, int details)
{
    char buffer[DP_RECORD + 4];
    DP_ROW record;
    DP_ROW total;
    DP_STATUS result;
    int count;
    int lines;
    int footer;
    size_t width;
    memset(&total, 0, sizeof(total));
    total.type = DP_SUMMARY;
    count = 0;
    lines = 0;
    footer = 0;
    while (fgets(buffer, sizeof(buffer), file)) {
        ++lines;
        width = strcspn(buffer, "\r\n");
        result = dp_read(buffer, width, &record);
        if (result != DP_DONE)
            return diagnose(result, lines);
        if (lines == 1 && record.type == DP_INTRO) {
            count = record.serial;
            if (details)
                printf("item\tcounter\tsales\trefunds\tnet\tcommission\tpayable\n");
        } else if (record.type == DP_DETAIL && lines > 1 && !footer) {
            if (record.serial != lines - 1)
                return diagnose(DP_TOTAL, lines);
            result = dp_total(&total, &record);
            if (result != DP_DONE)
                return diagnose(result, lines);
            if (details)
                show(&record);
        } else if (record.type == DP_SUMMARY && lines > 1 && !footer) {
            result = dp_consistent(&total, &record);
            if (result != DP_DONE || count != total.serial)
                return diagnose(DP_TOTAL, lines);
            footer = 1;
        } else {
            return diagnose(DP_FORMAT, lines);
        }
    }
    if (!footer)
        return diagnose(DP_EMPTY, lines + 1);
    memcpy(total.counter, "TOTAL", 6);
    show(&total);
    return 0;
}

int main(int argc, char **argv)
{
    const int details = argc == 1 || strcmp(argv[1], "--total") != 0;
#if defined(_WIN32)
    _setmode(_fileno(stdin), _O_BINARY);
#endif
    return scan(stdin, details);
}
