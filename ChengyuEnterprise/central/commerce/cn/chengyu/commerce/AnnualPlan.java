package cn.chengyu.commerce;

import com.google.gson.*;
import java.math.BigDecimal;
import java.math.RoundingMode;
import java.sql.SQLException;
import java.time.YearMonth;
import java.util.ArrayList;
import java.util.List;
import java.util.Set;
import static cn.chengyu.commerce.Fields.*;

/** Annual store plan, rolling forecast and the approved local budget. */
public final class AnnualPlan {
    static final List<String> AMOUNTS=List.of("net","margin","overhead");
    static final List<String> ACTIVITY=List.of("transactions","visitors","minutes");
    final Ledger db;
    final Fields input;
    final String id;
    final Fields plan;

    private AnnualPlan(Ledger db,Fields input) throws SQLException {
        this.db=db;
        this.input=input;
        id=input.required("scheme");
        plan=db.need("年度预算","SELECT * FROM tr_year WHERE scheme=? FOR UPDATE",id);
    }

    public static void configure(Directory desk) {
        desk.on("plan/index",AnnualPlan::index);
        desk.on("plan/create",AnnualPlan::create);
        desk.on("plan/detail",(db,p)->new AnnualPlan(db,p).summary());
        desk.on("plan/submit",(db,p)->new AnnualPlan(db,p).enter());
        desk.on("plan/distribute",(db,p)->new AnnualPlan(db,p).allocate());
        desk.on("plan/rebase",(db,p)->new AnnualPlan(db,p).reprice());
        desk.on("plan/shift",(db,p)->new AnnualPlan(db,p).move());
        desk.on("plan/copy",(db,p)->new AnnualPlan(db,p).duplicate());
        desk.on("plan/review",(db,p)->new AnnualPlan(db,p).transition("review"));
        desk.on("plan/approve",(db,p)->new AnnualPlan(db,p).transition("approved"));
        desk.on("plan/reject",(db,p)->new AnnualPlan(db,p).transition("draft"));
        desk.on("plan/end",(db,p)->new AnnualPlan(db,p).transition("closed"));
        desk.on("plan/versus",(db,p)->new AnnualPlan(db,p).comparison());
        desk.on("plan/forecast",(db,p)->new AnnualPlan(db,p).forecast());
        desk.on("plan/list",(db,p)->new AnnualPlan(db,p).list());
        desk.on("plan/compare",(db,p)->new AnnualPlan(db,p).variance());
    }

    private static JsonObject index(Ledger db,Fields input) throws SQLException {
        return new Search(input,"""
            SELECT y.*,(SELECT COUNT(DISTINCT store_id) FROM tr_budget t WHERE t.scheme=y.scheme) shops,
              (SELECT SUM(cny_net) FROM tr_budget t WHERE t.scheme=y.scheme) amount
            FROM tr_year y
            """).equalsAll("region","state","fiscal_year").match("name","scheme","planner")
            .page(db,"fiscal_year DESC,created DESC,scheme DESC");
    }

    private static String open(Ledger db,Fields input) throws SQLException {
        String id=db.next("AP",input);
        int year=input.integer("fiscal_year",input.date().getYear());
        var first=YearMonth.of(year,input.integer("first_month",1));
        db.write("""
            INSERT INTO tr_year(scheme,name,fiscal_year,start_month,end_month,region,state,currency,
               created,planner,description,prior,revision) VALUES(?,?,?,?,?,?,'draft','CNY',?,?,?,?,?)
            """,id,input.required("name"),year,first.toString(),first.plusMonths(11).toString(),
            input.text("region","*"),input.now(),input.user(),input.text("description"),
            input.text("prior"),input.integer("revision",1));
        return id;
    }

    private static JsonObject create(Ledger db,Fields input) throws SQLException {
        input.put("scheme",open(db,input));
        return new AnnualPlan(db,input).summary();
    }

    private String first() {return plan.text("start_month");}
    private String last() {return plan.text("end_month");}

    private void editable() {
        if (!plan.text("state").equals("draft")) throw new BusinessFault("只有预算草稿可以调整");
    }

    private void check(String period) {
        if (period.compareTo(first())<0 || period.compareTo(last())>0) {
            throw new BusinessFault("月份不在本预算年度之内 "+period);
        }
    }

