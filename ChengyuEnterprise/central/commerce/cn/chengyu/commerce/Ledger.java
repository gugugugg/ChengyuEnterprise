package cn.chengyu.commerce;

import com.google.gson.*;
import java.sql.*;
import java.util.*;
import static cn.chengyu.commerce.Fields.*;

public final class Ledger {
    private final Connection db;

    Ledger(Connection connection) {
        db = connection;
    }

    private static void bind(PreparedStatement s, Object[] values) throws SQLException {
        for (int i = 0; i < values.length; i++) {
            Object v = values[i];
            if (v instanceof JsonElement value) {
                if (value.isJsonNull()) v = null;
                else if (value.isJsonPrimitive()) v = value.getAsString();
                else v = value.toString();
            }
            s.setObject(i+1,v);
        }
    }

    private PreparedStatement statement(String sql, Object... values) throws SQLException {
        PreparedStatement result = db.prepareStatement(sql);
        bind(result,values);
        return result;
    }

    private static JsonObject convert(ResultSet rows) throws SQLException {
        ResultSetMetaData meta = rows.getMetaData();
        JsonObject row = new JsonObject();
        for (int n = 1; n <= meta.getColumnCount(); n++) {
            String name = meta.getColumnLabel(n);
            Object value = rows.getObject(n);
            if (value == null) row.add(name,JsonNull.INSTANCE);
            else if ("JSON".equalsIgnoreCase(meta.getColumnTypeName(n))) {
                row.add(name,JsonParser.parseString(rows.getString(n)));
            }
            else if (value instanceof Number number) row.addProperty(name,number);
            else if (value instanceof Boolean flag) row.addProperty(name,flag);
            else row.addProperty(name,rows.getString(n));
        }
        return row;
    }

    public int write(String sql, Object... params) throws SQLException {
        try (var cmd = statement(sql,params)) {
            return cmd.executeUpdate();
        }
    }

    public long append(String sql, Object... params) throws SQLException {
        try (var cmd = db.prepareStatement(sql,Statement.RETURN_GENERATED_KEYS)) {
            bind(cmd,params);
            cmd.executeUpdate();
            try (var numbers = cmd.getGeneratedKeys()) {
                return numbers.next() ? numbers.getLong(1) : 0;
            }
        }
    }

    public int[] batch(String sql, Iterable<Object[]> rows) throws SQLException {
        try (var command = db.prepareStatement(sql)) {
            for (Object[] values : rows) {
                bind(command,values);
                command.addBatch();
            }
            return command.executeBatch();
        }
    }

    public JsonObject find(String sql, Object... params) throws SQLException {
        try (var cmd = statement(sql,params); var result = cmd.executeQuery()) {
            return result.next() ? convert(result) : null;
        }
    }

    public JsonArray rows(String sql, Object... params) throws SQLException {
        JsonArray output = new JsonArray();
        try (var cmd = statement(sql,params); var result = cmd.executeQuery()) {
            while (result.next()) output.add(convert(result));
        }
        return output;
    }

    public Fields need(String name, String query, Object... parameters) throws SQLException {
        JsonObject row = find(query,parameters);
        if (row == null) throw BusinessFault.missing(name);
        return new Fields(row);
    }

    public long number(String sql, Object... params) throws SQLException {
        try (var cmd=statement(sql,params); var rows=cmd.executeQuery()) {
            return rows.next() ? rows.getLong(1) : 0;
        }
    }

    public String next(String kind, Fields params) throws SQLException {
        String prefix = kind + params.store() + params.today().replace("-","").substring(2);
        write("""
            INSERT INTO series (prefix, n) VALUES (?, 1)
            ON DUPLICATE KEY UPDATE n=n+1
            """, prefix);
        long n = number("SELECT n FROM series WHERE prefix=?", prefix);
        return String.format("%s%05d",prefix,n);
    }

    public JsonObject page(Fields input, String sql, List<?> bind, String order) throws SQLException {
        long total = number("SELECT count(*) FROM ("+sql+") d",bind.toArray());
        int number = Math.max(1,input.integer("page",1));
        int limit = Math.max(1,input.integer("limit",40));
        var values = new ArrayList<Object>(bind);
        values.add(limit);
        values.add((number-1)*limit);
        JsonArray rows = rows(sql+" ORDER BY "+order+" LIMIT ? OFFSET ?",values.toArray());
        return obj("items",rows,"total",total,"page",number,"limit",limit);
    }

    public Savepoint remember(String name) throws SQLException {
        return db.setSavepoint(name);
    }

    public void resume(Savepoint position) throws SQLException {
        db.rollback(position);
        db.releaseSavepoint(position);
    }
}
