package cn.chengyu.commerce.register;


import cn.chengyu.commerce.*;
import com.google.gson.JsonObject;

import java.sql.SQLException;
import java.util.ArrayList;
import java.util.List;
import java.util.Set;

import static cn.chengyu.commerce.Fields.obj;

/**
 * 商号、货号、会员卡和活动编号的统一登记。
 * 旧号在本店的每个受理渠道单独编目，营业时只需要查当日有效记录。
 */
public final class Register {
    public static void configure(Directory directory) {
        Intake.configure(directory);
        Findings.configure(directory);
        Publication.configure(directory);
        Lookup.configure(directory);
        directory.on("register/catalogue", Register::summary);
        directory.on("register/associations", Register::associations);
    }

    static Fields batch(Ledger db, Fields args, boolean exclusive) throws SQLException {
        return db.need("登记簿", "SELECT * FROM un_batch WHERE id=? AND store_id=?"
                + (exclusive ? " FOR UPDATE" : ""), args.required("id"), args.store());
    }

    static Fields subject(Ledger db, Fields args, long key) throws SQLException {
        return db.need("档案", "SELECT * FROM un_object WHERE store_id=? AND object_id=?",
                args.store(), key);
    }

    static void expect(Fields record, String... states) {
        if (!Set.of(states).contains(record.text("state"))) {
            throw new BusinessFault("请核对登记簿的当前办理进度");
        }
    }

    static JsonObject summary(Ledger db, Fields args) throws SQLException {
        return obj("store_id", args.store(),
            "families", db.rows("""
                SELECT family,count(*) AS objects,
                       sum(state='active') AS active,
                       max(effective) AS recent,
                       sum(revision>1) AS amended
                FROM un_object WHERE store_id=? GROUP BY family ORDER BY family
                """,args.store()),
            "open", db.rows("""
                SELECT family,state,count(*) AS batches, sum(received) AS entries
                FROM un_batch WHERE store_id=? AND state NOT IN ('issued','withdrawn')
                GROUP BY family,state ORDER BY family,state
                """,args.store()),
            "identities", db.rows("""
                SELECT source,family,count(*) AS numbers,count(distinct object_id) AS objects
                FROM un_identity WHERE store_id=? GROUP BY source,family ORDER BY source,family
                """,args.store()),
            "last_release",db.number("SELECT max(no) FROM un_release WHERE store_id=?",args.store()));
    }

    static JsonObject associations(Ledger db, Fields args) throws SQLException {
        Family family = Family.read(args);
        String sql = """
            SELECT i.source,i.source_no,i.object_id,i.first_batch,i.current_batch,
                   o.title,o.state,o.revision,o.local_no,o.effective
            FROM un_identity i JOIN un_object o ON o.object_id=i.object_id
            WHERE i.store_id=? AND i.family=?
            """;
        List<Object> values = new ArrayList<>(List.of(args.store(),family.key()));
        if (args.has("source")) {
            sql += " AND i.source=?";
            values.add(args.text("source"));
        }
        if (args.has("q")) {
            sql += " AND (i.source_no LIKE ? OR o.title LIKE ? OR o.local_no=?)";
            String term = "%"+args.text("q")+"%";
            values.addAll(List.of(term,term,args.text("q")));
        }
        if (args.flag("combined",false)) {
            sql += """
                AND EXISTS (SELECT 1 FROM un_identity ii
                    WHERE ii.object_id=i.object_id AND (ii.source<>i.source OR ii.source_no<>i.source_no))
                """;
        }
        return db.page(args,sql,values,"i.source,i.source_no");
    }
}
