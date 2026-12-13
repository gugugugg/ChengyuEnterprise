package cn.chengyu.commerce.register;


import cn.chengyu.commerce.*;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;

import java.sql.SQLException;
import java.time.LocalDate;
import java.time.format.DateTimeParseException;
import java.util.ArrayList;
import java.util.List;

import static cn.chengyu.commerce.Fields.obj;

/** 接入商品科、会员中心和采购部的交接表。各表可分卷。 */
final class Intake {
    static void configure(Directory routes) {
        routes.on("register/open", Intake::open);
        routes.on("register/part", Intake::part);
        routes.on("register/submit", Intake::submit);
        routes.on("register/booklet", Intake::detail);
        routes.on("register/batches", Intake::batches);
        routes.on("register/withdraw", Intake::withdraw);
    }

    static JsonObject open(Ledger db, Fields args) throws SQLException {
        String id=args.required("id");
        var old=db.find("SELECT * FROM un_batch WHERE id=? AND store_id=?",id,args.store());
        if (old!=null) return old;
        Family kind=Family.read(args);
        String day=LocalDate.parse(args.text("as_of",args.today())).toString();
        db.write("""
            INSERT INTO un_batch(id,store_id,source,family,title,as_of,collector,state,planned,
                                 opened_at,label,notes)
            VALUES (?,?,?,?,?,?,?,'collecting',?,?,?,?)
            """,id,args.store(),args.required("source"),kind.key(),args.required("title"),
                day,args.user(),args.amount("planned"),args.now(),args.text("label"),args.text("notes"));
        return Register.batch(db,args,false).all();
    }

    static JsonObject part(Ledger db, Fields args) throws SQLException {
        Fields batch=Register.batch(db,args,true);
        String id=batch.text("id");
        int part=args.integer("part_no",1);
        JsonObject past=db.find("SELECT * FROM un_part WHERE batch_id=? AND part_no=?",id,part);
        if (past!=null) return past;
        Register.expect(batch,"collecting");
        batch.put("currency",args.currency());
        Family family=Family.read(batch);
        int first=args.integer("first_line",batch.integer("received",0)+1);
        int line=first;
        var values=new ArrayList<Object[]>();
        for (JsonElement entry : args.items("rows")) {
            Fields body=new Fields(entry.getAsJsonObject());
            try {
                Fields normalized=family.normalize(body,batch);
                values.add(new Object[] {id,line,part,body.text(family.number()),normalized.text("name"),
                    family.distinguishing(normalized),family.reference(normalized),body.all(),
                    normalized.all(),"waiting",null,null});
            } catch (BusinessFault | DateTimeParseException | NumberFormatException ex) {
                values.add(new Object[] {id,line,part,body.text(family.number()),body.text("name"),
                    null,null,body.all(),null,"check","format",ex.getMessage()});
            }
            line++;
        }
        db.batch("""
            INSERT INTO un_entry (batch_id,line_no,part_no,source_no,source_title,discriminator,
                                  ref_key,body,proposal,outcome,flag,comment_text)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
            """,values);
        db.write("""
            INSERT INTO un_part(batch_id,part_no,first_line,last_line,accepted,remark,received_at)
            VALUES (?,?,?,?,?,?,?)
            """,id,part,first,line-1,values.size(),args.text("remark"),args.now());
        db.write("UPDATE un_batch SET received=received+? WHERE id=?",values.size(),id);
        return db.find("SELECT * FROM un_part WHERE batch_id=? AND part_no=?",id,part);
    }

    static JsonObject submit(Ledger db, Fields args) throws SQLException {
        Fields batch=Register.batch(db,args,true);
        Register.expect(batch,"collecting");
        if (batch.amount("received")!=batch.amount("planned"))
            throw new BusinessFault("分卷记录数与封面不符");
        Findings.prepare(db,batch);
        db.write("UPDATE un_batch SET state='checking',submitted_at=? WHERE id=?",args.now(),batch.text("id"));
        return detail(db,args);
    }

    static JsonObject detail(Ledger db, Fields args) throws SQLException {
        Fields batch=Register.batch(db,args,false);
        String id=batch.text("id");
        batch.put("parts",db.rows("SELECT * FROM un_part WHERE batch_id=? ORDER BY part_no",id));
        batch.put("counts",db.rows("""
            SELECT outcome,flag,count(*) AS n FROM un_entry WHERE batch_id=?
            GROUP BY outcome,flag ORDER BY outcome,flag
            """,id));
        batch.put("pending",db.number("""
            SELECT count(*) FROM un_entry WHERE batch_id=? AND outcome IN ('waiting','check')
            """,id));
        return batch.all();
    }

    static JsonObject batches(Ledger db, Fields args) throws SQLException {
        String sql="SELECT * FROM un_batch WHERE store_id=?";
        var values=new ArrayList<Object>(List.of(args.store()));
        for (String field: List.of("family","source","state","label")) {
            if (args.has(field)) {
                sql+=" AND "+field+"=?";
                values.add(args.text(field));
            }
        }
        return db.page(args,sql,values,"opened_at DESC,id DESC");
    }

    static JsonObject withdraw(Ledger db, Fields args) throws SQLException {
        Fields batch=Register.batch(db,args,true);
        Register.expect(batch,"checking","collecting");
        db.write("UPDATE un_batch SET state='withdrawn',confirmed_by=?,confirmed_at=?,notes=? WHERE id=?",
                 args.user(),args.now(),args.required("reason"),batch.text("id"));
        return detail(db,args);
    }
}
