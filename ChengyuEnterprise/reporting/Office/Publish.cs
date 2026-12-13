using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Text;

using Chengyu.Forms;
using Chengyu.Forms.Matching;

namespace Chengyu.Publisher
{
    internal sealed class Publish
    {
        private static readonly Encoding Utf8 = new UTF8Encoding(false);

        private static void Report(StreamWriter output, Publication issue, List<Printed> tables)
        {
            var codec = Wire.Codec();
            var report = new {
                title = issue.title,
                at = issue.at,
                publisher = issue.publisher,
                company = issue.company,
                period = issue.period,
                pages = tables.Count,
                count = tables.Sum(t => t.count),
                sheets = tables
            };
            output.Write(codec.Serialize(report));
        }

        private static int Run(string mode)
        {
            var input = new StreamReader(Console.OpenStandardInput(),Utf8);
            var codec = Wire.Codec();
            if (mode == "match")
            {
                var plan = codec.Deserialize<Comparison>(input.ReadToEnd());
                var ledger = new MatchingBook(plan);
                using (var streamOut = new StreamWriter(Console.OpenStandardOutput(),Utf8))
                    streamOut.Write(codec.Serialize(ledger.Close()));
                return 0;
            }
            var instruction = codec.Deserialize<Publication>(input.ReadToEnd());
            var tables = Composer.Produce(instruction);
            var stream = Console.OpenStandardOutput();
            if (mode == "xlsx")
            {
                using (var file = new MemoryStream())
                {
                    Workbook.Publish(file,instruction,tables);
                    file.WriteTo(stream);
                }
                return 0;
            }
            using (var output = new StreamWriter(stream,Utf8))
            {
                switch (mode)
                {
                    case "preview": Report(output,instruction,tables); break;
                    case "csv": Flat.Export(output,instruction,tables); break;
                    case "html": Markup.Export(output,instruction,tables); break;
                    default: throw new FormException("发布格式可用 preview / xlsx / csv / html");
                }
            }
            return 0;
        }

        public static int Main(string[] args)
        {
            try
            {
                return Run(args.Length>0 ? args[0] : "preview");
            }
            catch (Exception error)
            {
                using (var diagnostic = new StreamWriter(Console.OpenStandardError(),Utf8))
                    diagnostic.WriteLine(error.GetBaseException().Message);
                return 2;
            }
        }
    }
}
