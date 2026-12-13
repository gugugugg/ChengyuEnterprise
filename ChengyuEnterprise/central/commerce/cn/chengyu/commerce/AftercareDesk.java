package cn.chengyu.commerce;

import com.google.gson.*;
import java.sql.SQLException;
import java.util.ArrayList;
import java.util.Set;
import java.time.OffsetDateTime;
import static cn.chengyu.commerce.Fields.*;

/** Customer service keeps a case open until the collection, inspection and credit notes agree. */
public final class AftercareDesk {
    private final Ledger db;
    private final Fields form;
    private final Fields claim;
    private final String id;
    private final OrderBook order;

    private AftercareDesk(Ledger db, Fields input) throws SQLException {
        this.db=db;
        this.form=input;
        id=input.required("id");
        claim=db.need("线上售后单","SELECT * FROM ec_aftercare WHERE id=? FOR UPDATE",id);
        order=OrderBook.lock(db,claim.required("order_id"));
    }

    public static void configure(Directory service) {
        service.on("care/open",AftercareDesk::open);
        service.on("care/index",AftercareDesk::index);
        service.on("care/balance",AftercareDesk::balance);
        service.on("care/stats",AftercareDesk::report);
        service.on("care/detail",(db,p)->new AftercareDesk(db,p).detail());
        service.on("care/assign",(db,p)->new AftercareDesk(db,p).assign());
        service.on("care/notes",(db,p)->new AftercareDesk(db,p).note());
        service.on("care/approve",(db,p)->new AftercareDesk(db,p).approve());
        service.on("care/decline",(db,p)->new AftercareDesk(db,p).terminate("declined"));
        service.on("care/withdraw",(db,p)->new AftercareDesk(db,p).terminate("withdrawn"));
        service.on("care/parcel",(db,p)->new AftercareDesk(db,p).arrange());
        service.on("care/collect",(db,p)->new AftercareDesk(db,p).collect());
        service.on("care/intake",(db,p)->new AftercareDesk(db,p).intake());
        service.on("care/settle",(db,p)->new AftercareDesk(db,p).refund());
        service.on("care/reopen",(db,p)->new AftercareDesk(db,p).reopen());
        service.on("reverse/index",AftercareDesk::reverse);
    }

    private static JsonObject index(Ledger db, Fields input) throws SQLException {
        Search query=new Search(input,"SELECT * FROM ec_aftercare")
            .equalsAll("store_id","state","channel","member_id","owner","order_id","mode","service_type")
            .period("LEFT(issued,10)").match("id","order_id","member_id","phone","counter_ref","reason");
        if (input.flag("open",false)) query.where("state NOT IN ('credited','declined','withdrawn')");
        if (input.flag("overdue",false)) query.where("expires<? AND completed IS NULL",input.now());
        return query.page(db,"issued DESC,id DESC");
    }

    private static JsonObject reverse(Ledger db, Fields input) throws SQLException {
        return new Search(input,"SELECT * FROM ec_reverse_shipment")
            .equalsAll("store_id","case_id","order_id","carrier","state","shipping_method")
            .match("tracking","id","case_id","customer","phone").period("LEFT(booked,10)")
            .page(db,"booked DESC,id DESC");
    }

    private static JsonArray report(Ledger db, Fields input) throws SQLException {
        return new Search(input,"""
           SELECT channel,service_type,state,COUNT(*) items,SUM(requested) requested,
                  SUM(authorised) authorised,SUM(settled) settled,
                  SUM(first_response IS NULL) unassigned,MIN(issued) first_at,MAX(issued) recent_at
             FROM ec_aftercare
           """).equalsIf("store_id","store_id").period("LEFT(issued,10)")
           .group("channel,service_type,state").list(db,"channel,service_type,state");
    }

    private static JsonObject balance(Ledger db, Fields input) throws SQLException {
        String order=input.required("order_id");
        JsonArray items=db.rows("""
           SELECT l.position,l.sku,l.name,l.unit,l.qty_milli,l.returned_milli,l.net,l.refunded,
                  COALESCE(a.due,0) outstanding,l.qty_milli-l.returned_milli-COALESCE(a.due,0) available
             FROM ec_line l LEFT JOIN (
                SELECT r.sold_position,SUM(r.qty_milli) due FROM ec_return_line r
                JOIN ec_aftercare t ON t.id=r.case_id WHERE t.order_id=?
                  AND t.state IN ('new','working','approved','shipping','inspected')
                GROUP BY r.sold_position
             ) a ON l.position=a.sold_position
            WHERE l.order_id=? ORDER BY l.position
           """,order,order);
        var doc=OrderBook.view(db,order);
        return obj("id",order,"status",doc.state().key(),"remaining",doc.refundable(),"items",items);
    }

