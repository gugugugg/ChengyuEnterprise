package cn.chengyu.commerce.circular;


import cn.chengyu.commerce.*;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;

import java.sql.SQLException;
import java.util.List;

import static cn.chengyu.commerce.Fields.obj;

final class Handover {
    static void configure(Directory routes) {
        routes.on("circular/part",Handover::read);
        routes.on("circular/ack",Handover::ack);
        routes.on("circular/reconcile",Handover::check);
    }

    static JsonObject read(Ledger db, Fields args) throws SQLException {
        Fields head=Assembly.packet(db,args,true);
        String id=head.text("id");
        if ("withdrawn".equals(head.text("state"))) throw new BusinessFault("请查收重发的册页");
        int section=args.integer("part",1);
        int length=head.integer("part_size",500);
        int low=(section-1)*length+1,high=low+length-1;
        var entries=db.rows("""
            SELECT line_no,release_no,object_id,revision,local_no,starts,body
            FROM rd_detail WHERE packet=? AND line_no BETWEEN ? AND ? ORDER BY line_no
            """,id,low,high);
        if (entries.isEmpty()) throw new BusinessFault("请核对册页序列");
        var aliases=db.rows("""
            SELECT object_id,assignment,channel,token,display_text,factor,starts,ends,origin
            FROM rd_alias WHERE packet=? AND object_id IN
                (SELECT object_id FROM rd_detail WHERE packet=? AND line_no BETWEEN ? AND ?)
            ORDER BY object_id,assignment
            """,id,id,low,high);
        db.write("""
            INSERT INTO rd_delivery(packet,part_no,first_read,last_read,requests,lines_sent)
            VALUES (?,?,?,?,1,?)
            ON DUPLICATE KEY UPDATE last_read=?,requests=requests+1
            """,id,section,args.now(),args.now(),entries.size(),args.now());
        if ("ready".equals(head.text("state"))) {
            db.write("UPDATE rd_packet SET state='delivered',delivered=? WHERE id=?",args.now(),id);
        }
        return obj("packet",id,"part",section,"family",head.text("family"),"desk",head.text("desk"),
                "first",low,"last",low+entries.size()-1,"records",entries,"aliases",aliases);
    }

    static JsonObject ack(Ledger db, Fields args) throws SQLException {
        Fields head=Assembly.packet(db,args,true);
        String id=head.text("id");
        String receipt=args.required("receipt_no");
        String decision=args.text("decision","accepted");
        JsonObject existing=db.find("SELECT * FROM rd_register WHERE receipt_no=?",receipt);
        if (existing!=null) return existing;
        if ("withdrawn".equals(head.text("state"))) throw new BusinessFault("发布方已换卷");
        if ("accepted".equals(decision) && head.amount("entries")!=args.amount("records"))
            throw new BusinessFault("签收数量和发件数量不同");
        db.write("""
            INSERT INTO rd_register(receipt_no,packet,ack_type,received_at,recipient,records,tokens,notes)
            VALUES(?,?,?,?,?,?,?,?)
            """,receipt,id,decision,args.now(),args.user(),args.amount("records"),args.amount("tokens"),
                args.text("notes"));
        db.write("UPDATE rd_packet SET state=?,accepted=?,operator=?,receipt_no=? WHERE id=?",
                decision,args.now(),args.user(),receipt,id);
        if ("accepted".equals(decision)) {
            db.write("""
                UPDATE rd_subscriber SET last_packet=?,confirmed_no=?,last_ack=?
                WHERE store_id=? AND family=? AND desk=?
                """,id,head.amount("high_mark"),args.now(),args.store(),head.text("family"),head.text("desk"));
        }
        return db.find("SELECT * FROM rd_register WHERE receipt_no=?",receipt);
    }

    static JsonObject check(Ledger db, Fields args) throws SQLException {
        Fields head=Assembly.packet(db,args,false);
        String key=head.text("id");
        JsonObject summary=db.find("""
            SELECT count(*) AS pages,sum(lines_sent) AS delivered,sum(requests-1) AS repeats,
                   min(first_read) AS started,max(last_read) AS finished
            FROM rd_delivery WHERE packet=?
            """,key);
        var receipt=db.find("SELECT * FROM rd_register WHERE receipt_no=?",head.text("receipt_no"));
        long records=head.amount("entries");
        long codes=db.number("SELECT count(*) FROM rd_alias WHERE packet=?",key);
        long received=0,aliases=0;
        if (receipt!=null) {
            Fields signed=new Fields(receipt);
            received=signed.amount("records");
            aliases=signed.amount("tokens");
        }
        var byRevision=db.rows("""
            SELECT revision,min(starts) AS first_day,max(starts) AS last_day,count(*) AS line_count
            FROM rd_detail WHERE packet=? GROUP BY revision ORDER BY revision
            """,key);
        return obj("packet",key,"summary",summary,"receipt",receipt,"revisions",byRevision,
                "records",records,"tokens",codes,"missing",records-received,"omitted",codes-aliases);
    }
}
