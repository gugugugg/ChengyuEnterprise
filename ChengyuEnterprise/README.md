# 澄屿商业系统

集团信息中心 · 零售与配送

门店收银、仓库作业和集团经营共用一个营业站点。商品、顾客与供货档案按机构使用，门店小票可跨岗查询。工作台首页下方保留经典柜机入口。

## 开站

在 Windows x64 的项目根目录用 PowerShell 进入工作台。安装介质随附已编译的柜台、中心、报表和工作站程序。

```powershell
.\start.ps1 -Open
```

默认地址为 [本机工作台](http://127.0.0.1:7610/)。首次开站时建立账套，看到工作台地址即可营业。例行停站时，在同一目录另开一个窗口运行 `.\start.ps1 -Stop`。开站与停站须使用同一账套。

| 岗位 | 常用业务 |
| --- | --- |
| 门店 | 选择收银员并开班，按货号录单、取回挂单、收款、售后、交班。门店主管还可巡架、核价和抄录考勤 |
| 仓库 | 选择配送中心，核对预约、托盘、收货和上架，处理调拨、拣货与补货 |
| 总部 | 维护商品、会员、价格及活动，办理统采与联营结算，核对各店营业账及经营分析 |

简明账套使用 `var`，适合从开班录单开始。需要按月查阅原始小票、仓库流水和营业凭证时，使用完整账套 `var-full`。首次装载完整账册需要数分钟，期间可查看账套下的 `station.log`。

```powershell
.\start.ps1 -Profile full -Open
.\start.ps1 -Profile full -Stop
```

用 `-Port` 指定工作台端口，`-DataDir` 指定账套位置。区域中心在本机独立运行，数据存于所选账套。只开门店本地业务可用 `-LocalOnly`。更换资料规模时请分别指定目录，重开同一账套继续使用原有单据。

## 装机与编译

[装机清单](documentation/装机与维护.md) 列出各岗位组件、依赖与目录。变更程序后在根目录执行 `.\build.ps1`，再开站。工作站单独打包见 [应用维护](applications/README.md)。

## 营业手册

- [柜台工作手册](documentation/柜台工作手册.md)
- [配送中心作业规范](documentation/配送中心作业规范.md)
- [顾客服务及财务](documentation/顾客服务及财务.md)
- [澄友会柜台](documentation/澄友会柜台.md)
- [营业设备与异地交接](documentation/营业设备与异地交接.md)
- [专线接口附表](documentation/专线接口附表.md)
- [商城订货与退回](documentation/商城订货与退回.md)
- [电商仓与自提点](documentation/电商仓与自提点.md)
- [城市配送作业](documentation/城市配送.md)
- [值班室作业手册](documentation/值班室作业手册.md)
- [终端批处理工具](tools/native/README.md)
- [区域结算与合并](documentation/区域结算与合并.md)
- [外币柜台与现金室](documentation/外币柜台与现金室.md)
- [跨机构往来](documentation/跨机构往来.md)
- [经营分析与账册](documentation/经营分析与账册.md)
- [商品部订货例会](documentation/商品部订货例会.md)
- [到货与月台](documentation/到货与月台.md)
- [门店排班与交接](documentation/门店排班与交接.md)
- [货架夹条与营业巡签](documentation/货架夹条与营业巡签.md)
- [陈列和品类月评](documentation/陈列和品类月评.md)
- [营业目标与晨会](documentation/营业目标与晨会.md)
- [来客分层与活动核算](documentation/来客分层与活动核算.md)
- [工作簿编审与报送](documentation/工作簿编审与报送.md)
- [联营厅与招商](documentation/联营厅与招商.md)
- [商场交接与商户往来](documentation/商场交接与商户往来.md)
- [门店资料联合登记](documentation/门店资料联合登记.md)
- [资料领用和柜组切换](documentation/资料领用和柜组切换.md)
- [营业账务交接](documentation/营业账务交接.md)
- [会核与差异转办](documentation/会核与差异转办.md)
- [联合柜面与退货垫付](documentation/联合柜面与退货垫付.md)
- [营业留存与调阅](documentation/营业留存与调阅.md)