    private static JsonObject open(Ledger db, Fields input) throws SQLException {
        var original=OrderBook.lock(db,input.required("order_id"));
        if (original.state()!=OrderState.COMPLETED) {
            throw new BusinessFault("未交付订单请先联系配送站或撤单");
        }
        String key=db.next("RT",input);
        String place=input.text("mode","counter");
        String limit=input.text("expires",input.moment().plusDays(7).toString());
        long total=0;
        var requested=new ArrayList<Object[]>();
        for (var body:input.items("lines")) {
            Fields line=new Fields(body.getAsJsonObject());
            int pos=line.integer("original_position",0);
            var sold=original.line(pos);
            long count=line.amount("qty_milli");
            long onHold=db.number("""
                SELECT SUM(l.qty_milli) FROM ec_return_line l JOIN ec_aftercare c ON c.id=l.case_id
                 WHERE c.order_id=? AND l.sold_position=? AND c.state IN ('new','working','approved')
                """,original.id(),pos);
            if (count<=0 || count>sold.amount("qty_milli")-sold.amount("returned_milli")-onHold) {
                throw new BusinessFault("已在其他售后单登记 "+sold.text("name"));
            }
            long money=line.amount("amount");
            total+=money;
            requested.add(new Object[]{
                key,requested.size()+1,pos,line.text("sku"),line.text("name"),line.text("unit"),
                count,money,line.amount("tax"),line.text("batch"),sold.text("warehouse_id"),
                line.text("kind","inspect")
            });
        }
        if (requested.isEmpty()) throw new BusinessFault(400,"请先选择退货商品");
        db.write("""
            INSERT INTO ec_aftercare(id,store_id,order_id,member_id,channel,service_type,
               mode,reason,phone,address,state,currency,requested,issued,expires,changed,disposition)
            VALUES(?,?,?,?,?,?,?,?,?,?,'new',?,?,?,?,?,?)
            """,key,input.store(),original.id(),original.order().text("member_id"),input.text("channel","online"),
            input.text("service_type","return"),place,input.required("reason"),
            input.text("phone",original.order().text("phone")),
            input.text("address",original.order().text("address")),input.currency(),total,
            input.now(),limit,input.now(),input.text("disposition","inspect"));
        db.batch("""
            INSERT INTO ec_return_line(case_id,position,sold_position,sku,name,unit,qty_milli,
                amount,tax,origin,warehouse_id,disposition) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)
            """,requested);
        input.put("id",key);
        AftercareDesk desk=new AftercareDesk(db,input);
        desk.event("open","new",input.text("reason"),input.get("evidence"));
        original.event("return-request",input,obj("case_id",key,"requested",total));
        return desk.detail();
    }

    private void require(String... states) {
        if (!Set.of(states).contains(claim.text("state"))) throw new BusinessFault("此阶段不能办理所选售后操作");
    }

    private void event(String operation,String state,String note,JsonElement attachments) throws SQLException {
        db.write("""
            INSERT INTO ec_care_event(case_id,action,state,happened,operator,content,attachment)
            VALUES(?,?,?,?,?,?,?)
            """,id,operation,state,form.now(),form.user(),note,attachments);
        db.write("UPDATE ec_aftercare SET state=?,changed=? WHERE id=?",state,form.now(),id);
    }

    private JsonArray lines() throws SQLException {
        return db.rows("SELECT * FROM ec_return_line WHERE case_id=? ORDER BY position",id);
    }

    private JsonObject detail() throws SQLException {
        Fields record=db.need("售后单","SELECT * FROM ec_aftercare WHERE id=?",id);
        record.put("lines",lines());
        record.put("events",db.rows("SELECT * FROM ec_care_event WHERE case_id=? ORDER BY seq",id));
        record.put("collection",db.rows("SELECT * FROM ec_reverse_shipment WHERE case_id=? ORDER BY booked,id",id));
        return record.all();
    }

    private JsonObject assign() throws SQLException {
        require("new","working");
        String agent=form.required("owner");
        db.write("UPDATE ec_aftercare SET owner=?,first_response=COALESCE(first_response,?) WHERE id=?",
            agent,form.now(),id);
        event("assign","working","转 "+agent,null);
        return detail();
    }

    private JsonObject note() throws SQLException {
        event("message",claim.text("state"),form.required("message"),form.get("evidence"));
        return detail();
    }

    private JsonObject approve() throws SQLException {
        require("new","working");
        String result=form.text("decision","符合退回条件");
        db.write("""
            UPDATE ec_aftercare SET approved=?,decision=?,authorised=requested,
               first_response=COALESCE(first_response,?),owner=COALESCE(owner,?) WHERE id=?
            """,form.now(),result,form.now(),form.user(),id);
        db.write("UPDATE ec_return_line SET approved_amount=amount WHERE case_id=?",id);
        event("approve","approved",result,null);
        NoticeDesk.stage(db,order,form,"aftercare","售后单 "+id+" 已受理，请保留包装及原提货联。");
        return detail();
    }

