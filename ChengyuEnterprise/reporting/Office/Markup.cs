using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Net;
using System.Text;
using Chengyu.Forms;

namespace Chengyu.Publisher
{
    internal sealed class Markup
    {
        private TextWriter output;
        private Publication issue;
        private List<Printed> tables;

        private const string Styles = @"
:root { color-scheme:light; --sea:#115765; --ink:#18313c; --edge:#cbd9db; --mist:#e1f3ef; --mark:#a83c1c; }
* { box-sizing:border-box }
body { margin:0; font-family:'Segoe UI','Microsoft Yahei UI','PingFang SC',sans-serif; font-size:14px;
       background:#eff4f5; color:var(--ink); font-variant-numeric:tabular-nums }
a { text-decoration:none; color:inherit }
nav { background:white; border-bottom:1px solid var(--edge); display:flex; position:sticky;
      z-index:4; top:0; align-items:center; padding:0 max(4vw,18px); gap:30px }
.logo { display:flex; align-items:center; gap:10px; white-space:nowrap; font-size:16px; font-weight:650 }
.logo svg { width:29px; height:29px; flex:none }
.links { flex:1; display:flex; align-items:stretch; white-space:nowrap; overflow:auto; gap:22px }
.links a { border-bottom:3px solid transparent; padding:20px 2px 17px; color:#3a555d }
.links a:hover,.links a:focus-visible { border-color:var(--sea); color:var(--sea) }
:focus-visible { outline:3px solid #337284; outline-offset:-3px }
button { display:flex; align-items:center; gap:8px; font:inherit; font-weight:600; white-space:nowrap;
         color:var(--sea); background:#edf6f6; border:0; border-radius:5px; padding:8px 14px; cursor:pointer }
button:hover { background:#d5efed }
main { margin:auto; max-width:1500px; padding:2.8rem 4vw 4rem }
header { display:flex; flex-wrap:wrap; gap:14px 24px; align-items:baseline; padding-bottom:1.5rem }
h1,h2,h3,p { margin:0 }
h1 { font-size:clamp(23px,2.1vw,32px); font-weight:650; line-height:1.3 }
header p { color:var(--sea); font-size:16px; font-weight:550 }
header span { margin-left:auto; color:#516b75 }
section { background:white; padding:26px 30px 18px; border-top:3px solid var(--sea);
          margin:0 0 28px; scroll-margin-top:82px }
.heading { display:flex; align-items:baseline; justify-content:space-between; gap:12px; flex-wrap:wrap }
h2 { font-size:21px; font-weight:650 }
.heading small { font-size:13px; color:var(--sea); margin-left:auto }
section p { color:#53707a; line-height:1.7; padding-top:7px }
.scroll { max-width:100%; overflow:auto; margin-top:20px }
table { border-spacing:0; text-align:left; width:100%; font-size:14px; white-space:nowrap }
th,td { text-align:left; padding:12px 13px; border-bottom:1px solid #e4ecec }
th { color:#2d525c; font-size:13px; font-weight:600; background:#eff5f5; border-bottom-color:#b5c8ce }
th.number,.number { text-align:right }
td.number { font-size:15px; font-family:'Segoe UI',sans-serif }
td { position:relative }
td i { position:absolute; inset:0 auto 0 0; background:#d3eee9; border-right:2px solid #69b7ae }
td span { position:relative }
td.number:has(i) { min-width:13.5em }
td.neg { color:var(--mark) }
td.neg i { background:#f8e1d9; border-color:#de815f }
tr.shade { background:#f8fafb }
tr.detail:hover { background:#f1f7f8 }
tr.flagged td:first-child { border-left:3px solid #ce672b; padding-left:10px }
td.flag { background:#fff1de; color:#8a3c13; font-weight:650 }
tr.group td { color:var(--sea); background:#eff8f6; font-weight:600 }
tr.grand td { font-weight:700; border-top:1px solid #82adaf; background:var(--mist); color:#113c48 }
.line { display:flex; justify-content:space-between; flex-wrap:wrap; gap:10px; color:#546d74;
        font-size:12.5px; margin-top:16px; line-height:1.6 }
.notes { color:#4c6570; margin-top:12px; font-size:13px; line-height:1.7 }
.empty { padding:36px; text-align:center; font-size:14px; color:#637e87 }
@media(max-width:760px) {
  main { padding:24px 12px }
  nav { gap:12px; padding:0 12px }
  header { display:grid; gap:8px; padding-left:5px }
  header span { margin-left:0; font-size:13px }
  .logo span,button span { display:none }
  button { padding:10px }
  section { padding:16px 14px }
  .links { gap:16px }
  .links a { padding:16px 0 13px }
  .heading small { margin-left:0 }
  h2 { font-size:18px }
  th,td { padding:10px }
  .scroll { margin-top:12px }
}
@media print {
  @page { size:A4 landscape; margin:12mm }
  * { print-color-adjust:exact; -webkit-print-color-adjust:exact }
  body { background:white }
  nav { display:none }
  main,section { padding:0; margin:0; max-width:none }
  section { border:0; break-before:page }
  header+section { break-before:auto }
  .heading,header { break-after:avoid }
  tr { break-inside:avoid }
  .scroll { overflow:visible }
  table { white-space:normal; overflow-wrap:anywhere; table-layout:fixed }
  th,td,td.number { padding:6px; font-size:9pt }
  h1 { font-size:19pt }
  h2 { font-size:14pt }
  .line { break-before:avoid }
  td.number:has(i) { min-width:0 }
  td i { display:none }
}
";

        private string H(object value)
        {
            return WebUtility.HtmlEncode(Wire.Literal(value));
        }

        private void Navigation()
        {
            output.Write("<nav><a class='logo' href='#top'><svg viewBox='0 0 64 64' aria-hidden='true'>");
            output.Write("<rect width='64' height='64' rx='14' fill='#115765'/>");
            output.Write("<path d='M9 40h13L35 9h13L32 48H14Z' fill='#fff'/>");
            output.Write("<path d='m39 47 7-17 9 17ZM18 53h34v3H18z' fill='#b5e3d5'/></svg><span>");
            output.Write(H(issue.company));
            output.Write("</span></a><div class='links'>");
            for (int i=0; i<tables.Count; ++i)
            {
                output.Write("<a href='#table{0}'>{1}</a>",i,H(tables[i].name));
            }
            output.Write("</div><button onclick='window.print()' type='button' aria-label='打印报表'>");
            output.Write("<svg width='17' height='17' viewBox='0 0 24 24' stroke='currentColor' fill='none' stroke-width='1.8'><path d='M6 8V3H18V8 M6 17H2V8H22V17H18 M6 13H18V21H6z M17 11h2'/></svg>");
            output.Write("<span>打印报表</span></button></nav>");
        }

        private void Header()
        {
            output.Write("<!doctype html><html lang='zh-CN'><head><meta charset='utf-8'><link rel='icon' href='data:image/svg+xml,%3Csvg xmlns=%22http://www.w3.org/2000/svg%22 viewBox=%220 0 64 64%22%3E%3Crect width=%2264%22 height=%2264%22 rx=%2214%22 fill=%22%23115765%22/%3E%3Cpath d=%22M9 40h13L35 9h13L32 48H14Z%22 fill=%22white%22/%3E%3C/svg%3E'>");
            output.Write("<meta name='viewport' content='width=device-width,initial-scale=1'>");
            output.Write("<title>{0} | {1}</title><style>",H(issue.title),H(issue.company));
            output.Write(Styles);
            output.Write("</style></head><body id='top'>");
            Navigation();
            output.Write("<main><header><h1>{0}</h1><p>{1}</p>",H(issue.title),H(issue.period));
            output.Write("<span>制表人　{0}　　{1}</span></header>",H(issue.publisher),H(issue.at));
        }

        private void RenderCell(Column column, Line row, string unit, decimal cap, bool first)
        {
            object value = row.data.Field(column.key);
            string formatted = column.Formatted(value,unit);
            bool caption = row.kind!="detail" && first && !column.IsMetric;
            if (caption) formatted = row.title;
            var classes = new List<string>();
            if (column.IsMetric) classes.Add("number");
            if (column.IsMetric && value!=null && Wire.AsNumber(value)<0) classes.Add("neg");
            if (row.flags.Contains(column.key)) classes.Add("flag");
            output.Write("<td class='{0}'>",String.Join(" ",classes));
            if (cap>0 && value!=null && row.kind=="detail")
            {
                decimal percent = Math.Round(Math.Abs(Wire.AsNumber(value))/cap,4);
                output.Write("<i style='width:calc((100% - 6.5em) * {0})' aria-hidden='true'></i>",percent.ToString(Wire.Culture));
            }
            output.Write("<span>{0}</span></td>",H(formatted));
        }

        private void Table(Printed page)
        {
            output.Write("<div class='scroll' tabindex='0' role='region' aria-label='{0}'>",H(page.name));
            output.Write("<table><thead><tr>");
            var scales = new Dictionary<string,decimal>();
            foreach (var field in page.columns)
            {
                output.Write("<th scope='col' class='{0}'>{1}</th>",field.IsMetric ? "number" : "",H(field.Title));
                if (field.IsMetric && field.bar)
                    scales[field.key] = page.lines.Where(r => r.kind=="detail")
                        .Select(r => Math.Abs(r.data.Number(field.key))).DefaultIfEmpty(0).Max();
                else scales[field.key] = 0;
            }
            output.Write("</tr></thead><tbody>");
            if (page.visible_rows == 0)
                output.Write("<tr><td colspan='{0}' class='empty'>本期没有符合选定范围的营业记录</td></tr>",page.columns.Count);
            foreach (var row in page.lines)
            {
                string className = row.kind;
                if (page.alternate && row.sequence%2==0) className += " shade";
                if (row.marked) className += " flagged";
                output.Write("<tr class='{0}'>",className);
                for (int j=0; j<page.columns.Count; ++j)
                {
                    var field = page.columns[j];
                    RenderCell(field,row,page.currency,scales[field.key],j==0);
                }
                output.Write("</tr>");
            }
            output.Write("</tbody></table></div>");
        }

        private void Sheet(Printed page, int index)
        {
            output.Write("<section id='table{0}'><div class='heading'><h2>{1}</h2>",index,H(page.name));
            output.Write("<small>币种　{0}　　共 {1:N0} 条</small></div>",H(page.currency),page.visible_rows);
            if (!String.IsNullOrWhiteSpace(page.subtitle)) output.Write("<p>{0}</p>",H(page.subtitle));
            Table(page);
            output.Write("<div class='line'><span>{0}</span>",H(page.caption));
            output.Write("<span>表 {0} / {1}</span></div></section>",index+1,tables.Count);
        }

        public static void Export(TextWriter writer, Publication book, List<Printed> pages)
        {
            var printer = new Markup { output=writer,issue=book,tables=pages };
            printer.Header();
            for (int i=0; i<pages.Count; ++i) printer.Sheet(pages[i],i);
            if (!String.IsNullOrWhiteSpace(book.footnote))
                writer.Write("<p class='notes'>{0}</p>",printer.H(book.footnote));
            writer.Write("</main></body></html>");
        }
    }
}
