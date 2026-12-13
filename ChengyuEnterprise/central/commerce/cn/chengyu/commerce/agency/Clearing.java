package cn.chengyu.commerce.agency;

import cn.chengyu.commerce.*;
import com.google.gson.*;
import java.math.BigDecimal;
import java.math.RoundingMode;
import java.sql.SQLException;
import java.util.*;
import static cn.chengyu.commerce.Fields.obj;

/** 同一地区两家营业部之间的退款清算，退回商品留在受理店。 */
final class Clearing {
    static void configure(Directory directory) {
        directory.on("agency/open-items",Clearing::proposal);
        directory.on("agency/agreement",Clearing::create);
        directory.on("agency/history",Clearing::index);
        directory.on("agency/offset",Clearing::detail);
        directory.on("agency/sign",Clearing::sign);
        directory.on("agency/book",Clearing::posted);
        directory.on("agency/aging",Clearing::aging);
    }

    private static long scale(long x,long y,int decimals) {
        return BigDecimal.valueOf(x).multiply(BigDecimal.valueOf(y,decimals))
                .setScale(0,RoundingMode.HALF_UP).longValue();
    }

    private static Fields agreement(Ledger db,String number,boolean edit) throws SQLException {
        return db.need("会办清算单","SELECT * FROM cf_agreement WHERE id=?"+(edit?" FOR UPDATE":""),number);
    }

    static JsonObject proposal(Ledger db,Fields args) throws SQLException {
        String origin=args.required("origin"),outlet=args.required("beneficiary");
        Fields home=Assignment.branch(db,origin);
        String start=args.text("from",args.today()),through=args.text("to",args.today());
        long rate=args.amount("rate_bp");
        Set<String> subset=new HashSet<>();
        for (JsonElement item:args.items("applications")) subset.add(item.getAsString());
        var rows=db.rows("""
            SELECT a.id AS application,a.refund_no,a.ticket,a.business_day,a.paid_at,a.paid_amount AS amount,
                   a.tax,a.category,a.method,a.disposition,a.voucher,a.customer,a.operator,
                   (SELECT count(*) FROM cf_selection s WHERE s.application=a.id) AS selections,
                   (SELECT coalesce(sum(round(s.cost*s.qty_milli/1000)),0)
                      FROM cf_selection s WHERE s.application=a.id) AS goods
              FROM cf_return a WHERE a.outlet=? AND a.sale_store=? AND a.outlet<>a.sale_store
               AND a.state='paid' AND a.business_day BETWEEN ? AND ?
               AND NOT EXISTS (SELECT 1 FROM cf_refund_offset o JOIN cf_agreement g ON o.agreement=g.id
                               WHERE o.application=a.id AND g.status NOT IN ('cancelled','rejected'))
             ORDER BY a.business_day,a.refund_no
            """,outlet,origin,start,through);
        JsonArray open=new JsonArray();
        long sum=0,tax=0,goods=0,fees=0;
        for (var node:rows) {
            var line=new Fields(node.getAsJsonObject());
            if (!subset.isEmpty() && !subset.contains(line.text("application"))) continue;
            long charge=scale(line.amount("amount"),rate,4);
            line.put("commission",charge);
            line.put("payable",line.amount("amount")-line.amount("goods")+charge);
            sum+=line.amount("amount");
            goods+=line.amount("goods");
            tax+=line.amount("tax");
            fees+=charge;
            open.add(line.all());
        }
        return obj("origin",origin,"beneficiary",outlet,"currency",home.currency(),"start_date",start,
            "through",through,"items",open,"amount",sum,"goods",goods,"tax",tax,"commission",fees,
            "payable",sum-goods+fees,"rate_bp",rate,"count",open.size());
    }

