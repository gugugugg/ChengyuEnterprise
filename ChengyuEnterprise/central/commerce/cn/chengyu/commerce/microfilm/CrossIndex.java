package cn.chengyu.commerce.microfilm;


import cn.chengyu.commerce.Fields;
import cn.chengyu.commerce.Ledger;
import com.google.gson.JsonObject;

import java.sql.SQLException;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;

import static cn.chengyu.commerce.Fields.obj;

final class CrossIndex {
    private static final String FLAT="""
        SELECT j.*,c.volume,c.home,c.currency,c.purpose,c.section,c.label,c.origin,c.box,c.slot,
               c.model,c.edition,c.status,c.signed,c.version_no
          FROM mf_jacket j JOIN mf_catalog c ON j.folder=c.code
        """;

    private static String where(Fields args,List<Object> params,boolean report) {
        String filter=" WHERE 1=1";
        if (args.has("folder")) {
            filter+=" AND j.folder=?";
            params.add(args.text("folder"));
        } else filter+=" AND c.status='listed'";
        for (String name:List.of("home","section","model","purpose","volume","box")) {
            if (args.has(name)) {
                filter+=" AND c."+name+"=?";
                params.add(args.text(name));
            }
        }
        for (String field:List.of("kind","reference","parent","serial_no","trading_day","actual_day")) {
            if (args.has(field)) {
                filter+=" AND j."+field+"=?";
                params.add(args.text(field));
            }
        }
        if (args.has("number")) {
            filter+=" AND (j.reference=? OR j.parent=?)";
            params.add(args.text("number"));
            params.add(args.text("number"));
        }
        if (args.has("q")) {
            String name="%"+args.text("q")+"%";
            filter+=" AND (j.reference LIKE ? OR j.parent LIKE ? OR c.label LIKE ?)";
            params.addAll(List.of(name,name,name));
        }
        if (args.has("leaf")) {
            filter+=" AND j.first_page<=? AND j.first_page+j.pages>?";
            params.add(args.get("leaf"));
            params.add(args.get("leaf"));
        }
        if (args.has("from")) {
            filter+=" AND j.trading_day>=?";
            params.add(args.text("from"));
        }
        if (args.has("to")) {
            filter+=" AND j.trading_day<=?";
            params.add(args.text("to"));
        }
        if (args.has("after")) {
            filter+=" AND j.clock_time>=?";
            params.add(args.text("after"));
        }
        if (args.has("before")) {
            filter+=" AND j.clock_time<?";
            params.add(args.text("before"));
        }
        if (report) {
            filter+=" AND c.currency=? AND (j.flags&32)=0";
            params.add(args.currency());
        }
        return filter;
    }

    static JsonObject query(Ledger db,Fields args) throws SQLException {
        var params=new ArrayList<Object>();
        String sql=FLAT+where(args,params,false);
        String order=args.has("folder")?"j.serial_no":
            "j.trading_day DESC,j.clock_time DESC,c.signed DESC,j.folder,j.serial_no";
        return db.page(args,sql,params,order);
    }

    static JsonObject related(Ledger db,Fields args) throws SQLException {
        String ref=args.required("key");
        var selected=db.rows(FLAT+"""
            WHERE c.status='listed' AND j.reference=?
            ORDER BY c.signed DESC,c.code DESC
            """,ref);
        var dependents=db.rows(FLAT+"""
            WHERE c.status='listed' AND j.parent=?
            ORDER BY j.trading_day,j.clock_time,j.kind
            """,ref);
        var parents=db.rows(FLAT+"""
            WHERE c.status='listed' AND j.reference IN (
                SELECT t.parent FROM mf_jacket t JOIN mf_catalog s ON s.code=t.folder
                WHERE s.status='listed' AND t.reference=? AND t.parent IS NOT NULL)
            ORDER BY c.signed DESC,j.reference
            """,ref);
        return obj("reference",ref,"matches",selected,"attached",dependents,"parents",parents);
    }

    private static final Map<String,String> GROUPS=Map.of(
        "day","trading_day","month","date_format(trading_day,'%Y-%m')",
        "home","home","model","model","kind","kind","time","hour(clock_time)",
        "section","coalesce(section,'营业处')","purpose","purpose"
    );

    private static final String TOTALS="""
        count(*) AS entries,count(DISTINCT volume) AS rolls,
        sum(CASE WHEN kind='sale' THEN amount ELSE 0 END) AS sales,
        sum(CASE WHEN kind='refund' THEN -amount ELSE 0 END) AS refunded,
        sum(CASE WHEN kind IN ('sale','refund') THEN amount ELSE 0 END) AS net,
        sum(CASE WHEN kind IN ('sale','refund') THEN tax ELSE 0 END) AS tax,
        sum(CASE WHEN kind='voucher' THEN amount ELSE 0 END) AS posted,
        sum(CASE WHEN kind='invoice' THEN amount ELSE 0 END) AS billed,
        sum(row_count) AS row_count,sum(data_length) AS bytes_used
        """;

    static JsonObject survey(Ledger db,Fields args) throws SQLException {
        String group=args.text("group","home");
        String dimension=GROUPS.getOrDefault(group,"home");
        List<Object> params=new ArrayList<>();
        String sql=FLAT+where(args,params,true);
        String every=" FROM ("+sql+") copies";
        String latest="""
            FROM (SELECT copies.*,row_number() OVER (
                  PARTITION BY reference,kind ORDER BY signed DESC,version_no DESC,folder DESC
                  ) AS rn
            """+every+") chosen WHERE rn=1";
        String source=args.flag("copies",false)?every:latest;
        var data=db.rows("SELECT "+dimension+" AS code,"+TOTALS+source+
                        " GROUP BY "+dimension+" ORDER BY code",params.toArray());
        var sum=db.find("SELECT "+TOTALS+source,params.toArray());
        long copies=db.number("SELECT count(*) "+every,params.toArray());
        return obj("group",group,"currency",args.currency(),"items",data,"totals",sum,"originals",copies);
    }
}
