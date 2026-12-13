"""会籍中心、营销排期与积分台的复核流程。"""
from workstation import case, button, text, row, field, cents


def choose_member(panel, key):
    area = panel.get_by_placeholder('会员姓名、编号、卡号或手机号')
    area.fill(key)
    panel.get_by_role('option').filter(has_text=key).first.click()


@case(17,8,'充值当日撤销','原渠道收支净额')
def reverse_topup(v):
    v.open_shift()
    who = 'M000001'
    path = 'members/' + who
    base = v.get(path)['balance']
    receipt = v.post(path+'/topup',method='card',amount=2500)
    v.post(path+'/wallet/'+receipt['id']+'/reverse',reason='顾客更换付款方式')
    after = v.get(path)['balance']
    if base != after:
        raise RuntimeError('原账号余额未恢复，请先核对储值撤销')
    v.goto('#/hq/members?id='+who+'&tab=wallet')
    button(v.d,'储值收支').click()
    cells = row(v.d,'银行卡').locator('td')
    cells.last.wait_for()
    actual = cents(cells.last.inner_text())
    v.compare(0,actual,'单位为分。银行卡行 '+str(cells.all_inner_texts()))


@case(18,8,'禁止转出积分的家庭成员','区分未设上限和零额度')
def family_allowance(v):
    group = v.post('households',owner_id='M000001',title='江湾店周家',shared=True)
    who = 'M000002'
    group = v.post('households/'+group['id']+'/join',member_id=who,allowance=0,relation='家人')
    member = next(item for item in group['members'] if item['member_id']==who)
    if member['allowance'] != 0:
        raise RuntimeError('家庭组没有登记零额度')
    v.goto('#/hq/members')
    button(v.page,'家庭组').click()
    field(v.d,'家庭组编号').fill(group['id'])
    button(v.d,'查询').click()
    limit = row(v.d,who).locator('td').nth(3).inner_text()
    valid = limit.replace(' ','') in ('0','0分','禁止转出','不可转出','禁止转赠','不可转赠')
    v.truth(valid,'0 分或禁止转出',limit,group['id']+' · '+who)
@case(19,8,'沿用门店档期','称重品必购量')
def copy_campaign(v):
    seed = v.post('promotions',name='果园周末',kind='minus',status='paused',
                  threshold=100,amount=50,
                  products=[{'sku':'P000003','relation':'required','qty_milli':1250}])
    v.goto('#/hq/campaigns?id='+seed['id'])
    button(v.d,'沿用创建').click()
    with v.page.expect_response(lambda r:'/api/promotions' in r.url and r.request.method=='POST') as response:
        button(v.d,'保存并暂停' if v.d.get_by_label('暂不启用').is_checked() else '发布活动').click()
    created = v.result(response.value)
    new_id = created['id']
    detail = v.get('promotions/'+new_id)
    line = next((r for r in detail['products'] if r['sku']=='P000003'),{})
    actual = line.get('qty_milli')
    row(v.d,'P000003').wait_for()
    v.compare(1250,actual,'单位为克。原单 '+seed['id']+'，新排期 '+new_id)
    v.post('promotions/'+new_id+'/status',status='paused',reason='陈列布置中')
