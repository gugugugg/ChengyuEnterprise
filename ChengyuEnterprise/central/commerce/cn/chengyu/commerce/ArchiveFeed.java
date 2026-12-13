package cn.chengyu.commerce;

import com.google.gson.JsonArray;
import com.google.gson.JsonObject;
import java.sql.SQLException;
import java.util.ArrayList;
import static cn.chengyu.commerce.Fields.*;

/** 区域开业存根，按账册接收。每本同时保留收银索引和营业日汇总。 */
public final class ArchiveFeed {
    public static void configure(Directory methods) {
        methods.on("archive/accept", ArchiveFeed::receive);
        methods.on("archive/books", ArchiveFeed::books);
        methods.on("archive/daily", ArchiveFeed::daily);
        methods.on("archive/amounts", ArchiveFeed::amounts);
        methods.on("archive/status", ArchiveFeed::status);
        methods.on("archive/find", ArchiveFeed::find);
        methods.on("archive/check", ArchiveFeed::reconcile);
    }

    private static String key(Fields form) {
        return form.required("book_id");
    }

    private static final String LINE = """
        INSERT INTO ec_mirror(id,store_id,kind,ref,day,local_revision,envelope,payload,arrived)
        VALUES(?,?,?,?,?,?,?,?,?)
        """;
    private static final String DAILY = """
        INSERT INTO audit_counter(book_id,store_id,business_date,currency,clerk,customers,members,
              tickets,refund_count,gross,sales,refunds,tax,cost,cash,card,wallet,weather,units,returned)
        VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """;

    static JsonObject receive(Ledger db, Fields input) throws SQLException {
        var code = key(input);
        var current = db.find("SELECT * FROM audit_book WHERE id=?",code);
        if (current!=null) return current;
        var sums = new ArrayList<Object[]>();
        var lines = new ArrayList<Object[]>();
        var outlets = new java.util.LinkedHashSet<String>();
        for (var value:input.items("days")) {
            var d = new Fields(value.getAsJsonObject());
            outlets.add(d.store());
            sums.add(new Object[]{
                code,d.store(),d.required("business_date"),d.currency(),d.text("general_shift"),
                d.amount("visits"),d.amount("members"),d.amount("tickets"),d.amount("refund_count"),
                d.amount("gross"),d.amount("sales"),d.amount("refunds"),d.amount("tax"),
                d.amount("cost"),d.amount("cash"),d.amount("card"),d.amount("wallet"),d.text("weather"),
                d.amount("sale_milli"),d.amount("return_milli")
            });
        }
        long debit = 0;
        long credit = 0;
        int tickets = 0;
        int returns = 0;
        for (var value:input.items("items")) {
            var line = new Fields(value.getAsJsonObject());
            String reference = line.required("id");
            String kind = line.has("order_id") ? "refund":"sale";
            if (kind.equals("sale")) {
                debit += line.amount("net");
                tickets++;
            } else {
                credit += line.amount("amount");
                returns++;
            }
            lines.add(new Object[]{
                "H"+reference,line.store(),kind,reference,line.required("business_date"),
                0,code,line.all(),line.text("created_at")
            });
        }
        db.batch(DAILY,sums);
        db.batch(LINE,lines);
        db.write("""
            INSERT INTO audit_book(id,warehouse_id,period,stamp,author,stores,tickets,refunds,
                                   debit,credit,currency)
              VALUES(?,?,?,?,?,?,?,?,?,?,?)
            """,code,input.required("warehouse_id"),input.required("period"),input.now(),
            input.user(),outlets.size(),tickets,returns,debit,credit,input.currency());
        return db.need("区域开账","SELECT * FROM audit_book WHERE id=?",code).all();
    }

    static JsonObject books(Ledger db, Fields input) throws SQLException {
        return new Search(input,"SELECT *,debit-credit AS net FROM audit_book")
            .equalsAll("period","currency","warehouse_id").page(db,"period DESC,id");
    }

    static JsonObject daily(Ledger db, Fields input) throws SQLException {
        return new Search(input,"SELECT *,sales-refunds AS net FROM audit_counter")
            .equalsAll("store_id","book_id","currency","weather")
            .period("business_date").page(db,"business_date DESC,store_id");
    }

    static JsonArray amounts(Ledger db, Fields input) throws SQLException {
        var query = new Search(input,"""
            SELECT store_id,currency,date_format(business_date,'%Y-%m') AS period,
                  COUNT(*) AS days,SUM(tickets) AS tickets,SUM(refund_count) AS return_count,
                  SUM(sales) AS sales,SUM(refunds) AS refunds,SUM(sales-refunds) AS net,
                  SUM(tax) AS sales_tax,SUM(cost) AS cost,SUM(units-returned) AS sold,
                  SUM(members) AS members,SUM(customers) AS traffic,SUM(card) AS card,
                  SUM(cash) AS cash,SUM(wallet) AS wallet
              FROM audit_counter
            """);
        return query.equalsAll("store_id","currency").period("business_date")
                .group("store_id,currency,date_format(business_date,'%Y-%m')").list(db,"period,store_id");
    }

    static JsonObject status(Ledger db, Fields input) throws SQLException {
        return db.find("""
            SELECT COUNT(*) AS books,MIN(period) AS start,MAX(period) AS finish,
              SUM(tickets) AS tickets,SUM(refunds) AS refunds,SUM(stores) AS periods,
              (SELECT count(DISTINCT store_id) FROM audit_counter) AS branches
            FROM audit_book
            """);
    }

    static JsonObject find(Ledger db, Fields input) throws SQLException {
        var book = db.need("营业存根","SELECT * FROM audit_book WHERE id=?",key(input));
        book.put("days",db.rows("""
            SELECT * FROM audit_counter WHERE book_id=? ORDER BY store_id,business_date
            """,key(input)));
        book.put("shops",db.rows("""
            SELECT store_id,SUM(sales) AS sales,SUM(refunds) AS refunds,SUM(cost) AS cost,
                   SUM(sales-refunds) AS net FROM audit_counter WHERE book_id=? GROUP BY store_id
            """,key(input)));
        return book.all();
    }

    static JsonArray reconcile(Ledger db, Fields input) throws SQLException {
        return db.rows("""
            SELECT b.id,b.warehouse_id,b.period,b.currency,b.tickets,b.refunds,b.debit-b.credit AS registered,
                   SUM(d.sales-d.refunds) AS ledger,SUM(d.cash+d.card+d.wallet) AS bank,
                   SUM(d.sales-d.refunds)-b.debit+b.credit AS difference,
                   SUM(d.tickets)-b.tickets AS ticket_gap,SUM(d.refund_count)-b.refunds AS return_gap
            FROM audit_book b JOIN audit_counter d ON d.book_id=b.id
            GROUP BY b.id,b.warehouse_id,b.period,b.currency,b.tickets,b.refunds,b.debit,b.credit
            ORDER BY b.period,b.warehouse_id
            """);
    }
}
