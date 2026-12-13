package cn.chengyu.commerce;

import java.util.EnumSet;
import java.util.Locale;

public enum OrderState {
    CREATED("已下单"), PAID("已收款"), PICKING("拣货中"),
    SHIPPED("已出库"), COMPLETED("已交付"), CANCELLED("已取消");

    public final String label;
    OrderState(String label) { this.label=label; }
    public String key() { return name().toLowerCase(Locale.ROOT); }

    public static OrderState of(String code) {
        return valueOf(code.toUpperCase(Locale.ROOT));
    }

    public boolean isOpen() {
        return this!=COMPLETED && this!=CANCELLED;
    }

    public boolean paid() {
        return switch (this) {
            case PAID,PICKING,SHIPPED,COMPLETED -> true;
            case CREATED,CANCELLED -> false;
        };
    }

    public OrderState transition(String action) {
        if ("cancel".equals(action) && EnumSet.of(CREATED,PAID,PICKING).contains(this)) {
            return CANCELLED;
        }
        return switch (action) {
            case "pay" -> advance(CREATED,PAID,"待付款");
            case "pick" -> advance(PAID,PICKING,"已付款");
            case "ship" -> advance(PICKING,SHIPPED,"拣货中");
            case "complete" -> advance(SHIPPED,COMPLETED,"待交付");
            case "cancel" -> throw new BusinessFault("已出库的订单请转售后退货");
            default -> throw new BusinessFault(400,"没有此操作");
        };
    }

    private OrderState advance(OrderState expected, OrderState next, String description) {
        if (this != expected) throw new BusinessFault("请选中"+description+"的订单，当前"+label);
        return next;
    }
}
