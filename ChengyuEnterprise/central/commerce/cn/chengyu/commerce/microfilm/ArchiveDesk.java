package cn.chengyu.commerce.microfilm;


import cn.chengyu.commerce.*;
import com.google.gson.JsonObject;

import java.sql.SQLException;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.Set;

import static cn.chengyu.commerce.Fields.obj;

public final class ArchiveDesk {
    static final Map<String,Set<String>> STATES=Map.of(
        "received",Set.of("listed","returned","cancelled"),
        "listed",Set.of("suspended","retired"),
        "suspended",Set.of("listed","retired","returned")
    );

    public static void configure(Directory routes) {
        routes.on("microfilm/catalogue",ArchiveDesk::receive);
        routes.on("microfilm/history",ArchiveDesk::history);
        routes.on("microfilm/read",ArchiveDesk::read);
        routes.on("microfilm/change",ArchiveDesk::approve);
        routes.on("microfilm/site",ArchiveDesk::location);
        routes.on("microfilm/search",CrossIndex::query);
        routes.on("microfilm/stats",CrossIndex::survey);
        routes.on("microfilm/links",CrossIndex::related);
        routes.on("microfilm/issue",ReadingRoom::issue);
        routes.on("microfilm/notices",ReadingRoom::notices);
        routes.on("microfilm/visitor",ReadingRoom::visitor);
    }

    static Fields jacket(Ledger db,String code) throws SQLException {
        return db.need("档案目录","SELECT * FROM mf_catalog WHERE code=?",code);
    }

    private static void act(Ledger db,Fields args,String code,String operation,String old,
                            String state,String memo) throws SQLException {
        db.write("""
            INSERT INTO mf_task(folder,division,kind,user_name,changed,old_status,new_status,note)
            VALUES(?,?,?,?,?,?,?,?)
            """,code,args.store(),operation,args.user(),args.now(),old,state,memo);
    }

