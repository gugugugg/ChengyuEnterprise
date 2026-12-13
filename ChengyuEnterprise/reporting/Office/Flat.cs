using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text;
using Chengyu.Forms;

namespace Chengyu.Publisher
{
    internal static class Flat
    {
        private static string Escape(string value)
        {
            if (value.IndexOfAny(new[] {',','\r','\n','"'})<0) return value;
            return "\"" + value.Replace("\"","\"\"") + "\"";
        }

        private static void Row(TextWriter writer, IEnumerable<string> values)
        {
            writer.WriteLine(String.Join(",",values.Select(Escape)));
        }

        private static IEnumerable<string> Fields(Printed page, Line row)
        {
            bool first = true;
            foreach (var column in page.columns)
            {
                var value = row.data.Field(column.key);
                if (first && !column.IsMetric && row.kind!="detail")
                    yield return row.title;
                else if (value == null)
                    yield return "";
                else if (column.IsMetric)
                    yield return column.DisplayNumber(value,page.currency).ToString(Wire.Culture);
                else
                    yield return Wire.Literal(value);
                first = false;
            }
        }

        public static void Export(TextWriter writer, Publication book, IList<Printed> pages)
        {
            writer.Write('\ufeff');
            writer.NewLine = "\r\n";
            foreach (var sheet in pages)
            {
                if (pages.Count>1) Row(writer,new[] {sheet.name,book.period,sheet.currency});
                Row(writer,sheet.columns.Select(c => c.Title));
                foreach (var line in sheet.lines) Row(writer,Fields(sheet,line));
                if (pages.Count>1) writer.WriteLine();
            }
        }
    }
}
