package cn.chengyu.commerce.microfilm;


import cn.chengyu.commerce.BusinessFault;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.charset.StandardCharsets;
import java.time.LocalDate;
import java.time.LocalTime;
import java.util.ArrayList;
import java.util.Base64;
import java.util.List;
import java.util.Map;

/** 阅卷中心只收目录和页码。副本正文由原门店保存。 */
final class Jacket {
    static final int SIZE=128;
    static final int VOID=32;
    static final Map<Character,String> SERIES=Map.of(
        'S',"sale",'R',"refund",'I',"invoice",'W',"movement",'J',"voucher",'C',"shift"
    );

    final int edition;
    final String kind;
    final int marks;
    final LocalTime time;
    final LocalDate day,actual;
    final int serial;
    final long start;
    final int bytes;
    final int rows;
    final int leaf;
    final int span;
    final long amount;
    final long tax;
    final long quantity;
    final int places;
    final String currency, home, reference, parent;

    private static int pair(ByteBuffer data) {
        int n=Byte.toUnsignedInt(data.get());
        return (n>>4)*10+(n&15);
    }

    private static LocalDate date(ByteBuffer data) {
        int year=pair(data)*100+pair(data);
        int month=pair(data), number=pair(data);
        return LocalDate.of(year,month,number);
    }

    private static LocalTime unpack(int n) {
        int hour=n>>11;
        int minute=(n>>5)&63;
        int second=(n&31)*2;
        return LocalTime.of(hour,minute,second);
    }

    private static String text(ByteBuffer data,int width) {
        byte[] field=new byte[width];
        data.get(field);
        return new String(field,StandardCharsets.US_ASCII).stripTrailing();
    }

    private static long packed(ByteBuffer data,int width) {
        long sum=0;
        for (int n=1;n<width;n++)
            sum=sum*100+pair(data);
        int last=Byte.toUnsignedInt(data.get());
        sum=10*sum+(last>>4);
        // 总机说明书说 F 与 C 同义，任何负数都在最后一格盖 D 章。
        return (last&15)==13 ? -sum : sum;
    }

    private Jacket(ByteBuffer data) {
        if (!"JB".equals(text(data,2))) throw new BusinessFault("目录卡缺少装订代码");
        edition=Byte.toUnsignedInt(data.get());
        char type=(char)data.get();
        kind=SERIES.get(type);
        if (kind==null) throw new BusinessFault("没有登记这种凭单的索引");
        marks=Short.toUnsignedInt(data.getShort());
        time=unpack(Short.toUnsignedInt(data.getShort()));
        day=date(data);
        actual=date(data);
        serial=data.getInt();
        start=Integer.toUnsignedLong(data.getInt());
        bytes=data.getInt();
        rows=data.getInt();
        leaf=data.getInt();
        span=data.getInt();
        amount=packed(data,8);
        tax=packed(data,6);
        quantity=packed(data,7);
        places=Byte.toUnsignedInt(data.get());
        currency=text(data,3);
        home=text(data,7);
        reference=text(data,28);
        parent=text(data,28);
    }

    static List<Jacket> unpackDirectory(String directory) {
        ByteBuffer buffer=ByteBuffer.wrap(Base64.getDecoder().decode(directory)).order(ByteOrder.LITTLE_ENDIAN);
        if (buffer.remaining()%SIZE!=0)
            throw new BusinessFault("本卷末张目录卡没有传完");
        List<Jacket> result=new ArrayList<>(buffer.remaining()/SIZE);
        while (buffer.hasRemaining())
            result.add(new Jacket(buffer));
        return result;
    }

    Object[] fields(String name) {
        return new Object[]{name,serial,reference,parent.isEmpty()?null:parent,kind,day.toString(),
            actual.toString(),time.toString(),marks,amount,tax,quantity,start,bytes,rows,leaf,span};
    }

    boolean inTurnover() {
        if ((marks&VOID)!=0) return false;
        return "sale".equals(kind)||"refund".equals(kind);
    }
}
