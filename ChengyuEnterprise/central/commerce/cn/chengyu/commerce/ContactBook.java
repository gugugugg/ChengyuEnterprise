package cn.chengyu.commerce;

import com.google.gson.*;
import java.sql.SQLException;
import static cn.chengyu.commerce.Fields.*;

public final class ContactBook {
    public static void configure(Directory service) {
        service.on("directory/list",ContactBook::list);
        service.on("directory/add",ContactBook::add);
        service.on("directory/update",ContactBook::update);
        service.on("directory/prefer",ContactBook::prefer);
        service.on("directory/remove",ContactBook::remove);
        service.on("directory/find",ContactBook::near);
        service.on("favourites/index",ContactBook::items);
        service.on("favourites/watch",ContactBook::addFavourite);
        service.on("favourites/update",ContactBook::amendFavourite);
        service.on("favourites/delete",ContactBook::discard);
        service.on("favourites/folders",ContactBook::folders);
    }

    private static Fields consignee(Ledger db,String id) throws SQLException {
        return db.need("收货人","SELECT * FROM ec_consignee WHERE id=?",id);
    }

    private static JsonArray list(Ledger db,Fields input) throws SQLException {
        Search filter=new Search(input,"SELECT * FROM ec_consignee")
            .where("member_id=?",input.required("member_id"))
            .equalsAll("region","purpose","city")
            .match("recipient","phone","address","postcode","supplementary");
        if (!input.flag("history",false)) filter.where("enabled=1");
        return filter.list(db,"preferred DESC,modified DESC,id DESC");
    }

    private static void reset(Ledger db,String member,String purpose) throws SQLException {
        db.write("UPDATE ec_consignee SET preferred=0 WHERE member_id=? AND purpose=?",member,purpose);
    }

    private static JsonObject add(Ledger db,Fields input) throws SQLException {
        String key=db.next("ADR",input);
        String person=input.required("member_id");
        String purpose=input.text("purpose","home");
        boolean preferred=input.flag("preferred",false);
        if (preferred) reset(db,person,purpose);
        long homes=db.number("SELECT COUNT(*) FROM ec_consignee WHERE member_id=? AND purpose=?",person,purpose);
        db.write("""
           INSERT INTO ec_consignee(id,region,member_id,purpose,recipient,phone,country,city,district,
            postcode,address,supplementary,sorter,preferred,contactless,installed,modified)
           VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
           """,key,input.text("region",input.store().substring(0,2)),person,purpose,
           input.required("recipient"),input.required("phone"),input.text("country"),input.text("city"),
           input.text("district"),input.text("postcode"),input.required("address"),input.text("supplementary"),
           input.text("location_code"),preferred||homes==0,input.flag("contactless",false),input.now(),input.now());
        return consignee(db,key).all();
    }

    private static JsonObject update(Ledger db,Fields input) throws SQLException {
        Fields old=consignee(db,input.required("id"));
        String ref=old.text("id");
        for (String field:new String[]{"phone","recipient","country","city","district","postcode","address",
                                      "supplementary","purpose","sorter"}) {
            if (input.has(field)) {
                db.write("UPDATE ec_consignee SET "+field+"=?,modified=? WHERE id=?",
                    input.text(field),input.now(),ref);
            }
        }
        if (input.has("contactless")) {
            db.write("UPDATE ec_consignee SET contactless=? WHERE id=?",input.flag("contactless",false),ref);
        }
        if (input.flag("preferred",false)) return prefer(db,input);
        return consignee(db,ref).all();
    }

    private static JsonObject prefer(Ledger db,Fields input) throws SQLException {
        Fields record=consignee(db,input.required("id"));
        reset(db,record.text("member_id"),record.text("purpose"));
        db.write("UPDATE ec_consignee SET preferred=1,modified=? WHERE id=?",input.now(),record.text("id"));
        return consignee(db,record.text("id")).all();
    }

    private static JsonObject remove(Ledger db,Fields input) throws SQLException {
        String id=input.required("id");
        db.write("UPDATE ec_consignee SET enabled=0,preferred=0,modified=? WHERE id=?",input.now(),id);
        return consignee(db,id).all();
    }

    private static JsonObject near(Ledger db,Fields input) throws SQLException {
        return db.need("本区收货人","""
            SELECT * FROM ec_consignee WHERE member_id=? AND region=? AND enabled
            ORDER BY preferred DESC,modified DESC,id DESC LIMIT 1
            """,input.required("member_id"),input.text("region",input.store().substring(0,2))).all();
    }

    private static JsonObject items(Ledger db,Fields input) throws SQLException {
        return new Search(input,"SELECT * FROM ec_wish")
             .equalsAll("store_id","member_id","sku","folder")
             .match("name","sku","memo").page(db,"recorded DESC,id DESC");
    }

    private static JsonObject addFavourite(Ledger db,Fields input) throws SQLException {
        String member=input.required("member_id");
        String sku=input.required("sku");
        String folder=input.text("folder","常购");
        JsonObject previous=db.find("SELECT * FROM ec_wish WHERE member_id=? AND sku=? AND folder=?",
            member,sku,folder);
        if (previous!=null) return previous;
        String id=db.next("WS",input);
        db.write("""
           INSERT INTO ec_wish(id,member_id,store_id,folder,sku,name,price,currency,desired,
             remind_below,recorded,memo) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)
           """,id,member,input.store(),folder,sku,input.text("name"),input.amount("price"),input.currency(),
           input.amount("desired",1000),input.get("remind_below"),input.now(),input.text("memo"));
        return db.find("SELECT * FROM ec_wish WHERE id=?",id);
    }

    private static JsonObject amendFavourite(Ledger db,Fields input) throws SQLException {
        Fields row=db.need("收藏商品","SELECT * FROM ec_wish WHERE id=?",input.required("id"));
        db.write("""
            UPDATE ec_wish SET folder=?,desired=?,remind_below=?,memo=?,reminder=? WHERE id=?
            """,input.text("folder",row.text("folder")),input.amount("desired",row.amount("desired")),
            input.has("remind_below")?input.get("remind_below"):row.get("remind_below"),
            input.text("memo",row.text("memo")),input.text("reminder",row.text("reminder")),row.text("id"));
        return db.find("SELECT * FROM ec_wish WHERE id=?",row.text("id"));
    }

    private static JsonObject discard(Ledger db,Fields input) throws SQLException {
        int n=db.write("DELETE FROM ec_wish WHERE id=?",input.required("id"));
        return obj("removed",n);
    }

    private static JsonArray folders(Ledger db,Fields input) throws SQLException {
        return db.rows("""
            SELECT folder,COUNT(*) products,SUM(ROUND(price*desired/1000)) amount,MAX(recorded) last_edit
            FROM ec_wish WHERE store_id=? AND member_id=? GROUP BY folder ORDER BY folder
            """,input.store(),input.required("member_id"));
    }
}
