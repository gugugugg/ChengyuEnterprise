package cn.chengyu.commerce;

public final class BusinessFault extends RuntimeException {
    private final int code;

    public BusinessFault(String message) {
        this(409,message);
    }

    public BusinessFault(int status, String message) {
        super(message);
        this.code = status;
    }

    public int status() {
        return code;
    }

    public static BusinessFault missing(String name) {
        return new BusinessFault(404, name + "未登记");
    }
}