    static JsonObject create(Ledger db,Fields args) throws SQLException {
        var work=new Fields(proposal(db,args));
        if (work.items("items").isEmpty()) throw new BusinessFault("该期间没有可清算的联办退款");
        String id=db.next("CI",args);
        db.write("""
           INSERT INTO cf_agreement(id,origin,beneficiary,currency,title,start_date,through,method,status,
                                    opened,maker,amount,tax,goods,commission,payable,daily_rate,remarks)
           VALUES(?,?,?,?,?,?,?,?,'draft',?,?,?,?,?,?,?,?,?)
           """,id,work.text("origin"),work.text("beneficiary"),work.currency(),args.text("title","异店退货清算"),
           work.text("start_date"),work.text("through"),args.text("method","bank"),args.now(),args.user(),
           work.amount("amount"),work.amount("tax"),work.amount("goods"),work.amount("commission"),
           work.amount("payable"),work.amount("rate_bp"),args.text("remarks"));
        List<Object[]> lines=new ArrayList<>();
        for (var node:work.items("items")) {
            var line=new Fields(node.getAsJsonObject());
            lines.add(new Object[]{id,line.text("application"),line.text("refund_no"),line.text("ticket"),
                line.text("business_day"),line.amount("amount"),line.amount("tax"),line.amount("goods"),
                line.amount("commission"),line.amount("payable")});
        }
        db.batch("""
            INSERT INTO cf_refund_offset(agreement,application,refund_no,ticket,business_day,amount,tax,
                                         goods,commission,payable) VALUES(?,?,?,?,?,?,?,?,?,?)
            """,lines);
        return read(db,id);
    }

    static JsonObject read(Ledger db,String number) throws SQLException {
        var row=agreement(db,number,false);
        row.put("items",db.rows("""
            SELECT o.*,a.method,a.paid_at,a.voucher,a.customer,a.operator FROM cf_refund_offset o
              JOIN cf_return a ON o.application=a.id WHERE o.agreement=? ORDER BY o.business_day,o.refund_no
            """,number));
        row.put("postings",db.rows("""
            SELECT * FROM cf_settlement WHERE agreement=? ORDER BY created_at,journal_type
            """,number));
        var needed=new ArrayList<>(List.of("obligation","claim","disburse","collect"));
        for (var posting:row.items("postings")) needed.remove(posting.getAsJsonObject().get("journal_type").getAsString());
        row.put("outstanding",needed);
        return row.all();
    }

    static JsonObject detail(Ledger db,Fields args) throws SQLException {
        return read(db,args.required("id"));
    }

    static JsonObject index(Ledger db,Fields args) throws SQLException {
        String sql="""
            SELECT a.*,b.name AS from_name,c.name AS to_name,
                   (SELECT count(*) FROM cf_refund_offset x WHERE x.agreement=a.id) AS sources,
                   (SELECT count(*) FROM cf_settlement s WHERE s.agreement=a.id) AS posted
            FROM cf_agreement a JOIN branch b ON b.id=a.origin JOIN branch c ON c.id=a.beneficiary
            WHERE 1=1
            """;
        var values=new ArrayList<Object>();
        if (!args.flag("region",false)) {
            sql+=" AND (a.origin=? OR a.beneficiary=?)";
            values.add(args.store());
            values.add(args.store());
        }
        for (String key:List.of("method","origin","beneficiary","maker","status")) {
            if (args.has(key)) {
                sql+=" AND a."+key+"=?";
                values.add(args.text(key));
            }
        }
        if (args.has("application")) {
            sql+=" AND a.id IN (SELECT agreement FROM cf_refund_offset WHERE application=?)";
            values.add(args.text("application"));
        }
        if (args.has("from")) {
            sql+=" AND a.through>=?";
            values.add(args.text("from"));
        }
        if (args.has("to")) {
            sql+=" AND a.start_date<=?";
            values.add(args.text("to"));
        }
        return db.page(args,sql,values,"a.opened DESC,a.id DESC");
    }

