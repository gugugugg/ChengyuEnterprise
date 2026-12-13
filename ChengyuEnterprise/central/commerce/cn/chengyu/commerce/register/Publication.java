package cn.chengyu.commerce.register;


import cn.chengyu.commerce.*;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;

import java.sql.SQLException;
import java.util.ArrayList;
import java.util.List;

import static cn.chengyu.commerce.Fields.obj;

/** 核发日登记簿。业务号已在下户与会签环节配妥。 */
final class Publication {
    static void configure(Directory routes) {
        routes.on("register/issue", Publication::issue);
        routes.on("register/release", Publication::releases);
        routes.on("register/alias", Publication::archiveAlias);
        routes.on("register/end-alias", Publication::endAlias);
    }

    static JsonObject issue(Ledger db, Fields args) throws SQLException {
        Fields batch=Register.batch(db,args,true);
        String id=batch.text("id"), kind=batch.text("family"), store=batch.store();
        String origin=batch.text("source"), day=batch.text("as_of");
        if ("issued".equals(batch.text("state"))) return Intake.detail(db,args);
        Register.expect(batch,"checking");
        JsonObject pending=db.find("""
            SELECT line_no FROM un_entry WHERE batch_id=? AND outcome IN ('waiting','check') LIMIT 1
            """,id);
        if (pending!=null)
            throw new BusinessFault("交接单尚有未复核的项目，第 "+pending.get("line_no")+" 行");
        JsonObject collision=db.find("""
            SELECT source_no FROM un_entry WHERE batch_id=? AND outcome<>'skip'
            GROUP BY source_no HAVING count(*)>1 LIMIT 1
            """,id);
        if (collision!=null)
            throw new BusinessFault("同一来源编号只能留一条受理意见 "+collision.get("source_no"));

        Family family=Family.read(batch);
        String number="$."+family.number();
        db.write("""
            INSERT INTO un_object(object_id,store_id,family,title,discriminator,ref_key,local_no,
                                  state,revision,effective,last_batch,body)
            SELECT destination,?,?,source_title,discriminator,ref_key,
                   json_unquote(json_extract(proposal,?)),proposal->>'$.status',1,?,batch_id,proposal
            FROM un_entry WHERE batch_id=? AND outcome='new'
            """,store,kind,number,day,id);
        db.write("""
            UPDATE un_object o JOIN un_entry e ON o.object_id=e.destination
            SET o.title=e.source_title,o.discriminator=e.discriminator,o.ref_key=e.ref_key,
                o.state=e.proposal->>'$.status',o.revision=o.revision+1,
                o.effective=?,o.last_batch=?,o.body=e.proposal
            WHERE e.batch_id=? AND e.outcome='amend'
            """,day,id,id);
        db.write("""
            INSERT INTO un_identity(store_id,family,source,source_no,object_id,first_batch,current_batch)
            SELECT ?,?,?,e.source_no,e.destination,?,? FROM un_entry e
            WHERE e.batch_id=? AND e.outcome<>'skip'
            ON DUPLICATE KEY UPDATE object_id=e.destination,current_batch=?
            """,store,kind,origin,id,id,id,id);
        db.write("""
            INSERT INTO un_revision(object_id,revision,batch_id,effective,changed_at,editor,reason,body)
            SELECT object_id,revision,last_batch,effective,?,?,?,body FROM un_object
            WHERE store_id=? AND family=? AND last_batch=?
            """,args.now(),args.user(),args.text("memo",batch.text("title")),store,kind,id);

        db.write("""
            UPDATE un_alias a JOIN un_entry e ON e.destination=a.object_id
            SET a.ends=date_sub(?,INTERVAL 1 DAY)
            WHERE e.batch_id=? AND e.outcome='amend' AND a.origin=? AND a.ends IS NULL
            """,day,id,origin);
        addAliases(db,batch,args);
        db.write("""
            INSERT INTO un_release(store_id,family,kind,object_id,revision,document,effective,publisher,ready_at)
            SELECT ?,?,e.outcome,e.destination,o.revision,e.batch_id,?,?,?
            FROM un_entry e JOIN un_object o ON o.object_id=e.destination
            WHERE e.batch_id=? AND e.outcome IN ('new','amend','join') ORDER BY e.line_no
            """,store,kind,day,args.user(),args.now(),id);
        db.write("UPDATE un_batch SET state='issued',confirmed_by=?,confirmed_at=? WHERE id=?",
                args.user(),args.now(),id);
        return Intake.detail(db,args);
    }

