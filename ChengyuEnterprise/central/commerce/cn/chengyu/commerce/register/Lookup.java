package cn.chengyu.commerce.register;


import cn.chengyu.commerce.*;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;

import java.sql.SQLException;
import java.util.ArrayList;
import java.util.List;

import static cn.chengyu.commerce.Fields.obj;

public final class Lookup {
    static void configure(Directory routes) {
        routes.on("register/search", Lookup::search);
        routes.on("register/dossier", Lookup::dossier);
        routes.on("register/resolve", Lookup::resolve);
        routes.on("register/aliases", Lookup::aliases);
        routes.on("register/history", Lookup::history);
        routes.on("register/roll", Lookup::roll);
    }

    static JsonObject search(Ledger db, Fields args) throws SQLException {
        String sql="""
            SELECT object_id,title,ref_key,local_no,state,revision,effective,last_batch
            FROM un_object WHERE store_id=? AND family=?
            """;
        List<Object> values=new ArrayList<>(List.of(args.store(),Family.read(args).key()));
        if (args.has("q")) {
            sql+="""
                 AND (title LIKE ? OR ref_key LIKE ? OR local_no LIKE ? OR object_id IN
                     (SELECT object_id FROM un_alias WHERE store_id=? AND family=? AND token=?))
                """;
            String term="%"+args.text("q")+"%";
            values.addAll(List.of(term,term,term,args.store(),args.text("family"),Family.code(args.text("q"))));
        }
        if (args.has("state")) {
            sql+=" AND state=?";
            values.add(args.text("state"));
        }
        if (args.has("batch")) {
            sql+=" AND last_batch=?";
            values.add(args.text("batch"));
        }
        return db.page(args,sql,values,"local_no,object_id");
    }

    static JsonObject dossier(Ledger db, Fields args) throws SQLException {
        long key=args.amount("object_id");
        Fields value=Register.subject(db,args,key);
        value.put("identities",db.rows("""
            SELECT source,source_no,first_batch,current_batch FROM un_identity
            WHERE object_id=? ORDER BY source,source_no
            """,key));
        value.put("aliases",db.rows("SELECT * FROM un_alias WHERE object_id=? ORDER BY starts,assignment",key));
        value.put("editions",db.rows("""
            SELECT revision,batch_id,effective,editor,changed_at,reason FROM un_revision
            WHERE object_id=? ORDER BY revision DESC
            """,key));
        return value.all();
    }

    static JsonObject history(Ledger db, Fields args) throws SQLException {
        Fields current=Register.subject(db,args,args.amount("object_id"));
        long id=current.amount("object_id");
        long target=args.amount("revision",current.amount("revision"));
        long from=args.amount("base",target-1);
        Fields later=db.need("档案版本","SELECT * FROM un_revision WHERE object_id=? AND revision=?",id,target);
        JsonObject prior=db.find("SELECT * FROM un_revision WHERE object_id=? AND revision=?",id,from);
        JsonObject oldBody=prior==null ? new JsonObject() : prior.getAsJsonObject("body");
        return obj("current",later.all(),"previous",prior,
                "changes",Family.read(current).changes(oldBody,later.child("body").all()));
    }

    static JsonObject aliases(Ledger db, Fields args) throws SQLException {
        String sql="""
            SELECT a.*,o.local_no,o.title FROM un_alias a JOIN un_object o ON a.object_id=o.object_id
            WHERE a.store_id=? AND a.family=?
            """;
        List<Object> v=new ArrayList<>(List.of(args.store(),Family.read(args).key()));
        for (String col:List.of("channel","origin","object_id")) {
            if (args.has(col)) {
                sql+=" AND a."+col+"=?";
                v.add(args.text(col));
            }
        }
        if (args.has("q")) {
            sql+=" AND a.token LIKE ?";
            v.add("%"+Family.code(args.text("q"))+"%");
        }
        if (args.has("as_of")) {
            sql+=" AND a.starts<=? AND (a.ends IS NULL OR a.ends>=?)";
            v.add(args.text("as_of"));
            v.add(args.text("as_of"));
        }
        return db.page(args,sql,v,"a.token,a.starts DESC,a.assignment DESC");
    }

    public static JsonObject lookup(Ledger db, String store, String family, String code,
                                    String channel, String day) throws SQLException {
        String sql="""
            SELECT a.object_id,a.channel,a.factor,a.display_text,a.origin,a.starts,a.ends,
                   o.local_no,v.body,v.revision,v.effective
            FROM un_alias a JOIN un_object o ON a.object_id=o.object_id
            JOIN un_revision v ON v.object_id=o.object_id AND v.revision=(
                SELECT r.revision FROM un_revision r WHERE r.object_id=o.object_id
                AND r.effective<=? ORDER BY r.effective DESC,r.revision DESC LIMIT 1)
            WHERE a.store_id=? AND a.family=? AND a.token=?
            AND a.starts<=? AND (a.ends IS NULL OR a.ends>?)
            """;
        List<Object> input=new ArrayList<>(List.of(day,store,family,Family.code(code),day,day));
        if (channel!=null) {
            sql+=" AND a.channel=?";
            input.add(channel);
        }
        return db.find(sql+" ORDER BY a.starts DESC,a.assignment DESC LIMIT 1",input.toArray());
    }

    static JsonObject resolve(Ledger db, Fields args) throws SQLException {
        String kind=Family.read(args).key(), day=args.text("as_of",args.today());
        if (!args.has("codes"))
            return lookup(db,args.store(),kind,args.required("code"),args.text("channel"),day);
        var result=new JsonObject();
        for (JsonElement code:args.items("codes")) {
            String token=code.getAsString();
            result.add(token,lookup(db,args.store(),kind,token,args.text("channel"),day));
        }
        return result;
    }

    static JsonObject roll(Ledger db, Fields args) throws SQLException {
        String day=args.text("as_of",args.today());
        String sql="""
            SELECT o.object_id,o.family,o.local_no,v.revision,v.effective,v.body,v.batch_id
            FROM un_object o JOIN un_revision v ON o.object_id=v.object_id
            WHERE o.store_id=? AND o.family=? AND o.object_id>?
            AND v.revision=(SELECT r.revision FROM un_revision r WHERE r.object_id=o.object_id
                   AND r.effective<=? ORDER BY r.effective DESC,r.revision DESC LIMIT 1)
            """;
        var columns=List.of(args.store(),args.required("family"),args.amount("after"),day);
        return db.page(args,sql,columns,"o.object_id");
    }
}
