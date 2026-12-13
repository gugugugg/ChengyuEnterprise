package cn.chengyu.commerce.circular;


import cn.chengyu.commerce.*;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;

import java.sql.SQLException;
import java.util.ArrayList;
import java.util.List;
import java.util.Set;

import static cn.chengyu.commerce.Fields.obj;

/** 资料室按柜组分发核准册。旧收款机凭桌号领取。 */
public final class Circular {
    static final Set<String> BOOKS = Set.of("item","member","campaign","vendor");

    public static void configure(Directory routes) {
        routes.on("circular/add",Circular::subscribe);
        routes.on("circular/retire",Circular::retire);
        routes.on("circular/subscriptions",Circular::desks);
        routes.on("circular/status",Circular::status);
        Assembly.configure(routes);
        Handover.configure(routes);
    }

    static Fields subscription(Ledger db, Fields args, boolean exclusive) throws SQLException {
        return db.need("领用登记","""
            SELECT * FROM rd_subscriber WHERE store_id=? AND desk=? AND family=?
            """+(exclusive?" FOR UPDATE":""),args.store(),args.required("desk"),args.required("family"));
    }

    static JsonObject subscribe(Ledger db, Fields args) throws SQLException {
        String desk=args.required("desk"),family=args.required("family");
        if (!BOOKS.contains(family)) throw new BusinessFault("此类登记簿暂不下放");
        db.write("""
            INSERT INTO rd_subscriber(store_id,desk,family,title,registered,recipient,state)
            VALUES(?,?,?,?,?,?,'active')
            ON DUPLICATE KEY UPDATE title=?,recipient=?,state='active'
            """,args.store(),desk,family,args.text("title",desk),args.now(),args.user(),
                args.text("title",desk),args.user());
        return subscription(db,args,false).all();
    }

    static JsonObject retire(Ledger db, Fields args) throws SQLException {
        Fields desk=subscription(db,args,true);
        db.write("""
            UPDATE rd_subscriber SET state='retired' WHERE store_id=? AND desk=? AND family=?
            """,args.store(),desk.text("desk"),desk.text("family"));
        return subscription(db,args,false).all();
    }

    static JsonObject desks(Ledger db, Fields args) throws SQLException {
        String sql="""
            SELECT s.*,
             (SELECT count(*) FROM un_release u WHERE u.store_id=s.store_id AND u.family=s.family
              AND u.no>s.confirmed_no) AS waiting,
             (SELECT count(*) FROM rd_packet p WHERE p.store_id=s.store_id AND p.desk=s.desk
              AND p.family=s.family AND p.state IN ('ready','delivered')) AS outstanding
            FROM rd_subscriber s WHERE s.store_id=?
            """;
        var bind=new ArrayList<Object>(List.of(args.store()));
        for (String field:List.of("desk","family","state")) {
            if (args.has(field)) {
                sql+=" AND s."+field+"=?";
                bind.add(args.text(field));
            }
        }
        return db.page(args,sql,bind,"s.desk,s.family");
    }

    static JsonObject status(Ledger db, Fields args) throws SQLException {
        var desk=subscription(db,args,false);
        desk.put("updates",db.rows("""
            SELECT kind,count(*) AS entries,count(distinct object_id) AS objects,
                   min(no) AS first_no,max(no) AS last_no
            FROM un_release WHERE store_id=? AND family=? AND no>? GROUP BY kind ORDER BY kind
            """,args.store(),desk.text("family"),desk.amount("confirmed_no")));
        desk.put("pending",db.rows("""
            SELECT id,title,state,created_at,delivered,entries,low_mark,high_mark
            FROM rd_packet WHERE store_id=? AND desk=? AND family=?
            AND state IN ('ready','delivered') ORDER BY created_at,id
            """,args.store(),desk.text("desk"),desk.text("family")));
        return desk.all();
    }
}