    private JsonObject summary() throws SQLException {
        Fields head=db.need("年度预算","SELECT * FROM tr_year WHERE scheme=?",id);
        head.put("departments",db.rows("""
            SELECT store_id,currency,COUNT(*) months,SUM(net) net,SUM(margin) margin,
                   SUM(overhead) overhead,SUM(cny_net) target,SUM(cny_margin-cny_overhead) result,
                   SUM(transactions) transactions,SUM(visitors) visitors,SUM(minutes) minutes
            FROM tr_budget WHERE scheme=? GROUP BY store_id,currency ORDER BY store_id
            """,id));
        head.put("schedule",db.rows("""
            SELECT period,COUNT(*) shops,SUM(transactions) transactions,SUM(cny_net) target,
                   SUM(cny_margin) margin,SUM(cny_overhead) costs,
                   SUM(cny_margin-cny_overhead) result,SUM(visitors) visitors,SUM(minutes) minutes
            FROM tr_budget WHERE scheme=? GROUP BY period ORDER BY period
            """,id));
        head.put("totals",db.find("""
            SELECT COUNT(DISTINCT store_id) shops,COUNT(*) periods,COALESCE(SUM(transactions),0) transactions,
              COALESCE(SUM(cny_net),0) net,COALESCE(SUM(cny_margin),0) margin,
              COALESCE(SUM(cny_overhead),0) overhead,COALESCE(SUM(cny_margin-cny_overhead),0) surplus
              FROM tr_budget WHERE scheme=?
            """,id));
        return head.all();
    }

    private JsonObject list() throws SQLException {
        return new Search(input,"SELECT * FROM tr_budget").where("scheme=?",id)
            .equalsIf("branch","store_id").equalsIf("denomination","currency").equalsAll("period","source")
            .period("period").page(db,"store_id,period");
    }

    private static long convert(long value,String code,BigDecimal rate) {
        BigDecimal translated=BigDecimal.valueOf(value).multiply(rate);
        if ("JPY".equals(code)) translated=translated.movePointRight(2);
        return translated.setScale(0,RoundingMode.HALF_UP).longValue();
    }

    private void save(Fields row,String origin) throws SQLException {
        String branch=row.required("branch");
        String month=row.required("period");
        check(month);
        Fields outlet=db.need("门店资料","SELECT * FROM branch WHERE id=?",branch);
        if (!plan.text("region").equals("*") && !plan.text("region").equals(outlet.text("region"))) {
            throw new BusinessFault("该店不属于本预算单位 "+branch);
        }
        String currency=outlet.currency();
        BigDecimal price=currency.equals("CNY")?BigDecimal.ONE:row.decimal("exchange_rate",null);
        if (price==null) throw new BusinessFault("请为海外门店确定预算汇率");
        db.write("""
            INSERT INTO tr_budget(scheme,period,store_id,currency,exchange_rate,transactions,net,
              margin,overhead,visitors,minutes,cny_net,cny_margin,cny_overhead,source,modified,editor)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?) AS added ON DUPLICATE KEY UPDATE
              exchange_rate=added.exchange_rate,transactions=added.transactions,net=added.net,
              margin=added.margin,overhead=added.overhead,visitors=added.visitors,minutes=added.minutes,
              cny_net=added.cny_net,cny_margin=added.cny_margin,cny_overhead=added.cny_overhead,
              source=added.source,modified=added.modified,editor=added.editor
            """,id,month,branch,currency,price,row.amount("transactions"),row.amount("net"),
            row.amount("margin"),row.amount("overhead"),row.amount("visitors"),row.amount("minutes"),
            convert(row.amount("net"),currency,price),convert(row.amount("margin"),currency,price),
            convert(row.amount("overhead"),currency,price),origin,input.now(),input.user());
    }

    private JsonObject enter() throws SQLException {
        editable();
        for (JsonElement row:input.items("rows")) save(new Fields(row.getAsJsonObject()),"manual");
        return summary();
    }

    private long share(long total,long numerator,long denominator) {
        if (denominator==0) return 0;
        return BigDecimal.valueOf(total).multiply(BigDecimal.valueOf(numerator))
                .divide(BigDecimal.valueOf(denominator),0,RoundingMode.HALF_UP).longValue();
    }

