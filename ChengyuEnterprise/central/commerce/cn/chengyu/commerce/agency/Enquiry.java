package cn.chengyu.commerce.agency;

import cn.chengyu.commerce.*;
import com.google.gson.*;
import java.sql.SQLException;
import java.time.OffsetDateTime;
import java.util.*;
import static cn.chengyu.commerce.Fields.obj;

/** 会办席联查。当前余额和开账以来的发生额分栏展示。 */
final class Enquiry {
    static void configure(Directory directory) {
        directory.on("agency/enquiry",Enquiry::query);
        directory.on("agency/search",Enquiry::search);
        directory.on("agency/supply",Enquiry::supply);
        directory.on("agency/accounts",Enquiry::accounts);
    }

    static JsonObject query(Ledger db,Fields args) throws SQLException {
        String book=args.required("book"),home=args.text("home",args.store());
        var link=Assignment.find(db,args,book,home);
        if (!link.has("run_id") || "branch".equals(link.text("route")))
            return obj("seat",link.all(),"result",null);
        String id=args.required("reference");
        String run=link.text("run_id");
        JsonObject result=switch (book) {
            case "sales" -> receipt(db,run,id,args,false);
            case "club" -> card(db,run,id,args);
            case "inventory" -> stock(db,run,id,args);
            case "ledger" -> account(db,run,id);
            default -> throw new BusinessFault("此席位未办理该项业务");
        };
        return obj("seat",link.all(),"result",result);
    }

    static JsonObject receipt(Ledger db,String run,String id,Fields args,boolean exclusive)
            throws SQLException {
        String sql="SELECT * FROM hc_sale WHERE run_id=? AND ticket=?";
        JsonObject data=db.find(exclusive ? sql+" FOR UPDATE" : sql,run,id);
        if (data==null) return null;
        Fields ticket=new Fields(data);
        JsonArray lines=db.rows("""
            SELECT position_no AS position,sku,barcode,product AS name,measure AS unit,qty_milli,rate AS price,
                   cost,gross,discount,net,tax_bp,tax,returned_milli,returned AS returned_amount
            FROM hc_sale_line WHERE run_id=? AND ticket=? ORDER BY position_no
            """,run,id);
        JsonArray payments=db.rows("""
            SELECT position_no AS position,method,reference,amount,net FROM hc_cash
            WHERE run_id=? AND document=? ORDER BY position_no
            """,run,id);
        JsonArray credited=db.rows("""
            SELECT refund_no,outlet,issued,reason,amount FROM hc_refund WHERE run_id=? AND ticket=?
            ORDER BY issued,refund_no
            """,run,id);
        String exclude=args.text("exclude","");
        JsonArray pending=db.rows("""
            SELECT f.id,f.outlet,f.customer,f.state,f.expires_at,f.amount,f.refund_no,f.paid_at,
                   l.original,l.qty_milli,l.amount AS line_value,l.sku
            FROM cf_return f JOIN cf_selection l ON l.application=f.id
            WHERE f.ticket=? AND f.id<>? AND f.state IN ('approved','paid','inspected')
              AND NOT EXISTS(SELECT 1 FROM hc_refund r WHERE r.run_id=? AND f.refund_no=r.refund_no)
            ORDER BY f.created_at,l.line
            """,id,exclude,run);
        Map<Integer,Fields> positions=new LinkedHashMap<>();
        for (var line:lines) {
            Fields item=new Fields(line.getAsJsonObject());
            positions.put(item.integer("position",0),item);
            item.put("held_milli",0);
            item.put("held_value",0);
        }
        long held=0;
        JsonArray restrictions=new JsonArray();
        for (var record:pending) {
            Fields hold=new Fields(record.getAsJsonObject());
            boolean done="paid".equals(hold.text("state"));
            if (!done && hold.has("expires_at") &&
                    OffsetDateTime.parse(hold.text("expires_at")).isBefore(args.moment())) continue;
            Fields row=positions.get(hold.integer("original",0));
            if (row==null) continue;
            String quantity=done?"returned_milli":"held_milli";
            String value=done?"returned_amount":"held_value";
            row.put(quantity,row.amount(quantity)+hold.amount("qty_milli"));
            row.put(value,row.amount(value)+hold.amount("line_value"));
            if (done) ticket.put("refunded",ticket.amount("refunded")+hold.amount("line_value"));
            else held+=hold.amount("line_value");
            restrictions.add(record);
        }
        for (Fields row:positions.values()) {
            row.put("available_milli",row.amount("qty_milli")-row.amount("returned_milli")-row.amount("held_milli"));
            row.put("available",row.amount("net")-row.amount("returned_amount")-row.amount("held_value"));
        }
        ticket.put("id",id);
        ticket.put("business_date",ticket.text("business_day"));
        ticket.put("change",ticket.amount("change_due"));
        ticket.put("remaining",ticket.amount("net")-ticket.amount("refunded")-held);
        ticket.put("held",held);
        ticket.put("lines",lines);
        ticket.put("payments",payments);
        ticket.put("refunds",credited);
        ticket.put("applications",restrictions);
        return ticket.all();
    }

