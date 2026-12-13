package cn.chengyu.commerce;

import com.google.gson.*;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.sql.*;
import java.util.ArrayList;
import java.util.List;
import java.util.Properties;
import java.util.concurrent.LinkedBlockingDeque;
import java.util.concurrent.Semaphore;

public final class Database implements AutoCloseable {
    private final String url;
    private final Properties options = new Properties();
    private final LinkedBlockingDeque<Connection> idle = new LinkedBlockingDeque<>();
    private final Semaphore slots;

    @FunctionalInterface
    public interface Operation<T> {
        T run(Ledger ledger) throws SQLException;
    }

    public Database(Fields settings) throws SQLException {
        String base = "jdbc:mysql://127.0.0.1:" + settings.required("server") + "/";
        String schema = settings.required("schema");
        url = base + schema;
        options.setProperty("user",settings.required("user"));
        options.setProperty("password",settings.required("key"));
        options.setProperty("characterEncoding","UTF-8");
        options.setProperty("connectionTimeZone","UTC");
        options.setProperty("rewriteBatchedStatements","true");
        options.setProperty("useServerPrepStmts","true");
        options.setProperty("cachePrepStmts","true");
        options.setProperty("prepStmtCacheSize","80");
        options.setProperty("useAffectedRows","true");
        slots = new Semaphore(settings.integer("connections",12), true);
        try (Connection db = DriverManager.getConnection(base, options);
             Statement query = db.createStatement()) {
            query.executeUpdate("CREATE DATABASE IF NOT EXISTS " + schema
                + " CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_as_cs");
        }
    }

    public void apply(String resource) throws SQLException, IOException {
        try (InputStream stream = Database.class.getResourceAsStream("/"+resource)) {
            if (stream == null) throw new FileNotFoundException(resource);
            String script = new String(stream.readAllBytes(), StandardCharsets.UTF_8);
            try (Connection connection = DriverManager.getConnection(url,options);
                 Statement command = connection.createStatement()) {
                for (String sql : script.split(";\\s*(?:\\r?\\n|$)")) {
                    if (!sql.isBlank()) command.execute(sql);
                }
            }
        }
    }

    private Connection borrow() throws SQLException {
        Connection fromPool = idle.pollFirst();
        if (fromPool != null && !fromPool.isClosed()) return fromPool;
        var opening = DriverManager.getConnection(url,options);
        opening.setAutoCommit(false);
        opening.setTransactionIsolation(Connection.TRANSACTION_READ_COMMITTED);
        return opening;
    }

    public <T> T work(Operation<T> operation) throws SQLException {
        slots.acquireUninterruptibly();
        try {
            Connection connection = borrow();
            try {
                T result = operation.run(new Ledger(connection));
                connection.commit();
                return result;
            } catch (SQLException | RuntimeException exception) {
                connection.rollback();
                throw exception;
            } finally {
                idle.offerFirst(connection);
            }
        } finally {
            slots.release();
        }
    }

    @Override public void close() throws SQLException {
        Connection active;
        while ((active=idle.pollFirst()) != null) active.close();
    }
}
