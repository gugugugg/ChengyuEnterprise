using System;
using System.Collections.Generic;
using System.Linq;

namespace Chengyu.Forms
{
    public class Line
    {
        public int sequence { get; set; }
        public string kind { get; set; }
        public string title { get; set; }
        public int level { get; set; }
        public Record data { get; set; }
        public HashSet<string> flags { get; private set; }
        public bool marked { get; set; }

        public Line()
        {
            flags = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        }
    }

    public class Printed
    {
        public string code { get; set; }
        public string name { get; set; }
        public string caption { get; set; }
        public string subtitle { get; set; }
        public string currency { get; set; }
        public bool filtered { get; set; }
        public bool alternate { get; set; }
        public int source_rows { get; set; }
        public int visible_rows { get; set; }
        public int count { get; set; }
        public int marked { get; set; }
        public List<Column> columns { get; set; }
        public List<Line> lines { get; set; }
        public Record totals { get; set; }

        public Printed(Layout sheet, string unit)
        {
            code = sheet.code;
            name = sheet.name;
            currency = sheet.currency ?? unit;
            caption = sheet.caption;
            subtitle = sheet.subtitle;
            filtered = sheet.filter_buttons && !sheet.groups.Any();
            source_rows = sheet.rows.Count;
            alternate = sheet.alternate;
            columns = sheet.columns.Where(c => !c.hidden).ToList();
            lines = new List<Line>();
        }

        public void Write(Record row, string kind, string title, int level, Frame frame,
                          IDictionary<string,Expression> alerts, Expression highlight)
        {
            var line = new Line {
                sequence = lines.Count+1, kind = kind, title = title, level = level, data = row
            };
            if (kind == "detail")
            {
                ++count;
                if (highlight != null && Wire.AsFlag(highlight.Evaluate(frame)))
                {
                    line.marked = true;
                    ++marked;
                }
                foreach (var entry in alerts)
                {
                    if (Wire.AsFlag(entry.Value.Evaluate(frame))) line.flags.Add(entry.Key);
                }
            }
            lines.Add(line);
        }
    }

    internal sealed class FieldOrder : IComparer<Record>
    {
        private readonly string attribute;
        private readonly int sign;

        internal FieldOrder(string key, string direction)
        {
            attribute = key;
            sign = String.Equals(direction,"desc",StringComparison.OrdinalIgnoreCase) ? -1 : 1;
        }

        public int Compare(Record a, Record b)
        {
            var one = a.Field(attribute);
            var two = b.Field(attribute);
            if (one == null && two == null) return 0;
            if (one == null) return 1;
            if (two == null) return -1;
            return sign*Wire.Compare(one,two);
        }
    }
}
