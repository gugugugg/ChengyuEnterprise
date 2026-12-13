package cn.chengyu.commerce.agency;

import cn.chengyu.commerce.*;
import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import java.sql.SQLException;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import static cn.chengyu.commerce.Fields.obj;

final class Assignment {
    static final List<String> BOOKS=List.of("sales","ledger","inventory","club");

    static String area(String book,Fields place) {
        return switch(book) {
            case "sales","ledger" -> place.store();
            case "inventory" -> place.text("warehouse",place.text("warehouse_id"));
            case "club" -> place.currency();
            default -> throw new BusinessFault("不支持的主办账册");
        };
    }

    static Fields branch(Ledger db,String key) throws SQLException {
        return db.need("营业网点","SELECT id AS store_id,name,address,currency,region,warehouse_id,zone FROM branch WHERE id=?",key);
    }

    static Fields find(Ledger db,Fields args,String book,String home) throws SQLException {
        String date=args.text("on_date",args.today());
        Fields place=branch(db,home);
        String scope=area(book,place);
        JsonObject head=obj("home",home,"name",place.text("name"),"currency",place.currency(),
            "area",scope,"book",book,"on_date",date,"outlet",args.store(),"requested",home);
        JsonObject seat=db.find("""
            SELECT c.mandate,c.service,c.clerk,c.mode AS setting,c.office,c.scope_id,c.allowance,c.validity,
                   c.accepts_remote,m.home AS coordinator,m.label,m.run_id,m.contact,m.comparison,m.effective,
                   m.valid_until,r.state AS stage,r.first_day,r.as_of,s.state AS channel
            FROM cf_mandate m JOIN cf_counter c ON c.mandate=m.id
            JOIN hc_run r ON r.id=m.run_id JOIN hc_stream s ON s.run_id=m.run_id AND s.book=c.book
            WHERE c.book=? AND c.scope_id=? AND m.state='signed' AND m.effective<=?
            AND (m.valid_until IS NULL OR m.valid_until>?)
            ORDER BY m.effective DESC,m.confirmed DESC,m.id DESC LIMIT 1
            """,book,scope,date,date);
        if (seat==null) {
            head.addProperty("route","branch");
            head.addProperty("basis","原营业点承办");
            return new Fields(head);
        }
        seat.entrySet().forEach(x -> head.add(x.getKey(),x.getValue()));
        Fields selected=new Fields(head);
        String setting=selected.text("setting");
        String route=setting;
        String explanation;
        if ("branch".equals(setting)||"suspend".equals(setting)) {
            route="branch";
            explanation="按会办通知由门店接管";
        } else if (!"open".equals(selected.text("channel"))) {
            route="branch";
            explanation="该册暂缓移交";
        } else {
            switch (selected.text("stage")) {
                case "central" -> explanation="使用已选定的地区柜面";
                case "parallel" -> {
                    route="compare";
                    explanation="原店承办并显示区域数";
                }
                default -> {
                    route="branch";
                    explanation="门店交接处尚未切换";
                }
            }
        }
        selected.put("route",route);
        selected.put("basis",explanation);
        boolean remote=!home.equals(args.store());
        selected.put("remote",remote);
        selected.put("available",!remote || selected.flag("accepts_remote",true));
        return selected;
    }

    static Fields require(Ledger db,Fields args,String book,String home) throws SQLException {
        var record=find(db,args,book,home);
        if (!"central".equals(record.text("route")))
            throw new BusinessFault("该账册仍由网点承办");
        if (!record.flag("available",false))
            throw new BusinessFault("该受理席只办理原店业务");
        if (!args.currency().equals(record.currency()))
            throw new BusinessFault("请转原营业币种服务台");
        return record;
    }

    static JsonObject source(Ledger db,Fields args) throws SQLException {
        return find(db,args,args.required("book"),args.text("home",args.store())).all();
    }

    static JsonObject overview(Ledger db,Fields args) throws SQLException {
        JsonArray branches=db.rows("SELECT * FROM branch ORDER BY region,id");
        JsonArray rows=new JsonArray();
        Map<String,Integer> counts=new LinkedHashMap<>();
        Map<String,String> custodians=new LinkedHashMap<>();
        for (JsonElement node:branches) {
            Fields branch=new Fields(node.getAsJsonObject());
            if (args.has("region") && !branch.text("region").equals(args.text("region"))) continue;
            JsonObject items=obj();
            int group=0,parallel=0;
            for (String book:BOOKS) {
                Fields desk=find(db,args,book,branch.text("id"));
                items.add(book,desk.all());
                String mode=desk.text("route");
                counts.merge(mode,1,Integer::sum);
                if ("central".equals(mode)) {
                    group++;
                    custodians.put(book+"/"+desk.text("area"),desk.text("run_id"));
                }
                if ("compare".equals(mode)) parallel++;
            }
            rows.add(obj("store_id",branch.text("id"),"region",branch.text("region"),
                "name",branch.text("name"),"currency",branch.currency(),"warehouse",branch.text("warehouse_id"),
                "central",group,"parallel",parallel,"branch",BOOKS.size()-group-parallel,
                "items",items));
        }
        return obj("items",rows,"counts",counts,"principals",custodians,"branches",rows.size(),
            "date",args.text("on_date",args.today()));
    }
}
