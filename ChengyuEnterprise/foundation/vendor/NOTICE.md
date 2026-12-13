# 本机组件来源

| 组件 | 本地来源 | 使用范围 |
| --- | --- | --- |
| Lua 5.1.5 | `lua-5.1.5.tar.gz` 的运行库源码和随附说明 | 柜台券折让和会籍权益计算 |
| TinyXML 2.6.2 | `tinyxml_2_6_2.zip` 的 C++ 读取库 | 商品部活动册的模板、条件和备注提取 |

Lua 使用原发行包中的 [COPYRIGHT](lua-5.1.5/COPYRIGHT) 和 [README](lua-5.1.5/README)。编译清单在上层 build.py，柜台只注册规则脚本需要的库。TinyXML 使用 [tinyxml.h](tinyxml/tinyxml.h) 中的授权说明与 [readme.txt](tinyxml/readme.txt) 的组件说明，构建采用 STL 模式。
