package cn.chengyu.commerce.district;


import cn.chengyu.commerce.*;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;

import java.sql.SQLException;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.Set;

import static cn.chengyu.commerce.Fields.obj;

/**
 * 地区账套按店开簿，附带原配送仓和本币会员账的切换基准。
 * 各业务册独立接收，送交的单据保持原编号和交易当地时间。
 */
public final class District {
    private static final Map<String,Set<String>> TRANSITIONS=Map.of(
        "open",Set.of("parallel","paused","retired"),
        "parallel",Set.of("central","paused","retired"),
        "central",Set.of("parallel","paused","retired"),
        "paused",Set.of("open","parallel","central","retired")
    );

    public static void configure(Directory routes) {
        routes.on("district/open",District::open);
        routes.on("district/status",District::detail);
        routes.on("district/runs",District::runs);
        routes.on("district/state",District::switchRun);
        routes.on("district/book",District::suspend);
        Transfer.configure(routes);
        Distribution.configure(routes);
        FrontDesk.configure(routes);
        AccountsView.configure(routes);
        ClubView.configure(routes);
        DepotView.configure(routes);
    }

    static Fields get(Ledger db, Fields input, boolean exclusive) throws SQLException {
        return db.need("营业交接","SELECT * FROM hc_run WHERE id=? AND store_id=?"
                +(exclusive?" FOR UPDATE":""),input.required("run"),input.store());
    }

    static Fields stream(Ledger db, Fields input, String name, boolean exclusive) throws SQLException {
        return db.need("业务册","SELECT * FROM hc_stream WHERE run_id=? AND book=?"
                +(exclusive?" FOR UPDATE":""),input.required("run"),name);
    }

    static void log(Ledger db, Fields args, String book, String action, String before,
                    String after, String comment) throws SQLException {
        db.write("""
            INSERT INTO hc_history(run_id,book,action_code,current_state,prior_state,actor,occurred,notes)
            VALUES (?,?,?,?,?,?,?,?)
            """,args.required("run"),book,action,after,before,args.user(),args.now(),comment);
    }

    static void active(Fields run) {
        if (Set.of("retired","paused").contains(run.text("state")))
            throw new BusinessFault("该营业交接已停止接收材料");
    }

    static JsonObject open(Ledger db, Fields args) throws SQLException {
        String id=args.required("run");
        if (db.number("SELECT count(*) FROM hc_run WHERE id=?",id)>0)
            return detail(db,args);
        db.write("""
            INSERT INTO hc_run(id,store_id,warehouse,label,as_of,first_day,currency,owner,state,
                               opened,changed,comment_text)
            VALUES(?,?,?,?,?,?,?,?,'open',?,?,?)
            """,id,args.store(),args.required("warehouse"),args.text("label"),args.required("as_of"),
                args.required("first_day"),args.currency(),args.text("owner",args.user()),args.now(),
                args.now(),args.text("notes"));
        for (JsonElement element:args.items("books")) {
            Fields book=new Fields(element.getAsJsonObject());
            db.write("""
                INSERT INTO hc_stream(run_id,book,state,opened,changed,expected_count)
                VALUES(?,?,'open',?,?,?)
                """,id,book.required("book"),args.now(),args.now(),book.amount("baseline"));
        }
        log(db,args,null,"open",null,"open",args.text("label"));
        return detail(db,args);
    }

    static JsonObject detail(Ledger db, Fields args) throws SQLException {
        Fields run=get(db,args,false);
        String key=run.text("id");
        run.put("books",db.rows("""
            SELECT * FROM hc_stream WHERE run_id=? ORDER BY book
            """,key));
        run.put("history",db.rows("""
            SELECT * FROM hc_history WHERE run_id=? ORDER BY seq
            """,key));
        run.put("records",db.rows("""
            SELECT book,kind,state,count(*) AS n,min(sequence_no) AS first_no,max(sequence_no) AS last_no
            FROM hc_event WHERE run_id=? GROUP BY book,kind,state ORDER BY book,kind,state
            """,key));
        run.put("packets",db.rows("""
            SELECT book,state,count(*) AS n,sum(n_entries) AS entries,sum(n_duplicates) AS repeats
            FROM hc_packet WHERE run_id=? GROUP BY book,state ORDER BY book,state
            """,key));
        run.put("unresolved",db.number("""
            SELECT count(*) FROM hc_warning WHERE run_id=? AND resolved='open'
            """,key));
        return run.all();
    }

    static JsonObject runs(Ledger db, Fields args) throws SQLException {
        String sql="SELECT * FROM hc_run WHERE store_id=?";
        var values=new ArrayList<Object>(List.of(args.store()));
        for (String filter:List.of("state","owner","warehouse")) {
            if (args.has(filter)) {
                sql+=" AND "+filter+"=?";
                values.add(args.text(filter));
            }
        }
        return db.page(args,sql,values,"opened DESC,id DESC");
    }

    static JsonObject switchRun(Ledger db, Fields args) throws SQLException {
        var run=get(db,args,true);
        String state=args.required("state"), old=run.text("state");
        if (state.equals(old)) return detail(db,args);
        if (!TRANSITIONS.getOrDefault(old,Set.of()).contains(state))
            throw new BusinessFault("请按区域交接单的阶段进行启用和退出");
        db.write("UPDATE hc_run SET state=?,changed=? WHERE id=?",state,args.now(),run.text("id"));
        log(db,args,null,"transition",old,state,args.required("reason"));
        return detail(db,args);
    }

    static JsonObject suspend(Ledger db, Fields args) throws SQLException {
        Fields run=get(db,args,true);
        String section=args.required("book"),state=args.required("state");
        if ("retired".equals(run.text("state"))) throw new BusinessFault("本期交接已停办");
        Fields book=stream(db,args,section,true);
        if (!Set.of("paused","open").contains(state)) throw new BusinessFault("业务册可暂停或恢复");
        db.write("UPDATE hc_stream SET state=?,changed=? WHERE run_id=? AND book=?",
                state,args.now(),run.text("id"),section);
        log(db,args,section,"book",book.text("state"),state,args.required("reason"));
        return stream(db,args,section,false).all();
    }
}
