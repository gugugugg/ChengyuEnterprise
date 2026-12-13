package cn.chengyu.commerce;

import com.google.gson.JsonObject;
import java.sql.SQLException;
import static cn.chengyu.commerce.Fields.*;

public final class NoticeDesk {
    public static void configure(Directory desk) {
        desk.on("notices/index",NoticeDesk::list);
        desk.on("notices/dispatch",NoticeDesk::dispatch);
        desk.on("notices/receipt",NoticeDesk::receipt);
        desk.on("notices/retry",NoticeDesk::again);
        desk.on("notices/outstanding",NoticeDesk::pending);
    }

    public static String stage(Ledger db, OrderBook doc, Fields input, String kind, String message)
            throws SQLException {
        String id=db.next("NT",input);
        Fields order=doc.order();
        db.write("""
            INSERT INTO ec_notice(id,store_id,order_id,topic,recipient,target,message,channel,status,issued)
            VALUES(?,?,?,?,?,?,?,?,'queued',?)
            """,id,doc.shop(),doc.id(),kind,order.text("recipient"),order.text("phone"),message,
            input.text("notice_channel","sms"),input.now());
        return id;
    }

    private static JsonObject list(Ledger db, Fields input) throws SQLException {
        return new Search(input,"SELECT * FROM ec_notice")
            .equalsAll("store_id","status","topic","channel","order_id").match("order_id","recipient","target","message")
            .page(db,"issued DESC,id DESC");
    }

    private static JsonObject pending(Ledger db, Fields input) throws SQLException {
        return db.find("""
           SELECT COUNT(*) total,COALESCE(SUM(status='queued'),0) waiting,
                  COALESCE(SUM(status='sent'),0) unconfirmed,COALESCE(SUM(status='received'),0) received,
                  COALESCE(SUM(status='failed'),0) failures
             FROM ec_notice WHERE store_id=? AND issued LIKE ?
           """,input.store(),input.text("date",input.today())+"%");
    }

    private static JsonObject doc(Ledger db, String id) throws SQLException {
        return db.need("通知单","SELECT * FROM ec_notice WHERE id=?",id).all();
    }

    private static JsonObject dispatch(Ledger db, Fields input) throws SQLException {
        String id=input.required("id");
        String provider=input.text("external_number",id);
        int n=db.write("""
            UPDATE ec_notice SET status='sent',sent=?,attempts=attempts+1,external_number=?
            WHERE id=? AND status IN ('queued','failed')
            """,input.now(),provider,id);
        if (n==0) throw new BusinessFault("当前通知已发出");
        return doc(db,id);
    }

    private static JsonObject receipt(Ledger db, Fields input) throws SQLException {
        String outcome=input.flag("received",true)?"received":"failed";
        String ref=input.required("external_number");
        Fields row=db.need("下发记录","""
            SELECT * FROM ec_notice WHERE external_number=? ORDER BY sent DESC,id DESC LIMIT 1
            """,ref);
        db.write("UPDATE ec_notice SET status=?,received=? WHERE id=?",outcome,input.now(),row.text("id"));
        return doc(db,row.text("id"));
    }

    private static JsonObject again(Ledger db, Fields input) throws SQLException {
        String id=input.required("id");
        int n=db.write("UPDATE ec_notice SET status='queued',sent=NULL WHERE id=? AND status<>'received'",id);
        if (n==0) throw new BusinessFault("此通知已经送达");
        return doc(db,id);
    }
}
