using System;
using System.Collections.Generic;
using System.Globalization;
using System.Text;

namespace Chengyu.Forms
{
    internal enum Kind
    {
        End, Number, Literal, Function, Column, Open, Close, Comma, Operator
    }

    internal struct Token
    {
        public readonly Kind Type;
        public readonly string Text;
        public readonly int Offset;

        public Token(Kind type, string text, int offset)
        {
            Type = type;
            Text = text;
            Offset = offset;
        }
    }

    internal class Lexicon
    {
        private string text;
        private int current;
        private int start;

        public Lexicon(string input)
        {
            text = input;
        }

        private char Peek
        {
            get { return current == text.Length ? '\0' : text[current]; }
        }

        private Token Slice(Kind type)
        {
            return new Token(type, text.Substring(start,current-start), start);
        }

        private Token StringValue(char quote)
        {
            var buffer = new StringBuilder();
            while (current < text.Length)
            {
                char character = text[current++];
                if (character != quote)
                {
                    buffer.Append(character);
                    continue;
                }
                if (Peek == quote)
                {
                    buffer.Append(quote);
                    ++current;
                    continue;
                }
                return new Token(Kind.Literal,buffer.ToString(),start);
            }
            throw new FormException("常量缺少引号，起始列 " + (start+1));
        }

        private Token Field()
        {
            while (current < text.Length && Peek != ']') ++current;
            if (Peek != ']') throw new FormException("字段缺少右括号，起始列 " + (start+1));
            var name = text.Substring(start+1,current-start-1).Trim();
            ++current;
            return new Token(Kind.Column,name,start);
        }

        private Token Name()
        {
            while (Char.IsLetterOrDigit(Peek) || Peek == '_' || Peek == '.') ++current;
            var symbol = text.Substring(start,current-start);
            switch (symbol.ToUpperInvariant())
            {
                case "AND":
                case "OR":
                case "NOT":
                    return new Token(Kind.Operator,symbol.ToUpperInvariant(),start);
                default:
                    return new Token(Kind.Function,symbol,start);
            }
        }

        private Token Number()
        {
            while (Char.IsDigit(Peek)) ++current;
            if (Peek == '.')
            {
                ++current;
                while (Char.IsDigit(Peek)) ++current;
            }
            return Slice(Kind.Number);
        }

        public Token Next()
        {
            while (Char.IsWhiteSpace(Peek)) ++current;
            start = current;
            if (current == text.Length) return Slice(Kind.End);
            char first = text[current++];
            if (Char.IsDigit(first)) return Number();
            if (Char.IsLetter(first) || first == '_') return Name();
            switch (first)
            {
                case '(': return Slice(Kind.Open);
                case ')': return Slice(Kind.Close);
                case ',': return Slice(Kind.Comma);
                case '[': return Field();
                case '\'':
                case '"':
                    return StringValue(first);
                case '<':
                    if (Peek == '=' || Peek == '>') ++current;
                    return Slice(Kind.Operator);
                case '>':
                case '=':
                case '!':
                    if (Peek == '=') ++current;
                    return Slice(Kind.Operator);
                case '+':
                case '-':
                case '/':
                case '*':
                case '%':
                case '&':
                    return Slice(Kind.Operator);
                default:
                    throw new FormException("无法识别的符号 " + first + "，位置 " + (start+1));
            }
        }
    }
}