    static void addAliases(Ledger db, Fields batch, Fields args) throws SQLException {
        long after=0;
        Family family=Family.read(batch);
        while (true) {
            var block=db.rows("""
                SELECT seq,destination,outcome,proposal FROM un_entry
                WHERE batch_id=? AND seq>? AND outcome IN ('new','amend','join')
                ORDER BY seq LIMIT 1000
                """,batch.text("id"),after);
            if (block.isEmpty()) return;
            List<Object[]> additions=new ArrayList<>();
            for (JsonElement node:block) {
                Fields line=new Fields(node.getAsJsonObject());
                after=line.amount("seq");
                for (Family.Alias alias:family.aliases(line.child("proposal"),batch)) {
                    additions.add(new Object[] {line.amount("destination"),batch.store(),family.key(),
                        alias.channel(),alias.token(),alias.printed(),alias.factor(),alias.starts(),
                        alias.ends(),batch.text("source"),args.user()});
                }
            }
            db.batch("""
                INSERT INTO un_alias (object_id,store_id,family,channel,token,display_text,
                                      factor,starts,ends,origin,issuer)
                VALUES (?,?,?,?,?,?,?,?,?,?,?)
                """,additions);
        }
    }

    static void release(Ledger db, Fields args, Fields subject, String kind, String day) throws SQLException {
        db.write("""
            INSERT INTO un_release(store_id,family,kind,object_id,revision,document,effective,publisher,ready_at)
            VALUES (?,?,?,?,?,?,?,?,?)
            """,args.store(),subject.text("family"),kind,subject.amount("object_id"),subject.amount("revision"),
                subject.text("last_batch"),day,args.user(),args.now());
    }

    static JsonObject archiveAlias(Ledger db, Fields args) throws SQLException {
        Fields subject=Register.subject(db,args,args.amount("object_id"));
        String code=args.required("code");
        String starts=args.text("starts",args.today());
        var key=db.append("""
            INSERT INTO un_alias(object_id,store_id,family,channel,token,display_text,factor,
                                 starts,ends,origin,issuer)
            VALUES (?,?,?,?,?,?,?,?,?,'counter',?)
            """,subject.amount("object_id"),args.store(),subject.text("family"),args.text("channel","package"),
                Family.code(code),code,args.decimal("factor",java.math.BigDecimal.ONE),starts,args.text("ends"),args.user());
        release(db,args,subject,"alias",starts);
        return db.find("SELECT * FROM un_alias WHERE assignment=?",key);
    }

    static JsonObject endAlias(Ledger db, Fields args) throws SQLException {
        Fields old=db.need("对照号","SELECT * FROM un_alias WHERE assignment=? AND store_id=?",
                args.amount("assignment"),args.store());
        Fields subject=Register.subject(db,args,old.amount("object_id"));
        String ends=args.text("ends",args.today());
        db.write("UPDATE un_alias SET ends=? WHERE assignment=?",ends,old.amount("assignment"));
        release(db,args,subject,"retire",ends);
        return db.find("SELECT * FROM un_alias WHERE assignment=?",old.amount("assignment"));
    }

    static JsonObject releases(Ledger db, Fields args) throws SQLException {
        String sql="""
            SELECT r.no,r.kind,r.family,r.document,r.effective,r.publisher,r.ready_at,
                   r.object_id,r.revision,o.local_no,v.body
            FROM un_release r JOIN un_object o ON o.object_id=r.object_id
            JOIN un_revision v ON v.object_id=r.object_id AND v.revision=r.revision
            WHERE r.store_id=? AND r.no>?
            """;
        List<Object> argsList=new ArrayList<>(List.of(args.store(),args.amount("after")));
        if (args.has("family")) {
            sql+=" AND r.family=?";
            argsList.add(args.text("family"));
        }
        if (args.has("to")) {
            sql+=" AND r.no<=?";
            argsList.add(args.amount("to"));
        }
        return db.page(args,sql,argsList,"r.no");
    }
}
