package cn.chengyu.commerce.district;


import cn.chengyu.commerce.*;
import com.google.gson.JsonElement;

import java.sql.SQLException;
import java.util.ArrayList;
import java.util.List;

/** 原存根按交易日保留。退货另列负向发生额，并在原票注明退货进度。 */
final class TillLedger {
    private final List<Object[]> receipts=new ArrayList<>();
    private final List<Object[]> sold=new ArrayList<>();
    private final List<Object[]> returns=new ArrayList<>();
    private final List<Object[]> returned=new ArrayList<>();
    private final List<Object[]> payments=new ArrayList<>();
    private final List<Object[]> annotations=new ArrayList<>();
    private final List<Object[]> adjustments=new ArrayList<>();

    static String validateSale(Posting event) {
        Fields source=event.data();
        if (source.amount("gross")-source.amount("discount")!=source.amount("net"))
            return "原价减让利与实收不一致";
        if (event.sum("payments","amount")-source.amount("change")!=source.amount("net"))
            return "付款方式分摊扣除找零后不等于实收";
        if (event.sum("lines","net")!=source.amount("net"))
            return "实收与逐行净额不一致";
        if (event.sum("lines","tax")!=source.amount("tax"))
            return "行税合计与票头不一致";
        return null;
    }

    static String validateRefund(Posting event) {
        Fields source=event.data();
        if (event.sum("payments","amount")!=source.amount("amount"))
            return "退款路径与实际退额不一致";
        if (event.sum("lines","amount")!=source.amount("amount"))
            return "退货明细与总退款不一致";
        return null;
    }

    void tenders(Posting event, boolean reverse) {
        Fields header=event.data();
        int sign=reverse?-1:1;
        int row=0;
        for (JsonElement element:header.items("payments")) {
            Fields tender=new Fields(element.getAsJsonObject());
            long amount=tender.amount("amount")*sign;
            long net=amount;
            if (!reverse && "cash".equals(tender.text("method")))
                net-=header.amount("change");
            payments.add(new Object[]{
                event.run(),event.number(),tender.integer("position",++row),event.day(),
                reverse?"refund":"sale",header.text("shift_id"),tender.text("method"),
                tender.text("reference"),amount,net
            });
        }
    }

    void acceptSale(Posting event) {
        Fields head=event.data();
        receipts.add(new Object[]{
            event.run(),event.number(),event.id(),head.store(),event.day(),head.text("shift_id"),
            head.text("source"),head.text("operator"),head.text("member_id"),head.amount("gross"),
            head.amount("discount"),head.amount("net"),head.amount("tax"),head.amount("ex_tax"),
            head.amount("change"),head.amount("points_used"),head.get("offers"),head.currency(),event.time()
        });
        for (JsonElement element:head.items("lines")) {
            Fields line=new Fields(element.getAsJsonObject());
            sold.add(new Object[]{
                event.run(),event.number(),line.amount("position"),line.text("sku"),line.text("barcode"),
                line.text("name"),line.text("unit"),line.amount("qty_milli"),line.amount("price"),
                line.amount("cost"),line.amount("gross"),line.amount("discount"),line.amount("net"),
                line.amount("tax_bp"),line.amount("tax")
            });
        }
        tenders(event,false);
    }

    void acceptRefund(Posting event) {
        Fields head=event.data();
        String order=head.text("order_id");
        returns.add(new Object[]{
            event.run(),event.number(),event.id(),order,head.store(),head.text("sale_store"),event.day(),
            head.text("shift_id"),head.text("member_id"),head.text("operator"),head.text("method"),
            head.amount("amount"),head.amount("tax"),head.currency(),head.text("reason"),
            head.text("disposition"),head.text("status"),event.time()
        });
        annotations.add(new Object[]{head.amount("amount"),event.run(),order});
        for (JsonElement element:head.items("lines")) {
            Fields row=new Fields(element.getAsJsonObject());
            returned.add(new Object[]{
                event.run(),event.number(),row.amount("position"),row.amount("original_position"),row.text("sku"),
                row.text("name"),row.amount("qty_milli"),row.amount("amount"),row.amount("tax"),
                row.amount("cost"),row.text("batch"),row.text("kind"),row.text("movement")
            });
            adjustments.add(new Object[]{
                row.amount("amount"),row.amount("qty_milli"),event.run(),order,row.amount("original_position")
            });
        }
        tenders(event,true);
    }

    void write(Ledger db) throws SQLException {
        if (!receipts.isEmpty()) {
            db.batch("""
                INSERT INTO hc_sale(run_id,ticket,event_id,store_id,business_day,shift_no,source,
                    operator,member_id,gross,discount,net,tax,ex_tax,change_due,points,coupons,currency,paid_at)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                ON DUPLICATE KEY UPDATE event_id=values(event_id),source=values(source),operator=values(operator)
                """,receipts);
            db.batch("""
                INSERT INTO hc_sale_line(run_id,ticket,position_no,sku,barcode,product,measure,
                    qty_milli,rate,cost,gross,discount,net,tax_bp,tax)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                ON DUPLICATE KEY UPDATE product=values(product),barcode=values(barcode)
                """,sold);
        }
        if (!payments.isEmpty()) {
            db.batch("""
                INSERT INTO hc_cash(run_id,document,position_no,business_day,operation,shift_no,method,
                    reference,amount,net) VALUES(?,?,?,?,?,?,?,?,?,?)
                ON DUPLICATE KEY UPDATE reference=values(reference),net=values(net)
                """,payments);
        }
        if (!returns.isEmpty()) {
            db.batch("""
                INSERT INTO hc_refund(run_id,refund_no,event_id,ticket,outlet,sale_store,business_day,
                    shift_no,member_id,operator,method,amount,tax,currency,reason,disposition,status,issued)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                ON DUPLICATE KEY UPDATE status=values(status),reason=values(reason),event_id=values(event_id)
                """,returns);
            db.batch("""
                INSERT INTO hc_refund_line(run_id,refund_no,position_no,original,sku,article,qty_milli,
                    amount,tax,cost,lot,disposition,movement)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)
                ON DUPLICATE KEY UPDATE movement=values(movement)
                """,returned);
            db.batch("""
                UPDATE hc_sale SET refunded=refunded+? WHERE run_id=? AND ticket=?
                """,annotations);
            db.batch("""
                UPDATE hc_sale_line SET returned=returned+?,returned_milli=returned_milli+?
                WHERE run_id=? AND ticket=? AND position_no=?
                """,adjustments);
        }
    }
}
