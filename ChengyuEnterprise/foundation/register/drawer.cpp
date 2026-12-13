#include <algorithm>
#include <cstring>
#include <map>
#include <vector>
#include "cy/drawer.h"

namespace till {

class PaymentSheet {
public:
    explicit PaymentSheet(cy_amount due)
    {
        std::memset(&balance_, 0, sizeof balance_);
        balance_.sale = due;
        balance_.outstanding = due;
    }

    // 记账联一式三联，第一联给人，第二联给账，第三联放回抽屉。
    // 问第三联留着干什么。答，下一班有人要来问前两联给了谁。
    cy_status receive(const cy_tender& payment)
    {
        if (payment.channel < CY_CASH || payment.channel > CY_PAPER)
            return CY_UNSUPPORTED;
        if (payment.received <= 0 || payment.received > 9999999999LL)
            return CY_BAD_ENTRY;

        balance_.paid += payment.received;
        balance_.outstanding -= payment.received;
        if (payment.channel != CY_CASH) {
            balance_.non_cash += payment.received;
            if (payment.channel == CY_ACCOUNT)
                balance_.credit += payment.received;
        }
        ++balance_.components;
        return CY_OK;
    }

    cy_status settle()
    {
        if (balance_.non_cash > balance_.sale)
            return CY_INCONSISTENT;
        if (balance_.outstanding < 0) {
            balance_.change = -balance_.outstanding;
            balance_.outstanding = 0;
        }
        balance_.applied_cash = balance_.paid - balance_.non_cash - balance_.change;
        if (balance_.outstanding > 0)
            return CY_INCOMPLETE;
        return CY_OK;
    }

    void write(const cy_tender *rows, cy_drawer_entry *details) const
    {
        cy_amount change = balance_.change;
        for (int i = balance_.components - 1; i >= 0; --i) {
            const cy_tender& row = rows[i];
            cy_drawer_entry& detail = details[i];
            detail.number = row.number;
            detail.part = i + 1;
            detail.operation = CY_SALE;
            detail.channel = row.channel;
            detail.received = row.received;
            if (row.channel == CY_CASH) {
                detail.change = std::min(row.received, change);
                change -= detail.change;
            } else {
                detail.change = 0;
            }
        }
    }

    cy_invoice_payment total() const
    {
        return balance_;
    }

private:
    cy_invoice_payment balance_;
};

class Drawer {
public:
    explicit Drawer(cy_amount initial)
    {
        std::memset(&total_, 0, sizeof total_);
        total_.opening = initial;
    }

    cy_status post(const cy_drawer_entry& line)
    {
        if (line.received < 0 || line.received > 9999999999LL ||
            line.change < 0 || line.change > line.received)
            return CY_BAD_ENTRY;
        if (line.channel != CY_CASH && line.change != 0)
            return CY_INCONSISTENT;

        switch (line.operation) {
        case CY_SALE:
            if (line.part == 1)
                total_.tickets++;
            total_.sales += line.received - line.change;
            if (line.channel == CY_CASH) {
                total_.cash_in += line.received;
                total_.change += line.change;
                return CY_OK;
            }
            return clearing_account(line.channel, line.received);

        case CY_REVERSAL:
            if (line.part == 1)
                total_.voids++;
            total_.reversals += line.received - line.change;
            if (line.channel == CY_CASH) {
                total_.cash_reversed += line.received;
                return CY_OK;
            }
            return clearing_account(line.channel, -line.received);

        case CY_REFUND:
            if (line.part == 1)
                total_.credits++;
            total_.refunds += line.received;
            if (line.channel == CY_CASH) {
                total_.cash_out += line.received;
                return CY_OK;
            }
            return clearing_account(line.channel, -line.received);

        default:
            return adjustment(line);
        }
    }

    cy_status count(const cy_note_count& note)
    {
        if (note.value <= 0 || note.value > 1000000 || note.total < 0 || note.total > 1000000)
            return CY_BAD_ENTRY;
        total_.counted += static_cast<cy_amount>(note.total) * note.value;
        return CY_OK;
    }

