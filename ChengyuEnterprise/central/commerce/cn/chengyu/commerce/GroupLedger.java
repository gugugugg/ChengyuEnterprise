package cn.chengyu.commerce;

import com.google.gson.*;
import java.sql.SQLException;
import java.time.YearMonth;
import java.util.ArrayList;
import java.util.Set;
import static cn.chengyu.commerce.Fields.*;

/** Monthly group return. All control totals are stated in RMB minor units. */
public final class GroupLedger {
    final Ledger db;
    final Fields form;
    final Fields record;
    final String id;

    GroupLedger(Ledger db,Fields form) throws SQLException {
        this.db=db;
        this.form=form;
        id=form.required("id");
        record=db.need("集团报送单","SELECT * FROM tr_return WHERE id=? FOR UPDATE",id);
    }

    public static void configure(Directory service) {
        service.on("group/receive",GroupLedger::receive);
        service.on("group/list",GroupLedger::list);
        service.on("group/outlets",GroupLedger::outlets);
        service.on("group/totals",GroupLedger::totals);
        service.on("group/channel",GroupLedger::channels);
        service.on("group/view",(db,p)->new GroupLedger(db,p).view());
        service.on("group/compare",(db,p)->new GroupLedger(db,p).compare());
        service.on("group/answer",(db,p)->new GroupLedger(db,p).answer());
        service.on("group/approve",(db,p)->new GroupLedger(db,p).advance("accepted"));
        service.on("group/close",(db,p)->new GroupLedger(db,p).advance("closed"));
        service.on("group/open",(db,p)->new GroupLedger(db,p).advance("reopened"));
        service.on("group/reject",(db,p)->new GroupLedger(db,p).advance("rejected"));
        ConsolidationEntry.configure(service);
    }

    static JsonObject receive(Ledger db,Fields input) throws SQLException {
        String ref=input.required("client_ref");
        JsonObject prior=db.find("""
            SELECT id FROM tr_return WHERE client_ref=? AND state!='rejected'
            ORDER BY acquired DESC LIMIT 1
            """,ref);
        if (prior!=null) {
            input.put("id",prior.get("id"));
            return new GroupLedger(db,input).view();
        }
        String key=db.next("TR",input);
        String period=input.required("period");
        db.write("""
            INSERT INTO tr_return(id,client_ref,period,region,basis,acquired,author,state,shops,
             tickets,sales,refunds,net,tax,cost,margin,exchange_diff,memo)
            VALUES(?,?,?,?,?,?,?,'received',?,?,?,?,?,?,?,?,?,?)
            """,key,ref,period,input.required("region"),input.text("method"),input.now(),input.user(),
            input.items("outlets").size(),input.integer("tickets",0),input.amount("sales"),
            input.amount("credit"),input.amount("net"),input.amount("tax"),input.amount("cost"),
            input.amount("margin"),input.amount("difference"),input.text("note"));
        input.put("id",key);
        var receipt=new GroupLedger(db,input);
        var methods=new ArrayList<Object[]>();
        for (JsonElement item:input.items("outlets")) {
            Fields branch=new Fields(item.getAsJsonObject());
            receipt.saveStore(branch);
            for (var source:branch.items("channels")) {
                Fields row=new Fields(source.getAsJsonObject());
                methods.add(new Object[]{
                    branch.text("id"),key,branch.store(),period,row.text("method"),branch.currency(),
                    row.amount("tenders"),row.amount("credits"),row.amount("received"),
                    row.amount("change"),row.amount("paid_back"),row.amount("net"),row.amount("cny_net")
                });
            }
        }
        db.batch("""
            INSERT INTO tr_channel(register_id,filing,store_id,period,method,currency,tenders,
               credits,received,change_given,paid_back,net,cny_net) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,methods);
        receipt.log("receive",ref, input.text("note"),input.selection("month","shops","net").all());
        return receipt.compare();
    }

    private void saveStore(Fields row) throws SQLException {
        Fields shop=db.need("门店","SELECT * FROM branch WHERE id=?",row.store());
        db.write("""
            INSERT INTO tr_outlet(filing,store_id,register_id,period,region,rate_id,currency,revision,
              basis,exchange_rate,rate_date,business_date,tickets,credits,sales,refunds,net,tax,cost,
              cny_sales,cny_refunds,cny_net,cny_tax,cny_cost,confirmed_by,confirmation)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,id,row.store(),row.text("id"),row.text("month"),shop.text("region"),row.text("rate_id"),
            row.currency(),row.integer("revision",1),row.text("method"),row.text("exchange_rate"),
            row.text("rate_date"),row.text("cutoff"),row.amount("tickets"),row.amount("refund_count"),
            row.amount("sales"),row.amount("refunds"),row.amount("net"),row.amount("tax"),row.amount("cost"),
            row.amount("cny_sales"),row.amount("cny_refunds"),row.amount("cny_net"),row.amount("cny_tax"),
            row.amount("cny_cost"),row.text("confirmed_by"),row.text("confirmed_at"));
    }

