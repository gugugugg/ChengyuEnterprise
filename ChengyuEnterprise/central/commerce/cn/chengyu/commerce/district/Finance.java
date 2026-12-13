package cn.chengyu.commerce.district;


import cn.chengyu.commerce.*;
import com.google.gson.JsonElement;

import java.sql.SQLException;
import java.util.ArrayList;
import java.util.List;

final class Finance {
    private final List<Object[]> vouchers=new ArrayList<>();
    private final List<Object[]> lines=new ArrayList<>();

    static String validate(Posting event) {
        long debit=event.sum("lines","debit");
        long credit=event.sum("lines","credit");
        if (debit!=credit) return "原单借贷不平";
        if (debit!=event.data().amount("total")) return "凭证汇总与明细金额不同";
        for (JsonElement line:event.data().items("lines"))
            if (!new Fields(line.getAsJsonObject()).has("account")) return "会计分录未填科目";
        return null;
    }

    void accept(Posting event) {
        Fields head=event.data();
        vouchers.add(new Object[]{
            event.run(),event.number(),event.id(),event.seq(),event.day(),head.store(),head.text("kind"),
            head.text("ref"),head.currency(),head.text("memo"),head.text("operator"),head.text("status"),
            head.text("reversed_by"),event.sum("lines","debit"),event.sum("lines","credit"),
            head.text("origin"),event.time()
        });
        for (JsonElement value:head.items("lines")) {
            Fields line=new Fields(value.getAsJsonObject());
            lines.add(new Object[]{
                event.run(),event.number(),line.amount("position"),line.text("account"),
                line.amount("debit"),line.amount("credit"),line.text("dimension"),
                line.text("memo"),line.text("counterpart")
            });
        }
    }

    void write(Ledger db) throws SQLException {
        if (vouchers.isEmpty()) return;
        db.batch("""
            INSERT INTO hc_book(run_id,voucher,event_id,sequence_no,business_day,store_id,kind,reference,
                currency,memo,operator,state,reversed_by,debit,credit,source,recorded_at)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            ON DUPLICATE KEY UPDATE event_id=values(event_id),sequence_no=values(sequence_no),
                state=values(state),reversed_by=values(reversed_by),memo=values(memo),
                debit=values(debit),credit=values(credit)
            """,vouchers);
        db.batch("""
            INSERT INTO hc_posting(run_id,voucher,position_no,account,debit,credit,dimension_name,
                memo,counterpart) VALUES (?,?,?,?,?,?,?,?,?)
            ON DUPLICATE KEY UPDATE account=values(account),debit=values(debit),credit=values(credit),
                dimension_name=values(dimension_name),memo=values(memo),counterpart=values(counterpart)
            """,lines);
    }
}
