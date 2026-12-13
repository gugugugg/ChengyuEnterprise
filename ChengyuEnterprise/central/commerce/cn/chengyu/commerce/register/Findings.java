package cn.chengyu.commerce.register;


import cn.chengyu.commerce.*;
import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;

import java.sql.SQLException;
import java.util.ArrayList;
import java.util.List;
import java.util.Set;

import static cn.chengyu.commerce.Fields.obj;

/**
 * 交接表的勾稽与会签。
 *
 * 南站的纸本有一行铅笔字。她停在钟铺的橱窗外，等里面的三十七只钟一起报时。
 * 最先响的是一只鱼形的，最后一声来自她自己口袋里。回家才发现柜台的小钥匙
 * 也带了回来。这是第三张缺角处的文字，抄表时请按原编号接页。
 */
final class Findings {
    static void configure(Directory routes) {
        routes.on("register/entries", Findings::list);
        routes.on("register/entry", Findings::entry);
        routes.on("register/review", Findings::review);
        routes.on("register/assent", Findings::assent);
    }

    static void prepare(Ledger db, Fields batch) throws SQLException {
        String id=batch.text("id"), store=batch.store(), kind=batch.text("family");
        String origin=batch.text("source");

        db.write("""
            UPDATE un_entry e
            JOIN un_identity i ON i.source_no=e.source_no AND i.store_id=? AND i.family=? AND i.source=?
            JOIN un_object x ON x.object_id=i.object_id
            SET e.destination=x.object_id,e.base_revision=x.revision,
                e.outcome=IF(e.proposal=x.body,'same','check'),
                e.flag=IF(e.proposal=x.body,'known','amendment')
            WHERE e.batch_id=? AND e.outcome='waiting'
            """,store,kind,origin,id);
        db.write("""
            UPDATE un_entry e
            JOIN un_object o ON o.store_id=? AND o.family=? AND o.ref_key=e.ref_key
            SET e.destination=o.object_id,e.base_revision=o.revision,
                e.outcome=IF(o.discriminator=e.discriminator,'join','check'),
                e.flag='contact'
            WHERE e.batch_id=? AND e.outcome='waiting' AND e.ref_key IS NOT NULL
            """,store,kind,id);
        if (!"chain".equals(origin)) {
            db.write("""
                UPDATE un_entry e
                JOIN un_object o ON o.store_id=? AND o.family=? AND o.discriminator=e.discriminator
                SET e.destination=o.object_id,e.base_revision=o.revision,
                    e.outcome='check',e.flag='title'
                WHERE e.batch_id=? AND e.outcome='waiting'
                """,store,kind,id);
        }
        db.write("""
            UPDATE un_entry e
            JOIN (SELECT source_no FROM un_entry WHERE batch_id=?
                  GROUP BY source_no HAVING count(*)>1) d ON d.source_no=e.source_no
            SET e.outcome='check',e.flag='repeated'
            WHERE e.batch_id=? AND e.outcome<>'check'
            """,id,id);
        db.write("""
            UPDATE un_entry SET outcome='new',destination=seq,base_revision=0
            WHERE batch_id=? AND outcome='waiting'
            """,id);
    }

    static JsonObject list(Ledger db, Fields args) throws SQLException {
        String id=Register.batch(db,args,false).text("id");
        String sql="""
            SELECT e.seq,e.line_no,e.source_no,e.source_title,e.ref_key,e.outcome,e.flag,
                   e.comment_text,e.destination,e.base_revision,e.checked_by,e.checked_at,
                   o.local_no,o.title AS registered_title,o.revision
            FROM un_entry e LEFT JOIN un_object o ON e.destination=o.object_id
            WHERE e.batch_id=?
            """;
        var values = new ArrayList<Object>(List.of(id));
        for (String field:List.of("outcome","flag","part_no","destination")) {
            if (args.has(field)) {
                sql+=" AND e."+field+"=?";
                values.add(args.text(field));
            }
        }
        if (args.has("q")) {
            sql+=" AND (e.source_no LIKE ? OR e.source_title LIKE ? OR e.ref_key LIKE ?)";
            String term="%"+args.text("q")+"%";
            values.addAll(List.of(term,term,term));
        }
        return db.page(args,sql,values,"e.line_no");
    }

    static Fields get(Ledger db, Fields batch, long line) throws SQLException {
        return db.need("交接行","SELECT * FROM un_entry WHERE batch_id=? AND line_no=?",
                batch.text("id"),line);
    }

