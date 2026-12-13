package cn.chengyu.commerce.district;


import cn.chengyu.commerce.*;

import java.sql.SQLException;
import java.util.ArrayList;
import java.util.List;

final class Club {
    private final List<Object[]> members=new ArrayList<>();
    private final List<Object[]> entries=new ArrayList<>();

    static String validate(Posting event) {
        Fields data=event.data();
        if ("client".equals(event.kind())) {
            if (data.amount("balance")<0) return "储值余额低于零";
            if (data.amount("points")<0) return "会员积分低于零";
        } else if (!data.has("member_id")) return "变动没有指定会员";
        return null;
    }

    void profile(Posting event) {
        Fields person=event.data();
        members.add(new Object[]{
            event.run(),event.number(),person.store(),person.text("name"),person.text("tier"),
            person.text("status"),person.currency(),person.amount("points"),person.amount("balance"),
            person.amount("points"),person.amount("balance"),person.amount("lifetime_visits"),
            person.amount("lifetime_spend"),person.text("last_sale"),event.seq()
        });
    }

    void movement(Posting event) {
        Fields record=event.data();
        entries.add(new Object[]{
            event.run(),event.kind(),event.number(),event.id(),record.text("member_id"),record.store(),
            event.day(),record.text("kind"),record.text("ref"),record.text("method"),record.text("currency"),
            record.amount("delta"),record.amount("balance"),record.text("expiry"),record.text("reason"),
            record.text("operator"),event.time()
        });
    }

    void write(Ledger db) throws SQLException {
        if (!members.isEmpty()) {
            db.batch("""
                INSERT INTO hc_member(run_id,member_id,home,name,tier,state,currency,opening_points,
                    opening_funds,points,funds,lifetime_visits,lifetime_spend,last_sale,last_number)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                ON DUPLICATE KEY UPDATE
                    points=values(points),funds=values(funds),name=values(name),tier=values(tier),
                    lifetime_visits=values(lifetime_visits),lifetime_spend=values(lifetime_spend),
                    state=values(state),last_sale=values(last_sale),last_number=values(last_number)
                """,members);
        }
        if (!entries.isEmpty()) {
            db.batch("""
                INSERT INTO hc_club_entry(run_id,operation,slip,event_id,member_id,store_id,business_day,
                    kind,reference,method,currency,amount,current_value,expiry,memo,operator,occurred)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                ON DUPLICATE KEY UPDATE event_id=values(event_id),memo=values(memo)
                """,entries);
        }
    }
}
