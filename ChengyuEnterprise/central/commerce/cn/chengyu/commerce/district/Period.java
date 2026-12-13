package cn.chengyu.commerce.district;


import cn.chengyu.commerce.*;
import com.google.gson.JsonObject;

import java.sql.SQLException;
import java.time.LocalDate;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;

import static cn.chengyu.commerce.Fields.obj;

record Period(String run,String from,String to,String store,String currency,String depot) {
    static Period read(Ledger db,Fields args) throws SQLException {
        var record=District.get(db,args,false);
        String begin=args.text("from",record.required("first_day"));
        String end=args.text("to",args.today());
        if (args.has("date")) {
            begin=args.text("date");
            end=begin;
        }
        if (LocalDate.parse(end).isBefore(LocalDate.parse(begin)))
            throw new BusinessFault("截止日在起算日之前");
        return new Period(record.text("id"),begin,end,record.store(),record.currency(),record.text("warehouse"));
    }

    JsonObject head() {
        return obj("run",run,"from",from,"to",to,"store_id",store,"currency",currency,"warehouse",depot);
    }

    Object[] values() {
        return new Object[]{run,from,to};
    }

    Query within(Fields options,String sql) {
        return within(options,sql,"");
    }

    Query within(Fields options,String sql,String relation) {
        String prefix=relation.isEmpty()?"":relation+".";
        return new Query(options,sql+" WHERE "+prefix+"run_id=? AND "+prefix+"business_day BETWEEN ? AND ?",
                         run,from,to);
    }

    static final class Query {
        private final Fields request;
        private String statement;
        private final List<Object> parameters;

        Query(Fields request,String sql,Object... parameters) {
            this.request=request;
            this.statement=sql;
            this.parameters=new ArrayList<>(Arrays.asList(parameters));
        }

        Query when(String condition,Object... arguments) {
            statement+=" AND ("+condition+")";
            parameters.addAll(Arrays.asList(arguments));
            return this;
        }

        Query match(String... columns) {
            for (String col:columns) {
                String name=col.substring(col.lastIndexOf('.')+1);
                if (request.has(name)) when(col+"=?",request.text(name));
            }
            return this;
        }

        Query search(String... columns) {
            if (!request.has("q")) return this;
            String term="%"+request.text("q").strip()+"%";
            List<String> comparisons=new ArrayList<>();
            List<Object> terms=new ArrayList<>();
            for (String column:columns) {
                comparisons.add(column+" LIKE ?");
                terms.add(term);
            }
            return when(String.join(" OR ",comparisons),terms.toArray());
        }

        Query append(String sql) {
            statement+=" "+sql;
            return this;
        }

        String sql() { return statement; }
        Object[] args() { return parameters.toArray(); }

        JsonObject page(Ledger db,String order) throws SQLException {
            return db.page(request,statement,parameters,order);
        }

        JsonObject totals(Ledger db,String columns) throws SQLException {
            return db.find("SELECT "+columns+" FROM ("+statement+") totals",args());
        }
    }
}
