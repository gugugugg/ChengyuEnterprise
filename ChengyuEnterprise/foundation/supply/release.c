#include <stdlib.h>
#include <string.h>

#include "cy/release.h"

struct priority {
    int32_t assigned;
    int32_t first;
    int32_t second;
    int32_t third;
    size_t slot;
};

static int compare_slots(const void *a, const void *b)
{
    const struct priority *x = a;
    const struct priority *y = b;
    if (x->assigned != y->assigned)
        return x->assigned > y->assigned ? -1 : 1;
    if (x->first != y->first)
        return x->first < y->first ? -1 : 1;
    if (x->second != y->second)
        return x->second < y->second ? -1 : 1;
    if (x->third != y->third)
        return x->third < y->third ? -1 : 1;
    if (x->slot == y->slot)
        return 0;
    return x->slot < y->slot ? -1 : 1;
}

static void assign_priority(
    const cy_delivery_request *request, const cy_lot *lot, size_t slot,
    struct priority *result
)
{
    result->assigned = lot->own_hold > 0;
    result->slot = slot;
    if (request->rule == CY_FEFO) {
        result->first = lot->expires;
        result->second = lot->received;
        result->third = lot->route;
    } else if (request->rule == CY_FIFO) {
        result->first = lot->received;
        result->second = lot->expires;
        result->third = lot->route;
    } else {
        result->first = lot->route;
        result->second = lot->received;
        result->third = lot->expires;
    }
}

static int screen(
    const cy_delivery_request *request, const cy_lot *lot, cy_pick_row *row
)
{
    row->lot_id = lot->lot_id;
    row->remaining_days = -1;
    if (lot->expires)
        row->remaining_days = lot->expires - request->as_of - request->journey;
    row->balance = lot->on_hand;

    if (lot->status != CY_READY)
        return CY_NOT_RELEASED;
    if (lot->received > request->as_of)
        return CY_NOT_RECEIVED;
    if (request->lot_id && request->lot_id != lot->lot_id)
        return CY_OTHER_BATCH;
    if (request->section && request->section != lot->section)
        return CY_OTHER_SECTION;
    if (lot->expires && lot->expires < request->as_of)
        return CY_EXPIRED;
    if (lot->expires && row->remaining_days < request->keep_days)
        return CY_REMAINING_LIFE;

    cy_quantity available = lot->on_hand - lot->damaged - lot->held + lot->own_hold;
    if (available <= 0)
        return CY_NO_FREE_UNITS;

    row->eligible = available;
    row->usable = request->split ? available : (available / lot->pack) * lot->pack;
    if (row->usable <= 0)
        return CY_REMAINDER_ONLY;
    return CY_PICKABLE;
}

static int lot_accepted(const cy_lot *lot)
{
    return lot->pack > 0 && lot->on_hand >= 0 && lot->on_hand <= 999999999LL &&
        lot->held >= 0 && lot->held <= lot->on_hand && lot->damaged >= 0 &&
        lot->damaged <= lot->on_hand && lot->own_hold >= 0 && lot->own_hold <= lot->held &&
        lot->unit_cost >= 0 && lot->unit_cost <= 999999999LL &&
        lot->expires >= 0 && lot->received > 0;
}

static void describe_lot(
    const cy_lot *lot, const cy_pick_row *row, cy_release_summary *summary
)
{
    summary->physical += lot->on_hand;
    summary->reserved += lot->held;
    summary->damaged += lot->damaged;
    summary->eligible += row->eligible;
    summary->usable += row->usable;
    if (row->reason == CY_NOT_RELEASED)
        summary->blocked += lot->on_hand;
    if (row->reason == CY_EXPIRED)
        summary->expired += lot->on_hand;
}

static void issue(
    const cy_delivery_request *request, const cy_lot *lot, cy_pick_row *row,
    cy_release_summary *summary
)
{
    cy_quantity missing = request->need - summary->picked;
    cy_quantity qty = missing < row->usable ? missing : row->usable;
    if (!request->split)
        qty = (qty / lot->pack) * lot->pack;

    if (!qty)
        return;
    row->picked = qty;
    row->released = qty < lot->own_hold ? qty : lot->own_hold;
    row->balance = lot->on_hand - qty;
    row->cost = cy_mul_ratio(qty, lot->unit_cost, CY_WHOLE);

    summary->picked += qty;
    summary->released += row->released;
    summary->amount += row->cost;
    summary->touched++;
    if (lot->expires && (!summary->earliest || lot->expires < summary->earliest))
        summary->earliest = lot->expires;
}

cy_status cy_allocate_lots(
    const cy_delivery_request *request, const cy_lot *lots, size_t count,
    cy_pick_row *rows, cy_release_summary *summary
)
{
    if (request->need <= 0 || request->need > 9999999999LL ||
        request->journey < 0 || request->journey > 3650 || request->keep_days < 0 ||
        request->as_of < 1 || request->as_of > 3652059)
        return CY_BAD_ENTRY;
    memset(summary, 0, sizeof *summary);
    struct priority *order = count ? calloc(count, sizeof *order) : NULL;
    if (count && !order)
        return CY_CAPACITY;

    size_t active = 0;
    for (size_t i = 0; i < count; ++i) {
        const cy_lot *lot = &lots[i];
        if (!lot_accepted(lot)) {
            free(order);
            return CY_BAD_ENTRY;
        }
        cy_pick_row *row = &rows[i];
        memset(row, 0, sizeof *row);
        row->reason = screen(request, lot, row);
        describe_lot(lot, row, summary);
        if (row->reason == CY_PICKABLE) {
            assign_priority(request, lot, i, &order[active]);
            active++;
        }
    }

    if (active)
        qsort(order, active, sizeof *order, compare_slots);
    int may_pick = request->partial || summary->usable >= request->need;
    for (size_t index = 0; index < active; ++index) {
        size_t slot = order[index].slot;
        rows[slot].rank = (int32_t)index + 1;
        if (may_pick && summary->picked < request->need)
            issue(request, &lots[slot], &rows[slot], summary);
    }
    free(order);
    summary->shortage = request->need - summary->picked;
    return CY_OK;
}
