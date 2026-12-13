package cn.chengyu.commerce.microfilm;


import cn.chengyu.commerce.*;
import com.google.gson.JsonObject;
import java.sql.SQLException;
import java.util.ArrayList;
import java.util.List;

final class ReadingRoom {
    static JsonObject issue(Ledger db,Fields args) throws SQLException {
        String id=args.required("request");
        String folder=args.required("folder");
        var record=ArchiveDesk.jacket(db,folder);
        var prior=db.find("SELECT * FROM mf_picture WHERE notice=?",id);
        if (prior!=null) return prior;
        if (!"listed".equals(record.text("status")))
            throw new BusinessFault("本卷目录尚未入册，请联系原营业店");
        long value=0;
        int pages=0;
        var selections=args.items("serials");
        for (var index:selections) {
            Fields slip=db.need("卷内编号","SELECT * FROM mf_jacket WHERE folder=? AND serial_no=?",folder,index);
            value+=slip.amount("amount");
            pages+=slip.integer("pages",1);
        }
        db.write("""
            INSERT INTO mf_picture(notice,origin,outlet,folder,issued,status,reader,amount,originals,pages,reason)
            VALUES(?,?,?,?,?,'requested',?,?,?,?,?)
            """,id,record.text("home"),args.store(),folder,args.now(),args.user(),value,
            selections.size(),pages,args.text("reason"));
        return receipt(db,id);
    }

    static JsonObject receipt(Ledger db,String key) throws SQLException {
        return db.need("调阅回单","SELECT * FROM mf_picture WHERE notice=?",key).all();
    }

    static JsonObject visitor(Ledger db,Fields args) throws SQLException {
        String request=args.required("request");
        String status=args.required("status");
        Fields current=new Fields(receipt(db,request));
        String returned=args.text("returned");
        String issued=args.text("granted",current.text("granted"));
        db.write("""
            UPDATE mf_picture SET status=?,granted=?,expires=?,returned=?,impressions=?,local_copy=?
             WHERE notice=?
            """,status,issued,args.text("expires"),returned,args.integer("impressions",0),
            args.text("local_copy"),request);
        return receipt(db,request);
    }

    static JsonObject notices(Ledger db,Fields args) throws SQLException {
        var params=new ArrayList<Object>();
        String sql="""
            SELECT p.*,c.label,c.volume,c.currency,c.box,c.slot
            FROM mf_picture p JOIN mf_catalog c ON p.folder=c.code WHERE 1=1
            """;
        for (String field:List.of("origin","outlet","status","reader","folder","notice")) {
            if (args.has(field)) {
                sql+=" AND p."+field+"=?";
                params.add(args.text(field));
            }
        }
        if (args.has("volume")) {
            sql+=" AND c.volume=?";
            params.add(args.text("volume"));
        }
        if (args.flag("overdue",false)) {
            sql+=" AND p.status='issued' AND p.expires<?";
            params.add(args.today());
        }
        return db.page(args,sql,params,"p.issued DESC,p.notice DESC");
    }
}
