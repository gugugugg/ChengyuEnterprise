package cn.chengyu.commerce.district;


import cn.chengyu.commerce.*;
import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;

import java.sql.SQLException;

import static cn.chengyu.commerce.Fields.obj;

final class ClubView {
    static void configure(Directory routes) {
        routes.on("district/members",ClubView::members);
        routes.on("district/member",ClubView::member);
        routes.on("district/changes",ClubView::history);
        routes.on("district/rights",ClubView::rights);
        routes.on("district/external",ClubView::external);
        routes.on("district/benefits",ClubView::profile);
        routes.on("district/rewards",ClubView::earnings);
    }

    static JsonObject members(Ledger db,Fields args) throws SQLException {
        var run=District.get(db,args,false);
        var q=new Period.Query(args,"""
            SELECT *,points-opening_points AS points_delta,funds-opening_funds AS funds_delta
            FROM hc_member WHERE run_id=?
            """,run.text("id"));
        q.match("home","tier","state","member_id").search("member_id","name");
        if (args.flag("changed",false)) q.when("points<>opening_points OR funds<>opening_funds");
        if (args.flag("external",false)) q.when("home<>?",args.store());
        String order=switch(args.text("order","id")) {
            case "funds" -> "funds DESC,member_id";
            case "points" -> "points DESC,member_id";
            case "touched" -> "last_number DESC,member_id";
            default -> "member_id";
        };
        JsonObject page=q.page(db,order);
        page.add("totals",q.totals(db,"""
            count(*) AS members,coalesce(sum(funds),0) AS funds,coalesce(sum(points),0) AS points,
            coalesce(sum(opening_funds),0) AS initial_funds,coalesce(sum(opening_points),0) AS initial_points,
            coalesce(sum(lifetime_visits),0) AS visits,coalesce(sum(lifetime_spend),0) AS spent
            """));
        return page;
    }

    static JsonObject member(Ledger db,Fields args) throws SQLException {
        var run=District.get(db,args,false);
        String key=run.text("id"),number=args.required("member_id");
        var row=db.need("区域会员档","SELECT * FROM hc_member WHERE run_id=? AND member_id=?",key,number);
        var movements=db.rows("""
            SELECT operation,kind,count(*) AS documents,sum(amount) AS total,
                   sum(if(store_id<>?,amount,0)) AS external
            FROM hc_club_entry WHERE run_id=? AND member_id=?
            GROUP BY operation,kind ORDER BY operation,kind
            """,args.store(),key,number);
        long points=row.amount("opening_points"),funds=row.amount("opening_funds");
        for (JsonElement element:movements) {
            Fields entry=new Fields(element.getAsJsonObject());
            if ("points".equals(entry.text("operation"))) points+=entry.amount("total");
            else funds+=entry.amount("total");
        }
        row.put("movements",movements);
        row.put("expected_points",points);
        row.put("expected_funds",funds);
        row.put("points_gap",row.amount("points")-points);
        row.put("funds_gap",row.amount("funds")-funds);
        row.put("visits",db.rows("""
            SELECT ticket,business_day,source,net,refunded,points,paid_at
            FROM hc_sale WHERE run_id=? AND member_id=? ORDER BY paid_at DESC,ticket DESC
            """,key,number));
        row.put("revisions",db.rows("""
            SELECT sequence_no,origin,occurred,payload->>'$.tier' AS tier,
                   payload->>'$.points' AS points,payload->>'$.balance' AS balance
            FROM hc_event WHERE run_id=? AND kind='client' AND ref_no=? ORDER BY sequence_no
            """,key,number));
        return row.all();
    }

