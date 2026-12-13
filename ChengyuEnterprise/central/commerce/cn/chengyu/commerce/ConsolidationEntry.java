package cn.chengyu.commerce;

import java.math.BigDecimal;
import java.math.RoundingMode;
import java.sql.SQLException;
import java.util.Set;
import com.google.gson.*;
import static cn.chengyu.commerce.Fields.*;

/** Headquarters adjustments are separate from the original retail books. */
final class ConsolidationEntry {
    private final GroupLedger group;
    private final Ledger db;
    private final Fields input;

    private ConsolidationEntry(Ledger db,Fields input) throws SQLException {
        this.group=new GroupLedger(db,input);
        this.db=db;
        this.input=input;
    }

    static void configure(Directory service) {
        service.on("group/correction",(db,p)->new ConsolidationEntry(db,p).enter());
        service.on("group/post",(db,p)->new ConsolidationEntry(db,p).apply());
        service.on("group/discard",(db,p)->new ConsolidationEntry(db,p).withdraw());
        service.on("group/reverse",(db,p)->new ConsolidationEntry(db,p).reverse());
        service.on("group/ledger",ConsolidationEntry::entries);
        service.on("group/trial",ConsolidationEntry::trial);
    }

    private Fields item() throws SQLException {
        return db.need("合并调整项","SELECT * FROM tr_change WHERE id=? AND filing=? FOR UPDATE",
            input.required("change_id"),group.id);
    }

    private JsonObject enter() throws SQLException {
        group.require("received","accepted","reopened");
        String branch=input.required("branch");
        Fields original=db.need("报送网点","SELECT * FROM tr_outlet WHERE filing=? AND store_id=?",
            group.id,branch);
        String key=db.next("JE",input);
        String category=input.required("category");
        String currency=input.text("denomination",original.currency());
        String debit=input.required("debit");
        String credit=input.required("credit");
        String reason=input.required("reason");
        BigDecimal rate=currency.equals("CNY")?BigDecimal.ONE:
            input.decimal("rate",original.decimal("exchange_rate",BigDecimal.ONE));
        long local=input.amount("amount");
        BigDecimal value=BigDecimal.valueOf(local).multiply(rate);
        if ("JPY".equals(currency)) value=value.movePointRight(2);
        long cents=value.setScale(0,RoundingMode.HALF_UP).longValueExact();
        db.write("""
            INSERT INTO tr_change(id,filing,store_id,period,reason,category,created,author,account_debit,
              account_credit,effect,currency,local_amount,rate,state)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,'draft')
            """,key,group.id,branch,original.text("period"),reason,category,input.now(),input.user(),
            debit,credit,cents,currency,local,rate);
        group.log("prepare",key,reason,obj("amount",local,"currency",currency,"translated",cents));
        return group.view();
    }

    private JsonObject apply() throws SQLException {
        group.require("received","accepted","reopened");
        Fields row=item();
        if (!row.required("state").equals("draft")) throw new BusinessFault("请选取尚未入账的调整");
        db.write("UPDATE tr_change SET state='posted',changed=?,reviewer=? WHERE id=?",
            input.now(),input.user(),row.text("id"));
        db.write("UPDATE tr_return SET adjusted=adjusted+? WHERE id=?",row.amount("effect"),group.id);
        group.log("post",row.text("id"),input.text("memo"),row.all());
        return group.view();
    }

    private JsonObject withdraw() throws SQLException {
        Fields row=item();
        if (!row.required("state").equals("draft")) throw new BusinessFault("只能作废草稿");
        db.write("UPDATE tr_change SET state='cancelled',changed=?,reviewer=? WHERE id=?",
            input.now(),input.user(),row.text("id"));
        group.log("void",row.text("id"),input.required("reason"),row.all());
        return group.view();
    }

    private JsonObject reverse() throws SQLException {
        group.require("accepted","reopened");
        Fields row=item();
        if (!"posted".equals(row.text("state"))) throw new BusinessFault("请选取有效分录");
        String key=db.next("JE",input);
        String reason=input.required("reason");
        db.write("""
            INSERT INTO tr_change(id,filing,store_id,period,reason,category,created,author,account_debit,
             account_credit,effect,currency,local_amount,rate,state,changed,reviewer,reversal)
            SELECT ?,filing,store_id,period,?,category,?,?,account_debit,account_credit,
                   -effect,currency,-local_amount,rate,'posted',?,?,id FROM tr_change WHERE id=?
            """,key,reason,input.now(),input.user(),input.now(),input.user(),row.text("id"));
        db.write("UPDATE tr_change SET state='reversed',reversal=? WHERE id=?",key,row.text("id"));
        db.write("UPDATE tr_return SET adjusted=adjusted-? WHERE id=?",row.amount("effect"),group.id);
        group.log("reverse",key,reason,row.all());
        return group.view();
    }

    private static JsonObject entries(Ledger db,Fields input) throws SQLException {
        return new Search(input,"SELECT * FROM tr_change").equalsAll("period","filing","state","category")
            .equalsIf("branch","store_id").equalsIf("denomination","currency")
            .match("id","author","reviewer","category","reason","store_id")
            .page(db,"period DESC,created DESC,id DESC");
    }

    private static JsonArray trial(Ledger db,Fields input) throws SQLException {
        return new Search(input,"""
            SELECT account,SUM(debit) debit,SUM(credit) credit,SUM(debit-credit) balance FROM (
              SELECT store_id,period,filing,account_debit account,effect debit,0 credit
              FROM tr_change WHERE state='posted'
              UNION ALL
              SELECT store_id,period,filing,account_credit account,0 debit,effect credit
              FROM tr_change WHERE state='posted'
            ) j
            """).equalsIf("branch","store_id").equalsAll("period","filing","account")
            .group("account").list(db,"account");
    }
}
