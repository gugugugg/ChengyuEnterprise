package cn.chengyu.commerce.district;


import cn.chengyu.commerce.*;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import java.math.BigDecimal;
import java.math.RoundingMode;
import java.util.List;

record Posting(long id, String run, String book, long seq, String kind, String number, String day,
               String time, Fields data) {

    static Posting from(JsonObject raw) {
        Fields row=new Fields(raw);
        return new Posting(row.amount("id"),row.required("run_id"),row.text("book"),
                row.amount("sequence_no"),row.text("kind"),row.text("ref_no"),
                row.text("business_day"),row.text("occurred"),row.child("payload"));
    }

    long sum(String collection,String column) {
        long amount=0;
        for (JsonElement row:data.items(collection))
            amount+=new Fields(row.getAsJsonObject()).amount(column);
        return amount;
    }

    String fault(Fields header) {
        if (data.has("currency") && !header.currency().equals(data.currency()))
            return "入账币别与营业账套不一致";
        return switch (kind) {
            case "sale" -> TillLedger.validateSale(this);
            case "refund" -> TillLedger.validateRefund(this);
            case "voucher" -> Finance.validate(this);
            case "client", "points", "purse" -> Club.validate(this);
            case "move", "stock" -> Inventory.validate(this,header);
            default -> "地区业务目录中无相应账簿";
        };
    }

    static long cost(long price,long quantity) {
        return BigDecimal.valueOf(price).multiply(BigDecimal.valueOf(quantity))
                .movePointLeft(3).setScale(0,RoundingMode.HALF_UP).longValue();
    }
}
