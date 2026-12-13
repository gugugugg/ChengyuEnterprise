package cn.chengyu.commerce;

import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import java.sql.SQLException;
import java.util.Set;
import java.util.LinkedHashMap;
import java.util.Map;

public final class Directory {
    @FunctionalInterface
    public interface Handler {
        JsonElement accept(Ledger db, Fields input) throws SQLException;
    }

    private final Map<String,Handler> methods = new LinkedHashMap<>();
    private final Database database;

    public Directory(Database store) {
        database=store;
    }

    public void on(String name, Handler function) {
        methods.put(name,function);
    }

    public Set<String> names() {
        return methods.keySet();
    }

    public JsonElement send(String name, JsonObject args) throws SQLException {
        Handler function=methods.get(name);
        if (function==null) throw new BusinessFault(404,"中心暂未上线此业务");
        return database.work(db -> function.accept(db,new Fields(args)));
    }
}
