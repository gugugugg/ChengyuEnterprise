package cn.chengyu.commerce;

import com.google.gson.*;
import java.sql.SQLException;
import java.util.ArrayList;
import java.util.Set;
import static cn.chengyu.commerce.Fields.*;

/** Telephone orders, the self-service catalogue and the store agent share a saved cart. */
public final class BasketDesk {
    private final Ledger db;
    private final Fields input;
    private final Fields cart;
    private final String key;

    private BasketDesk(Ledger db,Fields input) throws SQLException {
        this.db=db;
        this.input=input;
        key=input.required("id");
        cart=db.need("购物清单","SELECT * FROM ec_cart WHERE id=? FOR UPDATE",key);
    }

    public static void configure(Directory service) {
        service.on("carts/index",BasketDesk::index);
        service.on("carts/new",BasketDesk::create);
        service.on("carts/detail",(db,p)->new BasketDesk(db,p).detail());
        service.on("carts/edit",(db,p)->new BasketDesk(db,p).edit());
        service.on("carts/append",(db,p)->new BasketDesk(db,p).append());
        service.on("carts/adjust",(db,p)->new BasketDesk(db,p).adjust());
        service.on("carts/remove",(db,p)->new BasketDesk(db,p).remove());
        service.on("carts/pick",(db,p)->new BasketDesk(db,p).select());
        service.on("carts/close",(db,p)->new BasketDesk(db,p).finish());
        service.on("carts/transfer",(db,p)->new BasketDesk(db,p).transfer());
        service.on("carts/merge",(db,p)->new BasketDesk(db,p).merge());
        service.on("carts/submit",(db,p)->new BasketDesk(db,p).submit());
        service.on("carts/stats",BasketDesk::traffic);
    }

    private static JsonObject index(Ledger db, Fields input) throws SQLException {
        return new Search(input,"""
            SELECT c.*,COALESCE((SELECT COUNT(*) FROM ec_cart_row r WHERE r.cart=c.id),0) AS lines,
                   (SELECT SUM(ROUND(r.qty_milli*r.unit_price/1000)) FROM ec_cart_row r
                     WHERE r.cart=c.id AND selected=1) AS amount
              FROM ec_cart c
            """).equalsAll("store_id","member_id","owner","channel","state")
            .match("id","display_name","member_id","last_order","owner")
            .page(db,"modified DESC,id DESC");
    }

    private static JsonObject create(Ledger db, Fields input) throws SQLException {
        String id=db.next("CRT",input);
        db.write("""
            INSERT INTO ec_cart(id,store_id,member_id,display_name,channel,state,owner,currency,
              address_id,offer_code,points,contactless,saved_note,issued,modified,retain_until,origin)
            VALUES(?,?,?,?,?,'open',?,?,?,?,?,?,?,?,?,?,?)
            """,id,input.store(),input.text("member_id"),input.text("name","顾客购物车"),
            input.text("channel","online"),input.user(),input.currency(),input.text("address_id"),
            input.text("coupon"),input.integer("points",0),input.flag("contactless",false),
            input.text("note"),input.now(),input.now(),
            input.text("retain_until",input.moment().plusDays(30).toString()),input.text("origin"));
        input.put("id",id);
        BasketDesk desk=new BasketDesk(db,input);
        desk.log("create",null,obj("channel",input.text("channel","online")));
        return desk.detail();
    }

    private JsonArray rows() throws SQLException {
        return db.rows("SELECT * FROM ec_cart_row WHERE cart=? ORDER BY id",key);
    }

    private JsonObject detail() throws SQLException {
        var lines=rows();
        long sum=0,units=0;
        int selected=0;
        for (JsonElement record:lines) {
            var line=new Fields(record.getAsJsonObject());
            long amount=(line.amount("qty_milli")*line.amount("unit_price")+500)/1000;
            if (line.flag("selected",false)) {
                units+=line.amount("qty_milli");
                sum+=amount;
                selected++;
            }
            line.put("amount",amount);
        }
        Fields head=db.need("购物清单","SELECT * FROM ec_cart WHERE id=?",key);
        if (head.has("address_id")) {
            head.put("address",db.find("SELECT * FROM ec_consignee WHERE id=?",head.text("address_id")));
        }
        head.put("lines",lines);
        head.put("count",lines.size());
        head.put("selected",selected);
        head.put("amount",sum);
        head.put("qty_milli",units);
        head.put("history",db.rows("SELECT * FROM ec_cart_log WHERE cart=? ORDER BY seq",key));
        return head.all();
    }

