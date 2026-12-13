package cn.chengyu.commerce.district;


import cn.chengyu.commerce.*;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;

import java.sql.SQLException;
import java.util.ArrayList;
import java.util.List;

import static cn.chengyu.commerce.Fields.obj;

/** 本店单号是营业票据，交接单号是封签，页码是起算点。 */
final class Transfer {
    static void configure(Directory routes) {
        routes.on("district/receive",Transfer::accept);
        routes.on("district/ack",Transfer::response);
        routes.on("district/inbox",Transfer::inbox);
        routes.on("district/envelope",Transfer::inspect);
        routes.on("district/events",Transfer::list);
        routes.on("district/event",Transfer::read);
    }

    static Fields envelope(Ledger db, Fields args, boolean exclusive) throws SQLException {
        return db.need("交接封签","SELECT * FROM hc_packet WHERE document=? AND run_id=? AND store_id=?"
                 +(exclusive?" FOR UPDATE":""),args.required("document"),args.required("run"),args.store());
    }

    static JsonObject accept(Ledger db, Fields args) throws SQLException {
        Fields run=District.get(db,args,true);
        District.active(run);
        String id=args.required("document"), key=run.text("id"), book=args.required("book");
        Fields section=District.stream(db,args,book,true);
        if (!"open".equals(section.text("state"))) throw new BusinessFault("该册暂停收件");
        if (db.number("SELECT count(*) FROM hc_packet WHERE document=?",id)>0) {
            db.write("UPDATE hc_packet SET attempt=attempt+1 WHERE document=?",id);
            return response(db,args);
        }
        var items=args.items("entries");
        if (items.isEmpty()) throw new BusinessFault("封套内未见业务页");
        long min=Long.MAX_VALUE,max=0;
        var values=new ArrayList<Object[]>();
        for (JsonElement el:items) {
            Fields entry=new Fields(el.getAsJsonObject());
            long seq=entry.amount("seq");
            min=Math.min(min,seq);
            max=Math.max(max,seq);
            values.add(new Object[] {
                key,book,id,seq,entry.required("kind"),entry.required("ref"),
                entry.required("day"),entry.text("occurred"),entry.get("payload")
            });
        }
        db.batch("""
            INSERT INTO hc_event(run_id,book,origin,sequence_no,kind,ref_no,business_day,
                                 occurred,payload,state) VALUES(?,?,?,?,?,?,?,?,?,'arrived')
            ON DUPLICATE KEY UPDATE id=id
            """,values);
        long arrivals=db.number("SELECT count(*) FROM hc_event WHERE origin=?",id);
        long duplicates=items.size()-arrivals;
        db.write("""
            INSERT INTO hc_packet(document,run_id,book,kind,store_id,state,origin,delivered_at,
                opened_at,attempt,n_entries,n_received,n_posted,n_held,n_duplicates,
                low_mark,high_mark,operator,note)
            VALUES (?,?,?,?,?,'arrived',?,?,?,1,?,?,0,0,?,?,?,?,?)
            """,id,key,book,args.text("kind","regular"),args.store(),args.text("origin"),args.now(),
                args.text("created"),items.size(),arrivals,duplicates,min,max,args.user(),args.text("note"));
        db.write("""
            UPDATE hc_stream SET packets=packets+1,arrivals=arrivals+?,
                first_seq=least(coalesce(first_seq,?),?),last_seq=greatest(coalesce(last_seq,?),?),changed=?
            WHERE run_id=? AND book=?
            """,arrivals,min,min,max,max,args.now(),key,book);
        db.write("UPDATE hc_run SET sequence_no=greatest(sequence_no,?) WHERE id=?",max,key);
        if (!args.flag("defer",false))
            return Distribution.post(db,args);
        return response(db,args);
    }

    static JsonObject response(Ledger db, Fields args) throws SQLException {
        var head=envelope(db,args,false);
        String id=head.text("document");
        head.put("differences",db.rows("""
            SELECT sequence_no,kind,ref_no,state,flag,complaint FROM hc_event
            WHERE origin=? AND state<>'posted' ORDER BY sequence_no
            """,id));
        return head.all();
    }

    static JsonObject inspect(Ledger db, Fields args) throws SQLException {
        var head=response(db,args);
        head.add("summary",db.rows("""
            SELECT kind,count(*) AS entries,min(business_day) AS first_day,max(business_day) AS last_day,
                   min(sequence_no) AS low_mark,max(sequence_no) AS high_mark
            FROM hc_event WHERE origin=? GROUP BY kind ORDER BY kind
            """,args.text("document")));
        return head;
    }

    static JsonObject inbox(Ledger db, Fields args) throws SQLException {
        var run=District.get(db,args,false);
        String sql="SELECT * FROM hc_packet WHERE run_id=?";
        var values=new ArrayList<Object>(List.of(run.text("id")));
        for (String field:List.of("book","kind","state","origin","operator")) {
            if (args.has(field)) {
                sql+=" AND "+field+"=?";
                values.add(args.text(field));
            }
        }
        return db.page(args,sql,values,"delivered_at DESC,document DESC");
    }

    static JsonObject list(Ledger db, Fields args) throws SQLException {
        var run=District.get(db,args,false);
        String sql="""
            SELECT id,sequence_no,book,origin,kind,ref_no,business_day,occurred,state,flag,
                   complaint,handled_at FROM hc_event WHERE run_id=?
            """;
        var values=new ArrayList<Object>(List.of(run.text("id")));
        for (String field:List.of("book","kind","origin","state","flag","ref_no","business_day")) {
            if (args.has(field)) {
                sql+=" AND "+field+"=?";
                values.add(args.text(field));
            }
        }
        if (args.has("after")) {
            sql+=" AND sequence_no>?";
            values.add(args.amount("after"));
        }
        return db.page(args,sql,values,"sequence_no");
    }

    static JsonObject read(Ledger db, Fields args) throws SQLException {
        String run=District.get(db,args,false).text("id");
        Fields value=db.need("接收页","SELECT * FROM hc_event WHERE run_id=? AND sequence_no=?",
                run,args.amount("seq"));
        value.put("notes",db.rows("""
            SELECT * FROM hc_warning WHERE event_id=? ORDER BY id
            """,value.amount("id")));
        return value.all();
    }
}
