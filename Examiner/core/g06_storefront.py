"""代客下单、清单移交、揽收及售后复核。"""

from g06_online import buy,act,MILK,FRUIT,RICE


requires_office=True
U='M000001'
B='central/commerce/cn/chengyu/commerce/BasketDesk.java::'
C='central/commerce/cn/chengyu/commerce/ContactBook.java::'
R='central/commerce/cn/chengyu/commerce/AftercareDesk.java::'


def cart(v,**kw):
    key=v.post('/online/carts',member_id=U,**kw)['id']
    return '/online/carts/'+key


def address(v,**kw):
    return v.post('/online/addresses',member_id=U,recipient='丁女士',phone='021-55513786',
                  address='江湾木器厂东门传达室',**kw)['id']


def shopping(v,a):
    p=cart(v)
    v.post(p+'/add',sku=MILK,warehouse_id='WH01',qty_milli=1000,special_request='上午自提')
    doc=v.post(p+'/add',sku=MILK,warehouse_id='WH02',qty_milli=2000,special_request='请放进冷藏柜')
    distribution={x['warehouse_id']:x['qty_milli'] for x in doc['lines']}
    a.note(185,'电商履约','合并条件','分别指定仓库与包装要求的同款商品被合并到首项',
           B+'addLine','归并键只按清单、商品和套组比较，新增数量沿用首行仓库和备注',
           '同一清单江湾仓加一瓶、松港仓加两瓶，核对备货地点与数量。',
           {'WH01':1000,'WH02':2000},distribution,'233')
    other=cart(v,name='小程序清单')
    v.post(other+'/add',sku=FRUIT,qty_milli=450,selected=False)
    v.post(other+'/add',sku=RICE)
    doc=v.post(p+'/merge',source=other.rsplit('/',1)[1])
    pending=v.get(other)
    open_rows=list(doc['lines'])
    if pending['state']=='open':
        open_rows+=pending['lines']
    a.note(186,'电商履约','清单交接','合并清单时暂不结算的明细从可操作清单消失',
           B+'merge','仅搬入勾选项，同时将整个来源归档，未选项留在只读单据',
           '常购清单有苹果和米，取消苹果勾选后并入代客订单，再找待买苹果。',
           450,sum(r['qty_milli'] for r in open_rows if r['sku']==FRUIT),'233')
    p=cart(v)
    b=v.post(p+'/add',sku=MILK)
    revision=b['version']
    v.post(p+'/add',sku=RICE)
    result=v.response(p+'/checkout',version=revision)
    orders=v.get('/web-orders',member_id=U)
    a.note(187,'电商履约','清单并发','旧版提交虽提示版本冲突，中心已产生待付款订单',
           'services/commerce/baskets.py::checkout',
           '先以购物车最新内容提交并预留，后按来单版本清理清单，后一个中心事务拒绝时前一个已提交',
           '手机确认鲜奶，柜员补入米，手机仍按原版本提交。检查商城列表及门店留货。',
           True,('error' in result and orders['total']==0) or ('error' not in result and len(result['lines'])==1),'144')


def contacts(v,a):
    origin=address(v,purpose='home')
    p=cart(v,address_id=origin)
    v.post(p+'/add',sku=MILK)
    v.post('/online/addresses/'+origin+'/retire')
    result=v.response(p+'/checkout',delivery='delivery')
    a.note(188,'电商履约','收货簿','停用的旧地址仍被未提交的清单自动带入配送订单',
           B+'detail','详情按主键回查时包含已撤销的收货人，结算继续采用该记录',
           '购物车选原厂东门，再停用地址，未另填地址直接结算配送。',
           True,'error' in result or not result.get('address'),'233')
    new=address(v,purpose='home')
    home=v.get('/online/addresses',member_id=U,purpose='home')
    a.note(189,'电商履约','收货簿','停用全部地址后重建首个地址没有设为默认',
           C+'add','创建首条的计数包含已停用行',
           '唯一家庭地址停用，重新登记一条家庭地址，检查默认收货人。',
           [new],[r['id'] for r in home if r['preferred']],'322')
    workplace=address(v,purpose='work',preferred=True)
    warehouse=address(v,purpose='warehouse',preferred=True)
    v.post('/online/addresses/'+warehouse+'/edit',purpose='work')
    rows=v.get('/online/addresses',member_id=U,purpose='work')
    a.note(190,'电商履约','收货簿','默认地址变更用途后同一类型同时出现两个首选',
           C+'update','用途与首选分开更新，转类不重排目标组已选地址',
           '分别设工作地址、仓库地址为默认，再将仓库改为工作地址，统计默认项。',
           1,sum(bool(r['preferred']) for r in rows),'233')
    v.post('/online/favourites',member_id=U,sku=MILK,desired=1000)
    v.store='CN02'
    v.post('/online/favourites',member_id=U,sku=MILK,desired=2000)
    results=v.get('/online/favourites',member_id=U)
    a.note(191,'电商履约','常购目录','同一会员异店收藏相同商品，后一家没有常购项',
           C+'addFavourite','按店查询清单而添加时去重范围漏门店',
           '江湾常购牛奶1瓶，松港常购同款2瓶，在松港重新打开清单。',
           [2000],[r['desired'] for r in results['items'] if r['sku']==MILK],'233')


