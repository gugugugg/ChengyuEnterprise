# 澄屿经营工作台

门店、仓库和集团共用一个营业服务。启动服务后，打开工作台，选择岗位和营业机构，填写当班人。原柜机的销售、仓储清册、营业内勤、发运和结算从首页下方的“经典应用”进入。

## 打包与装机

工作站使用 Windows x64、Node.js 24 和 npm 11。安装介质的 `Toolchain/frontend/npm` 存放离线包。工具链另盘安装时，把 `CHENGYU_TOOLS` 设为工具链根目录。

在工程根目录执行单项构建。

```powershell
.\build.ps1 -Component Frontend
```

需要单独安装依赖或查验类型时，进入 `applications` 目录。下列命令按安装介质的默认布局取包。

```powershell
npm.cmd ci --offline --cache ..\..\Toolchain\frontend\npm --no-audit --no-fund
npm.cmd run typecheck
npm.cmd run build
```

营业服务将 `dist` 作为站点根目录。随站交付整个目录，包括 `resources`、`legacy` 和站标。更新后重新打开工作台，让已经打开的柜台切换到新的页面资源。

## 联调

先启动营业服务，再在本目录执行 `npm.cmd run dev`。开发服务将 `/api` 转至 `http://127.0.0.1:7610`。使用其他地址时，在启动开发服务前修改环境变量 `CY_STATION`。

| 路径 | 工作内容 |
| --- | --- |
| `src/shell` | 岗位选择、菜单、网点切换和快捷查找 |
| `src/views` | 收银、商品、会员、仓配、采购、线上订单、财务、报表与终端操作 |
| `src/core` | 接口、单据字段、数值换算、打印和导出 |
| `src/shared` | 查询选择器、工作表、弹窗、表单控件 |
| `public/legacy` | 经典应用的网页与脚本，打包时按原路径发布 |

柜台金额按营业币种的最小单位传递，数量按千分量传递。销售单、退款和收款联以回单币种为准。仓内单据在当前作业仓办理，跨仓调拨由收货仓接收。选择总部岗位后可在顶栏切换经营门店。
