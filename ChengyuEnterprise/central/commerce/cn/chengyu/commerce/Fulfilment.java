package cn.chengyu.commerce;

import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import java.sql.SQLException;
import java.util.EnumSet;
import static cn.chengyu.commerce.Fields.*;

public final class Fulfilment {
    private final Ledger db;
    private final OrderBook doc;
    private final Fields form;

    private Fulfilment(Ledger db,Fields form) throws SQLException {
        this.db=db;
        this.form=form;
        this.doc=OrderBook.lock(db,form.required("id"));
    }

    public static void configure(Directory service) {
        DeliveryQuote.configure(service);
        DeliverySlots.configure(service);
        NoticeDesk.configure(service);
        PackingBench.configure(service);
        service.on("orders/submit",(db,input) -> new OrderEntry(db,input).submit());
        service.on("orders/view",(db,input) -> OrderBook.view(db,input.required("id")).detail());
        service.on("orders/index",OrderBook::index);
        service.on("orders/buyer",OrderBook::experience);
        service.on("orders/backlog",OrderBook::backlog);
        service.on("orders/advance",(db,input)->new Fulfilment(db,input).go());
        service.on("orders/modify",(db,input)->new Fulfilment(db,input).modify());
        service.on("orders/locate",(db,input)->new Fulfilment(db,input).changePoint());
        service.on("orders/ready",Fulfilment::ready);
        service.on("payments/index",CheckoutDesk::index);
        service.on("payments/summary",CheckoutDesk::collection);
        service.on("payments/cut",CheckoutDesk::cut);
    }

    private JsonObject pay() throws SQLException {
        var received=new CheckoutDesk(db,doc,form).capture();
        NoticeDesk.stage(db,doc,form,"paid","订单 "+doc.id()+" 已收到付款。");
        return received;
    }

    private JsonObject pick() throws SQLException {
        return new PackingBench(db,doc,form).pack();
    }

    private void markPickup() throws SQLException {
        String due=form.text("pickup_until",form.moment().plusDays(2).toString());
        String point=form.text("point",doc.order().text("location_code","一楼服务台"));
        db.write("""
            INSERT INTO ec_pickup(order_id,store_id,point,shelf,owner,notify_to,available_at,
                due_at,status) VALUES(?,?,?,?,?,?,?,?,'waiting')
            """,doc.id(),doc.shop(),point,form.text("shelf"),doc.order().text("recipient"),
            doc.order().text("phone"),form.now(),due);
        NoticeDesk.stage(db,doc,form,"ready","订单 "+doc.id()+" 已备齐，请在 "+point+" 领取。");
    }

    private JsonObject ship() throws SQLException {
        String tracking=form.text("tracking");
        if (tracking==null || tracking.isBlank()) tracking=db.next(doc.pickup()?"PU":"DL",form);
        String carrier=form.text("carrier",doc.pickup()?"门店自提":"澄屿同城");
        db.write("UPDATE ec_order SET tracking=?,carrier=? WHERE id=?",tracking,carrier,doc.id());
        db.write("UPDATE ec_crate SET tracking=?,released=?,status=? WHERE order_id=?",
            tracking,form.now(),doc.pickup()?"waiting":"transit",doc.id());
        if (doc.pickup()) markPickup();
        else {
            NoticeDesk.stage(db,doc,form,"dispatch","订单 "+doc.id()+" 已交 "+carrier+"，运单 "+tracking+"。");
        }
        return obj("carrier",carrier,"tracking",tracking);
    }

    private JsonObject complete() throws SQLException {
        String who=form.text("collector",doc.order().text("recipient"));
        if (doc.pickup()) {
            db.write("UPDATE ec_pickup SET status='collected',collected_at=?,collector=? WHERE order_id=?",
                form.now(),who,doc.id());
        }
        db.write("UPDATE ec_crate SET status='received' WHERE order_id=?",doc.id());
        db.write("UPDATE ec_line SET received_milli=packed_milli WHERE order_id=?",doc.id());
        return obj("recipient",who,"parcels",doc.crates().size(),"note",form.text("proof"));
    }

    private JsonObject cancel() throws SQLException {
        JsonObject result=doc.isPaid() ? new CheckoutDesk(db,doc,form).returnMoney(doc.refundable(),"cancel")
            : obj("refunded",0L);
        db.write("UPDATE ec_crate SET status='void' WHERE order_id=?",doc.id());
        NoticeDesk.stage(db,doc,form,"cancelled","订单 "+doc.id()+" 已取消，已支付款项原渠道退回。");
        return result;
    }

    private JsonObject go() throws SQLException {
        String action=form.required("action");
        OrderState to=doc.state().transition(action);
        JsonObject data=switch (to) {
            case PAID -> pay();
            case PICKING -> pick();
            case SHIPPED -> ship();
            case COMPLETED -> complete();
            case CANCELLED -> cancel();
            case CREATED -> new JsonObject();
        };
        DeliverySlots.update(db,doc,to);
        doc.setState(to,form,action,data);
        return OrderBook.view(db,doc.id()).detail();
    }

    private JsonObject modify() throws SQLException {
        if (!doc.state().isOpen()) throw new BusinessFault("历史单据不能更改联系方式");
        Fields old=doc.order();
        JsonObject changes=obj();
        for (String col:new String[]{"recipient","phone","address","district","postcode","note"}) {
            if (form.has(col) && !form.text(col).equals(old.text(col))) {
                changes.add(col,obj("old",old.text(col),"current",form.text(col)));
                db.write("UPDATE ec_order SET "+col+"=? WHERE id=?",form.text(col),doc.id());
            }
        }
        doc.clock(form);
        doc.event("address",form,changes);
        return OrderBook.view(db,doc.id()).detail();
    }

    private JsonObject changePoint() throws SQLException {
        if (!doc.pickup() || doc.state()!=OrderState.SHIPPED) throw new BusinessFault("请选择待自提的订单");
        db.write("UPDATE ec_pickup SET point=?,shelf=? WHERE order_id=?",
            form.required("point"),form.text("shelf"),doc.id());
        doc.event("move",form,form.selection("point","shelf").all());
        return doc.detail();
    }

    private static JsonObject ready(Ledger db, Fields form) throws SQLException {
        var list=new Search(form, "SELECT p.*,o.net,o.currency,o.tracking FROM ec_pickup p JOIN ec_order o ON p.order_id=o.id")
            .equalsIf("store_id","p.store_id").equalsIf("status","p.status")
            .equalsIf("point","p.point").match("p.order_id","p.owner","p.shelf","p.notify_to");
        if (form.flag("overdue",false)) list.where("p.due_at<=? AND p.status='waiting'",form.now());
        return list.page(db,"p.available_at,p.order_id");
    }
}
