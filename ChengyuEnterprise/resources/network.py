"""区域门店档案，按门店开业序号分配代码。"""

from infrastructure.runtime import STORE


def store(code, name, group, currency, zone, warehouse, number, address, format_name):
    return {
        'id':code,'name':'澄屿百货 · '+name,'region':group,'currency':currency,
        'zone':zone,'warehouse_id':warehouse,'accounting_no':number,'address':address,
        'format':format_name
    }


def branch(code, name, warehouse, address, style):
    return store('CN%02d'%code,name,'CN','CNY','Asia/Shanghai',warehouse,
                 310000+code,address,style)


DOMESTIC = [
    {**STORE,'accounting_no':310001,'address':'江湾路 105 号','format':'综合店'},
    branch(2,'松港店','WH02','松港大道 99 号','综合店'),
    branch(3,'清河里店','WH01','清河西街 116 弄','社区店'),
    branch(4,'梧桐店','WH01','山阴路 240 号','社区店'),
    branch(5,'南湖店','WH02','湖滨广场 1F','精品店'),
    branch(6,'景福建国店','WH02','建国路 71 号','旗舰店')
]


PACIFIC = [
    store('JP01','南港店','JP','JPY','Asia/Tokyo','WH03',550001,'南港北 2-10','综合店'),
    store('JP02','千里丘店','JP','JPY','Asia/Tokyo','WH03',550002,'千里丘 5-2','社区店'),
    store('JP03','梅桥店','JP','JPY','Asia/Tokyo','WH03',550003,'梅桥 1-6 西馆','精品店'),
    store('US01','海港店','US','USD','America/Los_Angeles','WH04',910001,'126 Harbor Way','综合店'),
    store('US02','榆树湾店','US','USD','America/Los_Angeles','WH04',910002,'43 Elm Bay Ave','社区店'),
    store('US03','西谷店','US','USD','America/Los_Angeles','WH04',910003,'715 West Valley Rd','旗舰店')
]


def retail_sites():
    result={}
    for item in DOMESTIC+PACIFIC:
        locale={'CN':'zh-CN','JP':'ja-JP','US':'en-US'}[item['region']]
        result[item['id']]={**item,'language':locale,'minor_units':0 if item['currency']=='JPY' else 2}
    return result
