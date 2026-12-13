# 首批工具与依赖

- MinGW-w64 GCC/G++/GFortran 15.2.0，D:\mingw\mingw64\bin。Windows x64。
- F:\Development\msys64\mingw64\bin 提供 CMake 4.3.2、Ninja 和 SQLite。
- Python 3.12.8 x64，本地解释器。Python 2.7.18 独立目录取自 https://www.python.org/ftp/python/2.7.18/python-2.7.18.amd64.msi ，使用管理安装解包，未更改系统默认版本。
- https://www.lua.org/ftp/lua-5.1.5.tar.gz
- https://downloads.sourceforge.net/project/tinyxml/tinyxml/2.6.2/tinyxml_2_6_2.zip
- https://repo.maven.apache.org/maven2/com/google/code/gson/gson/2.11.0/gson-2.11.0.jar
- https://repo.maven.apache.org/maven2/com/mysql/mysql-connector-j/8.4.0/mysql-connector-j-8.4.0.jar
- 本地 Java 17、21，Node v24.15.0。MySQL 8.4.9 只使用其可执行程序，在工程自有数据目录启用独立实例。
- Windows x64 系统 Framework64 v4.0.30319 目录的 csc.exe 4.8.9232.0，按 C# 5 编译工作簿，使用程序集 System.Web.Extensions、System.Xml.Linq 与 System.IO.Compression 等。
