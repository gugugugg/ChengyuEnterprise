package cn.chengyu.commerce;

import com.google.gson.*;
import java.math.BigDecimal;
import java.time.LocalDate;
import java.time.OffsetDateTime;
import java.util.Map;

/** Parameters as seen by the desktop terminal and the service dispatcher. */
public final class Fields {
    public static final Gson JSON = new GsonBuilder().serializeNulls().disableHtmlEscaping().create();
    private final JsonObject data;

    public Fields(JsonObject data) {
        this.data = data;
    }

    public static JsonElement json(Object value) {
        if (value == null) return JsonNull.INSTANCE;
        if (value instanceof JsonElement node) return node;
        return JSON.toJsonTree(value);
    }

    public static JsonObject obj(Object... values) {
        var row = new JsonObject();
        for (int i = 0; i < values.length; i += 2) {
            row.add((String)values[i], json(values[i+1]));
        }
        return row;
    }

    public JsonObject all() { return data; }

    public boolean has(String field) {
        return data.has(field) && !data.get(field).isJsonNull();
    }

    public JsonElement get(String field) {
        return data.get(field);
    }

    public String text(String field, String defaultValue) {
        return has(field) ? get(field).getAsString() : defaultValue;
    }

    public String text(String field) {
        return text(field, null);
    }

    public String required(String field) {
        String value = text(field);
        if (value == null || value.isBlank()) throw new BusinessFault(400,"请填写 " + field);
        return value;
    }

    public int integer(String field, int fallback) {
        return has(field) ? get(field).getAsInt() : fallback;
    }

    public long amount(String field) {
        return amount(field,0);
    }

    public long amount(String field, long fallback) {
        return has(field) ? get(field).getAsLong() : fallback;
    }

    public BigDecimal decimal(String field, BigDecimal fallback) {
        return has(field) ? get(field).getAsBigDecimal() : fallback;
    }

    public boolean flag(String field, boolean fallback) {
        if (!has(field)) return fallback;
        String value = text(field);
        return "true".equalsIgnoreCase(value) || "1".equals(value) || "yes".equals(value);
    }

    public Fields child(String key) {
        return new Fields(has(key) ? get(key).getAsJsonObject() : new JsonObject());
    }

    public JsonArray items(String field) {
        return has(field) ? get(field).getAsJsonArray() : new JsonArray();
    }

    public Fields selection(String... fields) {
        var result = new JsonObject();
        for (String field : fields) {
            if (data.has(field)) result.add(field,data.get(field));
        }
        return new Fields(result);
    }

    public void put(String field, Object value) {
        data.add(field, json(value));
    }

    public String store() { return required("store_id"); }
    public String user() { return text("operator","客服中心"); }
    public String now() { return required("now"); }
    public String today() { return required("today"); }
    public String currency() { return text("currency", "CNY"); }
    public OffsetDateTime moment() { return OffsetDateTime.parse(now()); }
    public LocalDate date() { return LocalDate.parse(today()); }
}