    private void opened() {
        if (!"open".equals(cart.text("state"))) throw new BusinessFault("该购物清单已归档");
        if (input.has("version") && input.integer("version",0)!=cart.integer("version",0)) {
            throw new BusinessFault("清单已由另一柜组修改，请重新收取");
        }
    }

    private void log(String action, String sku, JsonElement change) throws SQLException {
        db.write("""
            INSERT INTO ec_cart_log(cart,version,item,op,author,recorded,diff)
            VALUES(?,?,?,?,?,?,?)
            """,key,cart.integer("version",1),sku,action,input.user(),input.now(),change);
    }

    private JsonObject changed(String action, String sku,JsonElement payload) throws SQLException {
        db.write("UPDATE ec_cart SET modified=?,version=version+1 WHERE id=?",input.now(),key);
        log(action,sku,payload);
        return detail();
    }

    private JsonObject edit() throws SQLException {
        opened();
        db.write("""
            UPDATE ec_cart SET display_name=?,member_id=?,address_id=?,offer_code=?,
               points=?,contactless=?,saved_note=? WHERE id=?
            """,input.text("name",cart.text("display_name")),input.text("member_id",cart.text("member_id")),
            input.text("address_id",cart.text("address_id")),input.text("coupon",cart.text("offer_code")),
            input.amount("points",cart.amount("points")),input.flag("contactless",cart.flag("contactless",false)),
            input.text("note",cart.text("saved_note")),key);
        return changed("edit",null,input.selection("member_id","address_id","coupon","points","note").all());
    }