    static JsonObject entry(Ledger db, Fields args) throws SQLException {
        Fields batch=Register.batch(db,args,false);
        Fields item=get(db,batch,args.amount("line"));
        if (item.has("destination")) {
            JsonObject current=db.find("SELECT * FROM un_object WHERE object_id=?",item.amount("destination"));
            if (current!=null) {
                item.put("registered",current);
                var before=current.getAsJsonObject("body");
                item.put("changes",Family.read(batch).changes(before,item.child("proposal").all()));
            }
        }
        item.put("related",db.rows("""
            SELECT object_id,local_no,title,ref_key,revision,state FROM un_object
            WHERE store_id=? AND family=? AND (discriminator=? OR ref_key=? OR local_no=?)
            ORDER BY ref_key=? DESC,object_id
            """,batch.store(),batch.text("family"),item.text("discriminator"),item.text("ref_key"),
                item.text("source_no"),item.text("ref_key")));
        item.put("other_lines",db.rows("""
            SELECT line_no,source_no,source_title,ref_key,outcome FROM un_entry
            WHERE batch_id=? AND line_no<>? AND (source_no=? OR ref_key=?) ORDER BY line_no
            """,batch.text("id"),item.amount("line_no"),item.text("source_no"),item.text("ref_key")));
        item.put("opinions",db.rows("SELECT * FROM un_opinion WHERE entry_no=? ORDER BY no",item.amount("seq")));
        return item.all();
    }

    static JsonObject review(Ledger db, Fields args) throws SQLException {
        Fields batch=Register.batch(db,args,true);
        Register.expect(batch,"checking");
        Family family=Family.read(batch);
        batch.put("currency",args.currency());
        Fields item=get(db,batch,args.amount("line"));
        String action=args.required("action");
        String memo=args.required("memo");
        Long destination=null;
        int revision=0;
        Fields correction=args.child("correction");
        Fields proposed=item.has("proposal") ? item.child("proposal") : item.child("body");
        if (Set.of("new","amend","join").contains(action)) {
            for (var field:correction.all().entrySet())
                proposed.put(field.getKey(),field.getValue());
            proposed=family.normalize(proposed,batch);
            if ("new".equals(action)) destination=item.amount("seq");
            else {
                destination=args.amount("object_id",item.amount("destination"));
                Fields target=Register.subject(db,args,destination);
                if (!family.key().equals(target.text("family")))
                    throw new BusinessFault("并号时请使用同一本台账");
                revision=target.integer("revision",1);
            }
            db.write("""
                UPDATE un_entry SET source_no=?,source_title=?,ref_key=?,discriminator=?,proposal=?
                WHERE seq=?
                """,proposed.text(family.number()),proposed.text("name"),family.reference(proposed),
                    family.distinguishing(proposed),proposed.all(),item.amount("seq"));
        } else if ("check".equals(action)) {
            destination=item.has("destination") ? item.amount("destination") : null;
            revision=item.integer("base_revision",0);
        } else if (!"skip".equals(action)) {
            throw new BusinessFault("请选用新建、并号、修改或留在原簿");
        }
        db.write("""
            INSERT INTO un_opinion(entry_no,action_name,operator,discussed,memo,target,amendment)
            VALUES (?,?,?,?,?,?,?)
            """,item.amount("seq"),action,args.user(),args.now(),memo,destination,correction.all());
        db.write("""
            UPDATE un_entry SET outcome=?,destination=?,base_revision=?,checked_by=?,checked_at=?,comment_text=?
            WHERE seq=?
            """,action,destination,revision,args.user(),args.now(),memo,item.amount("seq"));
        return entry(db,args);
    }

    static JsonObject assent(Ledger db, Fields args) throws SQLException {
        Fields batch=Register.batch(db,args,true);
        Register.expect(batch,"checking");
        String id=batch.text("id"), memo=args.required("memo");
        String sql="batch_id=? AND outcome='check' AND flag='amendment'";
        var values=new ArrayList<Object>(List.of(id));
        if (args.has("lines")) {
            JsonArray selected=args.items("lines");
            if (selected.isEmpty()) throw new BusinessFault("请勾选同意更新的行");
            sql+=" AND line_no IN ("+"?,".repeat(selected.size()-1)+"?)";
            for (JsonElement n:selected) values.add(n.getAsInt());
        }
        var bind=new ArrayList<Object>(List.of(args.user(),args.now(),memo));
        bind.addAll(values);
        db.write("""
            INSERT INTO un_opinion(entry_no,action_name,operator,discussed,memo,target)
            SELECT seq,'amend',?,?,?,destination FROM un_entry WHERE
            """+sql,bind.toArray());
        int n=db.write("""
            UPDATE un_entry SET outcome='amend',checked_by=?,checked_at=?,comment_text=? WHERE
            """+sql,bind.toArray());
        var result=Intake.detail(db,args);
        result.addProperty("assented",n);
        return result;
    }
}
