using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Text;

namespace Chengyu.Forms.Matching
{
    public sealed class KeyPart
    {
        public string key { get; set; }
        public string label { get; set; }
        public string format { get; set; }
        public string branch { get; set; }
        public string region { get; set; }
        public Dictionary<string,string> aliases { get; set; }

        public string Read(Record row, bool center)
        {
            string column = (center ? region : branch) ?? key;
            string raw = row.Text(column).Normalize(NormalizationForm.FormKC).Trim();
            string mapped;
            if (aliases != null && aliases.TryGetValue(raw,out mapped)) raw = mapped;
            switch (format)
            {
                case "text": return raw;
                case "business": return raw.Split('T',' ')[0].Replace("/","-");
                case "month": return raw.Replace("/","-").Substring(0,7);
                case "number": return Wire.AsNumber(raw).ToString("0.####",Wire.Culture);
                case "phone":
                    return raw.Replace(" ","").Replace("-","").Replace("(","").Replace(")","");
                case "terminal":
                    return raw.PadLeft(4,'0');
                case "payment":
                    if (raw == "bank") return "card";
                    if (raw == "wechat" || raw == "alipay") return "wallet";
                    return raw.ToLowerInvariant();
                default: return raw.ToUpperInvariant();
            }
        }
    }

    public sealed class TestColumn
    {
        public string key { get; set; }
        public string label { get; set; }
        public string format { get; set; }
        public string reduce { get; set; }
        public string branch { get; set; }
        public string region { get; set; }
        public decimal tolerance { get; set; }
        public decimal rate_bp { get; set; }
        public decimal multiplier { get; set; }
        public int? digits { get; set; }
        public bool optional { get; set; }
        public bool ignore_case { get; set; }

        public bool Amount
        {
            get
            {
                return format=="money" || format=="quantity" || format=="integer" ||
                       format=="decimal" || format=="ratio";
            }
        }

        public TestColumn()
        {
            multiplier = 1;
            format = "money";
        }

        public object Pick(Record data, bool center)
        {
            string column = (center ? region : branch) ?? key;
            object value = data.Field(column);
            if (value == null && optional) return null;
            if (Amount)
            {
                if (value == null) return 0m;
                decimal n = Wire.AsNumber(value);
                if (center) n *= multiplier;
                if (digits.HasValue) n = Math.Round(n,digits.Value,MidpointRounding.AwayFromZero);
                return n;
            }
            string text = Wire.Literal(value).Trim();
            if (format=="business") return text.Split('T',' ')[0];
            if (format=="time" && text.Length>=16) return text.Substring(0,16).Replace('T',' ');
            if (format=="boolean") return Wire.AsFlag(value);
            return ignore_case ? text.ToUpperInvariant() : text;
        }

        public decimal Allowance(decimal baseline)
        {
            decimal byAmount = Math.Abs(baseline)*rate_bp/10000m;
            return Math.Max(tolerance,byAmount);
        }
    }

    public sealed class Side
    {
        public string source { get; set; }
        public string identifier { get; set; }
        public string when { get; set; }
        public List<Dictionary<string,object>> rows { get; set; }

        public Side()
        {
            rows = new List<Dictionary<string,object>>();
        }
    }

    public sealed class Comparison
    {
        public string name { get; set; }
        public string basis { get; set; }
        public string currency { get; set; }
        public string paired { get; set; }
        public string reference { get; set; }
        public bool retain { get; set; }
        public bool references { get; set; }
        public List<KeyPart> keys { get; set; }
        public List<TestColumn> columns { get; set; }
        public Side left { get; set; }
        public Side right { get; set; }

        public Comparison()
        {
            keys = new List<KeyPart>();
            columns = new List<TestColumn>();
            references = true;
        }

        public Record Key(Record data, bool center)
        {
            Record current = new Record();
            foreach (var part in keys) current[part.key] = part.Read(data,center);
            return current;
        }

        public string Index(Record keysRead)
        {
            StringBuilder text = new StringBuilder();
            foreach (var key in keys)
            {
                string token = keysRead.Text(key.key);
                text.Append(token.Length);
                text.Append('/');
                text.Append(token);
            }
            return text.ToString();
        }
    }

    public sealed class Trace
    {
        public int line { get; set; }
        public string reference { get; set; }
        public string stamp { get; set; }
    }

    public sealed class Variance
    {
        public string key { get; set; }
        public object branch { get; set; }
        public object region { get; set; }
        public decimal? gap { get; set; }
        public decimal? allowance { get; set; }
        public bool accepted { get; set; }
    }

    public sealed class Pair
    {
        public Record keys { get; set; }
        public Record left { get; set; }
        public Record right { get; set; }
        public int left_count { get; set; }
        public int right_count { get; set; }
        public string result { get; set; }
        public List<Trace> branch { get; set; }
        public List<Trace> region { get; set; }
        public List<Variance> variances { get; set; }

        public Pair()
        {
            variances = new List<Variance>();
        }
    }

    public sealed class ColumnTotals
    {
        public string key { get; set; }
        public decimal? branch { get; set; }
        public decimal? region { get; set; }
        public decimal? gap { get; set; }
        public decimal exposure { get; set; }
        public decimal highest { get; set; }
        public int changed { get; set; }
        public int accepted { get; set; }

        public ColumnTotals(TestColumn field)
        {
            key = field.key;
            if (field.Amount) branch = region = gap = 0m;
        }

        public void Add(Pair row)
        {
            if (branch.HasValue)
            {
                branch += row.left.Number(key);
                region += row.right.Number(key);
                gap = region - branch;
            }
            var difference = row.variances.Find(item => item.key==key);
            if (difference==null) return;
            changed++;
            if (difference.accepted) accepted++;
            decimal amount = Math.Abs(difference.gap ?? 0m);
            exposure += amount;
            highest = Math.Max(highest,amount);
        }
    }

    public sealed class Finding
    {
        public string reference { get; set; }
        public string basis { get; set; }
        public int left { get; set; }
        public int right { get; set; }
        public int compared { get; set; }
        public int agreed { get; set; }
        public int allowed { get; set; }
        public int unpaired_left { get; set; }
        public int unpaired_right { get; set; }
        public int differences { get; set; }
        public int repeated { get; set; }
        public List<Pair> items { get; set; }
        public List<ColumnTotals> totals { get; set; }

        public Finding(Comparison plan)
        {
            reference = plan.reference;
            basis = plan.basis;
            left = plan.left.rows.Count;
            right = plan.right.rows.Count;
            items = new List<Pair>();
            totals = plan.columns.Select(f => new ColumnTotals(f)).ToList();
        }

        public void Register(Pair row,bool keep)
        {
            compared++;
            switch (row.result)
            {
                case "left": unpaired_left++; break;
                case "right": unpaired_right++; break;
                case "accepted": allowed++; break;
                case "different": differences++; break;
                case "repeated": repeated++; break;
                default: agreed++; break;
            }
            foreach (var column in totals) column.Add(row);
            if (keep || row.result!="match") items.Add(row);
        }
    }
}
