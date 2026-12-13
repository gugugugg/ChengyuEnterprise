package cn.chengyu.link;

import java.io.Serializable;
import java.math.BigDecimal;
import java.math.RoundingMode;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

/** Rate card shared with the ageing telephone order terminal. Money is already in till units. */
public final class DeliveryRate implements Serializable {
    private static final long serialVersionUID = 4L;
    private final long base;
    private final long included;
    private final int scale;
    private final long step;
    private final long cold;
    private final long freeAt;
    private final int remoteBp;
    private final boolean chilledFree;

    public DeliveryRate(long base, long included, int scale, long step, long cold,
                        long freeAt, int remoteBp, boolean chilledFree) {
        this.base = base;
        this.included = included;
        this.scale = scale;
        this.step = step;
        this.cold = cold;
        this.freeAt = freeAt;
        this.remoteBp = remoteBp;
        this.chilledFree = chilledFree;
    }

    public static final class Charge implements Serializable {
        private static final long serialVersionUID = 1L;
        public final String title;
        public final int units;
        public final long amount;

        Charge(String title, int units, long amount) {
            this.title = title;
            this.units = units;
            this.amount = amount;
        }
    }

    public List<Charge> explain(long gross, long grams, boolean frozen, boolean remote) {
        List<Charge> result = new ArrayList<>();
        if (grams == 0) return result;
        long addition = Math.max(0, grams - included);
        int steps = (int) (addition / scale);
        if (freeAt <= 0 || gross < freeAt) {
            result.add(new Charge("基础配送", 1, base));
            if (steps != 0) result.add(new Charge("续重", steps, steps * step));
        } else {
            result.add(new Charge("达额免首重", 1, 0));
        }
        if (frozen && !(chilledFree && gross >= freeAt)) {
            result.add(new Charge("温控箱", 1, cold));
        }
        if (remote) {
            long subtotal = sum(result);
            long surcharge = BigDecimal.valueOf(subtotal).multiply(BigDecimal.valueOf(remoteBp))
                .divide(BigDecimal.valueOf(10000), 0, RoundingMode.HALF_UP).longValue();
            result.add(new Charge("延伸段", 1, surcharge));
        }
        return Collections.unmodifiableList(result);
    }

    public static long sum(List<Charge> rows) {
        long due = 0;
        for (Charge row : rows) due += row.amount;
        return due;
    }
}
