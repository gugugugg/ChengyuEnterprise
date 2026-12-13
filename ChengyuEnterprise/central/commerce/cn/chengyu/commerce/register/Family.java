package cn.chengyu.commerce.register;


import cn.chengyu.commerce.*;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;

import java.math.BigDecimal;
import java.text.Normalizer;
import java.time.LocalDate;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.Map;

import static cn.chengyu.commerce.Fields.obj;

/** 四套登记卡的填单口径。 */
enum Family {
    ITEM("item","sku") {
        @Override void format(Fields row, Fields batch) {
            row.put("sku",code(row.required("sku")));
            row.put("barcode",code(row.required("barcode")));
            row.put("weighted",row.flag("weighted",false));
            row.put("active",row.flag("active",true));
            row.put("status",row.flag("active",true) ? "active" : "inactive");
            row.required("category");
            row.required("unit");
            if (!row.has("price") || row.amount("price") < 0 || row.amount("cost") < 0)
                throw new BusinessFault("请复核店价和成本");
            if (row.integer("sale_pack",1)<1)
                throw new BusinessFault("零售换算关系未设定");
            row.put("sale_pack",row.integer("sale_pack",1));
            row.put("currency",row.text("currency",batch.currency()));
        }

        @Override String distinguishing(Fields row) {
            return compact(row.text("name"))+"|"+compact(row.text("size",""));
        }
        @Override String reference(Fields row) {
            return row.text("barcode");
        }
        @Override List<Alias> aliases(Fields row, Fields batch) {
            var all = new ArrayList<>(super.aliases(row,batch));
            String day = batch.text("as_of");
            all.add(new Alias("barcode",row.text("barcode"),BigDecimal.ONE,day,null));
            for (JsonElement el : row.items("codes")) {
                Fields alt = new Fields(el.getAsJsonObject());
                all.add(new Alias("package",alt.required("code"),
                        alt.decimal("ratio",BigDecimal.ONE),alt.text("starts",day),alt.text("ends")));
            }
            return all;
        }
    },
    MEMBER("member","id") {
        @Override void format(Fields row, Fields batch) {
            String phone = compact(row.required("phone"));
            if (phone.startsWith("+86")) phone=phone.substring(3);
            row.put("phone",phone);
            row.put("opt_in",row.flag("opt_in",false));
            row.put("region",row.text("region",batch.store().substring(0,2)));
            row.put("tier",row.text("tier","普通"));
            row.put("currency",row.text("currency",batch.currency()));
            row.put("balance",row.amount("balance"));
            row.put("points",row.amount("points"));
            String birthday=row.text("birthday");
            if (birthday!=null && !birthday.isBlank()) LocalDate.parse(birthday);
        }

        @Override String distinguishing(Fields row) {
            return compact(row.text("name"))+"|"+row.text("birthday","");
        }
        @Override String reference(Fields row) {
            return row.text("phone");
        }
        @Override List<Alias> aliases(Fields row, Fields batch) {
            var all = new ArrayList<>(super.aliases(row,batch));
            all.add(new Alias("phone",row.text("phone"),BigDecimal.ONE,batch.text("as_of"),null));
            for (JsonElement el : row.items("cards")) {
                Fields card = new Fields(el.getAsJsonObject());
                if ("active".equals(card.text("status","active"))) {
                    all.add(new Alias("card",card.required("number"),BigDecimal.ONE,
                            card.text("opened",batch.text("as_of")),card.text("closed")));
                }
            }
            return all;
        }
    },
    VENDOR("vendor","id") {
        @Override void format(Fields row, Fields batch) {
            row.put("currency",row.text("currency","CNY"));
            row.put("terms",row.integer("terms",30));
            row.put("lead_days",row.integer("lead_days",2));
            row.put("grade",row.text("grade","B"));
            if (row.amount("terms")<0) throw new BusinessFault("账期天数未填写");
            if (row.has("tax_no")) row.put("tax_no",compact(row.text("tax_no")));
        }

        @Override String distinguishing(Fields row) {
            return compact(row.text("name")).replace("有限责任公司","").replace("有限公司","");
        }
        @Override String reference(Fields row) {
            String tax=row.text("tax_no","");
            return tax.isBlank() ? null : tax;
        }
        @Override List<Alias> aliases(Fields row, Fields batch) {
            var all = new ArrayList<>(super.aliases(row,batch));
            if (reference(row)!=null)
                all.add(new Alias("tax",reference(row),BigDecimal.ONE,batch.text("as_of"),null));
            return all;
        }
    },
    CAMPAIGN("campaign","id") {
        @Override void format(Fields row, Fields batch) {
            row.required("kind");
            String starts = row.required("starts");
            String ends = row.required("ends");
            if (LocalDate.parse(ends).isBefore(LocalDate.parse(starts)))
                throw new BusinessFault("活动开始日期在结束日期以后");
            row.put("stackable",row.flag("stackable",false));
            row.put("threshold",row.amount("threshold"));
            row.put("amount",row.amount("amount"));
            row.put("rate_bp",row.amount("rate_bp"));
            row.put("currency",row.text("currency",batch.currency()));
        }

        @Override String distinguishing(Fields row) {
            return compact(row.text("name"))+"|"+row.text("kind")+"|"+row.text("starts");
        }
        @Override String reference(Fields row) {
            return row.text("coupon_series");
        }
    };

