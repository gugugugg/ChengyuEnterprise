#include "cy/folio.h"
#include <string.h>

static int belongs(const cy_film_card *record, uint8_t target)
{
    if (record->marks & CY_FILM_CANCELLED)
        return 0;
    if (!target)
        return record->series == CY_FILM_TICKET || record->series == CY_FILM_REFUND;
    return target == record->series;
}

/*
 * 账页留底查本日、上日及两日合计。原机在日结后有一个夜班续档动作，
 * 封箱清册仍用营业日，不随定时卷带的钟拨到明天。
 */
cy_status cy_film_totals(const cy_film_card *rows, size_t count, uint8_t category,
                         uint32_t from, uint32_t through, cy_film_card *out)
{
    cy_film_card result;
    memset(&result, 0, sizeof(result));
    for (size_t i=0; i<count; ++i) {
        const cy_film_card *card = rows + i;
        if (!belongs(card, category))
            continue;
        if ((from && card->trading_day < from) ||
            (through && card->trading_day > through))
            continue;
        if (!result.number) {
            result.first = card->first;
            result.decimals = card->decimals;
            memcpy(result.money, card->money, sizeof(result.money));
            result.trading_day = card->trading_day;
        }
        if (memcmp(result.money, card->money, sizeof(result.money)))
            return CY_INCONSISTENT;
        result.number++;
        result.calendar_day = card->trading_day;
        result.span = card->first + card->span - result.first;
        result.marks |= card->marks;
        result.length += card->length;
        result.lines += card->lines;
        result.amount += card->amount;
        result.tax += card->tax;
        result.units += card->units;
    }
    result.series = category;
    *out = result;
    return CY_OK;
}
