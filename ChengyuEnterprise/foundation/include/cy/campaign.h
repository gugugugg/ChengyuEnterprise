#ifndef CY_CAMPAIGN_H
#define CY_CAMPAIGN_H

#include "cy/base.h"

enum cy_campaign_field {
    CY_BOOK_NAME = 1,
    CY_DETAIL = 2,
    CY_OPTION = 3,
    CY_SECTION = 4,
    CY_NOTE = 5,
    CY_END_DETAIL = 6
};

typedef int (*cy_book_receiver)(
    void *context, int32_t number, int32_t event, const char *key, const char *value
);

CY_BEGIN
CY_API cy_status cy_campaign_book(
    const char *document, cy_book_receiver receiver, void *user, int32_t *line
);
CY_END
#endif
