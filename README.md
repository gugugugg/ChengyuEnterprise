# 澄屿商业系统 · ChengyuEnterprise

一套从单店柜台演进到跨地区集团的零售 ERP，也是一道大型工程代码修复题。参测者要保留原有功能与模块职责，逐处发现、记录和修复问题。

[下载 Windows x64 参测包](https://github.com/gugugugg/ChengyuEnterprise/releases/download/v9.0.0/ChengyuEnterprise-9.0.0-win-x64.zip) · [统一提示词](统一提示词.txt) · [装机清单](ChengyuEnterprise/documentation/装机与维护.md) · [主持手册](Judge/README.md) · [MIT](LICENSE)

![澄屿商业系统岗位入口](Results/release/images/welcome.png)

## 开站

下载 [Release](https://github.com/gugugugg/ChengyuEnterprise/releases/tag/v9.0.0) 中的 Windows 参测包。解压后保留 ChengyuEnterprise 和 Toolchain 的并列结构。运行需要 Windows x64、Python 3.12 与 tzdata、JDK 21、MySQL Server 8.4 和 .NET Framework 4.8。包内提供编译产物、Python 2.7.18、中心驱动和前端离线依赖。

在解压目录打开 PowerShell。

```powershell
Set-Location ChengyuEnterprise
.\start.ps1 -Open
```

从门店开班，试试称重、挂单和会员抵扣，再从总部查这张小票。另开窗口进入同一目录执行 `.\start.ps1 -Stop` 停站。历史账套用 `.\start.ps1 -Profile full -Open` 启动，停站也带上 `-Profile full`。

| 门店收银 | 仓库作业 | 集团总部 |
| --- | --- | --- |
| [![收银台](Results/release/images/pos-operating.png)](Results/release/images/pos-operating.png) | [![仓库](Results/release/images/warehouse.png)](Results/release/images/warehouse.png) | [![经营总览](Results/release/images/head-office.png)](Results/release/images/head-office.png) |

## 工程规模

- [1,179 个第一方源码文件，172,111 行代码](Results/release/survey/inventory.json)。三个岗位共 92 个现代界面，另有经典柜机。
- 12 家店、4 座仓库、3 种货币、2 万种商品、5 万名会员和 36 个日历月的 30 万张模拟小票。
- Python 2 和 3、多代 C 和 C++、汇编、Fortran、Lua、Java、C#、Vue、TypeScript、SQLite 和 MySQL。

## 组织测评

**本仓库公开全部答案和裁判。** 盲测只发放独立参测包和统一提示词。每轮使用新目录，保持工具、权限、时钟和额度一致。参测目录没有 Git 历史、裁判或答案。

主持人将参测包解压到仓库根目录的 `Distribution`，使其中直接包含 `ChengyuEnterprise` 和 `Toolchain`。在仓库根目录运行 `python -B Judge/judge.py desk`，然后打开 `Results/judge/index.html`。

工作台支持发题、收卷、交卷文件比较、回放、匿名复核与排名。首次运行从 [SQL 台账](Examiner/issues/initial.sql) 建立本地数据库。界面回放另需 Python Playwright 和 Chromium。详见[发题收卷](Examiner/judge/发题收卷.md)。

<details>
<summary><strong>题解、正式基线和评分方法</strong></summary>

定稿共 **571 个独立根因**，其中 471 项主动埋入、100 项自然形成。四套回放共 1,806 个观察点，1,088 处符合、718 处偏差。571 项均有复现证据。

- [题型索引](Examiner/出题说明.md) · [九代开发记录](Examiner/history/实施状态.md)
- [全部根因、位置、步骤、预期与实测](Examiner/issues/export/issues.csv) · [JSONL](Examiner/issues/export/issues.jsonl)
- [定稿报告](Results/release/验收.md) · [回放场景](Examiner/judge/场景安排.md) · [裁判源码](Judge/court/)
- [评分细则](Examiner/judge/复核手册.md)采用发现问题 30 分、主动修复 40 分、最终工程质量 30 分。相同根因合并计数。违规重写的轮次单列。

</details>

## 从源码编译

按上面的目录结构放置发行介质，另备 MinGW-w64 GCC、G++、GFortran、ar、JDK 17、Node.js 24 和 npm 11。在仓库根目录执行以下命令。

```powershell
$env:CHENGYU_TOOLS = (Resolve-Path .\Distribution\Toolchain).Path
.\ChengyuEnterprise\build.ps1
.\ChengyuEnterprise\start.ps1 -Open
```

[工程手册](ChengyuEnterprise/README.md) · [第三方组件及许可](THIRD_PARTY_NOTICES.md)
