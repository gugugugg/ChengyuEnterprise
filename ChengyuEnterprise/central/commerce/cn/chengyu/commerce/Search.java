package cn.chengyu.commerce;

import com.google.gson.JsonArray;
import com.google.gson.JsonObject;
import java.sql.SQLException;
import java.util.ArrayList;
import java.util.List;
import java.util.StringJoiner;

/** Optional filters used by the regional office desks. */
public final class Search {
    private final Fields input;
    private final StringBuilder query;
    private final ArrayList<Object> values = new ArrayList<>();

    public Search(Fields input, String select) {
        this.input = input;
        this.query = new StringBuilder(select).append(" WHERE 1=1");
    }

    public Search where(String condition, Object... params) {
        query.append(" AND (").append(condition).append(")");
        for (Object value : params) values.add(value);
        return this;
    }

    public Search equalsIf(String field, String column) {
        String value = input.text(field);
        if (value != null && !value.isBlank()) where(column+"=?",value);
        return this;
    }

    public Search equalsAll(String... columns) {
        for (String key : columns) equalsIf(key, key);
        return this;
    }

    public Search period(String column) {
        if (input.has("date")) where(column+"=?",input.text("date"));
        if (input.has("from")) where(column+">=?",input.text("from"));
        if (input.has("to")) where(column+"<=?",input.text("to"));
        return this;
    }

    public Search match(String... names) {
        String needle = input.text("q");
        if (needle!=null && !needle.isBlank()) {
            var expression=new StringJoiner(" OR ");
            var args=new ArrayList<>();
            for (String name : names) {
                expression.add(name+" LIKE ?");
                args.add("%"+needle.trim()+"%");
            }
            where(expression.toString(),args.toArray());
        }
        return this;
    }

    public Search group(String columns) {
        query.append(" GROUP BY ").append(columns);
        return this;
    }

    public JsonObject page(Ledger db, String order) throws SQLException {
        return db.page(input,query.toString(),values,order);
    }

    public JsonArray list(Ledger db, String order) throws SQLException {
        return db.rows(query+" ORDER BY "+order,values.toArray());
    }
}
