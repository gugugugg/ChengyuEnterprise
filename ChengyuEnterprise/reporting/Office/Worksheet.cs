using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Text;
using System.Xml;
using System.Xml.Linq;

using Chengyu.Forms;

namespace Chengyu.Publisher
{
    internal sealed class Worksheet
    {
        private static readonly XNamespace Ns = Workbook.Main;
        private Publication issue;
        private Printed sheet;
        private Palette paint;
        private int index;
        private List<string> spans;
        private string end;
        private string[] letters;
        private XmlWriter output;

        public Worksheet(Publication publication, Printed table, Palette styles, int number)
        {
            issue = publication;
            sheet = table;
            paint = styles;
            index = number;
            spans = new List<string>();
            letters = Enumerable.Range(1,sheet.columns.Count).Select(Address).ToArray();
            end = letters.Last();
        }

        // 表头抄到 Z 的时候隔壁桌说可以下班了。明天从 AA 开始。
        // 隔壁桌的人姓安，有一回把第一个 A 擦了，以为那是给他的信。
        private static string Address(int position)
        {
            var result = "";
            while (position>0)
            {
                position -= 1;
                result = (char)('A'+position%26)+result;
                position /= 26;
            }
            return result;
        }

        private static XAttribute A(string name, object value)
        {
            return new XAttribute(name,value);
        }

        private XElement Cell(string address, int style)
        {
            return new XElement(Ns+"c",A("r",address),A("s",style));
        }

        private XElement Text(string location, int style, string text)
        {
            var cell = Cell(location,style);
            if (String.IsNullOrEmpty(text)) return cell;
            var raw = new XElement(Ns+"t",new XAttribute(XNamespace.Xml+"space","preserve"),text);
            cell.Add(A("t","inlineStr"),new XElement(Ns+"is",raw));
            return cell;
        }

        private XElement Numeric(string location, int style, object value)
        {
            var cell = Cell(location,style);
            cell.Add(A("t","n"),new XElement(Ns+"v",Wire.Literal(value)));
            return cell;
        }

        private XElement Value(string address, Column column, Line line, bool leading)
        {
            object data = line.data.Field(column.key);
            int style = paint.Cell(column,sheet,line);
            if (leading && line.kind!="detail" && !column.IsMetric)
                return Text(address,style,line.title);
            if (data==null) return Cell(address,style);
            if (column.IsMetric)
                return Numeric(address,style,column.DisplayNumber(data,sheet.currency));
            var label = Wire.Literal(data);
            if (column.format == "date" || column.format == "time")
            {
                DateTime date;
                if (DateTime.TryParse(label,Wire.Culture,DateTimeStyles.None,out date))
                    return Numeric(address,style,date.ToOADate());
            }
            return Text(address,style,label);
        }

        private void Begin(string name)
        {
            output.WriteStartElement(name,Ns.NamespaceName);
        }

        private void Write(XElement entry)
        {
            entry.WriteTo(output);
        }

        private XElement Row(int number, int height)
        {
            return new XElement(Ns+"row",A("r",number),A("ht",height),A("customHeight",1));
        }

        private void Banner(int number, string value, int style, int height)
        {
            var row = Row(number,height);
            row.Add(Text("A"+number,style,value));
            for (int i=1; i<letters.Length; ++i)
                row.Add(Cell(letters[i]+number,style));
            if (letters.Length>1) spans.Add("A"+number+":"+end+number);
            Write(row);
        }

