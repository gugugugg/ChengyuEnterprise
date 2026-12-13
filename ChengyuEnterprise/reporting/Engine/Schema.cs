using System;
using System.Collections;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Web.Script.Serialization;

namespace Chengyu.Forms
{
    public class FormException : Exception
    {
        public FormException(string message) : base(message) { }
    }

    public static class Wire
    {
        public static readonly CultureInfo Culture = CultureInfo.InvariantCulture;

        public static JavaScriptSerializer Codec()
        {
            return new JavaScriptSerializer { MaxJsonLength = Int32.MaxValue };
        }

        public static string Literal(object value)
        {
            return value == null ? "" : Convert.ToString(value, Culture);
        }

        public static bool Numeric(object value)
        {
            return value is int || value is long || value is decimal || value is float || value is double;
        }

        public static decimal AsNumber(object value)
        {
            if (value == null || value is DBNull) return 0;
            if (value is bool) return (bool)value ? 1 : 0;
            decimal result;
            if (Decimal.TryParse(Literal(value), NumberStyles.Number, Culture, out result))
                return result;
            throw new FormException("数值列混有文本 " + Literal(value));
        }

        public static bool AsFlag(object value)
        {
            if (value == null) return false;
            if (value is bool) return (bool)value;
            if (value is string)
            {
                string raw = (string)value;
                return raw != "" && raw != "0" && !raw.Equals("false", StringComparison.OrdinalIgnoreCase);
            }
            return AsNumber(value) != 0;
        }

        public static int Compare(object left, object right)
        {
            if (left == null && right == null) return 0;
            if (left == null || right == null) return left == null ? -1 : 1;
            if (Numeric(left) || Numeric(right)) return AsNumber(left).CompareTo(AsNumber(right));
            return String.Compare(Literal(left), Literal(right), StringComparison.OrdinalIgnoreCase);
        }
    }

    public class Record : Dictionary<string, object>
    {
        public Record() : base(StringComparer.OrdinalIgnoreCase) { }

        public Record(IDictionary<string, object> raw) : this()
        {
            foreach (var pair in raw) this[pair.Key] = pair.Value;
        }

        public object Field(string name)
        {
            object found;
            return TryGetValue(name, out found) ? found : null;
        }

        public string Text(string name, string fallback = "")
        {
            var value = Field(name);
            return value == null ? fallback : Wire.Literal(value);
        }

        public decimal Number(string name)
        {
            return Wire.AsNumber(Field(name));
        }
    }

    public class Publication
    {
        public string title { get; set; }
        public string publisher { get; set; }
        public string period { get; set; }
        public string company { get; set; }
        public string at { get; set; }
        public string currency { get; set; }
        public string footnote { get; set; }
        public List<Layout> sheets { get; set; }
    }

    public class Layout
    {
        public string code { get; set; }
        public string name { get; set; }
        public string subtitle { get; set; }
        public string caption { get; set; }
        public string currency { get; set; }
        public string order { get; set; }
        public string order_by { get; set; }
        public string filter { get; set; }
        public string condition { get; set; }
        public int top { get; set; }
        public bool ties { get; set; }
        public bool totals { get; set; }
        public bool show_detail { get; set; }
        public bool alternate { get; set; }
        public bool filter_buttons { get; set; }
        public string[] groups { get; set; }
        public List<Column> columns { get; set; }
        public List<Dictionary<string,object>> rows { get; set; }
        public Dictionary<string,object> overall { get; set; }
        public Dictionary<string,object> params_used { get; set; }

        public Layout()
        {
            columns = new List<Column>();
            rows = new List<Dictionary<string,object>>();
            groups = new string[0];
            overall = new Dictionary<string,object>();
            params_used = new Dictionary<string,object>();
            show_detail = true;
            filter_buttons = true;
            alternate = true;
            totals = true;
        }
    }

    public class Column
    {
        public string key { get; set; }
        public string label { get; set; }
        public string format { get; set; }
        public string expression { get; set; }
        public string summary { get; set; }
        public string alert { get; set; }
        public string note { get; set; }
        public int decimals { get; set; }
        public int width { get; set; }
        public bool hidden { get; set; }
        public bool bar { get; set; }

        public Column()
        {
            format = "text";
            width = 0;
            decimals = -1;
            summary = "";
        }

        public string Title
        {
            get { return String.IsNullOrEmpty(label) ? key : label; }
        }

        public bool IsMetric
        {
            get { return format != "text" && format != "date" && format != "time"; }
        }

        public int Places(string unit)
        {
            if (decimals >= 0) return decimals;
            if (format == "money") return unit == "JPY" ? 0 : 2;
            if (format == "ratio" || format == "percent" || format == "decimal") return 2;
            if (format == "quantity") return 3;
            return 0;
        }

        public decimal DisplayNumber(object value, string unit)
        {
            decimal number = Wire.AsNumber(value);
            switch (format)
            {
                case "money": return unit == "JPY" ? number : number/100;
                case "quantity": return number/1000;
                case "ratio": return number/10000;
                default: return number;
            }
        }

        public string Formatted(object value, string unit)
        {
            if (value == null) return "";
            if (!IsMetric) return Wire.Literal(value);
            var number = DisplayNumber(value, unit);
            var percent = format == "ratio" || format == "percent";
            if (percent) number *= 100;
            return number.ToString("N"+Places(unit),Wire.Culture)+(percent ? "%" : "");
        }

        public int PreferredWidth()
        {
            int characters = Title.Sum(c => c > 255 ? 2 : 1);
            int preferred = format == "text" ? 20 : (format == "time" ? 23 : 15);
            return width > 0 ? width : Math.Max(preferred, characters+5);
        }
    }
}
