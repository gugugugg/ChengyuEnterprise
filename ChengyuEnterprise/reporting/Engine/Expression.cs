using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;

namespace Chengyu.Forms
{
    public sealed class Frame
    {
        public Record Row { get; private set; }
        public Record Parameters { get; private set; }
        public List<Record> Population { get; private set; }
        public Record Overall { get; private set; }
        public int Index { get; private set; }

        public Frame(List<Record> population, Record overall, Record options)
        {
            Population = population;
            Overall = overall;
            Parameters = options;
        }

        public Frame Select(Record row, int index)
        {
            Row = row;
            Index = index;
            return this;
        }

        public object Read(string key)
        {
            const StringComparison match = StringComparison.OrdinalIgnoreCase;
            if (key.StartsWith("all.",match)) return Overall.Field(key.Substring(4));
            if (key.StartsWith("param.",match)) return Parameters.Field(key.Substring(6));
            if (key.StartsWith("prior.",match))
                return Index > 0 ? Population[Index-1].Field(key.Substring(6)) : null;
            return Row.Field(key);
        }
    }

    public abstract class Expression
    {
        public abstract object Evaluate(Frame frame);

        public virtual IEnumerable<string> Dependencies()
        {
            yield break;
        }

        internal virtual string Alias
        {
            get { throw new FormException("汇总函数需要给出字段名"); }
        }

        public static Expression Parse(string formula)
        {
            if (String.IsNullOrWhiteSpace(formula)) return null;
            return new Parser(formula).Compile();
        }
    }

    internal sealed class Constant : Expression
    {
        private readonly object value;

        internal Constant(object input)
        {
            value = input;
        }

        public override object Evaluate(Frame frame)
        {
            return value;
        }
    }

    internal sealed class Field : Expression
    {
        private readonly string name;

        internal Field(string fieldName)
        {
            name = fieldName;
        }

        public override object Evaluate(Frame frame)
        {
            return frame.Read(name);
        }

        public override IEnumerable<string> Dependencies()
        {
            if (!name.Contains(".")) yield return name;
        }

        internal override string Alias { get { return name; } }
    }

    internal sealed class Unary : Expression
    {
        private readonly string op;
        private readonly Expression arg;

        public Unary(string operation, Expression term)
        {
            op = operation;
            arg = term;
        }

        public override object Evaluate(Frame frame)
        {
            object value = arg.Evaluate(frame);
            if (op == "NOT" || op == "!") return !Wire.AsFlag(value);
            if (value == null) return null;
            var amount = Wire.AsNumber(value);
            return op == "-" ? -amount : amount;
        }

        public override IEnumerable<string> Dependencies()
        {
            return arg.Dependencies();
        }
    }

    internal sealed class Binary : Expression
    {
        private readonly string op;
        private readonly Expression left;
        private readonly Expression right;

        public Binary(string operation, Expression first, Expression last)
        {
            left = first;
            right = last;
            op = operation;
        }

        public override object Evaluate(Frame frame)
        {
            var a = left.Evaluate(frame);
            if (op == "AND") return Wire.AsFlag(a) && Wire.AsFlag(right.Evaluate(frame));
            if (op == "OR") return Wire.AsFlag(a) || Wire.AsFlag(right.Evaluate(frame));
            var b = right.Evaluate(frame);
            switch (op)
            {
                case "&": return Wire.Literal(a) + Wire.Literal(b);
                case "=":
                case "==": return Wire.Compare(a,b)==0;
                case "<>":
                case "!=": return Wire.Compare(a,b)!=0;
                case ">": return Wire.Compare(a,b)>0;
                case "<": return Wire.Compare(a,b)<0;
                case "<=": return Wire.Compare(a,b)<=0;
                case ">=": return Wire.Compare(a,b)>=0;
            }
            if (a == null || b == null) return null;
            decimal before = Wire.AsNumber(a);
            decimal after = Wire.AsNumber(b);
            switch (op)
            {
                case "+": return before + after;
                case "-": return before - after;
                case "*": return before * after;
                case "/": return after == 0 ? null : (object)(before/after);
                case "%": return after == 0 ? null : (object)(before%after);
                default: throw new FormException("无法识别的运算 " + op);
            }
        }

        public override IEnumerable<string> Dependencies()
        {
            return left.Dependencies().Concat(right.Dependencies());
        }
    }

    internal sealed class Parser
    {
        private readonly Lexicon lexicon;
        private Token token;

        public Parser(string expression)
        {
            lexicon = new Lexicon(expression.Trim());
            Read();
        }

        private void Read()
        {
            token = lexicon.Next();
        }

        private bool Is(Kind type)
        {
            return token.Type == type;
        }

        private void Expect(Kind type, string reason)
        {
            if (!Is(type))
                throw new FormException(reason + "，位置 " + (token.Offset+1) + " " + token.Text);
            Read();
        }

        public Expression Compile()
        {
            if (Is(Kind.Operator) && token.Text == "=") Read();
            Expression result = ParseTerm(0);
            Expect(Kind.End,"请检查末尾的运算符或括号");
            return result;
        }

        private int Level()
        {
            if (!Is(Kind.Operator)) return -1;
            switch (token.Text)
            {
                case "OR": return 1;
                case "AND": return 2;
                case "=":
                case "==":
                case "!=":
                case "<>":
                case "<":
                case ">":
                case "<=":
                case ">=": return 3;
                case "&": return 4;
                case "+":
                case "-": return 5;
                case "*":
                case "/":
                case "%": return 6;
                default: return -1;
            }
        }

        private Expression ParseTerm(int precedence)
        {
            Expression part = ParseOperand();
            while (Level() >= precedence)
            {
                int own = Level();
                var symbol = token.Text;
                Read();
                var next = ParseTerm(own+1);
                part = new Binary(symbol,part,next);
            }
            return part;
        }

        private Expression ParseOperand()
        {
            var input = token;
            Read();
            switch (input.Type)
            {
                case Kind.Number:
                    return new Constant(Decimal.Parse(input.Text,Wire.Culture));
                case Kind.Literal:
                    return new Constant(input.Text);
                case Kind.Column:
                    return new Field(input.Text);
                case Kind.Function:
                    return ParseFunction(input.Text);
                case Kind.Open:
                    var part = ParseTerm(0);
                    Expect(Kind.Close,"需要右括号");
                    return part;
                case Kind.Operator:
                    if (input.Text == "+" || input.Text == "-" || input.Text == "NOT" || input.Text == "!")
                        return new Unary(input.Text,ParseTerm(7));
                    break;
            }
            throw new FormException("这里需要数据项或常量，位置 " + (input.Offset+1));
        }

        private Expression ParseFunction(string name)
        {
            switch (name.ToUpperInvariant())
            {
                case "TRUE": return new Constant(true);
                case "FALSE": return new Constant(false);
                case "NULL": return new Constant(null);
            }
            if (!Is(Kind.Open)) return new Field(name);
            Read();
            var args = new List<Expression>();
            if (!Is(Kind.Close))
            {
                args.Add(ParseTerm(0));
                while (Is(Kind.Comma))
                {
                    Read();
                    args.Add(ParseTerm(0));
                }
            }
            Expect(Kind.Close,"函数参数未结束");
            return new Function(name,args);
        }
    }
}
