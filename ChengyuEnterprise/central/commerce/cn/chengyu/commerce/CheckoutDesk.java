package cn.chengyu.commerce;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import java.sql.SQLException;
import java.util.Set;
import java.util.TreeMap;
import static cn.chengyu.commerce.Fields.*;

public final class CheckoutDesk {
    private static final Set<String> METHODS=Set.of("card","wallet","cash","gift","balance");
    private final Ledger db;
    private final OrderBook doc;
    private final Fields form;

    CheckoutDesk(Ledger db, OrderBook doc, Fields form) {
        this.db=db;
        this.doc=doc;
        this.form=form;
    }

    private String receipt(String kind, String method, long amount, String reference,
                           String previous, String state) throws SQLException {
        String id = db.next("WA",form);
        db.write("""
           INSERT INTO ec_receipt(id,order_id,action,method,currency,amount,reference,origin,
                merchant,state,business_date,created_at,authorised_at,operator)
           VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)
           """,id,doc.id(),kind,method,form.currency(),amount,reference==null?id:reference,
           previous,form.text("merchant",doc.shop()),state,form.today(),form.now(),
           "accepted".equals(state)?form.now():null,form.user());
        return id;
    }

    private JsonObject posting(Fields line) throws SQLException {
        String method=line.text("method","wallet");
        if (!METHODS.contains(method)) throw new BusinessFault(400,"线上收款方式无效");
        long amount=line.amount("amount",doc.due());
        if (amount<0) throw new BusinessFault("支付额度不能为负");
        String id=receipt("sale",method,amount,line.text("reference"),null,"accepted");
        return obj("id",id,"amount",amount,"method",method);
    }

    public JsonObject capture() throws SQLException {
        JsonArray entries=form.items("payments").deepCopy();
        if (entries.isEmpty()) entries.add(form.selection("amount","method","reference").all());
        var booked=new JsonArray();
        long collected=0;
        for (var row : entries) {
            JsonObject result=posting(new Fields(row.getAsJsonObject()));
            collected+=result.get("amount").getAsLong();
            booked.add(result);
        }
        if (collected!=doc.due()) throw new BusinessFault("线上实收必须与订单待收一致");
        db.write("UPDATE ec_order SET captured=captured+? WHERE id=?",collected,doc.id());
        return obj("paid",collected,"receipts",booked);
    }

    public JsonObject returnMoney(long sum, String cause) throws SQLException {
        long remaining=sum;
        if (remaining<0 || remaining>doc.refundable()) throw new BusinessFault("退款超出可用额度");
        var sources=db.rows("""
            SELECT r.*,r.amount+COALESCE((
                SELECT SUM(other.amount) FROM ec_receipt other
                 WHERE other.origin=r.id AND other.state='accepted'
            ),0) available
            FROM ec_receipt r WHERE r.order_id=? AND r.action='sale' AND r.state='accepted'
            ORDER BY r.created_at,r.id
            """,doc.id());
        var entries=new JsonArray();
        for (JsonElement row : sources) {
            if (remaining==0) break;
            Fields source=new Fields(row.getAsJsonObject());
            long part=Math.min(remaining,source.amount("available"));
            if (part<=0) continue;
            String id=receipt(cause,source.text("method"),-part,form.text("reference"),
                source.text("id"),"accepted");
            entries.add(obj("id",id,"amount",part,"method",source.text("method"),"original",source.text("id")));
            remaining-=part;
        }
        if (remaining>0) throw new BusinessFault("原支付凭据中可退款不足");
        db.write("UPDATE ec_order SET refunded=refunded+? WHERE id=?",sum,doc.id());
        return obj("refunded",sum,"receipts",entries);
    }

    public static JsonObject index(Ledger db, Fields form) throws SQLException {
        return new Search(form,"""
            SELECT r.*,o.store_id,o.recipient,o.channel,o.status FROM ec_receipt r
            JOIN ec_order o ON o.id=r.order_id
            """).equalsIf("store_id","o.store_id").equalsIf("method","r.method")
            .equalsIf("order_id","r.order_id").equalsIf("state","r.state")
            .equalsIf("action","r.action").equalsIf("batch_id","r.batch_id")
            .match("r.id","r.order_id","r.reference","o.recipient").period("r.business_date")
            .page(db,"r.created_at DESC,r.id DESC");
    }

    public static JsonObject collection(Ledger db, Fields form) throws SQLException {
        JsonArray rows=new Search(form,"""
            SELECT o.store_id,r.method,r.currency,COUNT(*) receipts,
                   SUM(r.amount) net,SUM(IF(r.amount>0,r.amount,0)) sales,
                   -SUM(IF(r.amount<0,r.amount,0)) refunds,
                   SUM(r.action='cancel') cancellations
              FROM ec_receipt r JOIN ec_order o ON o.id=r.order_id
            """)
            .equalsIf("store_id","o.store_id").equalsIf("channel","o.channel")
            .period("r.business_date").where("r.state='accepted'")
            .group("o.store_id,r.method,r.currency")
            .list(db,"o.store_id,r.method");
        long sum=0;
        for (var line:rows) sum+=line.getAsJsonObject().get("net").getAsLong();
        var outstanding=db.rows("""
            SELECT id,net,captured,refunded,created_at,recipient FROM ec_order
             WHERE store_id=? AND order_day=? AND status IN ('created','paid') AND captured<net
             ORDER BY created_at,id
            """,form.store(),form.text("date",form.today()));
        return obj("rows",rows,"net",sum,"currency",form.currency(),"outstanding",outstanding);
    }

    public static JsonObject cut(Ledger db, Fields form) throws SQLException {
        String day=form.text("date",form.today());
        String method=form.required("method");
        String batch=db.next("WR",form);
        int count=db.write("""
            UPDATE ec_receipt r JOIN ec_order o ON r.order_id=o.id
               SET r.batch_id=?,r.settled_at=?
             WHERE r.state='accepted' AND o.store_id=? AND r.method=?
               AND r.batch_id IS NULL AND r.business_date<=?
            """,batch,form.now(),form.store(),method,day);
        if (count==0) throw new BusinessFault("当期线上收单已结清");
        return db.find("""
            SELECT batch_id,method,MIN(business_date) first_day,MAX(business_date) last_day,
                   COUNT(*) receipts,COUNT(DISTINCT order_id) orders,SUM(amount) net,MAX(currency) currency
              FROM ec_receipt WHERE batch_id=? GROUP BY batch_id,method
            """,batch);
    }
}
