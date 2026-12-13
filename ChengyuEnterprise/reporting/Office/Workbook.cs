using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Text;
using System.Xml;
using System.Xml.Linq;

using Chengyu.Forms;

namespace Chengyu.Publisher
{
    internal sealed class Workbook
    {
        internal static readonly XNamespace Main = "http://schemas.openxmlformats.org/spreadsheetml/2006/main";
        private static readonly XNamespace Package = "http://schemas.openxmlformats.org/package/2006/relationships";
        private static readonly XNamespace Relations = "http://schemas.openxmlformats.org/officeDocument/2006/relationships";
        private static readonly XNamespace Types = "http://schemas.openxmlformats.org/package/2006/content-types";
        private const string Media = "application/vnd.openxmlformats-officedocument.spreadsheetml.";

        private readonly ZipArchive file;
        private readonly Publication publication;
        private readonly List<Printed> tables;
        private readonly Palette palette;
        private readonly List<string> names;

        private Workbook(ZipArchive zip, Publication issue, List<Printed> data)
        {
            file = zip;
            publication = issue;
            tables = data;
            palette = new Palette();
            names = new List<string>();
            foreach (var page in data) names.Add(Tab(page.name));
        }

        private string Tab(string title)
        {
            string value = String.IsNullOrWhiteSpace(title) ? "业务表" : title.Trim();
            foreach (char bad in @"[]:/\?*") value = value.Replace(bad,'-');
            value = value.Trim('\'');
            string label = value.Length<=31 ? value : value.Substring(0,31);
            int n = 2;
            while (names.Any(x => String.Equals(x,label,StringComparison.OrdinalIgnoreCase)))
            {
                string suffix = " ("+(n++)+")";
                label = value.Substring(0,Math.Min(value.Length,31-suffix.Length))+suffix;
            }
            return label;
        }

        private static XElement Relation(int id, string type, string target)
        {
            return new XElement(Package+"Relationship",new XAttribute("Id","rId"+id),
                new XAttribute("Type",Relations.NamespaceName+"/"+type),new XAttribute("Target",target));
        }

        private static XElement Part(string name, string type)
        {
            return new XElement(Types+"Override",new XAttribute("PartName","/"+name),
                new XAttribute("ContentType",Media+type+"+xml"));
        }

        private void Content()
        {
            var parts = new XElement(Types+"Types",
                new XElement(Types+"Default",new XAttribute("Extension","rels"),
                    new XAttribute("ContentType","application/vnd.openxmlformats-package.relationships+xml")),
                new XElement(Types+"Default",new XAttribute("Extension","xml"),
                    new XAttribute("ContentType","application/xml")),
                Part("xl/workbook.xml","sheet.main"),Part("xl/styles.xml","styles"));
            for (int j=1; j<=tables.Count; ++j) parts.Add(Part("xl/worksheets/sheet"+j+".xml","worksheet"));
            Store("[Content_Types].xml",parts);
            var rels = new XElement(Package+"Relationships",Relation(1,"officeDocument","xl/workbook.xml"));
            Store("_rels/.rels",rels);
        }

        private void Index()
        {
            var tabs = new XElement(Main+"sheets");
            var links = new XElement(Package+"Relationships");
            var regions = new XElement(Main+"definedNames");
            for (int j=0; j<tables.Count; ++j)
            {
                string code = "rId"+(j+1);
                tabs.Add(new XElement(Main+"sheet",new XAttribute("name",names[j]),
                    new XAttribute("sheetId",j+1),new XAttribute(Relations+"id",code)));
                links.Add(Relation(j+1,"worksheet","worksheets/sheet"+(j+1)+".xml"));
                var name = "'"+names[j].Replace("'","''")+"'";
                regions.Add(new XElement(Main+"definedName",new XAttribute("name","_xlnm.Print_Titles"),
                    new XAttribute("localSheetId",j),name+"!$1:$4"));
            }
            links.Add(Relation(tables.Count+1,"styles","styles.xml"));
            var book = new XElement(Main+"workbook",new XAttribute(XNamespace.Xmlns+"r",Relations),
                new XElement(Main+"bookViews",new XElement(Main+"workbookView",new XAttribute("activeTab",0))),
                tabs,regions);
            Store("xl/workbook.xml",book);
            Store("xl/_rels/workbook.xml.rels",links);
        }

        private void Write(string path, Action<XmlWriter> action)
        {
            var item = file.CreateEntry(path,CompressionLevel.Optimal);
            var options = new XmlWriterSettings { Encoding = new UTF8Encoding(false), Indent = false };
            using (var stream = item.Open())
            using (var output = XmlWriter.Create(stream,options))
            {
                output.WriteStartDocument(true);
                action(output);
                output.WriteEndDocument();
            }
        }

        private void Store(string path, XElement data)
        {
            Write(path, w => data.WriteTo(w));
        }

        private void Pages()
        {
            for (int i=0; i<tables.Count; ++i)
            {
                var sheet = new Worksheet(publication,tables[i],palette,i);
                Write("xl/worksheets/sheet"+(i+1)+".xml",sheet.Render);
            }
            Store("xl/styles.xml",palette.Describe());
        }

        public static void Publish(Stream destination, Publication issue, List<Printed> data)
        {
            using (var archive = new ZipArchive(destination,ZipArchiveMode.Create,true))
            {
                var book = new Workbook(archive,issue,data);
                book.Content();
                book.Index();
                book.Pages();
            }
        }
    }
}
