package cn.chengyu.commerce.agency;

import cn.chengyu.commerce.*;
import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;

import java.sql.SQLException;
import java.time.LocalDate;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.Set;

import static cn.chengyu.commerce.Fields.obj;

/** 区域主办台。一个营业网点允许把各业务册交给不同的核算组。 */
public final class Mandate {
    private static final Map<String,Set<String>> PROCESS=Map.of(
        "draft",Set.of("signed","cancelled"),
        "signed",Set.of("suspended","withdrawn"),
        "suspended",Set.of("signed","withdrawn")
    );

    public static void configure(Directory routes) {
        routes.on("agency/issue",Mandate::draft);
        routes.on("agency/detail",Mandate::detail);
        routes.on("agency/review",Mandate::review);
        routes.on("agency/adjust",Mandate::adjust);
        routes.on("agency/index",Mandate::list);
        routes.on("agency/counters",Mandate::counters);
        routes.on("agency/source",Assignment::source);
        routes.on("agency/region",Assignment::overview);
        Enquiry.configure(routes);
        ReturnDesk.configure(routes);
        Clearing.configure(routes);
    }

    static Fields lookup(Ledger db,String id,boolean lock) throws SQLException {
        return db.need("主办通知","SELECT * FROM cf_mandate WHERE id=?"+(lock?" FOR UPDATE":""),id);
    }

    private static void log(Ledger db,Fields args,String id,String book,String activity,
                            String before,String after,String text) throws SQLException {
        db.write("""
            INSERT INTO cf_register(mandate,business,action,before_state,after_state,acted,operator,notes)
            VALUES(?,?,?,?,?,?,?,?)
            """,id,book,activity,before,after,args.now(),args.user(),text);
    }

    static JsonObject draft(Ledger db,Fields args) throws SQLException {
        String run=args.required("run");
        Fields branch=db.need("营业交接","SELECT * FROM hc_run WHERE id=? AND store_id=?",run,args.store());
        String name=args.text("label",branch.text("label"));
        String effective=args.text("effective",args.today());
        String end=args.text("valid_until");
        if (end!=null && LocalDate.parse(end).isBefore(LocalDate.parse(effective)))
            throw new BusinessFault("结束日期早于启用日期");
        String id=db.next("JT",args);
        db.write("""
            INSERT INTO cf_mandate(id,home,label,run_id,currency,warehouse,issuer,contact,started,
                state,effective,valid_until,rule_note,comparison)
            VALUES(?,?,?,?,?,?,?,?,?,'draft',?,?,?,?)
            """,id,args.store(),name,run,branch.currency(),branch.text("warehouse"),args.user(),
            args.text("contact"),args.now(),effective,end,args.text("note"),args.text("comparison"));
        JsonArray selection=args.items("items");
        if (selection.isEmpty())
            selection=db.rows("SELECT book FROM hc_stream WHERE run_id=? ORDER BY book",run);
        for (JsonElement element:selection) {
            Fields line=new Fields(element.getAsJsonObject());
            String book=line.required("book");
            db.need("交接分册","SELECT * FROM hc_stream WHERE run_id=? AND book=?",run,book);
            String service=switch(book) {
                case "sales" -> "aftercare";
                case "club" -> "account";
                case "inventory" -> "supply";
                case "ledger" -> "statement";
                default -> throw new BusinessFault("请选择已登记的业务册");
            };
            String scope=Assignment.area(book,branch);
            db.write("""
                INSERT INTO cf_counter(mandate,book,office,scope_id,service,mode,clerk,
                           allowance,validity,accepts_remote,notes) VALUES(?,?,?,?,?,?,?,?,?,?,?)
                """,id,book,line.text("office",args.text("office","地区营业部")),scope,service,
                line.text("mode","central"),line.text("clerk",args.user()),line.amount("allowance"),
                line.integer("validity",3),line.flag("accepts_remote",true),line.text("notes"));
        }
        log(db,args,id,null,"create",null,"draft",name);
        return byId(db,id);
    }

    static JsonObject byId(Ledger db,String id) throws SQLException {
        Fields mandate=lookup(db,id,false);
        mandate.put("items",db.rows("SELECT * FROM cf_counter WHERE mandate=? ORDER BY book",id));
        mandate.put("history",db.rows("SELECT * FROM cf_register WHERE mandate=? ORDER BY seq",id));
        mandate.put("sales",db.find("""
            SELECT count(*) AS applications,coalesce(sum(state='paid'),0) AS settled,
                   coalesce(sum(if(state='paid',paid_amount,0)),0) AS cash
              FROM cf_return WHERE mandate=?
            """,id));
        return mandate.all();
    }