    private JsonObject allocate() throws SQLException {
        editable();
        var weights=input.items("weights");
        if (weights.size()!=12) throw new BusinessFault("请提供十二个自然月的分配权重");
        long sum=0;
        for (JsonElement n:weights) sum+=n.getAsLong();
        if (sum<=0) throw new BusinessFault("预算分配权重合计须大于零");
        YearMonth period=YearMonth.parse(first());
        for (int index=0;index<12;index++) {
            Fields row=new Fields(obj("branch",input.required("branch"),"period",period.toString()));
            row.put("exchange_rate",input.get("exchange_rate"));
            long weight=weights.get(index).getAsLong();
            for (String name:AMOUNTS) row.put(name,share(input.amount(name),weight,sum));
            for (String name:ACTIVITY) row.put(name,share(input.amount(name),weight,sum));
            save(row,"annual");
            period=period.plusMonths(1);
        }
        return summary();
    }

    private Fields row(String branch,String period) throws SQLException {
        var data=db.need("月度预算","SELECT * FROM tr_budget WHERE scheme=? AND period=? AND store_id=?",
            id,period,branch);
        data.put("branch",branch);
        return data;
    }

    private JsonObject reprice() throws SQLException {
        editable();
        String code=input.required("denomination");
        var start=input.text("start",first());
        var finish=input.text("end",last());
        var amounts=db.rows("""
            SELECT * FROM tr_budget WHERE scheme=? AND currency=? AND period BETWEEN ? AND ?
            """,id,code,start,finish);
        for (var body:amounts) {
            Fields current=new Fields(body.getAsJsonObject());
            current.put("branch",current.store());
            current.put("exchange_rate",input.required("exchange_rate"));
            save(current,"rate");
        }
        return summary();
    }

    private JsonObject move() throws SQLException {
        editable();
        String name=input.text("field","net");
        if (!AMOUNTS.contains(name) && !ACTIVITY.contains(name)) throw new BusinessFault("请选择调剂指标");
        String period=input.required("period");
        String branch=input.required("branch");
        Fields from=row(branch,period);
        Fields to=row(input.text("destination",branch),input.text("target_period",period));
        long n=input.amount("amount");
        if (from.amount(name)<n) throw new BusinessFault("调出数超过当月原指标");
        from.put(name,from.amount(name)-n);
        to.put(name,to.amount(name)+n);
        save(from,"shift-out");
        save(to,"shift-in");
        return summary();
    }
    private JsonObject duplicate() throws SQLException {
        var first=YearMonth.parse(first());
        input.put("fiscal_year",input.integer("fiscal_year",first.getYear()));
        input.put("first_month",first.getMonthValue());
        input.put("region",plan.text("region"));
        input.put("prior",id);
        input.put("revision",plan.integer("revision",0)+1);
        String key=open(db,input);
        input.put("scheme",key);
        AnnualPlan next=new AnnualPlan(db,input);
        int months=12*(input.integer("fiscal_year",0)-first.getYear());
        int adjustment=input.integer("growth_bp",0);
        var rows=db.rows("SELECT * FROM tr_budget WHERE scheme=? ORDER BY store_id,period",id);
        for (var row:rows) {
            Fields source=new Fields(row.getAsJsonObject());
            YearMonth period=YearMonth.parse(source.text("period"));
            source.put("period",period.plusMonths(months).toString());
            source.put("branch",source.store());
            for (String name:AMOUNTS) {
                long n=source.amount(name);
                source.put(name,n+share(n,adjustment,10000));
            }
            next.save(source,"carry");
        }
        return next.summary();
    }

    private JsonObject transition(String state) throws SQLException {
        var current=plan.text("state");
        boolean accepted=switch (state) {
            case "review" -> current.equals("draft");
            case "approved","draft" -> current.equals("review");
            case "closed" -> current.equals("approved");
            default -> false;
        };
        if (!accepted) throw new BusinessFault("请按预算办理顺序送审");
        if (state.equals("approved")) {
            db.write("""
                UPDATE tr_year SET state='closed' WHERE fiscal_year=? AND region=? AND state='approved'
                """,plan.integer("fiscal_year",0),plan.text("region"));
            db.write("UPDATE tr_year SET review_time=?,approved_by=? WHERE scheme=?",input.now(),input.user(),id);
        }
        db.write("UPDATE tr_year SET state=?,description=COALESCE(?,description) WHERE scheme=?",
            state,input.text("reason"),id);
        return summary();
    }

