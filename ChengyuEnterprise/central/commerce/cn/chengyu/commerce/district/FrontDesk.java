package cn.chengyu.commerce.district;


import cn.chengyu.commerce.*;
import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;

import java.sql.SQLException;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import static cn.chengyu.commerce.Fields.obj;

/** 区域回查岗处理本店存根与跨店退回。 */
final class FrontDesk {
    static void configure(Directory routes) {
        routes.on("district/sales",FrontDesk::sales);
        routes.on("district/ticket",FrontDesk::ticket);
        routes.on("district/returns",FrontDesk::refunds);
        routes.on("district/refund",FrontDesk::refund);
        routes.on("district/tenders",FrontDesk::tenders);
        routes.on("district/takings",FrontDesk::takings);
        routes.on("district/daily",FrontDesk::daily);
        routes.on("district/turnover",FrontDesk::products);
        routes.on("district/visits",FrontDesk::visitTotals);
    }

    static JsonObject sales(Ledger db,Fields args) throws SQLException {
        Period span=Period.read(db,args);
        var q=span.within(args,"SELECT s.* FROM hc_sale s","s")
            .match("s.source","s.shift_no","s.operator","s.member_id")
            .search("s.ticket","s.member_id","s.operator");
        if (args.has("sku")) {
            q.when("""
                EXISTS (SELECT 1 FROM hc_sale_line l WHERE l.run_id=s.run_id
                        AND s.ticket=l.ticket AND l.sku=?)
                """,args.text("sku"));
        }
        if (args.has("method")) {
            q.when("""
                EXISTS (SELECT 1 FROM hc_cash c WHERE c.run_id=s.run_id
                        AND s.ticket=c.document AND c.method=?)
                """,args.text("method"));
        }
        switch (args.text("state","all")) {
            case "returned" -> q.when("s.refunded=s.net AND s.refunded>0");
            case "partial" -> q.when("s.refunded BETWEEN 1 AND s.net-1");
            case "paid" -> q.when("s.refunded=0");
        }
        JsonObject page=q.page(db,"s.business_day DESC,s.paid_at DESC,s.ticket DESC");
        page.add("totals",q.totals(db,"""
            count(*) AS tickets,coalesce(sum(gross),0) AS gross,coalesce(sum(discount),0) AS discount,
            coalesce(sum(net),0) AS sales,coalesce(sum(tax),0) AS tax,
            coalesce(sum(refunded),0) AS returned,coalesce(sum(net-refunded),0) AS remaining
            """));
        return page;
    }

    static JsonObject ticket(Ledger db,Fields args) throws SQLException {
        String run=District.get(db,args,false).text("id"),id=args.required("ticket");
        var record=db.need("区域营业存根","SELECT * FROM hc_sale WHERE run_id=? AND ticket=?",run,id);
        var rows=db.rows("""
            SELECT *,qty_milli-returned_milli AS balance_milli,net-returned AS balance
            FROM hc_sale_line WHERE run_id=? AND ticket=? ORDER BY position_no
            """,run,id);
        long cost=0;
        for (JsonElement raw:rows) {
            Fields line=new Fields(raw.getAsJsonObject());
            long value=Posting.cost(line.amount("cost"),line.amount("qty_milli"));
            line.put("cost_value",value);
            line.put("margin",line.amount("net")-line.amount("tax")-value);
            cost+=value;
        }
        record.put("cost",cost);
        record.put("margin",record.amount("ex_tax")-cost);
        record.put("lines",rows);
        record.put("payments",payments(db,run,id));
        record.put("refunds",db.rows("""
            SELECT refund_no,business_day,outlet,amount,tax,reason,issued FROM hc_refund
            WHERE run_id=? AND ticket=? ORDER BY issued,refund_no
            """,run,id));
        record.put("remaining",record.amount("net")-record.amount("refunded"));
        record.put("evidence",documents(db,run,id));
        return record.all();
    }

    static JsonObject refunds(Ledger db,Fields args) throws SQLException {
        var period=Period.read(db,args);
        var q=period.within(args,"SELECT r.* FROM hc_refund r","r")
                .match("r.ticket","r.outlet","r.sale_store","r.shift_no","r.member_id","r.operator",
                       "r.method","r.disposition","r.status")
                .search("r.refund_no","r.ticket","r.reason");
        if (args.flag("remote",false)) q.when("r.sale_store<>r.outlet");
        if (args.has("sku")) q.when("""
            EXISTS (SELECT 1 FROM hc_refund_line l WHERE r.run_id=l.run_id AND r.refund_no=l.refund_no
                    AND l.sku=?)
            """,args.text("sku"));
        var page=q.page(db,"r.business_day DESC,r.issued DESC,r.refund_no DESC");
        page.add("totals",q.totals(db,"""
            count(*) AS refunds,coalesce(sum(amount),0) AS amount,coalesce(sum(tax),0) AS tax,
            coalesce(sum(outlet<>sale_store),0) AS remote
            """));
        return page;
    }

