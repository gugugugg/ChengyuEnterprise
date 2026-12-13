package cn.chengyu.commerce.circular;


import cn.chengyu.commerce.*;
import com.google.gson.JsonObject;

import java.sql.SQLException;
import java.util.ArrayList;
import java.util.List;

import static cn.chengyu.commerce.Fields.obj;

final class Assembly {
    static void configure(Directory routes) {
        routes.on("circular/assemble",Assembly::pack);
        routes.on("circular/packet",Assembly::detail);
        routes.on("circular/packets",Assembly::packets);
        routes.on("circular/withdraw",Assembly::withdraw);
    }

    static Fields packet(Ledger db, Fields args, boolean exclusive) throws SQLException {
        return db.need("发件","SELECT * FROM rd_packet WHERE store_id=? AND id=?"
                +(exclusive?" FOR UPDATE":""),args.store(),args.required("id"));
    }

    static JsonObject pack(Ledger db, Fields args) throws SQLException {
        Fields desk=Circular.subscription(db,args,true);
        if (!"active".equals(desk.text("state"))) throw new BusinessFault("该服务台已停止领用资料");
        String family=desk.text("family"), target=desk.text("desk");
        boolean rebuild=args.flag("full",false);
        long low=rebuild ? 0 : desk.amount("confirmed_no");
        long high=db.number("SELECT max(no) FROM un_release WHERE store_id=? AND family=?",
                args.store(),family);
        int size=args.integer("part_size",500);
        if (low>=high && !rebuild) return obj("state","current","high_mark",high,"entries",0);
        String key=db.next("RD",args);
        db.write("""
            INSERT INTO rd_packet(id,store_id,desk,family,kind,created_at,sender,title,low_mark,high_mark,
                                  part_size,state,note)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,'ready',?)
            """,key,args.store(),target,family,rebuild?"full":"delta",args.now(),args.user(),
                args.text("title",desk.text("title")+" "+args.today()),low,high,size,args.text("note"));

        // 名称或包装变动可多次追发。同一版的交接只带最后一张通知。
        db.write("""
            INSERT INTO rd_detail(packet,line_no,release_no,object_id,revision,local_no,starts,body)
            SELECT ?,row_number() over (ORDER BY m.notice),m.notice,m.object_id,m.revision,
                   o.local_no,v.effective,v.body
            FROM (SELECT object_id,revision,max(no) AS notice FROM un_release
                  WHERE store_id=? AND family=? AND no>? AND no<=? GROUP BY object_id,revision) m
            JOIN un_revision v ON m.object_id=v.object_id AND m.revision=v.revision
            JOIN un_object o ON o.object_id=m.object_id
            """,key,args.store(),family,low,high);
        db.write("""
            INSERT INTO rd_alias(packet,object_id,assignment,channel,token,display_text,factor,starts,ends,origin)
            SELECT ?,a.object_id,a.assignment,a.channel,a.token,a.display_text,a.factor,a.starts,a.ends,a.origin
            FROM (SELECT DISTINCT object_id FROM rd_detail WHERE packet=?) t
            JOIN un_alias a ON a.object_id=t.object_id
            """,key,key);
        long count=db.number("SELECT count(*) FROM rd_detail WHERE packet=?",key);
        db.write("UPDATE rd_packet SET entries=? WHERE id=?",count,key);
        args.put("id",key);
        return detail(db,args);
    }

    static JsonObject detail(Ledger db, Fields args) throws SQLException {
        Fields head=packet(db,args,false);
        String id=head.text("id");
        int size=head.integer("part_size",500);
        head.put("parts",(head.amount("entries")+size-1)/size);
        head.put("tokens",db.number("SELECT count(*) FROM rd_alias WHERE packet=?",id));
        head.put("delivery",db.rows("SELECT * FROM rd_delivery WHERE packet=? ORDER BY part_no",id));
        head.put("receipts",db.rows("""
            SELECT * FROM rd_register WHERE packet=? ORDER BY received_at,receipt_no
            """,id));
        return head.all();
    }

    static JsonObject packets(Ledger db, Fields args) throws SQLException {
        String sql="SELECT * FROM rd_packet WHERE store_id=?";
        var bind=new ArrayList<Object>(List.of(args.store()));
        for (String key:List.of("desk","family","kind","state")) {
            if (args.has(key)) {
                sql+=" AND "+key+"=?";
                bind.add(args.text(key));
            }
        }
        return db.page(args,sql,bind,"created_at DESC,id DESC");
    }

    static JsonObject withdraw(Ledger db, Fields args) throws SQLException {
        Fields head=packet(db,args,true);
        if ("accepted".equals(head.text("state")))
            throw new BusinessFault("收件岗已签收，请发更正资料");
        db.write("UPDATE rd_packet SET state='withdrawn',note=?,operator=? WHERE id=?",
                args.required("reason"),args.user(),head.text("id"));
        return detail(db,args);
    }
}