    void require(String... choices) {
        if (!Set.of(choices).contains(record.text("state"))) throw new BusinessFault("请核实合并单的办理状态");
    }

    void log(String op,String ref,String reason,JsonElement data) throws SQLException {
        db.write("""
            INSERT INTO tr_log(filing,event_type,object_ref,posted_at,actor,memo,original)
            VALUES(?,?,?,?,?,?,?)
            """,id,op,ref,form.now(),form.user(),reason,data);
    }

    JsonArray outlets() throws SQLException {
        return db.rows("""
            SELECT o.*,b.name FROM tr_outlet o JOIN branch b ON o.store_id=b.id
            WHERE filing=? ORDER BY o.store_id
            """,id);
    }

    JsonObject view() throws SQLException {
        var header=db.need("合并报送单","SELECT * FROM tr_return WHERE id=?",id);
        header.put("outlets",outlets());
        header.put("channels",db.rows("SELECT * FROM tr_channel WHERE filing=? ORDER BY store_id,method",id));
        header.put("events",db.rows("SELECT * FROM tr_log WHERE filing=? ORDER BY seq",id));
        header.put("differences",db.rows("SELECT * FROM tr_review WHERE filing=? ORDER BY seq",id));
        header.put("open_count",db.number("SELECT COUNT(*) FROM tr_review WHERE filing=? AND resolution IS NULL",id));
        header.put("adjustments",db.rows("SELECT * FROM tr_change WHERE filing=? ORDER BY created,id",id));
        header.put("adjusted_margin",header.amount("margin")+header.amount("adjusted"));
        return header.all();
    }

    private void compare(String shop,String subject,String title,long declared,long indexed) throws SQLException {
        if (declared==indexed) return;
        JsonObject existing=db.find("""
            SELECT * FROM tr_review WHERE filing=? AND store_id=? AND subject=?
            ORDER BY seq DESC LIMIT 1
            """,id,shop,subject);
        if (existing!=null) {
            db.write("""
                UPDATE tr_review SET value_index=?,value_book=?,variance=? WHERE seq=?
                """,indexed,declared,declared-indexed,existing.get("seq"));
        } else {
            db.write("""
                INSERT INTO tr_review(filing,store_id,subject,issue,value_book,value_index,variance)
                VALUES(?,?,?,?,?,?,?)
                """,id,shop,subject,title,declared,indexed,declared-indexed);
        }
    }

    private void reconcile(Fields shop) throws SQLException {
        String code=shop.store();
        if (!shop.text("period").equals(record.text("period"))) {
            throw new BusinessFault("请在同一期间送报");
        }
        YearMonth month=YearMonth.parse(shop.text("period"));
        Fields measures=db.need("收银汇总","""
            SELECT COUNT(DISTINCT CASE WHEN kind='sale' THEN ref END) tickets,
                   COUNT(DISTINCT CASE WHEN kind='refund' THEN ref END) credits,
                   SUM(CASE WHEN kind='sale' THEN payload->>'$.net' ELSE 0 END) sales,
                   SUM(CASE WHEN kind='refund' THEN payload->>'$.amount' ELSE 0 END) refunds
              FROM ec_mirror WHERE store_id=? AND day BETWEEN ? AND ?
            """,code,month.atDay(1).toString(),shop.text("business_date"));
        compare(code,"orders","销售笔数",shop.amount("tickets"),measures.amount("tickets"));
        compare(code,"turnover","实销金额",shop.amount("sales"),measures.amount("sales"));
        compare(code,"refunds","退货金额",shop.amount("refunds"),measures.amount("refunds"));
        compare(code,"credits","退货笔数",shop.amount("credits"),measures.amount("credits"));
        long net=db.number("SELECT SUM(net) FROM tr_channel WHERE filing=? AND store_id=?",id,code);
        compare(code,"channels","渠道收款",shop.amount("net"),net);
        long others=db.number("""
            SELECT count(*) FROM tr_outlet o JOIN tr_return t ON o.filing=t.id
             WHERE o.store_id=? AND o.period=? AND o.filing<>? AND t.state IN ('accepted','closed')
            """,code,shop.text("period"),id);
        compare(code,"repeat","已接收门店月份重复",0,others);
    }

    private JsonObject compare() throws SQLException {
        require("received","reopened");
        db.write("DELETE FROM tr_review WHERE filing=? AND resolution IS NULL",id);
        for (JsonElement row:outlets()) reconcile(new Fields(row.getAsJsonObject()));
        log("review",id,form.text("reason"),null);
        return view();
    }