    static JsonObject refund(Ledger db,Fields args) throws SQLException {
        String run=District.get(db,args,false).text("id"),id=args.required("refund_no");
        Fields record=db.need("区域退货凭单","SELECT * FROM hc_refund WHERE run_id=? AND refund_no=?",run,id);
        String ticket=record.text("ticket");
        record.put("lines",db.rows("""
            SELECT l.*,s.net AS sold_for,s.qty_milli AS sold_milli,s.rate
            FROM hc_refund_line l LEFT JOIN hc_sale_line s
              ON s.run_id=l.run_id AND s.ticket=? AND s.position_no=l.original
            WHERE l.run_id=? AND l.refund_no=? ORDER BY l.position_no
            """,ticket,run,id));
        record.put("sale",db.find("""
            SELECT ticket,business_day,store_id,net,refunded,source,operator
            FROM hc_sale WHERE run_id=? AND ticket=?
            """,run,ticket));
        record.put("payments",payments(db,run,id));
        record.put("evidence",documents(db,run,id));
        return record.all();
    }

    static JsonArray payments(Ledger db,String run,String document) throws SQLException {
        return db.rows("""
            SELECT position_no,method,reference,amount,net FROM hc_cash
            WHERE run_id=? AND document=? ORDER BY position_no
            """,run,document);
    }

    static JsonObject documents(Ledger db,String run,String source) throws SQLException {
        return obj("vouchers",db.rows("""
                    SELECT voucher,kind,state,debit,credit FROM hc_book
                    WHERE run_id=? AND reference=? ORDER BY voucher
                    """,run,source),
                "stock",db.rows("""
                    SELECT transfer_no,sku,kind,qty,lot,rate FROM hc_move
                    WHERE run_id=? AND source=? ORDER BY transfer_no
                    """,run,source),
                "club",db.rows("""
                    SELECT member_id,slip,operation,kind,amount,current_value FROM hc_club_entry
                    WHERE run_id=? AND reference=? ORDER BY slip
                    """,run,source));
    }

    static JsonObject tenders(Ledger db,Fields args) throws SQLException {
        Period span=Period.read(db,args);
        var q=span.within(args,"SELECT * FROM hc_cash")
                .match("shift_no","method","operation","reference","document")
                .search("reference","document");
        var page=q.page(db,"business_day DESC,document DESC,position_no");
        page.add("totals",q.totals(db,"""
            count(distinct document) AS documents,coalesce(sum(amount),0) AS received,
            coalesce(sum(amount-net),0) AS change_given,coalesce(sum(net),0) AS net
            """));
        return page;
    }

    static JsonObject takings(Ledger db,Fields args) throws SQLException {
        Period p=Period.read(db,args);
        var q=p.within(args,"""
            SELECT method,count(distinct document) AS documents,
                   sum(IF(operation='sale',amount,0)) AS gross,
                   sum(IF(operation='refund',-amount,0)) AS refunds,
                   sum(amount-net) AS change_given,sum(net) AS net
            FROM hc_cash
            """).match("shift_no","method").append("GROUP BY method ORDER BY method");
        JsonObject result=p.head();
        JsonArray entries=db.rows(q.sql(),q.args());
        long paid=0,returns=0,actual=0,change=0;
        for (JsonElement el:entries) {
            Fields row=new Fields(el.getAsJsonObject());
            paid+=row.amount("gross");
            returns+=row.amount("refunds");
            change+=row.amount("change_given");
            actual+=row.amount("net");
        }
        result.add("items",entries);
        result.add("totals",obj("received",paid,"refunds",returns,"change",change,"net",actual));
        return result;
    }

    static final class Day {
        long tickets,receipts,credit,refunds,discretionary,tax,returnedTax,paid,margin;
        String date;

        Day(String date) {this.date=date;}

        void add(Fields row) {
            tickets+=row.amount("tickets");
            receipts+=row.amount("sales");
            refunds+=row.amount("refunds");
            credit+=row.amount("credits");
            tax+=row.amount("tax");
            returnedTax+=row.amount("return_tax");
            discretionary+=row.amount("discount");
            paid+=row.amount("paid");
            margin+=row.amount("cost");
        }
        JsonObject export() {
            long net=receipts-refunds;
            return obj("day",date,"tickets",tickets,"sales",receipts,"discount",discretionary,
                "refunds",refunds,"credits",credit,"net",net,"tax",tax,"return_tax",returnedTax,
                "ex_tax",net-tax+returnedTax,"cost",margin,"gross_profit",net-tax+returnedTax-margin,
                "paid",paid,"unapplied",paid-net);
        }
    }

