package cn.chengyu.commerce;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import java.sql.SQLException;
import static cn.chengyu.commerce.Fields.*;

public final class OrderBook {
    private final Ledger db;
    private final Fields fields;
    private final String id;
    private final OrderState state;

    private OrderBook(Ledger db, Fields row) {
        this.db = db;
        fields = row;
        id = fields.required("id");
        state = OrderState.of(fields.required("status"));
    }

    public static OrderBook lock(Ledger db, String id) throws SQLException {
        return new OrderBook(db,db.need("线上单据","SELECT * FROM ec_order WHERE id=? FOR UPDATE",id));
    }

    public static OrderBook view(Ledger db, String id) throws SQLException {
        return new OrderBook(db,db.need("线上单据","SELECT * FROM ec_order WHERE id=?",id));
    }

    public String id() { return id; }
    public String shop() { return fields.store(); }
    public Fields order() { return fields; }
    public OrderState state() { return state; }
    public boolean pickup() { return "pickup".equals(fields.text("delivery")); }
    public boolean isPaid() { return state.paid(); }
    public long net() { return fields.amount("net"); }
    public long due() { return net()-fields.amount("captured"); }
    public long refundable() { return fields.amount("captured")-fields.amount("refunded"); }
    public String warehouse() { return fields.text("warehouse_id"); }

    public JsonArray lines() throws SQLException {
        return db.rows("SELECT * FROM ec_line WHERE order_id=? ORDER BY position",id);
    }

    public Fields line(int index) throws SQLException {
        return db.need("订单明细","SELECT * FROM ec_line WHERE order_id=? AND position=?",id,index);
    }

    public JsonArray events() throws SQLException {
        return db.rows("SELECT * FROM ec_event WHERE order_id=? ORDER BY seq",id);
    }

    public JsonArray payments() throws SQLException {
        return db.rows("SELECT * FROM ec_receipt WHERE order_id=? ORDER BY created_at,id",id);
    }

    public JsonArray crates() throws SQLException {
        return db.rows("SELECT * FROM ec_crate WHERE order_id=? ORDER BY parcel_no",id);
    }

    public JsonObject detail() throws SQLException {
        JsonObject row=fields.all().deepCopy();
        row.add("lines",lines());
        row.add("events",events());
        row.add("payments",payments());
        row.add("parcels",crates());
        row.addProperty("receivable",due());
        row.addProperty("refundable",refundable());
        row.addProperty("status_label",state.label);
        if (pickup()) {
            row.add("pickup",db.find("SELECT * FROM ec_pickup WHERE order_id=?",id));
        }
        if (fields.has("slot_id")) {
            row.add("slot",db.find("SELECT * FROM ec_slot WHERE id=?",fields.text("slot_id")));
        }
        return row;
    }

    public void event(String action, Fields input, JsonObject data) throws SQLException {
        event(state,action,input,data);
    }

    public void event(OrderState next, String action, Fields input, JsonObject data) throws SQLException {
        db.write("""
            INSERT INTO ec_event(order_id,status,action,operator,workstation,created_at,reason,metadata)
            VALUES(?,?,?,?,?,?,?,?)
            """,id,next.key(),action,input.user(),input.store(),input.now(),input.text("reason"),data);
    }

    public void setState(OrderState next, Fields input, String action, JsonObject data) throws SQLException {
        String col=switch (next) {
            case PAID -> "paid_at";
            case PICKING -> "picked_at";
            case SHIPPED -> "shipped_at";
            case COMPLETED -> "completed_at";
            case CANCELLED -> "cancelled_at";
            case CREATED -> "created_at";
        };
        db.write("UPDATE ec_order SET status=?,changed_at=?,revision=revision+1,"+col+"=? WHERE id=?",
            next.key(),input.now(),input.now(),id);
        event(next,action,input,data);
    }

    public void clock(Fields input) throws SQLException {
        db.write("UPDATE ec_order SET revision=revision+1,changed_at=? WHERE id=?",input.now(),id);
    }