    private JsonObject answer() throws SQLException {
        require("received","reopened");
        long n=form.amount("seq");
        Fields review=db.need("待核对事项","SELECT * FROM tr_review WHERE seq=? AND filing=?",n,id);
        String choice=form.required("resolution");
        String rationale=form.required("reason");
        db.write("""
            UPDATE tr_review SET resolution=?,settled=?,author=?,rationale=?
            WHERE seq=? AND filing=?
            """,choice,form.now(),form.user(),rationale,n,id);
        log("answer",""+n,rationale,review.all());
        return view();
    }
    private JsonObject advance(String target) throws SQLException {
        String time=form.now();
        switch (target) {
            case "accepted" -> {
                require("received","reopened");
                if (db.number("SELECT COUNT(*) FROM tr_review WHERE filing=? AND resolution IS NULL",id)>0) {
                    throw new BusinessFault("请先回复差异事项");
                }
                db.write("UPDATE tr_return SET state='accepted',reviewed=?,reviewer=? WHERE id=?",
                    time,form.user(),id);
            }
            case "closed" -> {
                require("accepted");
                db.write("UPDATE tr_return SET state='closed',sealed=? WHERE id=?",time,id);
            }
            case "reopened" -> {
                require("closed","accepted");
                db.write("UPDATE tr_return SET state='reopened',sealed=NULL,memo=? WHERE id=?",
                    form.required("reason"),id);
            }
            case "rejected" -> {
                require("received","reopened");
                db.write("UPDATE tr_return SET state='rejected',returned=?,memo=? WHERE id=?",
                    time,form.required("reason"),id);
            }
            default -> throw new BusinessFault("请确认合并办理状态");
        }
        log(target,id,form.text("reason"),record.selection("state","net","margin").all());
        return view();
    }

    private static JsonObject list(Ledger db,Fields form) throws SQLException {
        return new Search(form,"SELECT * FROM tr_return").equalsAll("period","region","state","basis","client_ref")
             .match("id","client_ref","author","reviewer","memo").period("LEFT(acquired,10)")
             .page(db,"period DESC,acquired DESC,id DESC");
    }

    private static JsonObject outlets(Ledger db,Fields input) throws SQLException {
        return new Search(input,"""
            SELECT o.*,t.state,t.acquired,t.author,b.name FROM tr_outlet o
              JOIN tr_return t ON t.id=o.filing JOIN branch b ON b.id=o.store_id
            """).equalsIf("region","o.region").equalsIf("branch","o.store_id")
            .equalsIf("period","o.period").equalsIf("state","t.state").equalsIf("filing","o.filing")
            .equalsIf("register_id","o.register_id").match("o.register_id","o.filing","b.name")
            .page(db,"o.period DESC,o.store_id,t.acquired DESC");
    }

    private static JsonArray totals(Ledger db,Fields input) throws SQLException {
        String dimension=switch (input.text("dimension","region")) {
            case "currency" -> "o.currency";
            case "store" -> "o.store_id";
            case "month" -> "o.period";
            case "basis" -> "o.basis";
            default -> "o.region";
        };
        return new Search(input,"SELECT "+dimension+"""
             AS code,COUNT(DISTINCT o.store_id) shops,COUNT(DISTINCT o.filing) filings,
             SUM(o.tickets) tickets,SUM(o.credits) credits,SUM(o.cny_sales) sales,
             SUM(o.cny_refunds) refunds,SUM(o.cny_net) net,SUM(o.cny_cost) cost,
             SUM(o.cny_tax) tax,SUM(o.cny_net-o.cny_tax-o.cny_cost) margin
             FROM tr_outlet o JOIN tr_return f ON f.id=o.filing
            """).equalsIf("period","o.period").equalsIf("region","o.region").equalsIf("branch","o.store_id")
            .where("f.state IN ('accepted','closed')").period("o.period")
            .group(dimension).list(db,"code");
    }

    private static JsonArray channels(Ledger db,Fields input) throws SQLException {
        return new Search(input,"""
            SELECT c.period,c.method,c.currency,COUNT(DISTINCT c.store_id) shops,
              SUM(c.tenders) tenders,SUM(c.credits) credits,SUM(c.received) received,
              SUM(c.change_given) change_given,SUM(c.paid_back) paid_back,SUM(c.net) net,
              SUM(c.cny_net) cny_net
            FROM tr_channel c JOIN tr_return t ON c.filing=t.id JOIN branch b ON b.id=c.store_id
            """).equalsIf("period","c.period").equalsIf("region","b.region").equalsIf("branch","c.store_id")
            .equalsIf("method","c.method").where("t.state IN ('accepted','closed')")
            .group("c.period,c.method,c.currency").list(db,"c.period DESC,c.method,c.currency");
    }
}