    static JsonObject detail(Ledger db,Fields args) throws SQLException {
        return byId(db,args.required("id"));
    }

    static JsonObject review(Ledger db,Fields args) throws SQLException {
        String id=args.required("id");
        var document=lookup(db,id,true);
        String next=args.required("state"),before=document.text("state");
        if (!PROCESS.getOrDefault(before,Set.of()).contains(next))
            throw new BusinessFault("请按主办通知当前进度选择操作");
        String notes=args.required("memo");
        db.write("""
            UPDATE cf_mandate SET state=?,review_note=?,reviewed_by=?,confirmed=? WHERE id=?
            """,next,notes,args.user(),args.now(),id);
        log(db,args,id,null,"review",before,next,notes);
        return byId(db,id);
    }

    static JsonObject adjust(Ledger db,Fields args) throws SQLException {
        String id=args.required("id");
        var document=lookup(db,id,true);
        if (Set.of("cancelled","withdrawn").contains(document.text("state")))
            throw new BusinessFault("主办通知已经停用");
        String book=args.required("book");
        Fields old=db.need("受理席位","SELECT * FROM cf_counter WHERE mandate=? AND book=?",id,book);
        String next=args.text("mode",old.text("mode"));
        String who=args.text("clerk",old.text("clerk"));
        String office=args.text("office",old.text("office"));
        if (!Set.of("central","compare","branch","suspend").contains(next))
            throw new BusinessFault("请选中心、对照、门店或暂停");
        db.write("""
            UPDATE cf_counter SET office=?,mode=?,clerk=?,allowance=?,validity=?,accepts_remote=?,notes=?
            WHERE mandate=? AND book=?
            """,office,next,who,args.amount("allowance",old.amount("allowance")),
            args.integer("validity",old.integer("validity",3)),
            args.flag("accepts_remote",old.flag("accepts_remote",true)),args.required("memo"),id,book);
        log(db,args,id,book,"seat",old.text("mode"),next,office+" · "+who+" / "+args.text("memo"));
        return byId(db,id);
    }

    static JsonObject list(Ledger db,Fields args) throws SQLException {
        String sql="""
            SELECT m.*,r.state AS progress,b.name AS branch_name,
                   (SELECT count(*) FROM cf_counter c WHERE c.mandate=m.id) AS seats
              FROM cf_mandate m JOIN hc_run r ON r.id=m.run_id JOIN branch b ON m.home=b.id
             WHERE 1=1
            """;
        var values=new ArrayList<Object>();
        for (String name:List.of("state","issuer","home","warehouse","run_id")) {
            if (args.has(name)) {
                sql+=" AND m."+name+"=?";
                values.add(args.text(name));
            }
        }
        if (args.has("q")) {
            sql+=" AND (m.label LIKE ? OR m.id LIKE ? OR b.name LIKE ?)";
            String term="%"+args.text("q")+"%";
            values.addAll(List.of(term,term,term));
        }
        if (args.has("book")) {
            sql+=" AND EXISTS (SELECT 1 FROM cf_counter x WHERE x.mandate=m.id AND x.book=?)";
            values.add(args.text("book"));
        }
        return db.page(args,sql,values,"m.effective DESC,m.started DESC,m.id DESC");
    }

    static JsonObject counters(Ledger db,Fields args) throws SQLException {
        String sql="""
            SELECT s.*,m.home,m.currency,m.label,m.contact,m.state,m.effective,m.valid_until,m.run_id,
                   r.state AS progress,b.state AS channel,r.opened
            FROM cf_counter s JOIN cf_mandate m ON s.mandate=m.id
            JOIN hc_run r ON r.id=m.run_id JOIN hc_stream b ON b.run_id=m.run_id AND b.book=s.book
            WHERE 1=1
            """;
        var bind=new ArrayList<Object>();
        for (String col:List.of("s.clerk","s.book","s.service","s.scope_id","m.home","m.state","s.mode")) {
            String name=col.substring(2);
            if (args.has(name)) {
                sql+=" AND "+col+"=?";
                bind.add(args.text(name));
            }
        }
        if (args.has("date")) {
            sql+=" AND m.effective<=? AND (m.valid_until IS NULL OR m.valid_until>=?)";
            bind.add(args.text("date"));
            bind.add(args.text("date"));
        }
        return db.page(args,sql,bind,"s.book,m.effective DESC,m.confirmed DESC,s.mandate");
    }
}