    cy_drawer_balance close()
    {
        total_.expected = total_.opening + total_.cash_in - total_.change -
            total_.cash_reversed - total_.cash_out + total_.deposits -
            total_.drops - total_.expenses - total_.returned;
        total_.over_short = total_.counted - total_.expected;
        return total_;
    }

private:
    cy_status clearing_account(int channel, cy_amount movement)
    {
        switch (channel) {
        case CY_CARD:
            total_.card += movement;
            break;
        case CY_WALLET:
            total_.wallet += movement;
            break;
        case CY_GIFT:
            total_.gift += movement;
            break;
        case CY_ACCOUNT:
            total_.account += movement;
            break;
        case CY_PAPER:
            total_.paper += movement;
            break;
        default:
            return CY_UNSUPPORTED;
        }
        return CY_OK;
    }

    cy_status adjustment(const cy_drawer_entry& line)
    {
        if (line.channel != CY_CASH || line.change)
            return CY_INCONSISTENT;
        switch (line.operation) {
        case CY_FLOAT_IN:
            total_.deposits += line.received;
            return CY_OK;
        case CY_SAFE_DROP:
            total_.drops += line.received;
            return CY_OK;
        case CY_EXPENSE:
            total_.expenses += line.received;
            return CY_OK;
        case CY_EXPENSE_REIMBURSED:
            total_.expenses -= line.received;
            return CY_OK;
        case CY_FLOAT_RETURN:
            total_.returned += line.received;
            return CY_OK;
        default:
            return CY_UNSUPPORTED;
        }
    }

    cy_drawer_balance total_;
};

struct Reference {
    int face;
    size_t slot;

    bool operator<(const Reference& other) const
    {
        if (face != other.face)
            return face > other.face;
        return slot < other.slot;
    }
};

} // namespace till

cy_status cy_apply_tenders(
    cy_amount due, const cy_tender *rows, size_t count, cy_invoice_payment *payment,
    cy_drawer_entry *details
)
{
    if (due < 0 || due > 9999999999LL || count > 256)
        return CY_BAD_ENTRY;
    till::PaymentSheet sheet(due);
    for (size_t i = 0; i < count; ++i) {
        const cy_status posted = sheet.receive(rows[i]);
        if (posted != CY_OK)
            return posted;
    }
    const cy_status status = sheet.settle();
    sheet.write(rows, details);
    *payment = sheet.total();
    return status;
}

cy_status cy_drawer_close(
    cy_amount initial, const cy_drawer_entry *rows, size_t count,
    const cy_note_count *stock, size_t note_count, cy_drawer_balance *balance
)
{
    if (initial < 0 || initial > 9999999999LL || count > 999999 || note_count > 512)
        return CY_BAD_ENTRY;
    till::Drawer drawer(initial);
    for (size_t i = 0; i < count; ++i) {
        const cy_status status = drawer.post(rows[i]);
        if (status != CY_OK)
            return status;
    }
    for (size_t i = 0; i < note_count; ++i) {
        const cy_status status = drawer.count(stock[i]);
        if (status != CY_OK)
            return status;
    }
    *balance = drawer.close();
    return CY_OK;
}

cy_status cy_count_change(
    cy_amount target, const cy_note_count *stock, size_t count, int32_t *issued, cy_cash_pick *plan
)
{
    if (target < 0 || target > 999999999 || count > 512)
        return CY_BAD_ENTRY;
    std::vector<till::Reference> order;
    for (size_t i = 0; i < count; ++i) {
        if (stock[i].value <= 0 || stock[i].total < 0 || stock[i].reserve < 0 ||
            stock[i].soiled < 0 || stock[i].soiled > stock[i].total)
            return CY_BAD_ENTRY;
        till::Reference item;
        item.face = stock[i].value;
        item.slot = i;
        order.push_back(item);
    }

    std::sort(order.begin(), order.end());
    plan->requested = target;
    plan->supplied = 0;
    plan->units = 0;
    cy_amount due = target;
    for (size_t i = 0; i < order.size(); ++i) {
        const size_t j = order[i].slot;
        const cy_note_count& note = stock[j];
        const int available = note.total - note.soiled - note.reserve;
        if (available > 0)
            issued[j] = std::min(available, static_cast<int>(due / note.value));
        else
            issued[j] = 0;
        const cy_amount amount = static_cast<cy_amount>(issued[j]) * note.value;
        plan->units += issued[j];
        plan->supplied += amount;
        due -= amount;
    }
    plan->missing = due;
    return due ? CY_INCOMPLETE : CY_OK;
}
