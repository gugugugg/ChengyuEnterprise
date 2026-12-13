#include <string.h>
#include "cy/bid.h"

struct delivery_lot {
    int ordered;
    int bonus;
    cy_quantity received;
    cy_quantity losses;
    cy_quantity good;
};

static int valid_bid(const cy_bid *bid)
{
    return bid->pack_milli >= 1 && bid->pack_milli <= 100000000 &&
        bid->minimum_milli >= 0 && bid->minimum_milli <= 1000000000 &&
        bid->free_every >= 0 && bid->free_count >= 0 && bid->free_count <= 1000 &&
        bid->pack_cost >= 0 && bid->pack_cost <= 100000000 &&
        bid->discount_bp >= 0 && bid->discount_bp <= CY_BASIS &&
        bid->damaged_bp >= 0 && bid->damaged_bp < CY_BASIS &&
        bid->tax_bp >= 0 && bid->tax_bp <= CY_BASIS &&
        bid->carriage >= 0 && bid->carriage <= 100000000 &&
        bid->ship_per_pack >= 0 && bid->ship_per_pack <= 1000000 &&
        bid->deposit_per_case >= 0 && bid->deposit_per_case <= 1000000 &&
        bid->dispatch_days >= 0 && bid->dispatch_days <= 3650 &&
        bid->journey_days >= 0 && bid->journey_days <= 3650 &&
        bid->terms_days >= 0 && bid->terms_days <= 3650;
}

static struct delivery_lot delivery(const cy_bid *bid, int ordered)
{
    struct delivery_lot lot;
    lot.ordered = ordered;
    lot.bonus = 0;
    if (bid->free_every > 0)
        lot.bonus = (lot.ordered / bid->free_every) * bid->free_count;
    lot.received = bid->pack_milli * (lot.ordered + (int64_t)lot.bonus);
    lot.losses = cy_mul_ratio(lot.received, bid->damaged_bp, CY_BASIS);
    lot.good = lot.received - lot.losses;
    return lot;
}

static int required_packs(
    const cy_demand *need, const cy_bid *bid, struct delivery_lot *lot
)
{
    int low = (int)((bid->minimum_milli + bid->pack_milli - 1) / bid->pack_milli);
    if (low < 1)
        low = 1;
    int high = 999999;
    if (bid->limit_milli > 0 && bid->limit_milli / bid->pack_milli < high)
        high = (int)(bid->limit_milli / bid->pack_milli);
    if (high < low || delivery(bid, high).good < need->requested_milli)
        return CY_SUPPLY_LIMIT;

    while (low < high) {
        int candidate = low + (high - low) / 2;
        if (delivery(bid, candidate).good < need->requested_milli)
            low = candidate + 1;
        else
            high = candidate;
    }
    *lot = delivery(bid, low);
    if (!need->allow_extra && lot->good != need->requested_milli)
        return CY_NOT_PACKED;
    if (need->warehouse_limit && lot->received > need->warehouse_limit)
        return CY_OVER_SHELF;
    return CY_ACCEPTABLE;
}

static cy_status match_schedule(
    const cy_break *schedule, size_t count, const cy_bid *bid, cy_evaluation *offer
)
{
    int best_break = -1;
    int price_adjustment = 0;
    offer->range_index = -1;
    offer->selected_cost = bid->pack_cost;

    for (size_t i = 0; i < count; ++i) {
        const cy_break *step = &schedule[i];
        if (step->bid_id != bid->bid_id || step->at_packs <= best_break)
            continue;
        if (offer->packs + offer->free_packs < step->at_packs)
            continue;
        if (step->pack_cost < 0 || step->pack_cost > 100000000 ||
            step->extra_discount_bp < 0 || step->extra_discount_bp > CY_BASIS)
            return CY_BAD_ENTRY;
        best_break = step->at_packs;
        offer->range_index = (int)i;
        offer->selected_cost = step->pack_cost;
        price_adjustment = step->extra_discount_bp;
    }

    offer->goods = offer->packs * offer->selected_cost;
    offer->off = cy_mul_ratio(offer->goods, bid->discount_bp, CY_BASIS);
    if (price_adjustment)
        offer->off += cy_mul_ratio(offer->goods - offer->off, price_adjustment, CY_BASIS);
    return CY_OK;
}

