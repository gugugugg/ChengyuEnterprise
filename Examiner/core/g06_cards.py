"""纸面作业卡移交异地处理台。"""

from g06_dispatch import job,manual,terminal

uses_scheduler=True


def old_version(v,a):
    finished=job(v,'price_list',lane='night',params={'sku':'P000002'})
    manual(v)
    terminal(v,finished)
    pending=job(v,'stock_check',lane='night')
    copy=v.get('/work/handover-file',lane='night',edition='WQ97')
    records=v.post('/work/handovers/preview',edition='WQ97',content=copy['content'])['rows']
    selected=[r['data']['kind'] for r in records if r['action']=='take']
    a.note(164,'收购兼容','同名不同义','旧式交接台反选已办作业并漏掉待办',
           'services/work/interchange.py::read_fields','旧 WQ97 的 1 表示待办，读取时套用现行完成码 1',
           '价目表已领，库存检查尚未派发，生成旧式交班文件并预览移交名单。',['stock_check'],selected,'234')


def preserve(v,a):
    raw='单号,门店,作业,通道,处理,经办,前项,说明\n0008,CN01,01,night,待办,马丽,,临时班\n0009,CN01,02,night,待办,马丽,0008,上一份签好再办\n'
    entered=v.post('/work/handovers',text=raw)
    child=v.get('/tasks/'+entered['rows'][1]['task'])
    a.note(165,'任务中心','主键转换','纸面编号去掉前导零导致前置作业关系失效',
           'services/work/interchange.py::convert_key','仅将单号转为整数再转回文本，未按原文与前项匹配',
           '登记0008及以0008为前提的0009，复查打印编号和依赖。',['0008',1],
           [entered['rows'][0]['reference'],len(child['dependencies'])],'233')


def reverse_order(v,a):
    raw='单号,门店,作业,通道,处理,经办,前项\nG20,CN01,02,night,待办,马丽,G10\nG10,CN01,01,night,待办,马丽,\n'
    result=v.post('/work/handovers',text=raw)
    work=v.get('/tasks/'+result['rows'][0]['task'])
    a.note(166,'任务中心','依赖顺序','抄表顺序倒排后前项编号在下一行时丢失',
           'services/work/interchange.py::receive','登记作业同时查找已读部分的前项，没有在表尾补全向前引用',
           '班组表按倒序导出，第二份作业在前，依赖的第一份在后，交接后核对。',1,
           len(work['dependencies']),'233',[165])


def remit(v,a):
    raw='单号,门店,作业,通道,处理,经办\nN201,CN02,01,night,待办,陈雪\n'
    loaded=v.post('/work/handovers',text=raw)
    report=v.get('/tasks/'+loaded['rows'][0]['task'])
    a.note(167,'任务中心','跨网点报送','异地交接台领取松港作业后错误查江湾营业额',
           'services/work/interchange.py::receive','预览保留报送店号，实际转任务时直接沿用交接员当前会话',
           '在江湾工作台代收松港门店的营业快报指令，检查任务的营业网点。','CN02',report['store_id'],'134',[140])


def old_note(v,a):
    file='单号,门店,作业,通道,处理,经办,说明\nCC-85,CN01,stock_check,night,待确认,李女士,转主管决定后再行登记\n'
    response=v.post('/work/handovers/preview',text=file)
    a.note(168,'任务中心','来源状态','合作方提供的待确认记录被直接计入待派发作业',
           'services/work/interchange.py::inspect','不在本地字典内的状态回落到普通待办，未进入人工复核',
           '代管柜台递交标为待确认的作业行，在交接预览中检查可立即派单数。',0,
           response['valid'],'233')


scenarios=[old_version,preserve,reverse_order,remit,old_note]
