#ifndef CY_LOYALTY_H
#define CY_LOYALTY_H

#include "cy/base.h"

typedef struct cy_member_request {
    cy_amount gross;
    int32_t tier;
    int32_t rate_bp;
    cy_amount threshold;
    cy_amount fixed;
    cy_amount cap;
    cy_amount points;
    cy_amount point_value;
    cy_amount earn_unit;
    int32_t member_bp;
} cy_member_request;

typedef struct cy_member_reduction {
    cy_amount gross;
    cy_amount member_discount;
    cy_amount campaign_discount;
    cy_amount points_used;
    cy_amount points_amount;
    cy_amount discount;
    cy_amount net;
    cy_amount earned;
    int32_t eligible;
} cy_member_reduction;

typedef struct cy_grade {
    int32_t tier;
    int32_t rate;
    int32_t earn_bp;
    int32_t welcome;
    int32_t months;
    int32_t carry_cap;
} cy_grade;

CY_BEGIN
CY_API cy_status cy_retail_offer(const cy_member_request *, cy_member_reduction *);
CY_API cy_status cy_retail_grade(int32_t tier, cy_grade *out);
CY_END
#endif
