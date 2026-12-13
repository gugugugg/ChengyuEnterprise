#include "cell.h"

#include <limits.h>

int32_t cy_cell_finished(int32_t stage)
{
    switch (stage) {
    case CY_FINISHED:
    case CY_ABORTED:
    case CY_BROKEN:
    case CY_RECORDED:
    case CY_EXPIRED:
        return 1;
    default:
        return 0;
    }
}

static int32_t start(struct cy_dock_record *row, const struct cy_dock_action *request)
{
    if (row->stage != CY_PREPARED && row->stage != CY_NOTIFIED)
        return CY_DOCK_SEQUENCE;
    if (row->attempts == INT_MAX)
        return CY_DOCK_FULL;
    if (request->worker)
        row->worker = request->worker;
    row->stage = CY_TRANSMITTED;
    row->notices &= ~CY_PENDING_SIGNAL;
    row->attempts += 1;
    return CY_DOCK_ACCEPTED;
}

static int32_t pause_for_signal(struct cy_dock_record *row)
{
    if (row->stage == CY_WAITING)
        return CY_DOCK_REPEATED;
    if (row->stage != CY_TRANSMITTED)
        return CY_DOCK_SEQUENCE;
    row->stage = CY_WAITING;
    row->notices &= ~(CY_SIGNAL_TAKEN | CY_PENDING_SIGNAL);
    return CY_DOCK_ACCEPTED;
}

static int32_t signal_ready(struct cy_dock_record *row, const struct cy_dock_action *request)
{
    if (row->stage == CY_NOTIFIED || (row->notices & CY_PENDING_SIGNAL))
        return CY_DOCK_REPEATED;
    if (row->stage == CY_WAITING) {
        row->stage = CY_NOTIFIED;
        row->notices |= CY_SIGNAL_TAKEN;
    } else if (row->stage == CY_TRANSMITTED) {
        row->notices |= CY_PENDING_SIGNAL;
    } else {
        return CY_DOCK_SEQUENCE;
    }
    row->result = request->result;
    row->outcome = request->status;
    return CY_DOCK_ACCEPTED;
}

static int32_t complete(struct cy_dock_record *row, const struct cy_dock_action *request)
{
    if (row->stage == CY_FINISHED || row->stage == CY_BROKEN)
        return CY_DOCK_REPEATED;
    if (row->stage == CY_RECORDED || row->stage == CY_EXPIRED)
        return CY_DOCK_ENDED;
    if (row->stage == CY_PREPARED)
        return CY_DOCK_SEQUENCE;
    row->stage = request->status ? CY_BROKEN : CY_FINISHED;
    row->result = request->result;
    row->outcome = request->status;
    row->notices &= ~CY_PENDING_SIGNAL;
    return CY_DOCK_ACCEPTED;
}

static int32_t stop(struct cy_dock_record *row, const struct cy_dock_action *request)
{
    if (cy_cell_finished(row->stage))
        return CY_DOCK_ENDED;
    row->stage = CY_ABORTED;
    row->outcome = request->status ? request->status : CY_CLOSED;
    row->notices &= ~CY_PENDING_SIGNAL;
    return CY_DOCK_ACCEPTED;
}

static int32_t save(struct cy_dock_record *row, const struct cy_dock_action *request)
{
    if (row->stage == CY_RECORDED)
        return CY_DOCK_REPEATED;
    if (!cy_cell_finished(row->stage))
        return CY_DOCK_SEQUENCE;
    if (request->ticket && row->ticket != request->ticket)
        return CY_DOCK_OWNER;
    row->stage = CY_RECORDED;
    return CY_DOCK_ACCEPTED;
}

static int32_t borrow(struct cy_dock_record *row)
{
    if (row->references >= INT_MAX)
        return CY_DOCK_FULL;
    if (row->stage == CY_RECORDED || row->stage == CY_EXPIRED)
        return CY_DOCK_ENDED;
    row->references += 1;
    return CY_DOCK_ACCEPTED;
}

static int32_t release(struct cy_dock_record *row)
{
    if (row->references <= 0)
        return CY_DOCK_REPEATED;
    if (row->references == 1 && !cy_cell_finished(row->stage))
        return CY_DOCK_BUSY;
    row->references -= 1;
    if (!row->references)
        row->stage = CY_FREE;
    return CY_DOCK_ACCEPTED;
}

static int32_t reassign(struct cy_dock_record *row, const struct cy_dock_action *request)
{
    if (cy_cell_finished(row->stage))
        return CY_DOCK_ENDED;
    if (row->stage == CY_TRANSMITTED)
        return CY_DOCK_BUSY;
    row->worker = request->worker;
    if (request->channel)
        row->channel = request->channel;
    row->notices |= CY_REDELIVERED;
    return CY_DOCK_ACCEPTED;
}

static int32_t rewind_item(struct cy_dock_record *row, const struct cy_dock_action *request)
{
    if (row->stage != CY_BROKEN && row->stage != CY_EXPIRED)
        return CY_DOCK_SEQUENCE;
    row->stage = CY_PREPARED;
    row->notices = CY_REDELIVERED;
    row->result = 0;
    row->outcome = 0;
    row->expiry = request->expiry;
    return CY_DOCK_ACCEPTED;
}

int32_t cy_cell_shift(struct cy_dock_record *row, const struct cy_dock_action *request)
{
    switch (request->operation) {
    case CY_SEND:
        return start(row, request);
    case CY_WAIT:
        return pause_for_signal(row);
    case CY_NOTIFY:
        return signal_ready(row, request);
    case CY_COMPLETE:
        return complete(row, request);
    case CY_STOP:
        return stop(row, request);
    case CY_POST:
        return save(row, request);
    case CY_ACQUIRE:
        return borrow(row);
    case CY_RELEASE:
        return release(row);
    case CY_INSPECT:
        return CY_DOCK_ACCEPTED;
    case CY_REASSIGN:
        return reassign(row, request);
    case CY_RENEW:
        if (cy_cell_finished(row->stage))
            return CY_DOCK_ENDED;
        if (request->expiry <= request->now)
            return CY_DOCK_SEQUENCE;
        row->expiry = request->expiry;
        return CY_DOCK_ACCEPTED;
    case CY_REWIND:
        return rewind_item(row, request);
    default:
        return CY_DOCK_UNKNOWN;
    }
}