    static JsonObject history(Ledger db,Fields args) throws SQLException {
        Period span=Period.read(db,args);
        var q=span.within(args,"""
            SELECT e.*,m.home,m.name,m.tier,m.currency AS card_currency
            FROM hc_club_entry e LEFT JOIN hc_member m ON m.run_id=e.run_id AND m.member_id=e.member_id
            ""","e");
        q.match("e.member_id","e.operation","e.kind","e.method","e.reference","e.operator","m.home");
        if (args.has("branch")) q.when("e.store_id=?",args.text("branch"));
        if (args.flag("external",false)) q.when("e.store_id<>m.home");
        q.search("e.slip","e.reference","e.member_id","m.name","e.memo");
        var page=q.page(db,"e.occurred DESC,e.slip DESC");
        page.add("totals",q.totals(db,"""
            coalesce(sum(if(operation='purse',amount,0)),0) AS funds,
            coalesce(sum(if(operation='points',amount,0)),0) AS points,
            count(distinct member_id) AS members
            """));
        return page;
    }

    static JsonObject rights(Ledger db,Fields args) throws SQLException {
        var run=District.get(db,args,false);
        String key=run.text("id");
        var q=new Period.Query(args,"""
            SELECT c.member_id,c.name,c.home,c.tier,c.points,c.funds,c.opening_points,c.opening_funds,
                   coalesce(m.p,0) AS points_delta,coalesce(m.f,0) AS funds_delta,
                   c.points-c.opening_points-coalesce(m.p,0) AS points_gap,
                   c.funds-c.opening_funds-coalesce(m.f,0) AS funds_gap
            FROM hc_member c LEFT JOIN (
                SELECT member_id,sum(if(operation='points',amount,0)) AS p,
                       sum(if(operation='purse',amount,0)) AS f
                FROM hc_club_entry WHERE run_id=? GROUP BY member_id
            ) m ON m.member_id=c.member_id WHERE c.run_id=?
            """,key,key);
        q.match("c.home","c.tier","c.member_id");
        if (args.flag("differences",true))
            q.when("c.points<>c.opening_points+coalesce(m.p,0) OR c.funds<>c.opening_funds+coalesce(m.f,0)");
        return q.page(db,"abs(funds_gap) DESC,abs(points_gap) DESC,c.member_id");
    }

    static JsonObject external(Ledger db,Fields args) throws SQLException {
        Period p=Period.read(db,args);
        var rows=db.rows("""
            SELECT m.home,e.store_id,e.operation,e.kind,count(*) AS documents,
                   count(distinct m.member_id) AS members,sum(e.amount) AS amount
            FROM hc_club_entry e JOIN hc_member m ON m.run_id=e.run_id AND m.member_id=e.member_id
            WHERE e.run_id=? AND e.business_day BETWEEN ? AND ? AND m.home<>e.store_id
            GROUP BY m.home,e.store_id,e.operation,e.kind ORDER BY m.home,e.store_id,e.operation,e.kind
            """,p.values());
        JsonObject page=p.head();
        page.add("items",rows);
        return page;
    }

    static JsonObject profile(Ledger db,Fields args) throws SQLException {
        Fields run=District.get(db,args,false);
        var rows=db.rows("""
            SELECT home,tier,state,count(*) AS members,sum(points) AS points,sum(funds) AS funds,
                   sum(opening_points) AS initial_points,sum(opening_funds) AS initial_funds,
                   sum(lifetime_spend) AS spend,sum(lifetime_visits) AS visits
            FROM hc_member WHERE run_id=? GROUP BY home,tier,state ORDER BY home,tier,state
            """,run.text("id"));
        return obj("currency",run.currency(),"items",rows);
    }

    static JsonObject earnings(Ledger db,Fields args) throws SQLException {
        Period p=Period.read(db,args);
        var q=p.within(args,"""
            SELECT member_id,sum(if(amount>0,amount,0)) AS earned,
                   -sum(if(amount<0,amount,0)) AS redeemed,sum(amount) AS net,
                   min(expiry) AS first_expiry,max(expiry) AS last_expiry,
                   count(distinct store_id) AS shops,max(occurred) AS recent
            FROM hc_club_entry
            """);
        q.match("member_id","kind").when("operation='points'").append("GROUP BY member_id");
        return q.page(db,"earned DESC,member_id");
    }
}
