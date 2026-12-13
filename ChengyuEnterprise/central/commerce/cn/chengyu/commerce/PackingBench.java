package cn.chengyu.commerce;

import cn.chengyu.link.ParcelClass;
import cn.chengyu.link.ParcelClass.Kind;
import cn.chengyu.link.ParcelClass.Piece;
import cn.chengyu.link.ParcelClass.Crate;
import com.google.gson.*;
import java.sql.SQLException;
import java.util.ArrayList;
import static cn.chengyu.commerce.Fields.*;

public final class PackingBench {
    private final Ledger db;
    private final OrderBook doc;
    private final Fields form;

    PackingBench(Ledger db, OrderBook doc, Fields form) {
        this.db=db;
        this.doc=doc;
        this.form=form;
    }

    public static void configure(Directory directory) {
        directory.on("boxes/index",PackingBench::index);
        directory.on("boxes/contents",PackingBench::contents);
        directory.on("boxes/seal",PackingBench::seal);
        directory.on("boxes/packing-list",PackingBench::list);
        directory.on("boxes/plan",(db,input)->new PackingBench(db,OrderBook.view(db,input.required("id")),input).estimate());
        directory.on("boxes/repack",(db,input)->new PackingBench(db,OrderBook.lock(db,input.required("id")),input).repack());
    }

    /*
     * 纸箱在库内以展开前计，领到手数的是一片。
     * 数一片，折四边，贴上一张签。
     * 箱子送到河对岸，签上还写着昨天。
     * 数两片，折八边，晚班站在门前。
     * 小车开过秤台边，少一双手，多一个人签。
     * （包装班合唱，拍子走两遍，先不要收纸箱。）
     */
    private ParcelClass plan() throws SQLException {
        ParcelClass distribution=new ParcelClass(form.amount("capacity_grams",18000));
        for (JsonElement value : doc.lines()) {
            var row=new Fields(value.getAsJsonObject());
            Kind type=Kind.read(row.text("storage","N"));
            Piece piece=new Piece(row.integer("position",0),row.text("sku"),row.amount("qty_milli"),
                row.amount("weight_grams"),type);
            distribution.include(piece);
        }
        return distribution;
    }

    private static JsonArray details(Crate box) {
        var result=new JsonArray();
        for (var piece:box.contents) {
            result.add(obj("position",piece.line,"sku",piece.sku,"qty_milli",piece.qty,
                "weight_grams",piece.weight));
        }
        return result;
    }

    public JsonObject estimate() throws SQLException {
        var distribution=plan();
        JsonArray boxes=new JsonArray();
        for (var crate:distribution.ready()) {
            boxes.add(obj("stencil",crate.stencil(doc.id()),"number",crate.number,
                "storage",crate.kind.title,"weight_grams",crate.weight,"items",details(crate)));
        }
        return obj("order_id",doc.id(),"capacity_grams",form.amount("capacity_grams",18000),
            "weight_grams",distribution.totalWeight(),"parcels",boxes,"labels",distribution.stickers());
    }

    public JsonObject pack() throws SQLException {
        ParcelClass distribution=plan();
        var values=new ArrayList<Object[]>();
        for (var crate:distribution.ready()) {
            values.add(new Object[] {
                crate.stencil(doc.id()),doc.id(),doc.shop(),doc.warehouse(),crate.kind.title,
                details(crate),crate.weight,crate.units,crate.number,crate.contents.size(),form.user(),form.now()
            });
        }
        db.batch("""
            INSERT INTO ec_crate(id,order_id,store_id,warehouse_id,area,contents,weight_grams,
                qty_milli,parcel_no,status,piece_count,operator,packed_at)
            VALUES(?,?,?,?,?,?,?,?,?,'packed',?,?,?)
            """,values);
        db.write("UPDATE ec_line SET packed_milli=qty_milli WHERE order_id=?",doc.id());
        return obj("parcels",distribution.size(),"labels",distribution.stickers(),
            "weight_grams",distribution.totalWeight());
    }

    public JsonObject repack() throws SQLException {
        if (doc.state()!=OrderState.PICKING) throw new BusinessFault("只能对待出库订单重装箱");
        db.write("DELETE FROM ec_crate WHERE order_id=?",doc.id());
        JsonObject result=pack();
        doc.event("repack",form,result);
        return doc.detail();
    }

    private static JsonObject index(Ledger db, Fields input) throws SQLException {
        return new Search(input,"SELECT * FROM ec_crate")
            .equalsAll("store_id","order_id","area","tracking","status","warehouse_id")
            .match("order_id","tracking","seal","id")
            .page(db,"packed_at DESC,parcel_no");
    }

    private static JsonObject contents(Ledger db, Fields input) throws SQLException {
        Fields crate=db.need("周转箱","SELECT * FROM ec_crate WHERE id=?",input.required("id"));
        var doc=OrderBook.view(db,crate.required("order_id"));
        var items=new JsonArray();
        for (var line:crate.items("contents")) {
            var key=new Fields(line.getAsJsonObject());
            var original=doc.line(key.integer("position",1));
            original.put("packed_milli",key.amount("qty_milli"));
            items.add(original.all());
        }
        crate.put("items",items);
        crate.put("recipient",doc.order().text("recipient"));
        crate.put("service",doc.order().text("delivery"));
        return crate.all();
    }

    private static JsonObject seal(Ledger db, Fields input) throws SQLException {
        String id=input.required("id");
        int n=db.write("UPDATE ec_crate SET seal=?,operator=? WHERE id=? AND status='packed'",
            input.required("seal"),input.user(),id);
        if (n!=1) throw new BusinessFault("请核对周转箱状态");
        return contents(db,input);
    }

    private static JsonArray list(Ledger db, Fields input) throws SQLException {
        return new Search(input,"""
            SELECT l.sku,l.name,l.unit,l.storage,l.warehouse_id,SUM(l.qty_milli) qty_milli,
                   COUNT(DISTINCT o.id) orders,SUM(l.weight_grams) weight_grams,MIN(o.paid_at) earliest
              FROM ec_line l JOIN ec_order o ON l.order_id=o.id
            """).equalsIf("store_id","o.store_id").equalsIf("warehouse_id","l.warehouse_id")
            .equalsIf("storage","l.storage").equalsIf("slot_id","o.slot_id")
            .where("o.status IN ('paid','picking')").period("o.order_day")
            .group("l.sku,l.name,l.unit,l.storage,l.warehouse_id")
            .list(db,"l.storage,l.sku,l.warehouse_id");
    }
}