    public static JsonObject index(Ledger db, Fields input) throws SQLException {
        var listing=new Search(input, "SELECT * FROM ec_order");
        if (!input.flag("group",false)) listing.equalsIf("store_id","store_id");
        if (input.flag("active",false)) listing.where("status NOT IN ('completed','cancelled')");
        if (input.flag("debt",false)) listing.where("captured<net AND status<>'cancelled'");
        if (input.has("deadline")) listing.where("deadline<?",input.text("deadline"));
        return listing.equalsAll("channel","external_id","status","member_id","delivery","warehouse_id",
            "tracking","slot_id","district","phone")
            .period("order_day")
            .match("id","recipient","phone","external_id","tracking","member_id","note")
            .page(db,"created_at DESC,id DESC");
    }

    public static JsonObject experience(Ledger db, Fields args) throws SQLException {
        String member=args.required("member_id");
        JsonObject counts=db.find("""
            SELECT count(*) orders, SUM(status='cancelled') cancelled,
                   SUM(status='completed') completed,SUM(captured-refunded) actual,
                   MIN(created_at) first_purchase, MAX(created_at) latest_purchase
              FROM ec_order WHERE member_id=? AND store_id=?
            """,member,args.store());
        JsonArray favourites=db.rows("""
            SELECT b.sku,MAX(b.name) name,SUM(b.qty_milli-b.returned_milli) qty_milli,
                   SUM(b.net-b.refunded) spent,COUNT(distinct b.order_id) visits
              FROM ec_line b JOIN ec_order o ON o.id=b.order_id
             WHERE o.member_id=? AND o.store_id=? AND o.status='completed'
             GROUP BY b.sku ORDER BY spent DESC,b.sku LIMIT 20
            """,member,args.store());
        JsonArray addresses=db.rows("""
            SELECT recipient,phone,address,district,postcode,MAX(id) reference,COUNT(*) frequency
              FROM ec_order WHERE store_id=? AND member_id=? AND delivery='delivery'
             GROUP BY recipient,phone,address,district,postcode
             ORDER BY frequency DESC,reference DESC LIMIT 10
            """,args.store(),member);
        return obj("member_id",member,"store_id",args.store(),"totals",counts,
            "favourites",favourites,"addresses",addresses);
    }

    public static JsonObject backlog(Ledger db, Fields args) throws SQLException {
        var date=args.text("date",args.today());
        var byState=db.rows("""
            SELECT status,COUNT(*) AS entries,SUM(net) sales,SUM(captured) paid,SUM(refunded) returns_total
              FROM ec_order WHERE store_id=? AND order_day=? GROUP BY status ORDER BY status
            """,args.store(),date);
        var over=db.rows("""
            SELECT id,deadline,recipient,delivery,net,currency FROM ec_order
            WHERE store_id=? AND deadline<=? AND status='created' ORDER BY deadline,id
            """,args.store(),args.now());
        var idle=db.rows("""
            SELECT o.id,o.recipient,o.phone,o.paid_at,o.delivery,o.warehouse_id,
               COALESCE(SUM(l.qty_milli),0) qty_milli,COUNT(l.position) items
            FROM ec_order o JOIN ec_line l ON l.order_id=o.id
            WHERE o.store_id=? AND o.status='paid'
            GROUP BY o.id ORDER BY o.paid_at,o.id
            """,args.store());
        var waiting=db.rows("""
            SELECT o.id,o.recipient,o.phone,o.picked_at,o.delivery,
                   COUNT(c.id) crates,SUM(c.weight_grams) grams
              FROM ec_order o LEFT JOIN ec_crate c ON c.order_id=o.id
             WHERE o.store_id=? AND o.status='picking'
             GROUP BY o.id ORDER BY o.picked_at,o.id
            """,args.store());
        return obj("date",date,"store_id",args.store(),"states",byState,"expired",over,
            "to_pick",idle,"to_ship",waiting);
    }
}
