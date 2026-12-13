package cn.chengyu.commerce.district;


import cn.chengyu.commerce.*;
import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;

import java.sql.SQLException;
import java.util.ArrayList;
import java.util.List;

import static cn.chengyu.commerce.Fields.obj;

final class DepotView {
    static void configure(Directory routes) {
        routes.on("district/stock", DepotView::stock);
        routes.on("district/position", DepotView::position);
        routes.on("district/moves", DepotView::moves);
        routes.on("district/movement", DepotView::movement);
        routes.on("district/lots", DepotView::trace);
        routes.on("district/storehouses", DepotView::classes);
        routes.on("district/count", DepotView::compare);
        routes.on("district/balance-sheet", DepotView::statement);
    }

    static Period.Query basis(Fields input,String key) {
        var q=new Period.Query(input,"""
            SELECT warehouse,sku,section,opened_milli,on_hand,reserved_qty,blocked_qty,rate,location,
                   on_hand-reserved_qty-blocked_qty AS available,
                   round(on_hand*rate/1000,0) AS book_value,last_number,last_seen
            FROM hc_stock WHERE run_id=?
            """,key);
        q.match("section","location","sku").search("sku","location","section");
        if (input.flag("held",false)) q.when("reserved_qty>0 OR blocked_qty>0");
        if (input.flag("empty",false)) q.when("on_hand-reserved_qty-blocked_qty<=0");
        return q;
    }

    static JsonObject stock(Ledger db,Fields args) throws SQLException {
        var run=District.get(db,args,false);
        var q=basis(args,run.text("id"));
        String order=switch(args.text("sort","sku")) {
            case "value" -> "book_value DESC,sku";
            case "reserved" -> "reserved_qty DESC,sku";
            case "location" -> "location,sku";
            case "latest" -> "last_number DESC,sku";
            default -> "sku";
        };
        JsonObject page=q.page(db,order);
        page.add("totals",q.totals(db,"""
            count(*) AS products,coalesce(sum(on_hand),0) AS qty_milli,
            coalesce(sum(book_value),0) AS amount,coalesce(sum(available),0) AS available_milli,
            coalesce(sum(reserved_qty),0) AS reserved_milli,coalesce(sum(blocked_qty),0) AS blocked_milli
            """));
        page.addProperty("warehouse",run.text("warehouse"));
        return page;
    }

    static JsonObject position(Ledger db,Fields args) throws SQLException {
        Fields run=District.get(db,args,false);
        String key=run.text("id"),sku=args.required("sku");
        Fields card=db.need("地区库存商品","SELECT * FROM hc_stock WHERE run_id=? AND sku=?",key,sku);
        long free=card.amount("on_hand")-card.amount("reserved_qty")-card.amount("blocked_qty");
        long value=Posting.cost(card.amount("rate"),card.amount("on_hand"));
        var journal=db.rows("""
            SELECT kind,count(*) AS moves,sum(qty) AS qty_milli,sum(round(rate*qty/1000,0)) AS amount,
                   min(occurred) AS earliest,max(occurred) AS latest
            FROM hc_move WHERE run_id=? AND sku=? GROUP BY kind ORDER BY kind
            """,key,sku);
        long delta=0;
        for (JsonElement row:journal)
            delta+=new Fields(row.getAsJsonObject()).amount("qty_milli");
        card.put("available",free);
        card.put("value",value);
        card.put("moved",delta);
        card.put("gap",card.amount("on_hand")-card.amount("opened_milli")-delta);
        card.put("journal",journal);
        card.put("receipts",db.rows("""
            SELECT sequence_no,business_day,state,origin,occurred FROM hc_event
            WHERE run_id=? AND kind='stock' AND ref_no=? ORDER BY sequence_no
            """,key,sku));
        return card.all();
    }

    static JsonObject moves(Ledger db,Fields args) throws SQLException {
        var span=Period.read(db,args);
        var q=span.within(args,"""
            SELECT m.*,round(m.rate*m.qty/1000,0) AS amount,
                   (SELECT count(*) FROM hc_lot l WHERE l.run_id=m.run_id
                    AND l.transfer_no=m.transfer_no) AS lots FROM hc_move m
            ""","m");
        q.match("m.sku","m.kind","m.source","m.operator","m.warehouse");
        q.search("m.sku","m.lot","m.source","m.transfer_no","m.memo");
        if (args.has("batch")) {
            q.when("""
                EXISTS (SELECT 1 FROM hc_lot l WHERE l.run_id=m.run_id AND l.transfer_no=m.transfer_no
                    AND l.batch=?)
                """,args.text("batch"));
        }
        if (args.has("direction"))
            q.when("in".equals(args.text("direction"))?"m.qty>0":"m.qty<0");
        JsonObject page=q.page(db,"m.occurred DESC,m.transfer_no DESC");
        page.add("totals",q.totals(db,"""
            coalesce(sum(if(qty>0,qty,0)),0) AS received,coalesce(-sum(if(qty<0,qty,0)),0) AS issued,
            coalesce(sum(qty),0) AS net,coalesce(sum(amount),0) AS amount
            """));
        return page;
    }

