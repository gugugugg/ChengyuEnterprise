package cn.chengyu.office;

import cn.chengyu.commerce.*;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import com.sun.net.httpserver.HttpExchange;
import com.sun.net.httpserver.HttpServer;

import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStreamReader;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.sql.SQLException;
import java.sql.SQLIntegrityConstraintViolationException;
import java.util.List;
import java.util.concurrent.Executors;
import java.util.concurrent.atomic.LongAdder;

import static cn.chengyu.commerce.Fields.*;

public final class HeadOffice {
    private final Directory operations;
    private final LongAdder total = new LongAdder();
    private final LongAdder errors = new LongAdder();

    private HeadOffice(Database db, Fields settings) throws SQLException, IOException {
        db.apply("commerce.sql");
        db.apply("storefront.sql");
        db.apply("treasury.sql");
        db.apply("intake.sql");
        db.apply("unification.sql");
        db.apply("circular.sql");
        db.apply("district.sql");
        db.apply("agency.sql");
        db.apply("microfilm.sql");
        operations = new Directory(db);
        Workplace.configure(operations);
        Fulfilment.configure(operations);
        BasketDesk.configure(operations);
        ContactBook.configure(operations);
        AftercareDesk.configure(operations);
        GroupLedger.configure(operations);
        AnnualPlan.configure(operations);
        ArchiveFeed.configure(operations);
        cn.chengyu.commerce.register.Register.configure(operations);
        cn.chengyu.commerce.circular.Circular.configure(operations);
        cn.chengyu.commerce.district.District.configure(operations);
        cn.chengyu.commerce.agency.Mandate.configure(operations);
        cn.chengyu.commerce.microfilm.ArchiveDesk.configure(operations);
        operations.on("office", (ledger, args) -> obj(
            "connection", "online",
            "engine", ledger.find("SELECT VERSION() AS version, DATABASE() AS catalogue"),
            "runtime", Runtime.version().feature(),
            "orders", ledger.number("SELECT count(*) FROM ec_order"),
            "calls", total.longValue(),
            "failures", errors.longValue()
        ));
        operations.send("branch/initialize",settings.selection("shops","today","clock").all());
    }

    private void write(HttpExchange exchange, int status, JsonObject result) throws IOException {
        byte[] body = JSON.toJson(result).getBytes(StandardCharsets.UTF_8);
        exchange.getResponseHeaders().set("Content-Type","application/json; charset=utf-8");
        exchange.sendResponseHeaders(status,body.length);
        try (var stream=exchange.getResponseBody()) {
            stream.write(body);
        }
    }

    private void call(HttpExchange exchange) throws IOException {
        String name = exchange.getRequestURI().getPath().substring(1);
        total.increment();
        try (exchange; var reader=new InputStreamReader(exchange.getRequestBody(),StandardCharsets.UTF_8)) {
            JsonObject body;
            int code;
            try {
                JsonObject params=JsonParser.parseReader(reader).getAsJsonObject();
                JsonElement reply=operations.send(name,params);
                body=obj("data",reply);
                code=200;
            } catch (BusinessFault fault) {
                code=fault.status();
                body=obj("error",fault.getMessage());
            } catch (SQLIntegrityConstraintViolationException duplicate) {
                System.err.println(name+" "+duplicate.getMessage());
                code=409;
                body=obj("error","该订单或行号已由其他网点提交");
            } catch (Exception err) {
                System.err.println("事务未完成 "+name);
                err.printStackTrace(System.err);
                code=500;
                body=obj("error","中心事务未完成，请查询区域服务器日志");
            }
            if (code>=400) errors.increment();
            write(exchange,code,body);
        }
    }

    void listen(BufferedReader manager) throws IOException {
        try (var requests=Executors.newVirtualThreadPerTaskExecutor()) {
            var http=HttpServer.create(new InetSocketAddress("127.0.0.1",0),0);
            http.createContext("/",this::call);
            http.setExecutor(requests);
            http.start();
            System.out.println("LISTEN "+http.getAddress().getPort());
            try {
                String message;
                while ((message=manager.readLine())!=null) {
                    if ("stop".equals(message)) break;
                    if ("report".equals(message)) {
                        System.out.printf("transactions=%d errors=%d%n",total.sum(),errors.sum());
                    }
                }
            } finally {
                http.stop(0);
            }
        }
    }

    public static void main(String[] args) throws Exception {
        try (var input = new BufferedReader(new InputStreamReader(System.in,StandardCharsets.UTF_8))) {
            String setup=input.readLine();
            if (setup==null) return;
            var settings=new Fields(JsonParser.parseString(setup).getAsJsonObject());
            try (Database store=new Database(settings)) {
                new HeadOffice(store,settings).listen(input);
            }
        }
    }
}