        private void Decorations()
        {
            var head = new XElement(Ns+"sheetPr",new XElement(Ns+"tabColor",A("rgb","FF115765")),
                new XElement(Ns+"pageSetUpPr",A("fitToPage","1")));
            Write(head);
            int lastRow = 4+sheet.lines.Count+1;
            Write(new XElement(Ns+"dimension",A("ref","A1:"+end+lastRow)));
            Write(new XElement(Ns+"sheetViews",new XElement(Ns+"sheetView",A("showGridLines",0),
                A("workbookViewId",0),A("tabSelected",index==0 ? 1 : 0),
                new XElement(Ns+"pane",A("ySplit",4),A("topLeftCell","A5"),
                    A("activePane","bottomLeft"),A("state","frozen")),
                new XElement(Ns+"selection",A("pane","bottomLeft"),A("activeCell","A5"),A("sqref","A5")))));
            Write(new XElement(Ns+"sheetFormatPr",A("defaultRowHeight",20)));
            var columns = new XElement(Ns+"cols");
            for (int i=0; i<sheet.columns.Count; ++i)
                columns.Add(new XElement(Ns+"col",A("min",i+1),A("max",i+1),
                    A("width",sheet.columns[i].PreferredWidth()),A("customWidth",1)));
            Write(columns);
        }

        private void PrintRows()
        {
            Begin("sheetData");
            Banner(1,issue.title+"    /    "+sheet.name,paint.Title,35);
            string[] marks = {issue.company,issue.period,"币种 "+sheet.currency,
                              "制表人 "+issue.publisher,issue.at};
            Banner(2,String.Join("      ",marks),paint.Deck,24);
            Banner(3,sheet.subtitle ?? "",paint.Key,23);
            var columns = Row(4,28);
            for (int i=0; i<sheet.columns.Count; ++i)
                columns.Add(Text(letters[i]+"4",paint.Head,sheet.columns[i].Title));
            Write(columns);
            int number = 4;
            foreach (Line data in sheet.lines)
            {
                ++number;
                var line = Row(number,data.kind=="detail" ? 21 : 26);
                if (data.level>0) line.Add(A("outlineLevel",data.level));
                for (int j=0; j<sheet.columns.Count; ++j)
                    line.Add(Value(letters[j]+number,sheet.columns[j],data,j==0));
                Write(line);
            }
            string footer = (sheet.caption ?? "")+"    "+(issue.footnote ?? "");
            Banner(number+1,footer.Trim(),paint.Caption,30);
            output.WriteEndElement();
        }

        private void Groups()
        {
            if (sheet.filtered && sheet.count>0)
                Write(new XElement(Ns+"autoFilter",A("ref","A4:"+end+(sheet.count+4))));
            if (spans.Count>0)
                Write(new XElement(Ns+"mergeCells",A("count",spans.Count),
                    spans.Select(range => new XElement(Ns+"mergeCell",A("ref",range)))));
        }

        private void Bars()
        {
            if (!sheet.filtered || sheet.count==0) return;
            int priority = 0;
            for (int i=0; i<sheet.columns.Count; ++i)
            {
                var field = sheet.columns[i];
                if (!field.bar || !field.IsMetric) continue;
                string range = letters[i]+"5:"+letters[i]+(sheet.count+4);
                var style = new XElement(Ns+"dataBar",A("minLength",0),A("maxLength",95),
                    new XElement(Ns+"cfvo",A("type","min")),
                    new XElement(Ns+"cfvo",A("type","max")),
                    new XElement(Ns+"color",A("rgb","FF77C9BA")));
                var rule = new XElement(Ns+"cfRule",A("type","dataBar"),A("priority",++priority),style);
                Write(new XElement(Ns+"conditionalFormatting",A("sqref",range),rule));
            }
        }

        private void Margins()
        {
            Write(new XElement(Ns+"printOptions",A("horizontalCentered",1),A("gridLines",0)));
            Write(new XElement(Ns+"pageMargins",A("left",0.32),A("right",0.32),
                A("top",0.48),A("bottom",0.55),A("header",0.2),A("footer",0.22)));
            Write(new XElement(Ns+"pageSetup",A("paperSize",9),A("orientation","landscape"),
                A("fitToWidth",1),A("fitToHeight",0)));
            Write(new XElement(Ns+"headerFooter",new XElement(Ns+"oddFooter",
                "&L"+(issue.company ?? "").Replace("&","&&")+"&C&A&R第 &P 页 / 共 &N 页")));
        }

        public void Render(XmlWriter stream)
        {
            output = stream;
            Begin("worksheet");
            Decorations();
            PrintRows();
            Groups();
            Bars();
            Margins();
            output.WriteEndElement();
        }
    }
}