    private long addLine(Fields row) throws SQLException {
        String sku=row.required("sku");
        long units=row.amount("qty_milli",1000);
        JsonObject current=db.find("""
            SELECT id,qty_milli FROM ec_cart_row WHERE cart=? AND sku=? AND bundle<=>?
            ORDER BY id LIMIT 1
            """,key,sku,row.text("bundle"));
        if (current!=null) {
            long id=current.get("id").getAsLong();
            db.write("UPDATE ec_cart_row SET qty_milli=qty_milli+?,last_edit=? WHERE id=?",
                units,input.now(),id);
            return id;
        }
        return db.append("""
            INSERT INTO ec_cart_row(cart,sku,name,barcode,unit,weighted,unit_price,currency,
                qty_milli,selected,warehouse_id,substitution,special_request,bundle,source,
                inserted,last_edit) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,key,sku,row.required("name"),row.text("barcode"),row.text("unit"),
            row.flag("weighted",false),row.amount("unit_price"),row.text("currency",cart.currency()),
            units,row.flag("selected",true),row.text("warehouse_id"),row.text("substitution","contact"),
            row.text("special_request"),row.text("bundle"),row.text("source",cart.text("channel")),
            input.now(),input.now());
    }

    private JsonObject append() throws SQLException {
        opened();
        JsonArray recorded=new JsonArray();
        for (JsonElement element:input.items("lines")) {
            Fields row=new Fields(element.getAsJsonObject());
            long id=addLine(row);
            recorded.add(obj("line",id,"sku",row.text("sku"),"qty_milli",row.amount("qty_milli")));
        }
        return changed("add",null,recorded);
    }

    private Fields line(long id) throws SQLException {
        return db.need("购物车明细","SELECT * FROM ec_cart_row WHERE cart=? AND id=?",key,id);
    }

    private JsonObject adjust() throws SQLException {
        opened();
        long id=input.amount("line");
        var prior=line(id);
        long qty=input.amount("qty_milli",prior.amount("qty_milli"));
        if (qty<=0) return remove();
        if (!prior.flag("weighted",false) && qty%1000!=0) throw new BusinessFault("整包装请按件修改");
        db.write("""
            UPDATE ec_cart_row SET qty_milli=?,selected=?,warehouse_id=?,substitution=?,
                special_request=?,last_edit=? WHERE id=?
            """,qty,input.flag("selected",prior.flag("selected",true)),
            input.text("warehouse_id",prior.text("warehouse_id")),
            input.text("substitution",prior.text("substitution")),
            input.text("special_request",prior.text("special_request")),input.now(),id);
        return changed("adjust",prior.text("sku"),obj("line",id,"from",prior.amount("qty_milli"),"to",qty));
    }

    private JsonObject remove() throws SQLException {
        opened();
        Fields row=line(input.amount("line"));
        db.write("DELETE FROM ec_cart_row WHERE id=?",row.amount("id"));
        return changed("remove",row.text("sku"),row.all());
    }

    private JsonObject select() throws SQLException {
        opened();
        boolean yes=input.flag("selected",true);
        if (input.items("lines").size()==0) {
            db.write("UPDATE ec_cart_row SET selected=?,last_edit=? WHERE cart=?",yes,input.now(),key);
        } else {
            for (var line:input.items("lines")) {
                db.write("UPDATE ec_cart_row SET selected=?,last_edit=? WHERE cart=? AND id=?",
                    yes,input.now(),key,line.getAsLong());
            }
        }
        return changed("select",null,obj("selected",yes,"lines",input.items("lines")));
    }

    private JsonObject transfer() throws SQLException {
        opened();
        String destination=input.required("destination");
        Fields branch=db.need("接单门店","SELECT * FROM branch WHERE id=?",destination);
        db.write("UPDATE ec_cart SET store_id=?,owner=?,currency=? WHERE id=?",
            destination,input.text("destination_agent",input.user()),branch.currency(),key);
        db.write("UPDATE ec_cart_row SET warehouse_id=? WHERE cart=?",branch.text("warehouse_id"),key);
        return changed("transfer",null,obj("from",cart.store(),"to",destination));
    }

    private JsonObject merge() throws SQLException {
        opened();
        String other=input.required("source");
        if (other.equals(key)) throw new BusinessFault("这是同一份清单");
        var previous=db.need("来源购物车","SELECT * FROM ec_cart WHERE id=? FOR UPDATE",other);
        if (!"open".equals(previous.text("state"))) throw new BusinessFault("来源清单已交接");
        var source=db.rows("SELECT * FROM ec_cart_row WHERE cart=? ORDER BY id",other);
        for (JsonElement item:source) {
            var line=new Fields(item.getAsJsonObject());
            if (line.flag("selected",true)) addLine(line);
        }
        db.write("UPDATE ec_cart SET state='merged',modified=? WHERE id=?",input.now(),other);
        return changed("merge",null,obj("source",other,"lines",source.size()));
    }

    private JsonObject submit() throws SQLException {
        opened();
        String order=input.required("order");
        db.write("DELETE FROM ec_cart_row WHERE cart=? AND selected=1",key);
        long remaining=db.number("SELECT COUNT(*) FROM ec_cart_row WHERE cart=?",key);
        db.write("UPDATE ec_cart SET last_order=?,state=?,offer_code=NULL,points=0 WHERE id=?",
            order,remaining==0?"submitted":"open",key);
        return changed("checkout",null,obj("order",order,"remaining",remaining));
    }

    private JsonObject finish() throws SQLException {
        opened();
        db.write("UPDATE ec_cart SET state='closed',modified=? WHERE id=?",input.now(),key);
        return changed("close",null,obj("reason",input.text("reason")));
    }

    private static JsonArray traffic(Ledger db,Fields input) throws SQLException {
        return new Search(input,"""
            SELECT channel,state,COUNT(*) AS entries,SUM(member_id IS NOT NULL) AS member_carts,
               COUNT(DISTINCT member_id) AS members,SUM(last_order IS NOT NULL) AS bought
              FROM ec_cart
            """).equalsAll("store_id","channel").period("LEFT(issued,10)")
            .group("channel,state").list(db,"channel,state");
    }
}