    private JsonObject terminate(String state) throws SQLException {
        require("new","working","approved");
        String comment=form.required("reason");
        db.write("UPDATE ec_aftercare SET completed=?,closed_by=?,decision=? WHERE id=?",
            form.now(),form.user(),comment,id);
        event("close",state,comment,null);
        return detail();
    }

    private JsonObject reopen() throws SQLException {
        require("declined","withdrawn");
        db.write("UPDATE ec_aftercare SET completed=NULL,closed_by=NULL,decision=NULL WHERE id=?",id);
        event("reopen","working",form.required("reason"),form.get("evidence"));
        return detail();
    }

    private JsonObject arrange() throws SQLException {
        require("approved");
        String number=db.next("RVS",form);
        db.write("""
            INSERT INTO ec_reverse_shipment(id,case_id,order_id,store_id,shipping_method,
               customer,phone,pickup_address,appointment,expected,carrier,tracking,cartons,fee,
               who_pays,state,booked) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,'booked',?)
            """,number,id,order.id(),form.store(),claim.text("mode"),
            form.text("recipient",order.order().text("recipient")),form.text("phone",claim.text("phone")),
            form.text("address",claim.text("address")),form.text("appointment"),
            form.text("expected"),form.text("carrier","门店自有运力"),form.text("tracking",number),
            form.integer("cartons",1),form.amount("fee"),form.text("who_pays","store"),form.now());
        event("arrange","approved",form.text("message","预约取件"),obj("number",number));
        return detail();
    }

    private JsonObject collect() throws SQLException {
        require("approved");
        String key=form.required("parcel");
        int n=db.write("""
            UPDATE ec_reverse_shipment SET state='shipping',collected=?,clerk=?
             WHERE id=? AND case_id=? AND state='booked'
            """,form.now(),form.user(),key,id);
        if (n!=1) throw new BusinessFault("请核对本次预约的回程单");
        event("pickup","shipping","已交揽件员",obj("number",key));
        return detail();
    }

    private JsonObject intake() throws SQLException {
        require("approved","shipping");
        JsonArray counted=form.items("lines");
        for (var row:lines()) {
            Fields claimLine=new Fields(row.getAsJsonObject());
            long units=claimLine.amount("qty_milli");
            String kind=claimLine.text("disposition","inspect");
            String comment=null;
            for (JsonElement value:counted) {
                var received=new Fields(value.getAsJsonObject());
                if (received.integer("position",0)!=claimLine.integer("position",0)) continue;
                units=received.amount("qty_milli",units);
                if (units>claimLine.amount("qty_milli")) throw new BusinessFault("实收超过申请数");
                kind=received.text("kind",kind);
                comment=received.text("comment");
            }
            db.write("""
                UPDATE ec_return_line SET accepted_milli=?,disposition=?,quality_note=?
                 WHERE case_id=? AND position=?
                """,units,kind,comment,id,claimLine.integer("position",0));
        }
        db.write("UPDATE ec_aftercare SET received=? WHERE id=?",form.now(),id);
        db.write("""
            UPDATE ec_reverse_shipment SET state='received',accepted=?,receipt=?
             WHERE case_id=? AND state='shipping'
            """,form.now(),form.text("receipt"),id);
        event("inspect","inspected",form.text("message","退回实物已点清"),counted);
        return detail();
    }

    private JsonObject refund() throws SQLException {
        require("inspected");
        long credit=form.amount("amount");
        if (credit>claim.amount("authorised")) throw new BusinessFault("实际退款超出授权金额");
        JsonObject reply=new CheckoutDesk(db,order,form).returnMoney(credit,"refund");
        for (JsonElement item:form.items("lines")) {
            var row=new Fields(item.getAsJsonObject());
            int pos=row.integer("original_position",0);
            db.write("""
                UPDATE ec_line SET returned_milli=returned_milli+?,refunded=refunded+?
                WHERE order_id=? AND position=?
                """,row.amount("qty_milli"),row.amount("amount"),order.id(),pos);
            db.write("UPDATE ec_return_line SET paid=? WHERE case_id=? AND sold_position=?",
                row.amount("amount"),id,pos);
        }
        db.write("UPDATE ec_aftercare SET settled=?,completed=?,closed_by=?,counter_ref=? WHERE id=?",
            credit,form.now(),form.user(),form.required("counter_ref"),id);
        event("settle","credited",form.text("message","已原路退回"),reply);
        order.event("credit",form,obj("case_id",id,"amount",credit,"ref",form.text("counter_ref")));
        order.clock(form);
        NoticeDesk.stage(db,order,form,"credit","售后单 "+id+" 已办结，请核对您的原收款渠道。");
        return detail();
    }
}
