"""积分兑礼台，支持到店即领与柜台预约留货。"""

from infrastructure.runtime import BusinessError
from infrastructure.transport import get,post
from services.membership import points,profiles
from services.stock import reservations


def find(ctx,key):
    return ctx.one(
        '''SELECT a.*,i.unit,i.name AS product FROM club_award a JOIN item i USING(sku)
           WHERE a.id=?''',(key,),missing='兑换品不存在')


@get('/awards')
def available(ctx):
    sql='''SELECT a.*,i.name AS product,i.unit FROM club_award a JOIN item i USING(sku)
           WHERE store_id=?'''
    args=[ctx.store_id]
    if ctx.data.get('all')!='1':
        sql+=' AND a.enabled=1 AND a.starts<=? AND a.ends>=? AND a.stock>0'
        args.extend([ctx.today,ctx.today])
    return ctx.page(sql,args,order='a.required,a.id')


@post('/awards')
def create(ctx):
    name,sku,cost,stock,ends=ctx.fields('name','sku','required','stock','ends')
    if int(cost)<=0 or int(stock)<=0:
        raise BusinessError('请设置积分和可兑换份数')
    key=ctx.serial('AW')
    ctx.db.execute(
        '''INSERT INTO club_award(id,name,sku,required,extra,qty_milli,starts,ends,stock,
           limit_per_member,store_id,enabled) VALUES(?,?,?,?,?,?,?,?,?,?,?,1)''',
        (key,name,sku,cost,int(ctx.data.get('extra',0)),int(ctx.data.get('qty_milli',1000)),
         ctx.data.get('starts',ctx.today),ends,stock,ctx.data.get('limit_per_member'),ctx.store_id))
    return find(ctx,key)


def redemption(ctx,key):
    return ctx.one(
        '''SELECT t.*,a.name,a.sku,c.name AS customer FROM award_ticket t
           JOIN club_award a ON t.award=a.id JOIN customer c ON t.member_id=c.id WHERE t.id=?''',
        (key,),missing='兑换单不存在')


@post('/awards/<key>/redeem')
def redeem(ctx,key):
    member_id,=ctx.fields('member_id')
    profiles.member(ctx,member_id,active=True)
    award=find(ctx,key)
    pieces=int(ctx.data.get('pieces',1))
    if not award['enabled'] or not award['starts']<=ctx.today<=award['ends']:
        raise BusinessError('不在兑换期')
    if pieces<1 or award['stock']<pieces:
        raise BusinessError('请检查可兑份数')
    limit=award['limit_per_member']
    if limit:
        prior=ctx.value(
            """SELECT COUNT(*) FROM award_ticket WHERE award=? AND member_id=? AND status!='cancelled'""",
            (key,member_id))
        if prior+pieces>limit:
            raise BusinessError('超过该会员可兑份数')
    ref=ctx.serial('AT')
    wh=ctx.store['warehouse_id']
    hold=reservations.create(ctx,wh,award['sku'],pieces*award['qty_milli'],'club',ref)
    cost=award['required']*pieces
    points.award(ctx,member_id,-cost,'redeem',ref,award['name'])
    ctx.db.execute('UPDATE club_award SET stock=stock-? WHERE id=?',(pieces,key))
    ctx.db.execute(
        '''INSERT INTO award_ticket(id,award,member_id,pieces,points,extra,movement,status,
           created_at,operator,warehouse) VALUES(?,?,?,?,?,?,?,'reserved',?,?,?)''',
        (ref,key,member_id,pieces,cost,award['extra']*pieces,hold['id'],ctx.now,
         ctx.data.get('operator','会籍部'),wh))
    if ctx.data.get('take_now'):
        return take(ctx,ref)
    return redemption(ctx,ref)


@post('/redemptions/<key>/take')
def take(ctx,key):
    row=redemption(ctx,key)
    if row['status']!='reserved':
        raise BusinessError('请使用有效的预约单')
    if row['extra'] != int(ctx.data.get('amount',0)):
        raise BusinessError('请收齐兑礼补差款')
    reservations.draw(ctx,row['movement'],kind='award')
    ctx.db.execute("UPDATE award_ticket SET status='completed',completed=? WHERE id=?",(ctx.now,key))
    return redemption(ctx,key)


@post('/redemptions/<key>/cancel')
def cancel(ctx,key):
    row=redemption(ctx,key)
    if row['status']!='reserved':
        raise BusinessError('兑换单已结束')
    reservations.release(ctx,row['movement'])
    points.award(ctx,row['member_id'],row['points'],'cancel-award',key,'取消预约返积分')
    ctx.db.execute('UPDATE club_award SET stock=stock+1 WHERE id=?',(row['award'],))
    ctx.db.execute("UPDATE award_ticket SET status='cancelled',completed=? WHERE id=?",(ctx.now,key))
    return redemption(ctx,key)


@get('/members/<key>/redemptions')
def list_orders(ctx,key):
    return ctx.page(
        '''SELECT t.*,a.name,a.sku FROM award_ticket t JOIN club_award a ON t.award=a.id
           WHERE t.member_id=?''',(key,),order='t.created_at DESC,t.id DESC')
