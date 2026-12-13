using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;

namespace Chengyu.Forms
{
    internal static class Statistics
    {
        public static decimal? Median(IEnumerable<decimal> observations)
        {
            var values = observations.OrderBy(x => x).ToArray();
            if (values.Length == 0) return null;
            int center = values.Length/2;
            if (values.Length%2 == 1) return values[center];
            return (values[center-1]+values[center])/2;
        }

        public static decimal? Percentile(IEnumerable<decimal> samples, decimal point)
        {
            var rows = samples.OrderBy(x => x).ToArray();
            if (rows.Length == 0) return null;
            decimal fraction = (rows.Length-1)*Math.Max(0,Math.Min(1,point));
            int lower = (int)Math.Floor(fraction);
            int upper = (int)Math.Ceiling(fraction);
            decimal rest = fraction-lower;
            return rows[lower]*(1-rest)+rows[upper]*rest;
        }

        public static decimal? Average(IEnumerable<decimal> samples)
        {
            decimal total = 0;
            int count = 0;
            foreach (var next in samples)
            {
                total += next;
                count++;
            }
            if (count == 0) return null;
            return total/count;
        }

        public static decimal? Weighted(IEnumerable<Record> values, string measure, string weight)
        {
            decimal amount = 0;
            decimal denominator = 0;
            foreach (var record in values)
            {
                var quantity = record.Number(weight);
                amount += record.Number(measure)*quantity;
                denominator += quantity;
            }
            return denominator==0 ? (decimal?)null : amount/denominator;
        }

        public static object Compute(string method, IEnumerable<Record> rows, string field)
        {
            var data = rows.Select(row => row.Field(field)).Where(value => value!=null);
            var amounts = data.Select(value => Wire.AsNumber(value));
            switch (method.ToLowerInvariant())
            {
                case "sum": return amounts.Sum();
                case "count": return data.Count();
                case "distinct": return data.Distinct().Count();
                case "mean":
                case "avg": return Average(amounts);
                case "median": return Median(amounts);
                case "min": return data.Any() ? (object)amounts.Min() : null;
                case "max": return data.Any() ? (object)amounts.Max() : null;
                case "first": return data.FirstOrDefault();
                case "last": return data.LastOrDefault();
                case "none":
                case "": return null;
            }
            throw new FormException("未登记的汇总方法 " + method);
        }

        public static int Rank(List<Record> rows, string item, object value, bool ascending)
        {
            int preceding = rows.Count(r => r.Field(item) != null &&
                (ascending ? Wire.Compare(r.Field(item),value)<0 : Wire.Compare(r.Field(item),value)>0));
            return preceding+1;
        }
    }
}
