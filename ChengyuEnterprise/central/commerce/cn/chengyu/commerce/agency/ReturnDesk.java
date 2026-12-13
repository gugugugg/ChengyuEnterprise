package cn.chengyu.commerce.agency;

import cn.chengyu.commerce.*;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import java.sql.SQLException;
import java.time.OffsetDateTime;
import java.util.*;
import static cn.chengyu.commerce.Fields.obj;

/** 同币种联办的退货申请。原始小票的货号、行次与收款方向跟随原柜机的凭条。 */
final class ReturnDesk {
    private static final Set<String> RECEPTION=Set.of("submitted","assigned","returned");
    private static final Set<String> PAYABLE=Set.of("approved","inspected");

    static void configure(Directory directory) {
        directory.on("agency/request",ReturnDesk::request);
        directory.on("agency/describe",ReturnDesk::describe);
        directory.on("agency/queue",ReturnDesk::queue);
        directory.on("agency/decision",ReturnDesk::review);
        directory.on("agency/pay",ReturnDesk::payment);
        directory.on("agency/deadlines",ReturnDesk::expire);
        directory.on("agency/summary",ReturnDesk::summary);
        directory.on("agency/trace",ReturnDesk::trace);
    }

    static Fields load(Ledger db,String id,boolean lock) throws SQLException {
        return db.need("联办申请","SELECT * FROM cf_return WHERE id=?"+(lock?" FOR UPDATE":""),id);
    }

    private static void history(Ledger db,Fields request,String id,String action,String before,
                                String after,String caption,Object remarks) throws SQLException {
        db.write("""
            INSERT INTO cf_visit(application,action_code,original,resulting,title,store_id,
                                 operator,recorded,details) VALUES(?,?,?,?,?,?,?,?,?)
            """,id,action,before,after,caption,request.store(),request.user(),request.now(),
            remarks==null?null:Fields.json(remarks));
    }

    static JsonObject view(Ledger db,String id) throws SQLException {
        var request=load(db,id,false);
        request.put("lines",db.rows("SELECT * FROM cf_selection WHERE application=? ORDER BY line",id));
        request.put("payments",db.rows("SELECT * FROM cf_route WHERE application=? ORDER BY position_no",id));
        request.put("history",db.rows("SELECT * FROM cf_visit WHERE application=? ORDER BY seq",id));
        request.put("settlements",db.rows("""
            SELECT g.id,g.origin,g.beneficiary,g.status,g.approved_at,x.amount,x.commission,x.payable
              FROM cf_agreement g JOIN cf_refund_offset x ON x.agreement=g.id
             WHERE x.application=? ORDER BY g.opened,g.id
            """,id));
        return request.all();
    }

    static JsonObject describe(Ledger db,Fields args) throws SQLException {
        return view(db,args.required("id"));
    }

    private static void checkLines(Fields ticket,Fields slip) {
        Map<Integer,Fields> items=new HashMap<>();
        for (JsonElement node:ticket.items("lines")) {
            Fields row=new Fields(node.getAsJsonObject());
            items.put(row.integer("position",0),row);
        }
        long amount=0;
        for (JsonElement value:slip.items("lines")) {
            Fields selected=new Fields(value.getAsJsonObject());
            Fields row=items.get(selected.integer("original_position",0));
            if (row==null||!row.text("sku").equals(selected.required("sku")))
                throw new BusinessFault("该货号未在所选小票行上登记");
            long qty=selected.amount("qty_milli"),price=selected.amount("amount");
            if (qty>row.amount("available_milli")||price>row.amount("available"))
                throw new BusinessFault(row.text("name")+" 已退或由其他柜组受理");
            amount+=price;
            row.put("available_milli",row.amount("available_milli")-qty);
            row.put("available",row.amount("available")-price);
        }
        if (amount!=slip.amount("amount"))
            throw new BusinessFault("移交总额与明细不符");
    }