    static JsonObject card(Ledger db,String run,String customer,Fields args) throws SQLException {
        var row=db.find("""
            SELECT m.*,m.member_id AS id,m.funds AS balance,m.state AS status,b.name AS origin
              FROM hc_member m LEFT JOIN branch b ON b.id=m.home WHERE m.run_id=? AND m.member_id=?
            """,run,customer);
        if (row==null) return null;
        Fields client=new Fields(row);
        client.put("entries",db.rows("""
            SELECT store_id,operation,slip,kind,reference,method,amount,current_value,business_day,occurred
              FROM hc_club_entry WHERE run_id=? AND member_id=?
             ORDER BY occurred DESC,event_id DESC LIMIT ?
            """,run,customer,args.integer("recent",10)));
        client.put("activity",db.rows("""
            SELECT operation,store_id,count(*) AS entries,sum(greatest(0,amount)) AS earned,
                   sum(greatest(0,-amount)) AS spent,sum(amount) AS net,max(business_day) AS latest
              FROM hc_club_entry WHERE run_id=? AND member_id=?
             GROUP BY operation,store_id ORDER BY operation,latest DESC
            """,run,customer));
        client.put("requests",db.rows("""
            SELECT id,outlet,ticket,amount,paid_amount,state,category,created_at
              FROM cf_return WHERE member_id=? ORDER BY created_at DESC,id DESC LIMIT ?
            """,customer,args.integer("recent",10)));
        return client.all();
    }

    static JsonObject stock(Ledger db,String run,String item,Fields args) throws SQLException {
        JsonObject head=db.find("""
            SELECT s.*,sku AS id,on_hand AS on_hand_milli,blocked_qty AS blocked_milli,
                   reserved_qty AS reserved_milli,on_hand-blocked_qty-reserved_qty AS available_milli,
                   rate AS cost,location AS bin FROM hc_stock s WHERE run_id=? AND sku=?
            """,run,item);
        if (head==null) return null;
        head.add("entries",db.rows("""
           SELECT transfer_no,business_day,kind,qty,on_hand,rate,source,lot,occurred
             FROM hc_move WHERE run_id=? AND sku=? ORDER BY occurred DESC,event_id DESC LIMIT ?
           """,run,item,args.integer("recent",10)));
        head.add("by_kind",db.rows("""
           SELECT kind,count(*) AS actions,sum(qty) AS quantity,max(occurred) AS latest
             FROM hc_move WHERE run_id=? AND sku=? GROUP BY kind ORDER BY latest DESC
           """,run,item));
        head.add("using",db.rows("""
            SELECT id,name,region FROM branch WHERE warehouse_id=? ORDER BY id
            """,head.get("warehouse")));
        return head;
    }

    static JsonObject account(Ledger db,String run,String id) throws SQLException {
        JsonObject result=db.find("""
            SELECT b.*,voucher AS id,state AS status,reference AS ref,recorded_at AS created_at
            FROM hc_book b WHERE run_id=? AND voucher=?
            """,run,id);
        if (result==null) return null;
        result.add("lines",db.rows("""
            SELECT position_no AS position,account,dimension_name AS dimension,counterpart,
                   memo,debit,credit FROM hc_posting
            WHERE run_id=? AND voucher=? ORDER BY position_no
            """,run,id));
        if (result.has("reference")) {
            result.add("related",db.rows("""
                SELECT voucher,kind,state,memo,debit,credit,recorded_at FROM hc_book
                WHERE run_id=? AND reference=? AND voucher<>? ORDER BY recorded_at
                """,run,result.get("reference"),id));
        }
        return result;
    }

