package cn.chengyu.commerce;

import cn.chengyu.link.DeliveryRate;
import com.google.gson.*;
import java.sql.SQLException;
import java.util.List;
import static cn.chengyu.commerce.Fields.*;

public final class DeliveryQuote {
    public static void configure(Directory directory) {
        directory.on("rate-cards/index",DeliveryQuote::index);
        directory.on("rate-cards/issue",DeliveryQuote::issue);
        directory.on("rate-cards/archive",DeliveryQuote::archive);
        directory.on("rate-cards/preflight",DeliveryQuote::estimate);
        directory.on("rate-cards/select",DeliveryQuote::select);
    }

    private static JsonObject index(Ledger db, Fields input) throws SQLException {
        return new Search(input,"SELECT * FROM ec_delivery_card")
            .equalsAll("store_id","service","state")
            .match("id","name","service")
            .page(db,"start_on DESC,id");
    }

    private static JsonObject issue(Ledger db, Fields input) throws SQLException {
        String id=db.next("DC",input);
        db.write("""
            INSERT INTO ec_delivery_card(id,store_id,service,name,currency,base_amount,included_grams,
                step_grams,step_amount,cold_amount,free_at,remote_bp,chilled_free,start_on,end_on)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,id,input.store(),input.required("service"),input.required("name"),input.currency(),
            input.amount("base_amount"),input.amount("included_grams",3000),
            input.amount("step_grams",1000),input.amount("step_amount"),input.amount("cold_amount"),
            input.amount("free_at"),input.integer("remote_bp",0),input.flag("chilled_free",false),
            input.text("start_on",input.today()),input.text("end_on"));
        return db.find("SELECT * FROM ec_delivery_card WHERE id=?",id);
    }

    private static JsonObject archive(Ledger db, Fields input) throws SQLException {
        String id=input.required("id");
        db.write("UPDATE ec_delivery_card SET state='archived',end_on=? WHERE id=?",input.today(),id);
        return db.need("配送报价表","SELECT * FROM ec_delivery_card WHERE id=?",id).all();
    }

    private static JsonObject select(Ledger db, Fields input) throws SQLException {
        String day=input.text("day",input.today());
        return db.need("适用的配送报价表","""
           SELECT * FROM ec_delivery_card WHERE store_id=? AND service=?
             AND start_on<=? AND (end_on IS NULL OR end_on>?) AND state='active'
           ORDER BY start_on DESC,id DESC LIMIT 1
           """,input.store(),input.text("service","standard"),day,day).all();
    }

    public static JsonObject estimate(Ledger db, Fields input) throws SQLException {
        Fields card=new Fields(select(db,input));
        var book=new DeliveryRate(
            card.amount("base_amount"),card.amount("included_grams"),
            card.integer("step_grams",1000),card.amount("step_amount"),
            card.amount("cold_amount"),card.amount("free_at"),
            card.integer("remote_bp",0),card.flag("chilled_free",false));
        long weight=input.amount("weight_grams");
        boolean frozen=input.flag("chilled",false);
        if (weight==0) {
            for (var item : input.items("lines")) {
                Fields line=new Fields(item.getAsJsonObject());
                weight+=line.amount("weight_grams");
                String kind=line.text("storage","N");
                if (kind.equals("C") || kind.equals("F")) frozen=true;
            }
        }
        List<DeliveryRate.Charge> charges=book.explain(input.amount("gross"),weight,frozen,input.flag("remote",false));
        long charge=DeliveryRate.sum(charges);
        return obj("id",card.text("id"),"name",card.text("name"),"service",card.text("service"),
            "fee",charge,"parts",charges,"currency",card.currency(),"weight_grams",weight,"chilled",frozen);
    }
}