    static JsonObject movement(Ledger db,Fields args) throws SQLException {
        Fields run=District.get(db,args,false);
        String key=run.text("id"),number=args.required("transfer_no");
        Fields receipt=db.need("出入库记录","SELECT * FROM hc_move WHERE run_id=? AND transfer_no=?",key,number);
        receipt.put("lots",db.rows("""
            SELECT * FROM hc_lot WHERE run_id=? AND transfer_no=? ORDER BY position_no
            """,key,number));
        receipt.put("amount",Posting.cost(receipt.amount("rate"),receipt.amount("qty")));
        receipt.put("sale",db.find("""
            SELECT ticket,net,refunded,operator,business_day FROM hc_sale WHERE run_id=? AND ticket=?
            """,key,receipt.text("source")));
        receipt.put("refund",db.find("""
            SELECT refund_no,ticket,amount,reason,business_day FROM hc_refund WHERE run_id=? AND refund_no=?
            """,key,receipt.text("source")));
        return receipt.all();
    }

    static JsonObject trace(Ledger db,Fields args) throws SQLException {
        var span=Period.read(db,args);
        var q=span.within(args,"""
            SELECT m.warehouse,m.sku,m.kind,m.source,m.occurred,m.business_day,l.*,
                   round(l.qty*l.rate/1000,0) AS amount
            FROM hc_lot l JOIN hc_move m ON m.run_id=l.run_id AND m.transfer_no=l.transfer_no
            ""","m");
        q.match("m.sku","m.source","m.kind","l.location","l.lot_id","l.batch")
            .search("l.lot_id","l.batch","m.source","m.sku");
        if (args.has("expiry")) q.when("l.expiry<=?",args.text("expiry"));
        return q.page(db,"m.occurred DESC,l.transfer_no,l.position_no");
    }

    static JsonObject classes(Ledger db,Fields args) throws SQLException {
        Fields run=District.get(db,args,false);
        String key=run.text("id");
        var rows=db.rows("""
            SELECT section,count(*) AS products,sum(on_hand) AS on_hand,sum(reserved_qty) AS reserved,
                   sum(blocked_qty) AS blocked,sum(on_hand-reserved_qty-blocked_qty) AS available,
                   sum(round(on_hand*rate/1000,0)) AS book_value,
                   sum(on_hand<=reserved_qty+blocked_qty) AS unavailable
            FROM hc_stock WHERE run_id=? GROUP BY section ORDER BY book_value DESC,section
            """,key);
        return obj("warehouse",run.text("warehouse"),"currency",run.currency(),"items",rows);
    }

    static JsonObject compare(Ledger db,Fields args) throws SQLException {
        var run=District.get(db,args,false);
        String key=run.text("id");
        var q=new Period.Query(args,"""
            SELECT s.sku,s.section,s.location,s.opened_milli,s.on_hand,coalesce(m.n,0) AS moved,
                   s.opened_milli+coalesce(m.n,0) AS target,
                   s.on_hand-s.opened_milli-coalesce(m.n,0) AS gap,
                   s.reserved_qty,s.blocked_qty,s.rate
            FROM hc_stock s LEFT JOIN (
              SELECT sku,sum(qty) AS n FROM hc_move WHERE run_id=? GROUP BY sku
            ) m ON s.sku=m.sku WHERE s.run_id=?
            """,key,key);
        q.match("s.sku","s.section","s.location");
        if (args.flag("differences",true))
            q.when("s.on_hand<>s.opened_milli+coalesce(m.n,0)");
        return q.page(db,"abs(gap) DESC,s.sku");
    }

    static JsonObject statement(Ledger db,Fields args) throws SQLException {
        var span=Period.read(db,args);
        var rows=db.rows("""
            SELECT business_day,kind,count(*) AS documents,sum(qty) AS qty,
                   sum(round(qty*rate/1000,0)) AS amount
            FROM hc_move WHERE run_id=? AND business_day BETWEEN ? AND ?
            GROUP BY business_day,kind ORDER BY business_day,kind
            """,span.values());
        JsonObject report=span.head();
        report.add("items",rows);
        report.add("summary",db.find("""
            SELECT sum(opened_milli) AS opening,sum(on_hand) AS physical,
                   sum(reserved_qty) AS reserved,sum(blocked_qty) AS blocked,
                   sum(round(rate*on_hand/1000,0)) AS amount FROM hc_stock WHERE run_id=?
            """,span.run()));
        return report;
    }
}