    private static void insertLines(Ledger db,String id,Fields slip) throws SQLException {
        int n=0;
        List<Object[]> rows=new ArrayList<>();
        for (var entry:slip.items("lines")) {
            Fields item=new Fields(entry.getAsJsonObject());
            rows.add(new Object[]{
                id,++n,item.integer("original_position",0),item.required("sku"),
                item.text("name"),item.text("unit"),item.amount("qty_milli"),item.text("kind"),
                item.amount("amount"),item.amount("tax"),item.amount("cost"),item.text("batch")
            });
        }
        db.batch("""
            INSERT INTO cf_selection(application,line,original,sku,article,measure,qty_milli,
                       disposition,amount,tax,cost,batch) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)
            """,rows);
        int line=0;
        for (var entry:slip.items("payments")) {
            var value=new Fields(entry.getAsJsonObject());
            db.write("""
                INSERT INTO cf_route(application,position_no,method,original,proposed) VALUES(?,?,?,?,?)
                """,id,++line,value.text("method"),value.text("reference"),value.amount("amount"));
        }
    }

    static JsonObject request(Ledger db,Fields args) throws SQLException {
        Fields slip=args.child("offer");
        String sale=slip.required("sale_store");
        var desk=Assignment.require(db,args,"sales",sale);
        String run=desk.text("run_id"),ticket=slip.required("order_id");
        var page=Enquiry.receipt(db,run,ticket,args,true);
        if (page==null) throw new BusinessFault("地区营业簿暂未收到这张小票");
        Fields original=new Fields(page);
        checkLines(original,slip);
        String id=db.next("RF",args);
        long sum=slip.amount("amount");
        String status=sum<=desk.amount("allowance")?"approved":"submitted";
        String valid=args.moment().plusDays(desk.integer("validity",3)).toString();
        db.write("""
            INSERT INTO cf_return(id,mandate,run_id,outlet,sale_store,ticket,order_day,business_day,member_id,
                   customer,contact,state,category,reason,disposition,method,currency,amount,tax,item_count,
                   local_case,operator,created_at,changed_at,expires_at,assignee)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,id,desk.text("mandate"),run,args.store(),sale,ticket,original.text("business_day"),
            args.today(),original.text("member_id"),args.text("customer","到店顾客"),args.text("contact"),
            status,args.text("category","return"),slip.required("reason"),slip.text("disposition"),
            slip.text("method"),args.currency(),sum,slip.amount("tax"),slip.items("lines").size(),
            args.text("local_case"),args.user(),args.now(),args.now(),valid,desk.text("clerk"));
        insertLines(db,id,slip);
        history(db,args,id,"present",null,status,slip.text("reason"),
                obj("mandate",desk.text("mandate"),"rule",desk.amount("allowance"),"ticket",ticket));
        return view(db,id);
    }

    static JsonObject queue(Ledger db,Fields args) throws SQLException {
        String sql="""
            SELECT a.*,b.name AS outlet_name,p.name AS sale_name
              FROM cf_return a JOIN branch b ON a.outlet=b.id JOIN branch p ON a.sale_store=p.id
             WHERE 1=1
            """;
        var values=new ArrayList<Object>();
        String role=args.text("role","received");
        if ("received".equals(role)) {
            sql+=" AND a.outlet=?";
            values.add(args.store());
        } else if ("origin".equals(role)) {
            sql+=" AND a.sale_store=?";
            values.add(args.store());
        } else if ("assigned".equals(role)) {
            sql+=" AND a.assignee=?";
            values.add(args.user());
        }
        for (String name:List.of("outlet","sale_store","state","method","category","contact",
                                   "member_id","ticket","operator","assignee","mandate","local_case")) {
            String field="operator".equals(name)?"made_by":name;
            if (args.has(field)) {
                sql+=" AND a."+name+"=?";
                values.add(args.text(field));
            }
        }
        if (args.has("q")) {
            String term="%"+args.text("q")+"%";
            sql+=" AND (a.id LIKE ? OR a.ticket LIKE ? OR a.customer LIKE ? OR a.refund_no LIKE ?)";
            values.addAll(Collections.nCopies(4,term));
        }
        if (args.has("from")) {
            sql+=" AND a.business_day>=?";
            values.add(args.text("from"));
        }
        if (args.has("to")) {
            sql+=" AND a.business_day<=?";
            values.add(args.text("to"));
        }
        if (args.flag("remote",false)) sql+=" AND a.sale_store<>a.outlet";
        if (args.flag("waiting",false)) sql+=" AND a.state IN ('submitted','assigned','returned')";
        if (args.flag("cashier",false)) sql+=" AND a.state IN ('approved','inspected')";
        var result=db.page(args,sql,values,"a.changed_at DESC,a.id DESC");
        result.add("totals",db.find("""
            SELECT count(*) AS applications,coalesce(sum(amount),0) AS proposed,
                   coalesce(sum(if(state IN ('approved','inspected'),amount,0)),0) AS authorized,
                   coalesce(sum(paid_amount),0) AS paid FROM (
            """+sql+") totals",values.toArray()));
        return result;
    }

    static void permit(String state,Set<String> expected) {
        if (!expected.contains(state)) throw new BusinessFault("本申请当前不能办理此项操作");
    }

    static boolean expired(Fields doc,Fields args) {
        return OffsetDateTime.parse(doc.text("expires_at")).isBefore(args.moment());
    }

    static JsonObject review(Ledger db,Fields args) throws SQLException {
        String id=args.required("id"),step=args.required("action"),memo=args.required("memo");
        var form=load(db,id,true);
        String previous=form.text("state");
        String state=previous;
        String clerk=form.text("assignee");
        String reviewer=form.text("reviewer");
        String reviewed=form.text("review_time");
        String due=form.text("expires_at");
        switch (step) {
            case "assign" -> {
                permit(previous,RECEPTION);
                clerk=args.required("assignee");
                state="assigned";
            }
            case "supplement" -> {
                permit(previous,Set.of("returned"));
                state="submitted";
            }
            case "approve","return","decline" -> {
                permit(previous,RECEPTION);
                reviewer=args.user();
                reviewed=args.now();
                state=switch(step) {
                    case "approve" -> "approved";
                    case "return" -> "returned";
                    default -> "declined";
                };
            }
            case "inspect" -> {
                permit(previous,Set.of("approved","inspected"));
                state="inspected";
                for (var selected:args.items("lines")) {
                    Fields line=new Fields(selected.getAsJsonObject());
                    db.write("""
                        UPDATE cf_selection SET disposition=?,batch=coalesce(?,batch)
                         WHERE application=? AND line=?
                        """,line.text("kind"),line.text("batch"),id,line.integer("line",0));
                }
            }
            case "extend" -> {
                permit(previous,PAYABLE);
                due=OffsetDateTime.parse(due).plusDays(args.integer("days",1)).toString();
            }
            case "withdraw" -> {
                permit(previous,Set.of("submitted","approved","assigned","returned","inspected"));
                state="cancelled";
            }
            case "comment" -> { }
            default -> throw new BusinessFault("未登记该办理项目");
        }
        db.write("""
            UPDATE cf_return SET state=?,assignee=?,reviewer=?,review_time=?,changed_at=?,
                                 comment_text=?,expires_at=? WHERE id=?
            """,state,clerk,reviewer,reviewed,args.now(),memo,due,id);
        history(db,args,id,step,previous,state,memo,
            args.selection("lines","customer","assignee","days","content").all());
        return view(db,id);
    }
    static JsonObject payment(Ledger db,Fields args) throws SQLException {
        String id=args.required("id");
        Fields record=load(db,id,true);
        String status=record.text("state");
        Fields receipt=args.child("receipt");
        String refund=receipt.required("id");
        if ("paid".equals(status) && refund.equals(record.text("refund_no"))) return view(db,id);
        permit(status,PAYABLE);
        if (!args.store().equals(record.text("outlet")))
            throw new BusinessFault("请由受理门店回填退款凭条");
        if (!record.text("ticket").equals(receipt.text("order_id")))
            throw new BusinessFault("付款小票与申请不一致");
        long paid=receipt.amount("amount");
        db.write("""
            UPDATE cf_return SET state='paid',refund_no=?,paid_at=?,paid_amount=?,voucher=?,
                                  changed_at=?,invoice=? WHERE id=?
            """,refund,receipt.text("created_at",args.now()),paid,args.text("voucher"),
            args.now(),args.text("invoice"),id);
        for (var entry:receipt.items("lines")) {
            Fields line=new Fields(entry.getAsJsonObject());
            db.write("""
                UPDATE cf_selection SET movement=?,batch=?,disposition=?
                WHERE application=? AND line=?
                """,line.text("movement"),line.text("batch"),line.text("kind"),id,line.integer("position",0));
        }
        int index=0;
        for (var entry:receipt.items("payments")) {
            Fields line=new Fields(entry.getAsJsonObject());
            db.write("""
                UPDATE cf_route SET paid=?,payment_ref=? WHERE application=? AND position_no=?
                """,line.amount("amount"),line.text("reference"),id,++index);
        }
        history(db,args,id,"cashier",status,"paid","收到门店付款回执",
            obj("receipt",refund,"voucher",args.text("voucher"),"amount",paid,"operator",receipt.text("operator")));
        return view(db,id);
    }

    static JsonObject expire(Ledger db,Fields args) throws SQLException {
        var list=db.rows("""
            SELECT id,state,expires_at,amount FROM cf_return WHERE outlet=?
              AND state IN ('submitted','assigned','returned','approved','inspected')
            ORDER BY expires_at FOR UPDATE
            """,args.store());
        var affected=new ArrayList<String>();
        long released=0;
        for (var node:list) {
            Fields form=new Fields(node.getAsJsonObject());
            if (!expired(form,args)) continue;
            String id=form.text("id");
            if (PAYABLE.contains(form.text("state"))) released+=form.amount("amount");
            db.write("UPDATE cf_return SET state='expired',changed_at=? WHERE id=?",args.now(),id);
            history(db,args,id,"expire",form.text("state"),"expired","超过受理有效期",null);
            affected.add(id);
        }
        return obj("checked",list.size(),"count",affected.size(),"items",affected,"released",released);
    }

    static JsonObject summary(Ledger db,Fields args) throws SQLException {
        String start=args.text("from",args.today()),end=args.text("to",args.today());
        String dimension=switch (args.text("group","outlet")) {
            case "home" -> "sale_store";
            case "day" -> "business_day";
            case "clerk" -> "operator";
            case "state" -> "state";
            case "reason" -> "category";
            case "method" -> "method";
            default -> "outlet";
        };
        String measures="""
            count(*) AS applications,sum(sale_store<>outlet) AS remote,
            sum(state IN ('assigned','submitted','returned')) AS waiting,
            sum(state IN ('approved','inspected')) AS authorized,
            sum(state IN ('declined','cancelled','expired')) AS discontinued,
            sum(state='paid') AS completed,
            coalesce(sum(amount),0) AS proposed,
            coalesce(sum(if(state IN ('approved','inspected'),amount,0)),0) AS reserved,
            coalesce(sum(paid_amount),0) AS paid,
            coalesce(sum(if(state='paid',paid_amount-amount,0)),0) AS variance
            """;
        String base=" FROM cf_return WHERE currency=? AND business_day BETWEEN ? AND ?";
        Object[] bind=new Object[]{args.currency(),start,end};
        return obj("from",start,"to",end,"currency",args.currency(),"dimension",dimension,
            "items",db.rows("SELECT "+dimension+" AS code,"+measures+base+
                " GROUP BY "+dimension+" ORDER BY paid DESC,code",bind),
            "totals",db.find("SELECT "+measures+base,bind));
    }

    static JsonObject trace(Ledger db,Fields args) throws SQLException {
        Fields doc=load(db,args.required("id"),false);
        String ticket=doc.text("ticket"),run=doc.text("run_id");
        String number=doc.text("refund_no");
        var profile=Mandate.lookup(db,doc.text("mandate"),false);
        var receipt=Enquiry.receipt(db,run,ticket,args,false);
        var output=obj("document",view(db,doc.text("id")),"origin",profile.all(),"receipt",receipt);
        if (number!=null) {
            output.add("refunds",db.rows("""
                SELECT h.id,h.state,h.store_id,d.amount,d.tax,d.issued,d.refund_no
                FROM hc_refund d JOIN hc_run h ON d.run_id=h.id WHERE d.refund_no=?
                ORDER BY h.changed DESC
                """,number));
            output.add("journals",db.rows("""
                SELECT h.store_id,h.id,h.state,b.voucher,b.memo,b.debit,b.credit,b.state AS posting
                  FROM hc_book b JOIN hc_run h ON b.run_id=h.id WHERE b.reference=? ORDER BY h.changed DESC
                """,number));
            output.add("returned",db.rows("""
                SELECT x.run_id,x.transfer_no,x.warehouse,x.sku,x.kind,x.qty,x.lot,x.occurred
                  FROM hc_move x WHERE x.source=? ORDER BY x.occurred,x.transfer_no
                """,number));
        }
        return output;
    }
}
