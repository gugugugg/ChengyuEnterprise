package cn.chengyu.commerce;

import com.google.gson.JsonArray;
import com.google.gson.JsonObject;
import java.sql.SQLException;
import java.time.LocalDate;
import java.time.LocalTime;
import java.time.OffsetDateTime;
import java.time.ZoneId;
import java.time.temporal.ChronoUnit;
import static cn.chengyu.commerce.Fields.*;

public final class DeliverySlots {
    public static void configure(Directory directory) {
        directory.on("windows/create",DeliverySlots::create);
        directory.on("windows/detail",DeliverySlots::one);
        directory.on("windows/index",DeliverySlots::index);
        directory.on("windows/adjust",DeliverySlots::adjust);
        directory.on("windows/duplicate",DeliverySlots::duplicate);
        directory.on("windows/diary",DeliverySlots::diary);
        directory.on("windows/move",DeliverySlots::move);
    }

    private static String cutoff(Fields input, String day, String when) {
        ZoneId office=ZoneId.of(input.required("zone"));
        return LocalDate.parse(day).atTime(LocalTime.parse(when)).atZone(office)
            .minusMinutes(input.integer("lead_minutes",60)).toOffsetDateTime().toString();
    }

    private static String insert(Ledger db, Fields input, String day) throws SQLException {
        String id=db.next("TW",input);
        String start=input.required("starts");
        String end=input.required("ends");
        if (LocalTime.parse(start).equals(LocalTime.parse(end))) {
            throw new BusinessFault(400,"请核对可配送时间段");
        }
        db.write("""
           INSERT INTO ec_slot(id,store_id,service,day,starts,ends,zone,capacity,cutoff,notes)
           VALUES(?,?,?,?,?,?,?,?,?,?)
           """,id,input.store(),input.text("service","standard"),day,start,end,
           input.text("district"),input.integer("capacity",16),
           input.text("cutoff",cutoff(input,day,start)),input.text("notes"));
        return id;
    }

    static JsonObject create(Ledger db, Fields input) throws SQLException {
        String id=insert(db,input,input.required("day"));
        return get(db,id).all();
    }

    static Fields get(Ledger db, String id) throws SQLException {
        return db.need("配送时段","""
            SELECT s.*,capacity-booked-in_route-delivered AS remaining
              FROM ec_slot s WHERE id=?
            """,id);
    }

    static JsonObject one(Ledger db, Fields input) throws SQLException {
        String id=input.required("id");
        var row=get(db,id);
        row.put("orders",db.rows("""
            SELECT id,recipient,phone,address,delivery,status,created_at,weight_grams,carrier
              FROM ec_order WHERE slot_id=? ORDER BY created_at,id
            """,id));
        return row.all();
    }

    static JsonObject index(Ledger db, Fields input) throws SQLException {
        var list = new Search(input,
            "SELECT *,capacity-booked-in_route-delivered AS remaining FROM ec_slot")
            .equalsAll("store_id","service").equalsIf("district","zone")
            .period("day");
        if (input.flag("available",false)) {
            list.where("enabled=1 AND capacity>booked+in_route+delivered AND cutoff>?",input.now());
        }
        return list.page(db,"day,starts,id");
    }

    static JsonObject adjust(Ledger db, Fields input) throws SQLException {
        var row = get(db,input.required("id"));
        int size = input.integer("capacity",row.integer("capacity",0));
        if (size < row.amount("booked")) throw new BusinessFault("名额小于现有预约数");
        db.write("""
            UPDATE ec_slot SET capacity=?,enabled=?,notes=?,cutoff=?,zone=? WHERE id=?
            """,size,input.flag("enabled",row.flag("enabled",true)),input.text("notes",row.text("notes")),
            input.text("cutoff",row.text("cutoff")),input.text("district",row.text("zone")),row.text("id"));
        return one(db,input);
    }

    static JsonArray duplicate(Ledger db, Fields input) throws SQLException {
        var from=LocalDate.parse(input.required("from"));
        var to=LocalDate.parse(input.required("to"));
        var rows=db.rows("SELECT * FROM ec_slot WHERE store_id=? AND day=? ORDER BY starts,id",
            input.store(),input.required("source"));
        var result=new JsonArray();
        for (var day=from;!day.isAfter(to);day=day.plusDays(1)) {
            if (input.flag("weekdays",false) && day.getDayOfWeek().getValue()>5) continue;
            for (var template:rows) {
                var form=new Fields(template.getAsJsonObject()).selection(
                    "service","capacity","starts","ends","notes","store_id");
                form.put("today",input.today());
                form.put("zone",input.required("zone"));
                form.put("district",template.getAsJsonObject().get("zone"));
                String key=insert(db,form,day.toString());
                result.add(get(db,key).all());
            }
        }
        return result;
    }

    static JsonArray diary(Ledger db, Fields input) throws SQLException {
        return new Search(input,"""
            SELECT day,service,zone,COUNT(*) AS periods,SUM(capacity) AS capacity,
                   SUM(booked) AS booked,SUM(in_route) in_route,SUM(delivered) delivered,
                   SUM(capacity-booked-in_route-delivered) remaining
              FROM ec_slot
            """).equalsAll("store_id","service").period("day").where("enabled=1")
            .group("day,service,zone").list(db,"day,service,zone");
    }

    static void book(Ledger db, String id, Fields input) throws SQLException {
        Fields row=get(db,id);
        if (!row.flag("enabled",false) || row.amount("remaining")<1) throw new BusinessFault("该时段无余量");
        if (row.has("cutoff") && OffsetDateTime.parse(row.text("cutoff")).isBefore(input.moment())) {
            throw new BusinessFault("当前时段已截单");
        }
        db.write("UPDATE ec_slot SET booked=booked+1 WHERE id=?",id);
    }

    static void update(Ledger db, OrderBook order, OrderState next) throws SQLException {
        String id=order.order().text("slot_id");
        if (id==null) return;
        switch (next) {
            case CANCELLED -> db.write("UPDATE ec_slot SET booked=booked-1 WHERE id=?",id);
            case SHIPPED -> db.write("UPDATE ec_slot SET booked=booked-1,in_route=in_route+1 WHERE id=?",id);
            case COMPLETED -> db.write("UPDATE ec_slot SET in_route=in_route-1,delivered=delivered+1 WHERE id=?",id);
            default -> { }
        }
    }

    static JsonObject move(Ledger db, Fields input) throws SQLException {
        var doc=OrderBook.lock(db,input.required("id"));
        if (!doc.state().isOpen() || doc.state()==OrderState.SHIPPED) {
            throw new BusinessFault("订单已离开门店，联系配送员改约");
        }
        String before=doc.order().text("slot_id");
        String after=input.required("slot_id");
        book(db,after,input);
        if (before!=null && doc.state()==OrderState.CREATED) {
            db.write("UPDATE ec_slot SET booked=booked-1 WHERE id=?",before);
        }
        db.write("UPDATE ec_order SET slot_id=?,changed_at=? WHERE id=?",after,input.now(),doc.id());
        doc.event("reschedule",input,obj("from",before,"to",after));
        return OrderBook.view(db,doc.id()).detail();
    }
}