    static JsonObject search(Ledger db,Fields args) throws SQLException {
        String home=args.text("home",args.store()),book=args.required("book");
        var link=Assignment.find(db,args,book,home);
        if (!link.has("run_id")||"branch".equals(link.text("route")))
            return obj("seat",link.all(),"total",0,"items",List.of());
        String term="%"+args.text("q","")+"%";
        String selection=switch(book) {
            case "sales" -> """
                SELECT ticket AS id,member_id AS label,business_day AS day,source AS tag,net AS amount,
                       refunded,operator,paid_at AS recent FROM hc_sale
                WHERE run_id=? AND (ticket LIKE ? OR member_id LIKE ?)
                """;
            case "inventory" -> """
                SELECT sku AS id,location AS label,section AS tag,rate AS amount,
                       on_hand-blocked_qty-reserved_qty AS available_milli,last_seen AS recent
                FROM hc_stock WHERE run_id=? AND (sku LIKE ? OR location LIKE ?)
                """;
            case "club" -> """
                SELECT member_id AS id,name AS label,tier AS tag,funds AS amount,home,state,points,
                       last_sale AS recent FROM hc_member WHERE run_id=? AND (member_id LIKE ? OR name LIKE ?)
                """;
            case "ledger" -> """
                SELECT voucher AS id,memo AS label,business_day AS day,kind AS tag,debit AS amount,
                       reference,state,recorded_at AS recent FROM hc_book
                WHERE run_id=? AND (voucher LIKE ? OR reference LIKE ?)
                """;
            default -> throw new BusinessFault("未登记该类查询");
        };
        var result=db.page(args,selection,List.of(link.text("run_id"),term,term),"recent DESC,id DESC");
        result.add("seat",link.all());
        return result;
    }

    static JsonObject supply(Ledger db,Fields args) throws SQLException {
        String sku=args.required("sku");
        long wanted=args.amount("quantity",1000),available=0;
        var rows=new JsonArray();
        var seen=new HashSet<String>();
        for (var node:db.rows("SELECT id FROM branch WHERE currency=? ORDER BY id",args.currency())) {
            String store=node.getAsJsonObject().get("id").getAsString();
            var link=Assignment.find(db,args,"inventory",store);
            if (!"central".equals(link.text("route"))) continue;
            String depot=link.text("area");
            if (!seen.add(depot)) continue;
            var position=stock(db,link.text("run_id"),sku,args);
            if (position==null) continue;
            long left=position.get("available_milli").getAsLong();
            available+=left;
            rows.add(obj("warehouse",depot,"store",store,"desk",link.text("office"),
                "available",left,"meets",left>=wanted,"position",position));
        }
        return obj("sku",sku,"quantity",wanted,"offers",rows,"available",available,
                   "shortfall",Math.max(0,wanted-available),"currency",args.currency());
    }

    static JsonObject accounts(Ledger db,Fields args) throws SQLException {
        String reference=args.required("reference");
        var docs=new JsonArray();
        long debit=0,credit=0;
        for (var node:db.rows("SELECT id,name FROM branch WHERE currency=? ORDER BY id",args.currency())) {
            Fields company=new Fields(node.getAsJsonObject());
            var link=Assignment.find(db,args,"ledger",company.text("id"));
            if (!"central".equals(link.text("route"))) continue;
            var journals=db.rows("""
                SELECT voucher,kind,state,memo,business_day,debit,credit,recorded_at
                  FROM hc_book WHERE run_id=? AND reference=? ORDER BY recorded_at,voucher
                """,link.text("run_id"),reference);
            for (var movement:journals) {
                var voucher=new Fields(movement.getAsJsonObject());
                voucher.put("store_id",company.text("id"));
                voucher.put("name",company.text("name"));
                if (!"draft".equals(voucher.text("state"))) {
                    debit+=voucher.amount("debit");
                    credit+=voucher.amount("credit");
                }
                docs.add(voucher.all());
            }
        }
        return obj("reference",reference,"statements",docs,"debit",debit,"credit",credit,
            "currency",args.currency());
    }
}