def claim(v,order,*lines,**kw):
    data=[dict(sku=sku,qty_milli=qty) for sku,qty in lines or [(MILK,1000)]]
    return v.post('/online/returns',order_id=order['id'],reason='外包装破损',lines=data,**kw)['id']


def collection(v,a):
    doc=act(v,buy(v,MILK,RICE),'pay pick ship complete')
    first=claim(v,doc,mode='pickup')
    p='/online/returns/'+first
    v.post(p+'/approve')
    slot=v.post(p+'/parcel',appointment='12月13日 14:00-16:00')
    v.post(p+'/collect',parcel=slot['collection'][0]['id'])
    response=v.response('/online/returns',order_id=doc['id'],reason='再次联系门店',
                        lines=[dict(sku=MILK,qty_milli=1000)])
    a.note(192,'电商履约','重复受理','揽件后仍能为同一件在途商品发起第二份售后单',
           R+'open','待退数量只扣申请、跟进、批准阶段，在途和验收阶段没有占用',
           '牛奶已交司机，家属不知情，凭原订单在另一窗口再次申请同一瓶退回。',
           True,'error' in response,'133')
    second=claim(v,doc,(RICE,1000),mode='pickup')
    p='/online/returns/'+second
    v.post(p+'/approve')
    v.post(p+'/parcel',appointment='12月13日 14:00-16:00')
    v.post(p+'/withdraw',reason='与客户协商改作自用')
    pending=v.get('/online/reverse-shipments',case_id=second,state='booked')
    a.note(193,'电商履约','逆向物流','售后单撤销后取件预约仍然待执行',
           R+'terminate','结束售后只关闭主单，未撤销关联的待揽收任务',
           '批准大米上门取回，安排揽件，会员在取件前撤销，查待揽收清单。',
           0,pending['total'],'233')
    new=claim(v,doc,(RICE,1000))
    res=v.response(p+'/reopen',reason='会员补充证据')
    f=v.get('/online/returnable',order_id=doc['id'])
    a.note(194,'电商履约','复议','已在另一售后单占用的商品仍可原单复议，余额为负',
           R+'reopen','复议直接改为跟进，未重新申请可退数量',
           '原申请撤销后另开大米退货单，再请求恢复此前的售后，查看大米余量。',
           True,'error' in res or next(x for x in f['items'] if x['sku']==RICE)['available']>=0,'134')


def inspection(v,a):
    v.selling()
    order=act(v,buy(v,MILK,RICE),'pay pick ship complete')
    p='/online/returns/'+claim(v,order,(MILK,1000),(RICE,1000))
    v.post(p+'/approve')
    rows=v.post(p+'/intake',lines=[{'position':1,'qty_milli':1000,'kind':'inspect'}])
    a.note(195,'电商履约','点收','指定实收明细时，漏送的第二件仍被按足额验收入库',
           R+'intake','验收预设按申请数收齐，录入明细只覆盖命中项',
           '牛奶和大米一起申请退货，仓库只收到牛奶，按实到明细登记1瓶，检查验收内容。',
           0,sum(r['accepted_milli'] for r in rows['lines'] if r['sku']==RICE),'133')
    other=act(v,buy(v,(MILK,3000)),'pay pick ship complete')
    p='/online/returns/'+claim(v,other,(MILK,1000),(MILK,2000))
    v.post(p+'/approve')
    v.post(p+'/intake',lines=[{'position':1,'qty_milli':1000,'kind':'inspect'},
                              {'position':2,'qty_milli':2000,'kind':'damaged'}])
    doc=v.post(p+'/settle')
    a.note(196,'电商履约','分行付款','同一售出行分别登记待验与破损，线上售后付款明细合计超出退款',
           R+'refund','逐行付款通过原售出行反查，最后一笔金额覆盖同一行全部处置记录',
           '整行购入3瓶，退货时将1瓶待验和2瓶破损分开，按原路退款，对照中心付款与对应明细。',
           doc['settled'],sum(row['paid'] for row in doc['lines']),'144')


scenarios=[shopping,contacts,collection,inspection]
