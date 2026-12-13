using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;

namespace Chengyu.Forms
{
    internal sealed class Function : Expression
    {
        private readonly string name;
        private readonly List<Expression> args;

        public Function(string title, List<Expression> parameters)
        {
            args = parameters;
            name = title.ToUpperInvariant();
            Validate();
        }

        private void Size(int least, int most)
        {
            if (args.Count<least || args.Count>most)
                throw new FormException(name + " 的参数数量不符，已收到 " + args.Count + " 个");
        }

        private void Validate()
        {
            switch (name)
            {
                case "ROW":
                case "ROWS":
                    Size(0,0);
                    break;
                case "IF":
                    Size(3,3);
                    break;
                case "ROUND":
                case "RANK":
                case "LAG":
                case "TOTAL":
                case "LEAD":
                    Size(1,2);
                    break;
                case "ABS":
                case "SIGN":
                case "FLOOR":
                case "CEILING":
                case "EMPTY":
                case "LEN":
                case "UPPER":
                case "LOWER":
                case "MONTH":
                case "YEAR":
                case "WEEKDAY":
                case "RUNNING":
                case "SHARE":
                    Size(1,1);
                    break;
                case "RATE":
                case "GROWTH":
                case "RATIO":
                case "PERCENTILE":
                case "WEIGHTED":
                case "MOVING":
                case "LEFT":
                case "RIGHT":
                case "CONTAINS":
                case "DAYS":
                case "DATEADD":
                    Size(2,2);
                    break;
                case "COALESCE":
                case "SUM":
                case "MIN":
                case "MAX":
                case "AVERAGE":
                    Size(1,Int32.MaxValue);
                    break;
                default: throw new FormException("未登记的栏目函数 " + name);
            }
        }

        private object Value(Frame frame, int index)
        {
            return args[index].Evaluate(frame);
        }

        private decimal Number(Frame frame, int index)
        {
            return Wire.AsNumber(Value(frame,index));
        }

        private int Count(Frame frame, int index, int fallback)
        {
            return index<args.Count ? (int)Number(frame,index) : fallback;
        }

        private string StringValue(Frame frame, int index)
        {
            return Wire.Literal(Value(frame,index));
        }

        private DateTime Day(Frame frame, int index)
        {
            var text = StringValue(frame,index);
            DateTime value;
            if (DateTime.TryParse(text,Wire.Culture,DateTimeStyles.AllowWhiteSpaces,out value))
                return value.Date;
            throw new FormException("无法读取营业日 " + text);
        }

        private object Offset(Frame frame, int step)
        {
            var selected = frame.Index + step;
            if (selected<0 || selected>=frame.Population.Count) return null;
            return frame.Population[selected].Field(args[0].Alias);
        }

        private object Summary(Frame frame)
        {
            string key = args[0].Alias;
            var values = frame.Population;
            switch (name)
            {
                case "TOTAL":
                    string method = args.Count==2 ? StringValue(frame,1) : "sum";
                    return Statistics.Compute(method,values,key);
                case "RUNNING":
                    return Statistics.Compute("sum",values.Take(frame.Index+1),key);
                case "MOVING":
                    int length = Count(frame,1,1);
                    int start = Math.Max(0,frame.Index-length+1);
                    return Statistics.Compute("avg",values.Skip(start).Take(length),key);
                case "WEIGHTED":
                    return Statistics.Weighted(values,key,args[1].Alias);
                case "RANK":
                    bool ascending = args.Count>1 && Wire.AsFlag(Value(frame,1));
                    return Statistics.Rank(values,key,Value(frame,0),ascending);
                case "PERCENTILE":
                    return Statistics.Percentile(values.Where(row => row.Field(key)!=null)
                        .Select(row => row.Number(key)), Number(frame,1));
                case "SHARE":
                    var baseAmount = Wire.AsNumber(Statistics.Compute("sum",values,key));
                    return baseAmount == 0 ? null : (object)(Number(frame,0)/baseAmount);
                default:
                    throw new FormException("没有该汇总方式 " + name);
            }
        }

        private object Scalar(Frame frame)
        {
            var numbers = args.Select(arg => arg.Evaluate(frame)).Where(r => r!=null)
                .Select(value => Wire.AsNumber(value)).ToList();
            if (name == "SUM") return numbers.Sum();
            if (!numbers.Any()) return null;
            if (name == "MIN") return numbers.Min();
            if (name == "MAX") return numbers.Max();
            return Statistics.Average(numbers);
        }

        public override object Evaluate(Frame frame)
        {
            switch (name)
            {
                case "IF":
                    return Wire.AsFlag(Value(frame,0)) ? Value(frame,1) : Value(frame,2);
                case "COALESCE":
                    foreach (var term in args)
                    {
                        var candidate = term.Evaluate(frame);
                        if (candidate!=null && !String.IsNullOrEmpty(Wire.Literal(candidate))) return candidate;
                    }
                    return null;
                case "EMPTY": return String.IsNullOrEmpty(StringValue(frame,0));
                case "ROW": return frame.Index+1;
                case "ROWS": return frame.Population.Count;
                case "LEN": return StringValue(frame,0).Length;
                case "UPPER": return StringValue(frame,0).ToUpperInvariant();
                case "LOWER": return StringValue(frame,0).ToLowerInvariant();
                case "CONTAINS": return StringValue(frame,0).Contains(StringValue(frame,1));
                case "LEFT":
                case "RIGHT":
                    string text = StringValue(frame,0);
                    int n = Math.Min(text.Length,Math.Max(0,Count(frame,1,0)));
                    return text.Substring(name == "LEFT" ? 0 : text.Length-n,n);
                case "YEAR": return Day(frame,0).Year;
                case "MONTH": return Day(frame,0).Month;
                case "WEEKDAY": return ((int)Day(frame,0).DayOfWeek+6)%7+1;
                case "DAYS": return (Day(frame,0)-Day(frame,1)).Days;
                case "DATEADD": return Day(frame,0).AddDays(Count(frame,1,0)).ToString("yyyy-MM-dd");
                case "LAG": return Offset(frame,-Count(frame,1,1));
                case "LEAD": return Offset(frame,Count(frame,1,1));
                case "TOTAL":
                case "MOVING":
                case "RANK":
                case "RUNNING":
                case "WEIGHTED":
                case "PERCENTILE":
                case "SHARE":
                    return Summary(frame);
                case "SUM":
                case "AVERAGE":
                case "MIN":
                case "MAX":
                    return Scalar(frame);
            }
            var raw = Value(frame,0);
            if (raw == null) return null;
            decimal first = Wire.AsNumber(raw);
            switch (name)
            {
                case "ROUND": return Math.Round(first,Count(frame,1,0));
                case "SIGN": return Math.Sign(first);
                case "ABS": return Math.Abs(first);
                case "CEILING": return Math.Ceiling(first);
                case "FLOOR": return Math.Floor(first);
                case "RATE":
                case "RATIO":
                case "GROWTH":
                    decimal reference = Number(frame,1);
                    if (reference == 0) return null;
                    if (name == "GROWTH") return (first-reference)/reference;
                    return (name == "RATE" ? 10000 : 1)*first/reference;
                default: throw new FormException("没有该函数 " + name);
            }
        }

        public override IEnumerable<string> Dependencies()
        {
            return args.SelectMany(input => input.Dependencies());
        }
    }
}