    private static JsonObject receive(Ledger db,Fields args) throws SQLException {
        String key=args.required("volume");
        int edition=args.integer("edition",3);
        String home=args.text("branch",args.store());
        Fields branch=db.need("营业门店","SELECT * FROM branch WHERE id=?",home);
        var rows=Jacket.unpackDirectory(args.required("directory"));
        String code=db.next("FC",args);
        int version=1+(int)db.number("SELECT coalesce(MAX(version_no),0) FROM mf_catalog WHERE volume=?",key);
        long net=0,tax=0,body=0;
        int leaves=0;
        var batch=new ArrayList<Object[]>();
        for (Jacket line:rows) {
            if (!line.home.equals(home)||!line.currency.equals(branch.currency())||line.edition!=edition)
                throw new BusinessFault("目录卡与卷首门店、币种或机型不符");
            if (line.inTurnover()) {
                net+=line.amount;
                tax+=line.tax;
            }
            body+=line.bytes;
            leaves=Math.max(leaves,line.leaf+line.span-1);
            batch.add(line.fields(code));
        }
        if (args.integer("originals",rows.size())!=rows.size())
            throw new BusinessFault("目录卡数与本次登记份数不符");
        db.write("""
            INSERT INTO mf_catalog(code,volume,version_no,home,region,currency,label,section,
                start_day,through,model,edition,purpose,encoding,sender,submitted,origin,box,slot,
                hold_until,leaves,originals,net,tax,paper_net,paper_tax,bytes_used,status,memo)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,'received',?)
            """,code,key,version,home,branch.text("region"),branch.currency(),args.required("label"),
            args.text("section"),args.text("start_date"),args.text("end_date"),args.text("template"),
            edition,args.text("purpose"),args.text("encoding"),args.user(),args.now(),args.text("origin"),
            args.text("box"),args.get("box_slot"),args.text("hold_until"),leaves,rows.size(),net,tax,
            args.amount("net"),args.amount("tax"),body,args.text("notes"));
        db.batch("""
            INSERT INTO mf_jacket(folder,serial_no,reference,parent,kind,trading_day,actual_day,clock_time,
                                  flags,amount,tax,units,address,data_length,row_count,first_page,pages)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,batch);
        act(db,args,code,"deliver",null,"received",args.text("notes"));
        return details(db,code);
    }

    private static JsonObject history(Ledger db,Fields args) throws SQLException {
        String sql="""
            SELECT c.*,b.name AS branch_name,c.net-c.paper_net AS gap,
                (SELECT count(*) FROM mf_picture p WHERE p.folder=c.code AND p.status='issued') AS borrowed
            FROM mf_catalog c JOIN branch b ON c.home=b.id WHERE 1=1
            """;
        var values=new ArrayList<Object>();
        for (String field:List.of("status","volume","home","section","purpose","box","sender","model","region")) {
            if (args.has(field)) {
                sql+=" AND c."+field+"=?";
                values.add(args.text(field));
            }
        }
        if (args.flag("latest",false)) {
            sql+=" AND c.version_no=(SELECT max(version_no) FROM mf_catalog s WHERE s.volume=c.volume)";
        }
        if (args.has("q")) {
            sql+=" AND (c.label LIKE ? OR c.volume LIKE ? OR c.code LIKE ?)";
            String term="%"+args.text("q")+"%";
            values.addAll(List.of(term,term,term));
        }
        if (args.flag("unbalanced",false)) sql+=" AND (c.paper_net<>c.net OR c.paper_tax<>c.tax)";
        if (args.has("from")) {
            sql+=" AND c.through>=?";
            values.add(args.required("from"));
        }
        if (args.has("to")) {
            sql+=" AND c.start_day<=?";
            values.add(args.required("to"));
        }
        return db.page(args,sql,values,"c.submitted DESC,c.code DESC");
    }

    static JsonObject details(Ledger db,String id) throws SQLException {
        Fields record=jacket(db,id);
        record.put("gap",record.amount("net")-record.amount("paper_net"));
        record.put("tax_gap",record.amount("tax")-record.amount("paper_tax"));
        record.put("parts",db.rows("""
            SELECT kind,count(*) AS entries,min(first_page) AS first_page,max(first_page+pages-1) AS last_page,
                sum(amount) AS amount,sum(tax) AS tax,sum(units) AS qty_milli,
                sum(data_length) AS bytes_used,min(trading_day) AS first_day,max(trading_day) AS last_day
            FROM mf_jacket WHERE folder=? GROUP BY kind ORDER BY min(serial_no)
            """,id));
        record.put("history",db.rows("SELECT * FROM mf_task WHERE folder=? ORDER BY serial DESC",id));
        record.put("issues",db.rows("""
            SELECT notice,outlet,reader,issued,status,returned,impressions
            FROM mf_picture WHERE folder=? ORDER BY issued DESC
            """,id));
        record.put("versions",db.rows("""
            SELECT code,version_no,submitted,signed,status FROM mf_catalog WHERE volume=? ORDER BY version_no DESC
            """,record.text("volume")));
        return record.all();
    }

    private static JsonObject read(Ledger db,Fields args) throws SQLException {
        return details(db,args.required("code"));
    }

    private static JsonObject approve(Ledger db,Fields args) throws SQLException {
        String key=args.required("code");
        Fields record=jacket(db,key);
        String state=args.required("status");
        String previous=record.text("status");
        if (!STATES.getOrDefault(previous,Set.of()).contains(state))
            throw new BusinessFault("请按档案收件状态办理登记");
        String note=args.required("memo");
        if ("listed".equals(state)) {
            String archive=record.text("volume");
            var former=db.rows("""
                SELECT code FROM mf_catalog WHERE volume=? AND code<>? AND status='listed'
                """,archive,key);
            for (var node:former) {
                String id=node.getAsJsonObject().get("code").getAsString();
                db.write("UPDATE mf_catalog SET status='superseded' WHERE code=?",id);
                act(db,args,id,"replaced","listed","superseded",key);
            }
        }
        db.write("UPDATE mf_catalog SET status=?,signed=?,signed_by=?,memo=? WHERE code=?",
                 state,args.now(),args.user(),note,key);
        act(db,args,key,"sign",previous,state,note);
        return details(db,key);
    }

    private static JsonObject location(Ledger db,Fields args) throws SQLException {
        String id=args.required("code");
        Fields record=jacket(db,id);
        db.write("UPDATE mf_catalog SET box=?,slot=?,hold_until=? WHERE code=?",
                 args.text("box"),args.get("slot"),args.text("hold_until"),id);
        act(db,args,id,"location",record.text("status"),record.text("status"),args.text("memo"));
        return details(db,id);
    }
}