    static JsonObject daily(Ledger db,Fields args) throws SQLException {
        Period p=Period.read(db,args);
        Map<String,Day> days=new java.util.TreeMap<>();
        Day total=new Day("total");
        List<String> sources=List.of(
            """
            SELECT business_day,count(*) AS tickets,sum(net) AS sales,sum(discount) AS discount,
                  sum(tax) AS tax FROM hc_sale WHERE run_id=? AND business_day BETWEEN ? AND ?
            GROUP BY business_day""",
            """
            SELECT business_day,count(*) AS credits,sum(amount) AS refunds,sum(tax) AS return_tax
            FROM hc_refund WHERE run_id=? AND business_day BETWEEN ? AND ? GROUP BY business_day""",
            """
            SELECT business_day,sum(net) AS paid FROM hc_cash
            WHERE run_id=? AND business_day BETWEEN ? AND ? GROUP BY business_day""",
            """
            SELECT s.business_day,sum(round(l.cost*l.qty_milli/1000,0)) AS cost FROM hc_sale s
            JOIN hc_sale_line l ON l.run_id=s.run_id AND l.ticket=s.ticket
            WHERE s.run_id=? AND s.business_day BETWEEN ? AND ? GROUP BY s.business_day""",
            """
            SELECT r.business_day,-sum(round(l.cost*l.qty_milli/1000,0)) AS cost FROM hc_refund r
            JOIN hc_refund_line l ON r.run_id=l.run_id AND r.refund_no=l.refund_no
            WHERE r.run_id=? AND r.business_day BETWEEN ? AND ? GROUP BY r.business_day"""
        );
        for (String query:sources) {
            for (JsonElement element:db.rows(query,p.values())) {
                Fields amount=new Fields(element.getAsJsonObject());
                days.computeIfAbsent(amount.text("business_day"),Day::new).add(amount);
                total.add(amount);
            }
        }
        JsonObject reply=p.head();
        reply.add("items",Fields.json(days.values().stream().map(Day::export).toList()));
        reply.add("totals",total.export());
        return reply;
    }

    static JsonObject products(Ledger db,Fields args) throws SQLException {
        Period span=Period.read(db,args);
        String sql="""
            SELECT sku,max(article) AS name,sum(qty) AS units_milli,sum(value_sold) AS sales,
                   sum(refunded) AS refunds,sum(value_sold-refunded) AS net,sum(tax) AS tax,sum(cost) AS cost
            FROM (
             SELECT l.sku,l.product AS article,l.qty_milli AS qty,l.net AS value_sold,0 AS refunded,l.tax,
                    round(l.qty_milli*l.cost/1000,0) AS cost
             FROM hc_sale_line l JOIN hc_sale s ON s.run_id=l.run_id AND s.ticket=l.ticket
             WHERE s.run_id=? AND s.business_day BETWEEN ? AND ?
             UNION ALL
             SELECT d.sku,d.article,-d.qty_milli,0,d.amount,-d.tax,-round(d.qty_milli*d.cost/1000,0)
             FROM hc_refund_line d JOIN hc_refund r ON r.run_id=d.run_id AND r.refund_no=d.refund_no
             WHERE r.run_id=? AND r.business_day BETWEEN ? AND ?
            ) records WHERE 1=1
            """;
        var q=new Period.Query(args,sql,span.run(),span.from(),span.to(),span.run(),span.from(),span.to());
        q.match("sku").search("article","sku").append("GROUP BY sku");
        var page=q.page(db,"net DESC,sku");
        page.add("totals",q.totals(db,"sum(net) AS net,sum(cost) AS cost,sum(tax) AS tax"));
        return page;
    }

    static JsonObject visitTotals(Ledger db,Fields args) throws SQLException {
        Period period=Period.read(db,args);
        String dimension=switch (args.text("group","shift")) {
            case "clerk" -> "operator";
            case "member" -> "member_id";
            case "source" -> "source";
            default -> "shift_no";
        };
        var q=period.within(args,"SELECT "+dimension+"""
             AS code,count(*) AS tickets,sum(net) AS sales,sum(refunded) AS refunds,
                sum(net-refunded) AS retained,sum(discount) AS discount,sum(tax) AS tax,
                min(paid_at) AS first_time,max(paid_at) AS last_time
            FROM hc_sale
            """).match("operator","shift_no","member_id","source").append("GROUP BY "+dimension);
        return q.page(db,"retained DESC,code");
    }
}
