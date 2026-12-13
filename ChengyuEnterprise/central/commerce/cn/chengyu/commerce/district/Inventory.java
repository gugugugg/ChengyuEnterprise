package cn.chengyu.commerce.district;


import cn.chengyu.commerce.*;
import com.google.gson.JsonElement;

import java.sql.SQLException;
import java.util.ArrayList;
import java.util.List;

/** 余额用最后一张仓位通知，出入库按单号逐笔入册。 */
final class Inventory {
    private final List<Object[]> cards=new ArrayList<>();
    private final List<Object[]> moves=new ArrayList<>();
    private final List<Object[]> lots=new ArrayList<>();

    static String validate(Posting event,Fields run) {
        Fields payload=event.data();
        if (!run.text("warehouse").equals(payload.text("warehouse_id")))
            return "库存资料不在本次交接仓区";
        if ("stock".equals(event.kind()) &&
                payload.amount("on_hand_milli")<payload.amount("reserved_milli")+payload.amount("blocked_milli"))
            return "冻结与占用合计大于在库";
        return null;
    }

    void balance(Posting ev) {
        var data=ev.data();
        cards.add(new Object[]{
            ev.run(),data.text("warehouse_id"),ev.number(),data.text("category"),data.amount("on_hand_milli"),
            data.amount("on_hand_milli"),data.amount("reserved_milli"),data.amount("blocked_milli"),
            data.amount("cost"),data.text("bin"),ev.seq(),ev.time()
        });
    }

    void move(Posting event) {
        Fields header=event.data();
        moves.add(new Object[]{
            event.run(),event.number(),event.id(),header.text("warehouse_id"),header.text("sku"),event.day(),
            header.text("kind"),header.amount("delta_milli"),header.amount("balance_milli"),header.amount("cost"),
            header.text("ref"),header.text("batch"),header.text("reason"),header.text("operator"),event.time()
        });
        for (JsonElement element:header.items("lots")) {
            var lot=new Fields(element.getAsJsonObject());
            lots.add(new Object[]{
                event.run(),event.number(),lot.amount("position"),lot.text("lot_id"),lot.text("batch"),
                lot.text("bin"),lot.amount("cost"),lot.amount("qty_milli"),lot.text("expires")
            });
        }
    }

    void write(Ledger db) throws SQLException {
        if (!cards.isEmpty()) {
            db.batch("""
                INSERT INTO hc_stock(run_id,warehouse,sku,section,opened_milli,on_hand,reserved_qty,
                    blocked_qty,rate,location,last_number,last_seen)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
                ON DUPLICATE KEY UPDATE
                  on_hand=if(last_number<values(last_number),values(on_hand),on_hand),
                  reserved_qty=values(reserved_qty),blocked_qty=values(blocked_qty),
                  rate=values(rate),location=values(location),last_seen=values(last_seen),
                  last_number=greatest(last_number,values(last_number))
                """,cards);
        }
        if (!moves.isEmpty()) {
            db.batch("""
                INSERT INTO hc_move(run_id,transfer_no,event_id,warehouse,sku,business_day,kind,qty,
                    on_hand,rate,source,lot,memo,operator,occurred)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                ON DUPLICATE KEY UPDATE event_id=values(event_id),memo=values(memo),lot=values(lot)
                """,moves);
        }
        if (!lots.isEmpty()) {
            db.batch("""
                INSERT INTO hc_lot(run_id,transfer_no,position_no,lot_id,batch,location,rate,qty,expiry)
                VALUES(?,?,?,?,?,?,?,?,?)
                ON DUPLICATE KEY UPDATE lot_id=values(lot_id),expiry=values(expiry)
                """,lots);
        }
    }
}
