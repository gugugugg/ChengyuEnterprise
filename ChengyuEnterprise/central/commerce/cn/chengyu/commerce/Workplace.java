package cn.chengyu.commerce;

import com.google.gson.*;
import java.sql.SQLException;
import static cn.chengyu.commerce.Fields.*;

public final class Workplace {
    public static void configure(Directory directory) {
        directory.on("branch/list",Workplace::branches);
        directory.on("branch/initialize",Workplace::load);
        directory.on("schedule/hours",Workplace::hours);
        directory.on("schedule/write",Workplace::edit);
        directory.on("register/accept",Workplace::accept);
        directory.on("register/batch",Workplace::batch);
        directory.on("register/index",Workplace::index);
        directory.on("register/summary",Workplace::totals);
    }

    static JsonObject load(Ledger db, Fields args) throws SQLException {
        int size = 0;
        for (var value : args.items("shops")) {
            var store=new Fields(value.getAsJsonObject());
            String id = store.required("id");
            db.write("""
                INSERT INTO branch(id,name,region,currency,zone,warehouse_id,address)
                    VALUES(?,?,?,?,?,?,?) AS fresh
                ON DUPLICATE KEY UPDATE name=fresh.name,address=fresh.address,
                    warehouse_id=fresh.warehouse_id
                """,id,store.required("name"),store.text("region"),store.currency(),store.text("zone"),
                store.required("warehouse_id"),store.text("address"));
            int base = switch (store.currency()) {
                case "JPY" -> 380;
                case "USD" -> 750;
                default -> 600;
            };
            db.write("""
                INSERT IGNORE INTO ec_delivery_card(id,store_id,service,name,currency,
                    base_amount,included_grams,step_grams,step_amount,cold_amount,free_at,
                    remote_bp,chilled_free,start_on)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,id+"-B",id,"standard","同城标准",store.currency(),
                base,3000,1000,base/4,base/2,base*10,2000,false,"2016-01-01");
            size++;
        }
        return obj("loaded",size,"orders",db.number("SELECT count(*) FROM ec_order"));
    }

    static JsonArray branches(Ledger db, Fields args) throws SQLException {
        return db.rows("SELECT * FROM branch ORDER BY id");
    }

    static JsonObject hours(Ledger db, Fields args) throws SQLException {
        return db.need("门店","SELECT * FROM branch WHERE id=?",args.store()).all();
    }

    static JsonObject edit(Ledger db, Fields args) throws SQLException {
        db.write("UPDATE branch SET day_start=?,cutoff=?,enabled=? WHERE id=?",
            args.required("day_start"),args.required("cutoff"),args.flag("enabled",true),args.store());
        return hours(db,args);
    }

    static JsonObject accept(Ledger db, Fields args) throws SQLException {
        int stored = db.write("""
            INSERT INTO ec_mirror(id,store_id,kind,ref,day,local_revision,envelope,payload,arrived)
            VALUES(?,?,?,?,?,?,?,?,?) AS arrival ON DUPLICATE KEY UPDATE arrived=arrival.arrived,
              payload=arrival.payload,envelope=arrival.envelope,local_revision=arrival.local_revision
            """,args.required("id"),args.store(),args.required("kind"),args.text("ref"),
            args.text("day",args.today()),args.integer("revision",0),args.text("envelope"),
            args.get("payload"),args.now());
        return obj("id",args.text("id"),"changes",stored);
    }

    static JsonObject batch(Ledger db, Fields args) throws SQLException {
        int count = 0;
        for (JsonElement line : args.items("items")) {
            Fields receipt=new Fields(line.getAsJsonObject());
            receipt.put("now",args.now());
            receipt.put("today",args.today());
            accept(db,receipt);
            count++;
        }
        return obj("received",count);
    }

    static JsonObject index(Ledger db, Fields args) throws SQLException {
        return new Search(args,"SELECT * FROM ec_mirror")
            .equalsAll("store_id","kind","ref")
            .period("day").match("ref","id").page(db,"arrived DESC,id DESC");
    }

    static JsonArray totals(Ledger db, Fields args) throws SQLException {
        return new Search(args,"""
            SELECT store_id,day,kind,COUNT(*) AS entries,
                   SUM(COALESCE(payload->>'$.net',0)) AS sales,
                   SUM(COALESCE(payload->>'$.amount',0)) AS amount
              FROM ec_mirror
            """).equalsAll("store_id","kind")
            .period("day")
            .group("store_id,day,kind")
            .list(db,"day DESC,kind");
    }
}