    static JsonObject sign(Ledger db,Fields args) throws SQLException {
        String id=args.required("id"),status=args.required("status");
        var sheet=agreement(db,id,true);
        if (!"draft".equals(sheet.text("status"))) throw new BusinessFault("该清算单已签批");
        if (!Set.of("approved","rejected","cancelled").contains(status))
            throw new BusinessFault("请选择签批、退回或撤销");
        db.write("""
            UPDATE cf_agreement SET status=?,approved_by=?,approved_at=?,remarks=? WHERE id=?
            """,status,args.user(),args.now(),args.text("remarks",sheet.text("remarks")),id);
        return read(db,id);
    }

    static JsonObject posted(Ledger db,Fields args) throws SQLException {
        String id=args.required("id"),action=args.required("kind"),voucher=args.required("voucher");
        var sheet=agreement(db,id,true);
        var existing=db.find("""
            SELECT * FROM cf_settlement WHERE agreement=? AND journal_type=?
            """,id,action);
        if (existing!=null) {
            if (voucher.equals(existing.get("reference").getAsString())) return read(db,id);
            throw new BusinessFault("本次登记已有对应凭证");
        }
        if (!Set.of("approved","posting","collecting").contains(sheet.text("status")))
            throw new BusinessFault("请先完成清算单签批");
        String responsible=switch(action) {
            case "obligation","disburse" -> sheet.text("origin");
            case "claim","collect" -> sheet.text("beneficiary");
            default -> throw new BusinessFault("请填写记账项目");
        };
        if (!args.store().equals(responsible))
            throw new BusinessFault("请切换至对应记账网点");
        db.write("""
            INSERT INTO cf_settlement(agreement,journal_type,store_id,reference,amount,business_day,
                            operator,created_at,memo) VALUES(?,?,?,?,?,?,?,?,?)
            """,id,action,args.store(),voucher,sheet.amount("payable"),args.today(),
            args.user(),args.now(),args.text("memo"));
        long n=db.number("SELECT count(*) FROM cf_settlement WHERE agreement=?",id);
        String state=n==4?"settled":n<2?"posting":"collecting";
        db.write("UPDATE cf_agreement SET status=? WHERE id=?",state,id);
        return read(db,id);
    }

    static JsonObject aging(Ledger db,Fields args) throws SQLException {
        String through=args.text("through",args.today());
        var items=db.rows("""
            SELECT g.id,g.origin,g.beneficiary,g.status,g.through,g.payable,
                   datediff(?,g.through) AS days,
                   coalesce(sum(if(s.journal_type='obligation',s.amount,0)),0) AS debt,
                   coalesce(sum(if(s.journal_type='claim',s.amount,0)),0) AS claims,
                   coalesce(sum(if(s.journal_type='disburse',s.amount,0)),0) AS remitted,
                   coalesce(sum(if(s.journal_type='collect',s.amount,0)),0) AS credited
            FROM cf_agreement g LEFT JOIN cf_settlement s ON g.id=s.agreement AND s.business_day<=?
            WHERE g.currency=? AND g.through<=? AND g.status NOT IN ('draft','rejected','cancelled','settled')
            GROUP BY g.id ORDER BY days DESC,g.origin,g.beneficiary
            """,through,through,args.currency(),through);
        long debtor=0,creditor=0,undelivered=0;
        Map<String,Long> byAge=new LinkedHashMap<>();
        for (var entry:items) {
            var row=new Fields(entry.getAsJsonObject());
            long open=row.amount("payable")-row.amount("credited");
            long liability=row.amount("debt")-row.amount("remitted");
            long receivable=row.amount("claims")-row.amount("credited");
            long transit=row.amount("remitted")-row.amount("credited");
            long days=row.amount("days");
            String bucket=days<=7?"within_7":days<=30?"within_30":days<=60?"within_60":"older";
            row.put("open",open);
            row.put("in_transit",transit);
            row.put("payables",liability);
            row.put("receivables",receivable);
            row.put("bucket",bucket);
            byAge.merge(bucket,open,Long::sum);
            debtor+=liability;
            creditor+=receivable;
            undelivered+=transit;
        }
        return obj("through",through,"items",items,"by_age",byAge,"in_transit",undelivered,
            "receivables",creditor,"payables",debtor,"currency",args.currency());
    }
}