    record Alias(String channel, String printed, BigDecimal factor, String starts, String ends) {
        String token() {
            return code(printed);
        }
        JsonObject display() {
            return obj("channel",channel,"code",printed,"factor",factor,"starts",starts,"ends",ends);
        }
    }

    private final String key;
    private final String number;

    Family(String key, String number) {
        this.key=key;
        this.number=number;
    }
    String key() {return key;}
    String number() {return number;}
    static Family read(Fields args) {
        String id=args.required("family");
        for (var kind: values()) if (kind.key().equals(id)) return kind;
        throw new BusinessFault(400,"未开通的登记业务 "+id);
    }

    static String code(String value) {
        String token=Normalizer.normalize(value,Normalizer.Form.NFKC).strip().toUpperCase(Locale.ROOT);
        if (token.matches("0+[0-9]{4,}")) token=token.replaceFirst("^0+(?=\\d)","");
        return token;
    }

    static String compact(String value) {
        String token=Normalizer.normalize(value,Normalizer.Form.NFKC).toUpperCase(Locale.ROOT);
        return token.replaceAll("[\\s·.()\\-_/]","");
    }

    abstract String distinguishing(Fields row);
    abstract String reference(Fields row);
    abstract void format(Fields row, Fields batch);

    List<Alias> aliases(Fields row, Fields batch) {
        return List.of(new Alias("local",row.text(number),BigDecimal.ONE,batch.text("as_of"),null));
    }

    Fields normalize(Fields input, Fields batch) {
        Fields row = new Fields(input.all().deepCopy());
        row.put(number,code(input.required(number)));
        row.put("name",input.required("name").strip());
        row.put("status",input.text("status","active"));
        format(row,batch);
        for (Alias alias : aliases(row,batch)) {
            if (alias.factor().signum()<=0) throw new BusinessFault("请核对包装数量");
            LocalDate start=LocalDate.parse(alias.starts());
            if (alias.ends()!=null && LocalDate.parse(alias.ends()).isBefore(start))
                throw new BusinessFault("对照号的终止日早于生效日");
        }
        return row;
    }

    JsonObject changes(JsonObject oldBody, JsonObject next) {
        JsonObject diff = new JsonObject();
        for (Map.Entry<String, JsonElement> item: next.entrySet()) {
            String field = item.getKey();
            JsonElement before=oldBody.get(field);
            if (before==null && item.getValue().isJsonNull()) continue;
            if (!item.getValue().equals(before)) diff.add(field,obj("old",before,"new",item.getValue()));
        }
        return diff;
    }
}