    private JsonObject comparison() throws SQLException {
        var rows=new Search(input,"""
            SELECT b.period,b.store_id,b.currency,b.exchange_rate,b.net target_local,b.cny_net target,
               b.cny_margin target_margin,b.cny_overhead costs,b.transactions,b.visitors,b.minutes,
               COALESCE(t.earned,0) turnover,COALESCE(t.local_sum,0) local_sum,
               COALESCE(t.margin,0) margin,COALESCE(t.sold,0) actual,
               COALESCE(t.reports,0) reports
            FROM tr_budget b LEFT JOIN (
               SELECT o.period,o.store_id,SUM(o.tickets) sold,SUM(o.net) local_sum,
                   SUM(o.cny_net) earned,SUM(o.cny_net-o.cny_tax-o.cny_cost) margin,COUNT(*) reports
               FROM tr_outlet o JOIN tr_return h ON h.id=o.filing WHERE h.state IN ('closed','accepted')
               GROUP BY o.period,o.store_id
            ) t ON b.store_id=t.store_id AND b.period=t.period
            """).where("b.scheme=?",id).equalsIf("branch","b.store_id")
            .equalsIf("period","b.period").period("b.period").list(db,"b.period,b.store_id");
        long target=0,actual=0,margin=0,constant=0;
        int closed=0;
        for (var source:rows) {
            Fields item=new Fields(source.getAsJsonObject());
            long turnover=item.amount("turnover");
            long proposal=item.amount("target");
            long n=convert(item.amount("local_sum"),item.currency(),item.decimal("exchange_rate",BigDecimal.ONE));
            item.put("constant",n);
            item.put("currency_effect",turnover-n);
            item.put("gap",turnover-proposal);
            item.put("achieved_bp",proposal>0?share(turnover,10000,proposal):null);
            item.put("margin_gap",item.amount("margin")-item.amount("target_margin"));
            item.put("basket",share(turnover,1,item.amount("actual")));
            item.put("expected_basket",share(proposal,1,item.amount("transactions")));
            if (item.amount("reports")>0) closed++;
            target+=proposal;
            actual+=turnover;
            margin+=item.amount("margin");
            constant+=n;
        }
        return obj("scheme",id,"lines",rows,"target",target,"actual",actual,"margin",margin,
            "constant",constant,"currency_effect",actual-constant,"gap",actual-target,
            "achievement_bp",share(actual,10000,target),"periods",rows.size(),"reported",closed);
    }

    private JsonObject forecast() throws SQLException {
        Fields performance=new Fields(comparison());
        String asOf=input.text("through",input.today().substring(0,7));
        long completed=0,remaining=0,expected=0;
        for (var row:performance.items("lines")) {
            Fields result=new Fields(row.getAsJsonObject());
            if (result.text("period").compareTo(asOf)<=0) {
                completed+=result.amount("turnover");
                expected+=result.amount("target");
            } else {
                remaining+=result.amount("target");
            }
        }
        long pace=expected==0?10000:share(completed,10000,expected);
        long optimism=input.amount("adjust_bp",0);
        long forward=share(remaining,pace+optimism,10000);
        return obj("scheme",id,"through",asOf,"target",performance.amount("target"),
            "closed",completed,"plan_to_date",expected,"remaining",remaining,
            "run_rate_bp",pace,"adjust_bp",optimism,"forecast",completed+forward,
            "gap",completed+forward-performance.amount("target"));
    }

    private JsonObject variance() throws SQLException {
        String other=input.required("other");
        var changes=db.rows("""
            SELECT a.store_id,a.period,a.currency,a.net original_amount,b.net proposed,
                   a.cny_net original_cny,b.cny_net proposed_cny,b.cny_net-a.cny_net variance,
                   b.cny_margin-a.cny_margin margin,b.cny_overhead-a.cny_overhead cost,
                   b.transactions-a.transactions transactions
              FROM tr_budget a LEFT JOIN tr_budget b
                ON a.period=b.period AND a.store_id=b.store_id AND b.scheme=?
             WHERE a.scheme=? AND (b.scheme IS NULL OR a.cny_net<>b.cny_net OR a.cny_margin<>b.cny_margin
               OR a.cny_overhead<>b.cny_overhead OR a.transactions<>b.transactions)
             ORDER BY a.period,a.store_id
            """,other,id);
        long before=db.number("SELECT SUM(cny_net) FROM tr_budget WHERE scheme=?",id);
        long after=db.number("SELECT SUM(cny_net) FROM tr_budget WHERE scheme=?",other);
        return obj("prior",id,"revision",other,"before",before,"after",after,
                   "variance",after-before,"count",changes.size(),"changes",changes);
    }
}
