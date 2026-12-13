package cn.chengyu.commerce.district;


import cn.chengyu.commerce.*;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;

import java.sql.SQLException;
import java.util.ArrayList;
import java.util.List;
import java.util.Set;

import static cn.chengyu.commerce.Fields.obj;

final class Distribution {
    static void configure(Directory routes) {
        routes.on("district/post",Distribution::post);
        routes.on("district/held",Distribution::holds);
        routes.on("district/review",Distribution::review);
        routes.on("district/pending",Distribution::pending);
    }

    static void hold(Ledger db, Fields args, Posting row, String fault) throws SQLException {
        db.write("""
            UPDATE hc_event SET state='held',flag='amount',complaint=?,handled_at=? WHERE id=?
            """,fault,args.now(),row.id());
        db.write("""
            INSERT INTO hc_warning(run_id,event_id,category,ref_no,reason,resolved,created_at)
            VALUES (?,?,?,?,?,'open',?)
            """,row.run(),row.id(),row.kind(),row.number(),fault,args.now());
    }

    static void journal(Ledger db,List<Posting> rows) throws SQLException {
        var till=new TillLedger();
        var books=new Finance();
        var inventory=new Inventory();
        var club=new Club();
        for (Posting row:rows) {
            switch (row.kind()) {
                case "sale" -> till.acceptSale(row);
                case "refund" -> till.acceptRefund(row);
                case "voucher" -> books.accept(row);
                case "stock" -> inventory.balance(row);
                case "move" -> inventory.move(row);
                case "client" -> club.profile(row);
                case "purse", "points" -> club.movement(row);
                default -> throw new BusinessFault("未知凭证种类 "+row.kind());
            }
        }
        till.write(db);
        books.write(db);
        inventory.write(db);
        club.write(db);
    }

    static JsonObject post(Ledger db,Fields args) throws SQLException {
        Fields run=District.get(db,args,false);
        District.active(run);
        Fields cover=Transfer.envelope(db,args,true);
        if (cover.has("reply")) return Transfer.response(db,args);
        String packet=cover.text("document"),section=cover.text("book");
        Fields stream=District.stream(db,args,section,true);
        if ("paused".equals(stream.text("state"))) throw new BusinessFault("本册暂停记账");
        var accepted=new ArrayList<Posting>();
        int held=0;
        var records=db.rows("""
            SELECT * FROM hc_event WHERE origin=? AND state='arrived' ORDER BY sequence_no
            """,packet);
        for (JsonElement element:records) {
            var item=Posting.from(element.getAsJsonObject());
            String fault=item.fault(run);
            if (fault==null) accepted.add(item);
            else {
                hold(db,args,item,fault);
                held++;
            }
        }
        journal(db,accepted);
        String receipt=db.next("HX",args);
        db.write("""
            UPDATE hc_event SET state='posted',handled_at=? WHERE origin=? AND state='arrived'
            """,args.now(),packet);
        db.write("""
            UPDATE hc_packet SET state=?,reply=?,handled_at=?,n_posted=?,n_held=? WHERE document=?
            """,held>0?"partial":"posted",receipt,args.now(),accepted.size(),held,packet);
        db.write("""
            UPDATE hc_stream SET posted=posted+?,rejected=rejected+?,last_receipt=?,changed=?
            WHERE run_id=? AND book=?
            """,accepted.size(),held,receipt,args.now(),run.text("id"),section);
        return Transfer.response(db,args);
    }

    static JsonObject pending(Ledger db,Fields args) throws SQLException {
        var record=District.get(db,args,false);
        return obj("run",record.text("id"),"items",db.rows("""
            SELECT document,book,n_entries,n_received,n_duplicates,low_mark,high_mark,delivered_at
            FROM hc_packet WHERE run_id=? AND state='arrived' ORDER BY low_mark
            """,record.text("id")));
    }

    static JsonObject holds(Ledger db,Fields args) throws SQLException {
        var run=District.get(db,args,false);
        String sql="""
            SELECT h.*,e.sequence_no,e.book,e.business_day,e.origin
            FROM hc_warning h JOIN hc_event e ON e.id=h.event_id WHERE h.run_id=?
            """;
        var params=new ArrayList<Object>(List.of(run.text("id")));
        for (String field:List.of("ref_no","owner","resolved","category")) {
            if (args.has(field)) {
                sql+=" AND h."+field+"=?";
                params.add(args.text(field));
            }
        }
        return db.page(args,sql,params,"h.id");
    }

    static JsonObject review(Ledger db,Fields args) throws SQLException {
        var run=District.get(db,args,true);
        Fields warning=db.need("差异单","SELECT * FROM hc_warning WHERE id=? AND run_id=? FOR UPDATE",
                args.amount("warning"),run.text("id"));
        String choice=args.required("decision"),memo=args.required("memo");
        String owner=args.text("owner",args.user());
        String target=switch(choice) {
            case "assign" -> "open";
            case "exclude" -> "excluded";
            case "accept" -> "accepted";
            case "replace" -> "replaced";
            default -> throw new BusinessFault("请核对处置方式");
        };
        if (!"open".equals(warning.text("resolved"))) throw new BusinessFault("差异单已结案");
        Fields entry=db.need("交接页","SELECT * FROM hc_event WHERE id=?",warning.amount("event_id"));
        if ("accept".equals(choice)) journal(db,List.of(Posting.from(entry.all())));
        if ("replace".equals(choice)) {
            Fields replacement=db.need("更正页","""
                SELECT * FROM hc_event WHERE run_id=? AND sequence_no=? AND state='posted'
                """,run.text("id"),args.amount("replacement"));
            if (!entry.text("ref_no").equals(replacement.text("ref_no")))
                throw new BusinessFault("更正页与待核资料不是同一业务编号");
        }
        if (!"open".equals(target)) {
            db.write("UPDATE hc_event SET state=?,handled_at=? WHERE id=?",
                    "accept".equals(choice)?"posted":target,args.now(),entry.amount("id"));
            db.write("""
                UPDATE hc_stream SET rejected=rejected-1,posted=posted+?,changed=?
                WHERE run_id=? AND book=?
                ""","accept".equals(choice)?1:0,args.now(),run.text("id"),entry.text("book"));
        }
        db.write("""
            UPDATE hc_warning SET resolved=?,owner=?,processed=?,memo=? WHERE id=?
            """,target,owner,args.now(),memo,warning.amount("id"));
        District.log(db,args,entry.text("book"),"review","open",target,memo);
        return db.find("SELECT * FROM hc_warning WHERE id=?",warning.amount("id"));
    }
}
