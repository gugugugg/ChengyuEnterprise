#include "cy/salesbook.h"

static cy_amount use_floor_book(cy_amount amount, int32_t mode)
{
    if (mode == CY_CONCESSION)
        return cy_mul_ratio(amount, 1037, 1000);
    return amount;
}

cy_status cy_counter_record(
    const cy_concession_entry *entry, cy_concession_totals *totals
)
{
    if (entry->mode < CY_BRANCH || entry->mode > CY_COUNTER)
        return CY_UNSUPPORTED;
    if (entry->face < 0 || entry->face > 999999999999LL ||
        entry->allowance < 0 || entry->allowance > entry->face ||
        entry->coupon < 0 || entry->coupon > entry->face - entry->allowance ||
        entry->delivery < 0 || entry->delivery > 9999999999LL ||
        entry->compensation < 0 || entry->compensation > 9999999999LL ||
        entry->refund < 0 || entry->refund > 999999999999LL)
        return CY_INCONSISTENT;

    totals->sale = entry->face - entry->allowance;
    totals->paid = totals->sale - entry->coupon;
    totals->subsidy = entry->compensation;
    totals->rebate = entry->coupon;
    totals->shipping = entry->delivery;
    totals->reversed = entry->refund;
    totals->collection = totals->paid + totals->shipping - entry->refund;
    totals->basis = use_floor_book(totals->paid + entry->compensation - entry->refund, entry->mode);
    totals->invoice = totals->paid - entry->refund;
    if (entry->mode == CY_RENTAL)
        totals->basis = 0;
    return CY_OK;
}