static void account_for_delivery(
    const cy_demand *need, const cy_bid *bid, cy_evaluation *offer
)
{
    cy_amount net = offer->goods - offer->off;
    int received = offer->packs + offer->free_packs;
    if (!bid->free_at || offer->goods < bid->free_at)
        offer->transport = bid->carriage + bid->ship_per_pack * received;

    offer->tax = cy_mul_ratio(net, bid->tax_bp, CY_BASIS + bid->tax_bp);
    offer->recoverable = need->claim_tax ? offer->tax : 0;
    offer->deposit = received * bid->deposit_per_case;
    offer->payable = net + offer->deposit + offer->transport;
    offer->landed = net - offer->recoverable + offer->transport;

    int credit_days = bid->terms_days;
    int64_t rate_days = (int64_t)need->funding_bp * credit_days;
    offer->interest = cy_mul_ratio(offer->payable, rate_days, (int64_t)CY_BASIS * 365);
    offer->effective = offer->landed;
    if (need->preference == CY_WORKING_CAPITAL)
        offer->effective -= offer->interest;
    offer->per_unit = cy_mul_ratio(offer->landed, CY_WHOLE, offer->acceptable_milli);

    if (bid->credit_left > 0 && offer->payable > bid->credit_left)
        offer->rejection = CY_CREDIT_LIMIT;
}

static int preferable(const cy_demand *need, const cy_evaluation *first, const cy_evaluation *second)
{
    if (need->preference == CY_FIRST_AVAILABLE && first->promised_day != second->promised_day)
        return first->promised_day < second->promised_day;
    if (first->effective != second->effective)
        return first->effective < second->effective;
    if (first->spare_milli != second->spare_milli)
        return first->spare_milli < second->spare_milli;
    if (first->promised_day != second->promised_day)
        return first->promised_day < second->promised_day;
    return first->bid_id < second->bid_id;
}

cy_status cy_compare_bids(
    const cy_demand *need, const cy_bid *bids, size_t count, const cy_break *schedule,
    size_t steps, cy_evaluation *results, int32_t *winner
)
{
    if (need->requested_milli <= 0 || need->requested_milli > 99999999999LL ||
        need->funding_bp < 0 || need->funding_bp > CY_BASIS ||
        need->order_day <= 0 || need->order_day > 3652059)
        return CY_BAD_ENTRY;

    *winner = -1;
    for (size_t i = 0; i < count; ++i) {
        const cy_bid *bid = &bids[i];
        cy_evaluation *option = &results[i];
        if (!valid_bid(bid))
            return CY_BAD_ENTRY;
        memset(option, 0, sizeof *option);
        option->bid_id = bid->bid_id;
        option->range_index = -1;
        option->promised_day = need->order_day + bid->dispatch_days + bid->journey_days;
        option->due_day = option->promised_day + bid->terms_days;
        if ((bid->offer_begins && need->order_day < bid->offer_begins) ||
            (bid->offer_ends && need->order_day > bid->offer_ends)) {
            option->rejection = CY_OUTSIDE_DATE;
            continue;
        }
        if (need->delivery_day > 0 && option->promised_day > need->delivery_day) {
            option->rejection = CY_PAST_ETA;
            continue;
        }

        struct delivery_lot lot;
        option->rejection = required_packs(need, bid, &lot);
        if (option->rejection)
            continue;
        option->packs = lot.ordered;
        option->free_packs = lot.bonus;
        option->delivered_milli = lot.received;
        option->damaged_milli = lot.losses;
        option->acceptable_milli = lot.good;
        option->spare_milli = lot.good - need->requested_milli;

        cy_status status = match_schedule(schedule, steps, bid, option);
        if (status != CY_OK)
            return status;
        account_for_delivery(need, bid, option);
        if (option->rejection)
            continue;

        if (*winner < 0 || preferable(need, option, results + *winner))
            *winner = (int32_t)i;
    }
    return CY_OK;
}
