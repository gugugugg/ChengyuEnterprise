#ifndef CY_PORT_H
#define CY_PORT_H

#include "cy/base.h"

enum cy_dock_step {
    CY_FREE = 0,
    CY_PREPARED,
    CY_TRANSMITTED,
    CY_WAITING,
    CY_NOTIFIED,
    CY_FINISHED,
    CY_ABORTED,
    CY_BROKEN,
    CY_RECORDED,
    CY_EXPIRED
};

enum cy_dock_order {
    CY_RESERVE = 1,
    CY_SEND,
    CY_WAIT,
    CY_NOTIFY,
    CY_COMPLETE,
    CY_STOP,
    CY_POST,
    CY_ACQUIRE,
    CY_RELEASE,
    CY_INSPECT,
    CY_REASSIGN,
    CY_RENEW,
    CY_SWEEP,
    CY_REWIND
};

enum cy_dock_notice {
    CY_PENDING_SIGNAL = 1,
    CY_SIGNAL_TAKEN = 2,
    CY_REDELIVERED = 4,
    CY_CLOSE_WHEN_IDLE = 8,
    CY_PIN_HANDLE = 16
};

enum cy_dock_state {
    CY_DOCK_ACCEPTED = 0,
    CY_DOCK_STALE,
    CY_DOCK_UNKNOWN,
    CY_DOCK_SEQUENCE,
    CY_DOCK_BUSY,
    CY_DOCK_REPEATED,
    CY_DOCK_ENDED,
    CY_DOCK_FULL,
    CY_DOCK_DRAINING,
    CY_DOCK_OWNER,
    CY_DOCK_MISSING
};

struct cy_dock_action {
    uint64_t handle;
    int64_t now;
    int64_t expiry;
    int64_t result;
    int32_t operation;
    int32_t ticket;
    int32_t worker;
    int32_t channel;
    int32_t format;
    int32_t status;
};

struct cy_dock_record {
    uint64_t handle;
    int64_t opened;
    int64_t changed;
    int64_t expiry;
    int64_t result;
    int32_t ticket;
    int32_t worker;
    int32_t channel;
    int32_t stage;
    int32_t notices;
    int32_t references;
    int32_t attempts;
    int32_t outcome;
    int32_t decision;
    int32_t previous;
};

struct cy_dock_totals {
    uint64_t created;
    uint64_t released;
    uint64_t completed;
    uint64_t abandoned;
    uint64_t notified;
    uint64_t reclaimed;
    uint64_t rejected;
    int32_t active;
    int32_t free_slots;
    int32_t peak;
    int32_t closing;
};

CY_BEGIN
CY_API cy_status cy_dock_open(int32_t slots, uint64_t *registry);
CY_API cy_status cy_dock_execute(
    uint64_t registry, const struct cy_dock_action *change,
    struct cy_dock_record *result
);
CY_API cy_status cy_dock_read(
    uint64_t registry, struct cy_dock_record *rows, size_t capacity, size_t *count,
    struct cy_dock_totals *totals
);
CY_API cy_status cy_dock_close(uint64_t registry, int32_t drain);
CY_END
#endif
