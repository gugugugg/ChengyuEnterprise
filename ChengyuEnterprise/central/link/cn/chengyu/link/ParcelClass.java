package cn.chengyu.link;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/** Physical packing list exported to branch sorting stations. */
public final class ParcelClass {
    public enum Kind {
        AMBIENT("普通", "N"), CHILLED("冷藏", "C"), FROZEN("冷冻", "F"), GLASS("易碎", "G");
        public final String title;
        public final String stencil;
        Kind(String title, String stencil) {
            this.title = title;
            this.stencil = stencil;
        }
        public static Kind read(String value) {
            for (Kind kind : Kind.values()) {
                if (kind.name().equalsIgnoreCase(value) || kind.title.equals(value)
                        || kind.stencil.equals(value)) return kind;
            }
            return AMBIENT;
        }
    }

    public static final class Piece {
        public final int line;
        public final String sku;
        public final long qty;
        public final long weight;
        public final Kind kind;

        public Piece(int line, String sku, long qty, long weight, Kind kind) {
            this.line = line;
            this.sku = sku;
            this.qty = qty;
            this.weight = weight;
            this.kind = kind;
        }
    }

    public static final class Crate {
        public final Kind kind;
        public final int number;
        public long weight = 0;
        public long units = 0;
        public final List<Piece> contents = new ArrayList<>();

        public Crate(Kind kind, int number) {
            this.kind = kind;
            this.number = number;
        }
        void append(Piece item) {
            weight += item.weight;
            units += item.qty;
            contents.add(item);
        }
        public String stencil(String id) {
            return id + "-" + kind.stencil + String.format("%02d", number);
        }
    }

    private final long maximum;
    private final Map<Kind,Crate> loading = new LinkedHashMap<>();
    private final List<Crate> packed = new ArrayList<>();

    public ParcelClass(long maximum) {
        this.maximum = maximum;
    }

    private Crate create(Kind kind) {
        Crate crate = new Crate(kind, packed.size() + 1);
        loading.put(kind, crate);
        packed.add(crate);
        return crate;
    }

    public void include(Piece item) {
        Crate current = loading.get(item.kind);
        if (current == null || current.weight + item.weight > maximum) {
            current = create(item.kind);
        }
        current.append(item);
    }

    public List<Crate> ready() {
        return new ArrayList<>(packed);
    }

    public int size() { return packed.size(); }
    public int stickers() {
        int count = 0;
        for (Crate crate : packed) count += crate.contents.size();
        return count;
    }
    public long totalWeight() {
        long weight = 0;
        for (Crate crate : packed) weight += crate.weight;
        return weight;
    }
}
