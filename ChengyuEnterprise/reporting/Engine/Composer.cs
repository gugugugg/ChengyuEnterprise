using System;
using System.Collections.Generic;
using System.Linq;

namespace Chengyu.Forms
{
    public sealed class Composer
    {
        private readonly Layout sheet;
        private readonly Printed output;
        private readonly Record options;
        private readonly Record totals;
        private readonly Dictionary<string,Expression> formulas;
        private readonly Dictionary<string,Expression> endOfPage;
        private readonly Dictionary<string,Expression> alerts;
        private readonly List<string> sequence;
        private readonly Expression condition;
        private readonly Expression filter;

        public Composer(Layout definition, string unit)
        {
            sheet = definition;
            output = new Printed(sheet,unit);
            options = new Record(sheet.params_used);
            totals = new Record(sheet.overall);
            var comparer = StringComparer.OrdinalIgnoreCase;
            formulas = new Dictionary<string,Expression>(comparer);
            endOfPage = new Dictionary<string,Expression>(comparer);
            alerts = new Dictionary<string,Expression>(comparer);
            sequence = new List<string>();
            condition = Expression.Parse(sheet.condition);
            filter = Expression.Parse(sheet.filter);
            if (output.columns.Count==0)
                throw new FormException(sheet.name + " 尚未配置输出列");
            foreach (var c in sheet.columns)
            {
                Register(formulas,c.key,c.expression);
                if (!String.IsNullOrEmpty(c.summary) && c.summary.StartsWith("="))
                    Register(endOfPage,c.key,c.summary);
                Register(alerts,c.key,c.alert);
            }
            var path = new HashSet<string>(comparer);
            foreach (var c in sheet.columns) Order(c.key,path);
        }

        private static void Register(Dictionary<string,Expression> table, string key, string formula)
        {
            if (String.IsNullOrWhiteSpace(formula)) return;
            try
            {
                table[key] = Expression.Parse(formula);
            }
            catch (FormException error)
            {
                throw new FormException(key + " 列 " + error.Message);
            }
        }

        private void Order(string name, HashSet<string> stack)
        {
            if (sequence.Contains(name,StringComparer.OrdinalIgnoreCase)) return;
            if (!stack.Add(name)) throw new FormException("相互引用的计算项包含 " + name);
            if (formulas.ContainsKey(name))
                foreach (var dependency in formulas[name].Dependencies())
                    if (formulas.ContainsKey(dependency)) Order(dependency,stack);
            if (endOfPage.ContainsKey(name))
                foreach (var dependency in endOfPage[name].Dependencies())
                    if (endOfPage.ContainsKey(dependency)) Order(dependency,stack);
            stack.Remove(name);
            sequence.Add(name);
        }

        private object Compute(string column, Expression expression, Frame context)
        {
            try
            {
                return expression.Evaluate(context);
            }
            catch (FormException error)
            {
                throw new FormException(String.Format("{0} 第 {1} 行的 {2} 列，{3}",
                    sheet.name,context.Index+1,column,error.Message));
            }
        }

        private Record Summary(List<Record> items, bool grand)
        {
            var record = new Record();
            var frame = new Frame(items,totals,options).Select(record,items.Count);
            foreach (var c in sheet.columns)
            {
                if (endOfPage.ContainsKey(c.key)) continue;
                if (c.summary == "overall" && grand)
                    record[c.key] = totals.Field(c.key);
                else if (c.summary == "overall")
                    record[c.key] = Statistics.Compute("sum",items,c.key);
                else if (!String.IsNullOrEmpty(c.summary))
                    record[c.key] = Statistics.Compute(c.summary,items,c.key);
            }
            foreach (var column in sequence)
            {
                if (endOfPage.ContainsKey(column))
                    record[column] = Compute(column,endOfPage[column],frame);
            }
            return record;
        }

        private void Print(List<Record> data, int depth)
        {
            if (depth<sheet.groups.Length)
            {
                string key = sheet.groups[depth];
                foreach (var part in data.GroupBy(row => row.Text(key)))
                {
                    var rows = part.ToList();
                    string name = String.IsNullOrWhiteSpace(part.Key) ? "未分类" : part.Key;
                    Print(rows,depth+1);
                    var current = Summary(rows,false);
                    current[key] = name;
                    output.Write(current,"group",name + " 小计",depth,null,alerts,null);
                }
                return;
            }
            if (!sheet.show_detail) return;
            var frame = new Frame(data,totals,options);
            for (int i=0; i<data.Count; ++i)
            {
                output.Write(data[i],"detail",null,depth,frame.Select(data[i],i),alerts,condition);
            }
        }

        private void Calculate(List<Record> rows)
        {
            var frame = new Frame(rows,totals,options);
            foreach (var key in sequence)
            {
                if (!formulas.ContainsKey(key)) continue;
                for (int i=0; i<rows.Count; ++i)
                    rows[i][key] = Compute(key,formulas[key],frame.Select(rows[i],i));
            }
        }

        private List<Record> Select(List<Record> rows)
        {
            if (filter == null) return rows;
            var frame = new Frame(rows,totals,options);
            var visible = new List<Record>();
            for (int i=0; i<rows.Count; ++i)
            {
                if (Wire.AsFlag(filter.Evaluate(frame.Select(rows[i],i)))) visible.Add(rows[i]);
            }
            return visible;
        }

        private List<Record> Sort(List<Record> rows)
        {
            if (!String.IsNullOrEmpty(sheet.order_by))
            {
                var comparer = new FieldOrder(sheet.order_by,sheet.order);
                rows = rows.OrderBy(row => row,comparer).ToList();
            }
            if (sheet.top<=0 || sheet.top>=rows.Count) return rows;
            int count = sheet.top;
            if (sheet.ties && !String.IsNullOrEmpty(sheet.order_by))
            {
                var value = rows[count-1].Field(sheet.order_by);
                while (count<rows.Count && Wire.Compare(rows[count].Field(sheet.order_by),value)==0)
                    count++;
            }
            return rows.Take(count).ToList();
        }

        public Printed Publish()
        {
            var rows = sheet.rows.Select(row => new Record(row)).ToList();
            Calculate(rows);
            var visible = Sort(Select(rows));
            output.visible_rows = visible.Count;
            Print(visible,0);
            output.totals = Summary(visible,true);
            if (sheet.totals)
                output.Write(output.totals,"grand","合计",0,null,alerts,null);
            return output;
        }

        public static List<Printed> Produce(Publication issue)
        {
            if (issue.sheets == null || issue.sheets.Count == 0)
                throw new FormException("请指定需要刊发的报表");
            var output = new List<Printed>();
            foreach (var sheet in issue.sheets)
                output.Add(new Composer(sheet,issue.currency ?? "CNY").Publish());
            return output;
        }
    }
}
