package cn.chengyu.commerce;

import cn.chengyu.link.StoreTicket;
import com.google.gson.*;
import java.sql.SQLException;
import java.time.OffsetDateTime;
import java.util.ArrayList;
import java.util.Set;
import static cn.chengyu.commerce.Fields.*;

public final class OrderEntry {
    private static final Set<String> MODES=Set.of("pickup","delivery");
    private final Ledger db;
    private final Fields input;

    public OrderEntry(Ledger db, Fields input) {
        this.db=db;
        this.input=input;
    }

    private String existing() throws SQLException {
        if (!input.has("external_id")) return null;
        JsonObject row=db.find("""
            SELECT id FROM ec_order WHERE channel=? AND external_id=? LIMIT 1
            """,input.text("channel","online"),input.text("external_id"));
        return row==null ? null : row.get("id").getAsString();
    }

    private void lines(String id, JsonArray items) throws SQLException {
        var entries=new ArrayList<Object[]>();
        for (JsonElement element : items) {
            Fields row=new Fields(element.getAsJsonObject());
            entries.add(new Object[] {
                id,row.integer("position",entries.size()+1),row.required("sku"),row.text("name"),
                row.text("barcode"),row.text("category"),row.text("unit"),row.amount("qty_milli"),
                row.amount("price"),row.amount("gross"),row.amount("discount"),row.amount("net"),
                row.integer("tax_bp",0),row.amount("tax"),row.amount("cost"),
                row.text("warehouse_id",input.text("warehouse_id")),row.text("reservation"),
                row.amount("weight_grams"),row.text("storage","N"),row.text("substitute"),row.text("notes")
            });
        }
        db.batch("""
            INSERT INTO ec_line(order_id,position,sku,name,barcode,category,unit,qty_milli,price,
                gross,discount,net,tax_bp,tax,cost,warehouse_id,reservation,weight_grams,storage,
                substitute,notes) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,entries);
    }

    private void ticket(String id, String delivery) throws SQLException {
        String day=input.today();
        String stripe=StoreTicket.fromWeb(id,day,input.store(),input.integer("counter",1)).stripe();
        String limit=input.text("deadline",input.moment().plusMinutes(30).toString());
        db.write("""
            INSERT INTO ec_order(id,store_id,warehouse_id,member_id,channel,external_id,
                recipient,phone,delivery,address,postcode,district,location_code,due_from,due_to,slot_id,
                status,currency,gross,discount,shipping,net,tax,offers,coupon,points_used,weight_grams,
                order_day,created_at,changed_at,deadline,note,operator,contactless,counter_ref)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,'created',?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,id,input.store(),input.required("warehouse_id"),input.text("member_id"),
            input.text("channel","online"),input.text("external_id"),input.required("recipient"),
            input.required("phone"),delivery,input.text("address",""),input.text("postcode"),
            input.text("district"),input.text("location_code"),input.text("due_from"),
            input.text("due_to"),input.text("slot_id"),input.currency(),input.amount("gross"),
            input.amount("discount"),input.amount("shipping"),input.amount("net"),
            input.amount("tax"),input.items("offers"),input.text("coupon"),input.amount("points_used"),
            input.amount("weight_grams"),day,input.now(),input.now(),limit,input.text("note"),
            input.user(),input.flag("contactless",false),stripe);
    }

    public JsonObject submit() throws SQLException {
        String found=existing();
        if (found!=null) return OrderBook.view(db,found).detail();
        String delivery=input.required("delivery");
        if (!MODES.contains(delivery)) throw new BusinessFault(400,"请选择自提或者配送");
        if ("delivery".equals(delivery)) input.required("address");
        JsonArray items=input.items("lines");
        if (items.isEmpty()) throw new BusinessFault(400,"请添加商品");
        String id=input.required("id");
        if (input.has("slot_id")) DeliverySlots.book(db,input.required("slot_id"),input);
        ticket(id,delivery);
        lines(id,items);
        OrderBook order=OrderBook.view(db,id);
        order.event("create",input,obj("origin",input.text("channel","online"),"lines",items.size()));
        return order.detail();
    }
}
