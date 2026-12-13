package cn.chengyu.commerce.district;


import cn.chengyu.commerce.*;
import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;

import java.sql.SQLException;
import java.util.ArrayList;
import java.util.List;

import static cn.chengyu.commerce.Fields.obj;

final class AccountsView {
    static void configure(Directory routes) {
        routes.on("district/vouchers",AccountsView::vouchers);
        routes.on("district/voucher",AccountsView::voucher);
        routes.on("district/journal",AccountsView::journal);
        routes.on("district/trial",AccountsView::trial);
        routes.on("district/statements",AccountsView::daily);
        routes.on("district/account",AccountsView::account);
        routes.on("district/matching",AccountsView::matching);
    }

    static JsonObject vouchers(Ledger db,Fields args) throws SQLException {
        var period=Period.read(db,args);
        var q=period.within(args,"SELECT b.* FROM hc_book b","b");
        q.match("b.kind","b.state","b.operator","b.reference","b.source")
          .search("b.voucher","b.reference","b.memo");
        if (args.has("account")) {
            q.when("""
                EXISTS (SELECT 1 FROM hc_posting e WHERE e.run_id=b.run_id
                    AND e.voucher=b.voucher AND e.account=?)
                """,args.text("account"));
        }
        if (args.flag("active",false)) q.when("b.state<>'draft'");
        var page=q.page(db,"b.business_day DESC,b.recorded_at DESC,b.voucher DESC");
        page.add("totals",q.totals(db,"""
            count(*) AS vouchers,coalesce(sum(debit),0) AS debit,coalesce(sum(credit),0) AS credit,
            coalesce(sum(state='draft'),0) AS drafts,coalesce(sum(reversed_by IS NOT NULL),0) AS reversals
            """));
        return page;
    }

    static JsonObject voucher(Ledger db,Fields args) throws SQLException {
        String key=District.get(db,args,false).text("id"),id=args.required("voucher");
        Fields record=db.need("地区凭证","SELECT * FROM hc_book WHERE run_id=? AND voucher=?",key,id);
        record.put("lines",db.rows("""
            SELECT * FROM hc_posting WHERE run_id=? AND voucher=? ORDER BY position_no
            """,key,id));
        record.put("related",db.rows("""
            SELECT voucher,reference,business_day,kind,state,debit,credit FROM hc_book
            WHERE run_id=? AND voucher<>? AND (reference=? OR reversed_by=? OR voucher=?)
            ORDER BY business_day,recorded_at
            """,key,id,record.text("reference"),id,record.text("reversed_by")));
        record.put("history",db.rows("""
            SELECT sequence_no,origin,state,payload->>'$.status' AS original_state,handled_at
            FROM hc_event WHERE run_id=? AND kind='voucher' AND ref_no=? ORDER BY sequence_no
            """,key,id));
        return record.all();
    }

    static final String JOIN_BOOK="""
            FROM hc_posting p JOIN hc_book b ON b.run_id=p.run_id AND b.voucher=p.voucher
            """;

    static JsonObject journal(Ledger db,Fields args) throws SQLException {
        var period=Period.read(db,args);
        var q=period.within(args,"""
            SELECT b.business_day,b.recorded_at,b.kind,b.state,b.reference,b.source,b.operator,
                   p.*,p.debit-p.credit AS change_amount
            """+JOIN_BOOK,"b");
        q.match("p.account","p.voucher","p.dimension_name","p.counterpart","b.kind","b.reference",
                "b.state","b.source","b.operator");
        q.search("p.memo","b.reference","p.counterpart","b.voucher");
        if (!args.has("state")) q.when("b.state<>'draft'");
        if (args.has("prefix")) q.when("p.account LIKE ?",args.text("prefix")+"%");
        var page=q.page(db,"b.business_day,b.recorded_at,b.voucher,p.position_no");
        page.add("totals",q.totals(db,"""
            coalesce(sum(debit),0) AS debit,coalesce(sum(credit),0) AS credit,
            coalesce(sum(change_amount),0) AS net,count(distinct voucher) AS documents
            """));
        return page;
    }

