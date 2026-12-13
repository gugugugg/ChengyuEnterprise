using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Xml.Linq;
using Chengyu.Forms;

namespace Chengyu.Publisher
{
    internal sealed class Palette
    {
        private static readonly XNamespace Ns = Workbook.Main;
        private const string Dark = "FF18313C";
        private const string Sea = "FF115765";
        private const string Muted = "FF56717C";
        private const string White = "FFFFFFFF";
        private const string Orange = "FF993B1A";
        private const string Tint = "FFDEF1EE";
        private const string Border = "FFC9DADA";

        private readonly List<XElement> fonts;
        private readonly List<XElement> fills;
        private readonly List<XElement> borders;
        private readonly List<XElement> pictures;
        private readonly List<XElement> formats;
        private readonly Dictionary<string,int> custom;
        private readonly Dictionary<string,int> registered;

        public int Title { get; private set; }
        public int Head { get; private set; }
        public int Deck { get; private set; }
        public int Caption { get; private set; }
        public int Key { get; private set; }

        private static XAttribute Attr(string name, object value)
        {
            return new XAttribute(name,value);
        }

        private static XElement Font(string color, int size, bool bold)
        {
            var font = new XElement(Ns+"font");
            if (bold) font.Add(new XElement(Ns+"b"));
            font.Add(
                new XElement(Ns+"sz",Attr("val",size)),
                new XElement(Ns+"color",Attr("rgb",color)),
                new XElement(Ns+"name",Attr("val","Microsoft YaHei UI")),
                new XElement(Ns+"family",Attr("val",2)));
            return font;
        }

        private static XElement Pattern(string name)
        {
            return new XElement(Ns+"fill",new XElement(Ns+"patternFill",Attr("patternType",name)));
        }

        private static XElement Paint(string color)
        {
            return new XElement(Ns+"fill",new XElement(Ns+"patternFill",Attr("patternType","solid"),
                new XElement(Ns+"fgColor",Attr("rgb",color)),new XElement(Ns+"bgColor",Attr("indexed",64))));
        }

        private static XElement Rule(string weight, string color)
        {
            var bottom = new XElement(Ns+"bottom");
            if (weight!=null)
            {
                bottom.Add(Attr("style",weight),new XElement(Ns+"color",Attr("rgb",color)));
            }
            return new XElement(Ns+"border",new XElement(Ns+"left"),new XElement(Ns+"right"),
                new XElement(Ns+"top"),bottom,new XElement(Ns+"diagonal"));
        }

        private static XElement Appearance(int font, int fill, int border, int number)
        {
            return new XElement(Ns+"xf",Attr("numFmtId",number),Attr("fontId",font),
                Attr("fillId",fill),Attr("borderId",border));
        }

        private int Add(int font, int fill, int border, int number, string horizontal, bool wrap = false)
        {
            string identity = String.Join("/",font,fill,border,number,horizontal,wrap);
            int known;
            if (registered.TryGetValue(identity,out known)) return known;
            int index = pictures.Count;
            var format = Appearance(font,fill,border,number);
            format.Add(Attr("xfId",0),Attr("applyAlignment",1),Attr("applyFont",1),
                Attr("applyFill",1),Attr("applyBorder",1),Attr("applyNumberFormat",1));
            var align = new XElement(Ns+"alignment",Attr("vertical","center"),
                Attr("horizontal",horizontal),Attr("wrapText",wrap ? 1 : 0));
            if (horizontal!="center") align.Add(Attr("indent",1));
            format.Add(align);
            pictures.Add(format);
            registered.Add(identity,index);
            return index;
        }

        public Palette()
        {
            fonts = new List<XElement> {
                Font(Dark,10,false),Font(White,16,true),Font(Sea,10,true),
                Font(Muted,10,false),Font(Orange,10,true),Font(Dark,10,true)
            };
            fills = new List<XElement> {
                Pattern("none"), Pattern("gray125"), Paint(Sea), Paint("FFF1F6F6"),
                Paint("FFF8FAFB"), Paint(Tint), Paint("FFFFF1DE"),Paint("FFEDF7F5")
            };
            borders = new List<XElement> {
                Rule(null,null),Rule("hair",Border),Rule("thin","FF9BBCC0"),Rule("medium",Sea)
            };
            pictures = new List<XElement>();
            formats = new List<XElement>();
            custom = new Dictionary<string,int>();
            registered = new Dictionary<string,int>();
            Add(0,0,0,0,"left");
            Title = Add(1,2,0,0,"left");
            Head = Add(2,3,2,0,"center",true);
            Deck = Add(3,0,0,0,"left",true);
            Caption = Add(3,0,0,0,"left",true);
            Key = Add(2,7,1,0,"left");
        }

        private int NumericStyle(Column field, string unit)
        {
            if (field.format=="date") return Custom("yyyy-mm-dd");
            if (field.format=="time") return Custom("yyyy-mm-dd hh:mm");
            if (!field.IsMetric) return 49;
            int places = field.Places(unit);
            string fraction = places>0 ? "." + new String('0',places) : "";
            string pattern = "#,##0" + fraction;
            if (field.format=="ratio" || field.format=="percent") pattern += "%";
            return Custom(pattern + ";[Red]-" + pattern + ";" + pattern);
        }

        private int Custom(string pattern)
        {
            int key;
            if (custom.TryGetValue(pattern,out key)) return key;
            key = 164 + formats.Count;
            formats.Add(new XElement(Ns+"numFmt",Attr("numFmtId",key),Attr("formatCode",pattern)));
            custom.Add(pattern,key);
            return key;
        }

        public int Cell(Column field, Printed page, Line row)
        {
            var style = NumericStyle(field,page.currency);
            var alignment = field.IsMetric ? "right" : "left";
            if (row.kind=="grand") return Add(2,5,3,style,alignment);
            if (row.kind=="group") return Add(5,7,2,style,alignment);
            if (row.flags.Contains(field.key)) return Add(4,6,1,style,alignment);
            if (row.marked) return Add(0,6,1,style,alignment);
            bool alternate = page.alternate && row.sequence%2==0;
            return Add(0,alternate ? 4 : 0,1,style,alignment);
        }

        private XElement Group(string name, List<XElement> values)
        {
            return new XElement(Ns+name,Attr("count",values.Count),values);
        }

        public XElement Describe()
        {
            var normal = new XElement(Ns+"cellStyleXfs",Attr("count",1),Appearance(0,0,0,0));
            var labels = new XElement(Ns+"cellStyles",Attr("count",1),
                new XElement(Ns+"cellStyle",Attr("name","Normal"),Attr("xfId",0),Attr("builtinId",0)));
            return new XElement(Ns+"styleSheet",Group("numFmts",formats),Group("fonts",fonts),
                Group("fills",fills),Group("borders",borders),normal,Group("cellXfs",pictures),
                labels,new XElement(Ns+"dxfs",Attr("count",0)));
        }
    }
}
