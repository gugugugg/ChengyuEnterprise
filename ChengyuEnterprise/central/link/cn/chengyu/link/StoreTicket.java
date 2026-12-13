package cn.chengyu.link;

import java.nio.charset.Charset;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.Objects;

/** Fixed-width till identifier understood by the label writer and the store concentrator. */
public final class StoreTicket {
    private static final Charset ARCHIVE = Charset.forName("GB18030");
    private final String store;
    private final String day;
    private final int counter;
    private final String sequence;
    private final String source;

    public StoreTicket(String store, String day, int counter, String sequence, String source) {
        this.store = Objects.requireNonNull(store);
        this.day = day.replace("-", "");
        this.counter = counter;
        this.sequence = sequence;
        this.source = source;
    }

    private static String right(String field, int size) {
        int skip = Math.max(0, field.length() - size);
        return field.substring(skip);
    }

    public String store() { return store; }
    public String businessDay() { return day; }
    public int counter() { return counter; }
    public String number() { return sequence; }
    public String channel() { return source; }

    public String stripe() {
        return store + right(day, 6) + String.format("%02d", counter)
                + right("00000" + sequence, 5);
    }

    public static StoreTicket fromStripe(String label, String source) {
        String store = label.substring(0, 4);
        int lane = Integer.parseInt(label.substring(10, 12));
        String series = label.substring(12, 17);
        return new StoreTicket(store, "20" + label.substring(4, 10), lane, series, source);
    }

    public static StoreTicket fromWeb(String order, String day, String shop, int desk) {
        return new StoreTicket(shop, day, desk, right(order, 5), "EC");
    }

    public String counterFile() {
        return store + right(day, 4) + "." + String.format("%02d", counter) + source.charAt(0);
    }

    public byte[] header(String customer, int parcels) {
        String row = stripe() + "|" + source + "|" + parcels + "|" + customer + "\r\n";
        return row.getBytes(ARCHIVE);
    }

    public Map<String, Object> fields() {
        Map<String,Object> row = new LinkedHashMap<>();
        row.put("store_id", store);
        row.put("business_date", day);
        row.put("counter", counter);
        row.put("sequence", sequence);
        row.put("source", source);
        row.put("barcode", stripe());
        return row;
    }
}
