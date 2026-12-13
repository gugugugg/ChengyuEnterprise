using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Text;

namespace Chengyu.Forms.Matching
{
    internal sealed class Tally
    {
        private readonly TestColumn field;
        private readonly string reducer;
        private int counted;
        private decimal sum;
        private object sample;
        private SortedSet<string> list;
        private string time;

        public Tally(TestColumn field)
        {
            this.field = field;
            reducer = field.reduce ?? (field.Amount ? "sum" : "first");
            if (reducer=="values" || reducer=="distinct")
                list = new SortedSet<string>(StringComparer.OrdinalIgnoreCase);
        }

        public void Take(object value,string stamp)
        {
            if (value==null && field.optional) return;
            ++counted;
            switch (reducer)
            {
                case "rows":
                    break;
                case "sum":
                case "mean":
                    sum += Wire.AsNumber(value);
                    break;
                case "min":
                    if (sample==null || Wire.Compare(sample,value)>0) sample = value;
                    break;
                case "max":
                    if (sample==null || Wire.Compare(sample,value)<0) sample = value;
                    break;
                case "last":
                    sample = value;
                    break;
                case "earliest":
                    if (time==null || String.CompareOrdinal(stamp,time)<0)
                    {
                        time = stamp;
                        sample = value;
                    }
                    break;
                case "latest":
                    if (time==null || String.CompareOrdinal(stamp,time)>0)
                    {
                        time = stamp;
                        sample = value;
                    }
                    break;
                case "first":
                    if (counted==1) sample = value;
                    break;
                case "distinct":
                case "values":
                    list.Add(Wire.Literal(value));
                    break;
                default:
                    throw new FormException("未找到栏目合计方法 " + reducer);
            }
        }

        public object Result()
        {
            if (counted==0 && field.optional) return null;
            switch (reducer)
            {
                case "rows": return counted;
                case "distinct": return list.Count;
                case "values": return String.Join(" / ",list);
                case "mean": return counted==0 ? 0m : Math.Round(sum/counted,field.digits ?? 2);
                case "sum": return sum;
                default: return sample;
            }
        }
    }

    internal sealed class Account
    {
        private readonly Comparison plan;
        private readonly bool center;
        private readonly Side source;
        private readonly Tally[] fields;
        internal int Count;
        internal readonly List<Trace> Members;

        internal Account(Comparison plan,bool center)
        {
            this.plan = plan;
            this.center = center;
            source = center ? plan.right : plan.left;
            fields = plan.columns.Select(field => new Tally(field)).ToArray();
            if (plan.references) Members = new List<Trace>();
        }

        internal void Take(Record row,int line)
        {
            Count++;
            string date = source.when==null ? "" : row.Text(source.when);
            for (int i=0; i<fields.Length; ++i)
                fields[i].Take(plan.columns[i].Pick(row,center),date);
            if (Members!=null)
            {
                Members.Add(new Trace {
                    reference = source.identifier==null ? "" : row.Text(source.identifier),
                    line = line, stamp = date
                });
            }
        }

        internal Record Value()
        {
            var output = new Record();
            if (Count==0) return output;
            for (int i=0; i<fields.Length; ++i)
                output[plan.columns[i].key] = fields[i].Result();
            return output;
        }
    }

    internal sealed class Page
    {
        private readonly Comparison plan;
        private readonly Record keys;
        private readonly Account branch;
        private readonly Account region;

        public Page(Comparison plan,Record key)
        {
            this.plan = plan;
            keys = key;
            branch = new Account(plan,false);
            region = new Account(plan,true);
        }

        public void Take(Record row,int line,bool center)
        {
            Account side = center ? region : branch;
            side.Take(row,line);
        }

        private Variance Compare(TestColumn field,Pair pair)
        {
            var first = pair.left.Field(field.key);
            var second = pair.right.Field(field.key);
            if (field.optional && (first==null || second==null)) return null;
            var difference = new Variance { key=field.key, branch=first, region=second };
            if (field.Amount)
            {
                decimal left = Wire.AsNumber(first);
                decimal right = Wire.AsNumber(second);
                decimal gap = right - left;
                if (gap==0) return null;
                difference.gap = gap;
                difference.allowance = field.Allowance(left);
                difference.accepted = Math.Abs(gap) <= difference.allowance;
            }
            else
            {
                if (Object.Equals(first,second)) return null;
            }
            return difference;
        }

        internal Pair Match()
        {
            Pair pair = new Pair {
                keys=keys, left=branch.Value(), right=region.Value(),
                left_count=branch.Count, right_count=region.Count,
                branch=branch.Members, region=region.Members
            };
            foreach (var field in plan.columns)
            {
                Variance delta = Compare(field,pair);
                if (delta!=null) pair.variances.Add(delta);
            }
            if (pair.left_count==0) pair.result = "right";
            else if (pair.right_count==0) pair.result = "left";
            else if (plan.paired=="one" && (pair.left_count>1 || pair.right_count>1))
                pair.result = "repeated";
            else if (pair.variances.Count==0) pair.result = "match";
            else if (pair.variances.All(change => change.accepted)) pair.result = "accepted";
            else pair.result = "different";
            return pair;
        }
    }

    public sealed class MatchingBook
    {
        private readonly Comparison specification;
        private readonly Dictionary<string,Page> accounts;
        private readonly List<Page> order;

        public MatchingBook(Comparison plan)
        {
            specification = plan;
            accounts = new Dictionary<string,Page>(StringComparer.Ordinal);
            order = new List<Page>();
        }

        private void Group(Side source,bool center)
        {
            int line = 0;
            foreach (var raw in source.rows)
            {
                ++line;
                var row = new Record(raw);
                var keys = specification.Key(row,center);
                string number = specification.Index(keys);
                Page leaf;
                if (!accounts.TryGetValue(number,out leaf))
                {
                    leaf = new Page(specification,keys);
                    accounts.Add(number,leaf);
                    order.Add(leaf);
                }
                leaf.Take(row,line,center);
            }
        }

        public Finding Close()
        {
            var output = new Finding(specification);
            Group(specification.left,false);
            Group(specification.right,true);
            foreach (var page in order)
                output.Register(page.Match(),specification.retain);
            return output;
        }
    }
}