    static JsonObject trial(Ledger db,Fields args) throws SQLException {
        var period=Period.read(db,args);
        String by=switch(args.text("group","account")) {
            case "source" -> "b.source";
            case "kind" -> "b.kind";
            case "dimension" -> "p.dimension_name";
            case "counterpart" -> "p.counterpart";
            default -> "p.account";
        };
        String select="""
            SELECT %s AS code,
                  sum(if(b.business_day<?,p.debit-p.credit,0)) AS opening,
                  sum(if(b.business_day>=?,p.debit,0)) AS debit,
                  sum(if(b.business_day>=?,p.credit,0)) AS credit,
                  sum(p.debit-p.credit) AS closing,
                  count(distinct if(b.business_day>=?,b.voucher,NULL)) AS documents
            """.formatted(by);
        var q=new Period.Query(args,select+JOIN_BOOK+"""
            WHERE b.run_id=? AND b.business_day<=? AND b.state<>'draft'
            """,period.from(),period.from(),period.from(),period.from(),period.run(),period.to());
        q.match("p.account","b.kind","b.source","p.dimension_name");
        if (args.has("prefix")) q.when("p.account LIKE ?",args.text("prefix")+"%");
        q.append("GROUP BY "+by+" ORDER BY code");
        JsonObject report=period.head();
        JsonArray rows=db.rows(q.sql(),q.args());
        long debit=0,credit=0,start=0,end=0;
        for (JsonElement el:rows) {
            Fields row=new Fields(el.getAsJsonObject());
            row.put("net",row.amount("debit")-row.amount("credit"));
            debit+=row.amount("debit");
            credit+=row.amount("credit");
            start+=row.amount("opening");
            end+=row.amount("closing");
        }
        report.add("items",rows);
        report.add("totals",obj("debit",debit,"credit",credit,"opening",start,"closing",end,"gap",debit-credit));
        return report;
    }

    static JsonObject daily(Ledger db,Fields args) throws SQLException {
        Period p=Period.read(db,args);
        var page=p.head();
        var rows=db.rows("""
            SELECT business_day,count(*) AS vouchers,sum(debit) AS debit,sum(credit) AS credit,
                   sum(state='draft') AS drafts,sum(debit-credit) AS gap,
                   sum(reversed_by IS NOT NULL) AS reversed
            FROM hc_book WHERE run_id=? AND business_day BETWEEN ? AND ? AND state<>'draft'
            GROUP BY business_day ORDER BY business_day
            """,p.values());
        page.add("items",rows);
        return page;
    }

    static JsonObject account(Ledger db,Fields args) throws SQLException {
        var span=Period.read(db,args);
        String account=args.required("account");
        long opening=db.number("SELECT coalesce(sum(p.debit-p.credit),0) "+JOIN_BOOK+"""
            WHERE b.run_id=? AND b.business_day<? AND b.state<>'draft' AND p.account=?
            """,span.run(),span.from(),account);
        var byDay=db.rows("""
            SELECT b.business_day,sum(p.debit) AS debit,sum(p.credit) AS credit,
                count(distinct b.voucher) AS documents
            """+JOIN_BOOK+"""
            WHERE b.run_id=? AND b.business_day BETWEEN ? AND ? AND b.state<>'draft' AND p.account=?
            GROUP BY b.business_day ORDER BY b.business_day
            """,span.run(),span.from(),span.to(),account);
        long balance=opening;
        for (JsonElement value:byDay) {
            Fields day=new Fields(value.getAsJsonObject());
            day.put("opening",balance);
            balance+=day.amount("debit")-day.amount("credit");
            day.put("closing",balance);
        }
        return obj("account",account,"from",span.from(),"to",span.to(),"opening",opening,
                "closing",balance,"items",byDay,"currency",span.currency());
    }

    static JsonObject matching(Ledger db,Fields args) throws SQLException {
        Period p=Period.read(db,args);
        var q=new Period.Query(args,"""
            SELECT t.source,t.kind,t.business_day,t.amount,coalesce(b.total,0) AS posted,
                   t.amount-coalesce(b.total,0) AS gap,b.documents
            FROM (
                SELECT ticket AS source,'sale' AS kind,business_day,net AS amount
                FROM hc_sale WHERE run_id=? AND business_day BETWEEN ? AND ?
                UNION ALL
                SELECT refund_no,'refund',business_day,-amount FROM hc_refund
                WHERE run_id=? AND business_day BETWEEN ? AND ?
            ) t LEFT JOIN (
                SELECT r.reference,sum(e.credit-e.debit) AS total,count(distinct r.voucher) AS documents
                FROM hc_book r JOIN hc_posting e ON e.run_id=r.run_id AND e.voucher=r.voucher
                WHERE r.run_id=? AND r.state<>'draft' AND e.account IN ('6001','2221')
                GROUP BY r.reference
            ) b ON b.reference=t.source WHERE 1=1
            """,p.run(),p.from(),p.to(),p.run(),p.from(),p.to(),p.run());
        q.match("t.source","t.kind");
        if (args.flag("differences",true)) q.when("t.amount<>coalesce(b.total,0)");
        return q.page(db,"abs(gap) DESC,t.business_day,t.source");
    }
}
