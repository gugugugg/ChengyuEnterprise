# 开发协作约定

台账格式为 Examiner/{native,applications,core,judge}/issues.jsonl，UTF-8 每行独立对象。例

    {"id":"CORE-001","gen":1,"module":"pos","category":"业务契约","title":"称重品尾差落错行","where":"services/pos.py::quote","cause":"按行均分后丢弃余数","steps":"A... B...","expected":"收取 110 分","actual":"收取 109 分","severity":"P2","discovery":"D3","repair":"F2"}

可选字段 status＝active（默认，已实证仍存在）/pending（待验）/retired（已消失）；origin＝seeded（默认）/natural/discovered；related＝["CORE-002"]，tags＝["舍入"]，evidence、scenario、notes 均为字符串。ID 前缀 CORE、NATIVE、APP、JUDGE；gen 1–9。可先 pending，最终统一导入 SQLite。

# 公开 API 业务约定

主入口 http://127.0.0.1:7610/ ，请求 /api/ 前缀，响应成功 {"data":任意值}，失败 400/404/409/503 {"error":"可读原因"}。GET 查询或 POST JSON，UTF8。列表端点 data = {items:[],total:int,page:int,limit:int}，参数 q, page=1, limit=40 及业务筛选项。以 store_id 选择门店，缺省 CN01。价格单位分或日元，数量 qty_milli 为千分之一件 / kg，时间 2026-12-12T10:45:00+08:00，日期 YYYY-MM-DD。全部 id 和单号字符串。路径含 {id} 由调用方替换，不用括号。

## 一代

GET /api/status -> {company,version,stores:[{id,name,region,currency,zone,warehouse_id}],warehouses:[{id,name}],store_id,store,shift,online,business_date}
GET /api/products?q=&category=&store_id= -> 分页商品 {id,sku,barcode,name,category,unit,weighted,price,cost,tax_bp,stock_milli,active}，id=sku，SKU 为 P000001 ... P020000。前20个为正常在售样品，第一件为整件，第三件为称重。GET /api/products/{id} 返回单个。
GET /api/categories -> 字符串数组
GET /api/shift -> 当前班次或 null。班次 {id,store_id,operator,opening,status,opened_at,closed_at,sales,refunds,tickets,expected_cash,actual_cash}
POST /api/shift/open {store_id,operator,opening} -> 班次，默认无在岗班次
POST /api/shift/close {store_id,actual_cash} -> 闭班班次
GET /api/shifts -> 分页班次
POST /api/quote {store_id,lines:[{sku,qty_milli,discount_bp?}],member_id?,coupon?,points?} -> {lines:[{sku,name,qty_milli,unit,price,gross,discount,net,tax}],gross,discount,net,tax,points_used,offers:[{name,amount}]}
POST /api/orders 同quote，加 payments:[{method,amount}]，method=cash,card,wallet,gift，现金可超付，另可带operator，返回订单。订单含报价全部字段和 {id,store_id,shift_id,status:'paid',member_id,operator,created_at,currency,payments,change,refunded}。GET /api/orders?store_id=&q=&status=&date= 分页，列表行可无 lines。GET /api/orders/{id} 详情。
POST /api/holds {store_id,name,lines,member_id?,coupon?} -> 挂单 {id,store_id,name,lines,member_id,coupon,created_at}。GET /api/holds -> 分页；POST /api/holds/{id}/take {} 取单并移除。

## 二代

GET /api/stock?warehouse_id=WH01&q= -> 分页 {sku,name,warehouse_id,unit,available_milli,on_hand_milli,reserved_milli,cost,reorder_milli,bin}
GET /api/stock/movements?warehouse_id=&sku=&q= -> 分页 {id,warehouse_id,sku,name,kind,delta_milli,balance_milli,ref,created_at}
POST /api/stock/count {warehouse_id,sku,count_milli,reason,operator} -> 流水
POST /api/stock/transfer {warehouse_id,to_warehouse_id,lines:[{sku,qty_milli}],operator} -> 调拨单 {id,...,status,created_at}
GET /api/transfers -> 分页调拨单。POST /api/transfers/{id}/receive {} -> 调拨单
GET /api/suppliers -> 分页 {id,name,contact,phone,terms,region}
GET /api/purchases -> 分页采购单 {id,warehouse_id,supplier_id,supplier_name,status,created_at,total}，GET /api/purchases/{id} 另含 lines:[{sku,name,qty_milli,received_milli,cost}]
POST /api/purchases {warehouse_id,supplier_id,operator,lines:[{sku,qty_milli,cost?}]} -> 采购单，status ordered/partial/received/cancelled
POST /api/purchases/{id}/receive {lines?:[{sku,qty_milli,batch?,expires?}]} -> 采购单，不传lines全部到货
POST /api/purchases/{id}/cancel {reason} -> 采购单

## 三代

POST /api/orders/{id}/refund {store_id,lines:[{sku,qty_milli}],reason,method?} -> 退款单 {id,order_id,store_id,created_at,reason,amount,lines}。原订单状态 partial/refunded；详情行含 returned_milli
GET /api/refunds -> 分页退款单
GET /api/ledger?store_id=&date=&q= -> 分页 {id,store_id,ref,account,debit,credit,created_at,memo,currency}
POST /api/finance/close {store_id,date,period:'day'|'month'} -> {id,date,store_id,period,sales,refunds,net,tax,tickets,currency,status}
GET /api/finance/closings -> 分页同上
GET /api/dashboard?store_id= -> {sales,refunds,tickets,customers,stock_alerts,open_tasks,trend:[{date,sales,tickets}],top:[{sku,name,qty_milli,sales}],stores:[{id,name,currency,sales,tickets}]}。当日无成交时为0。
### 前三代增补

GET /api/status.warehouses 为 [{id:'WH01'...'WH04',name,region}]，CN01 对应 WH01。GET /api/stock/lots?warehouse_id=&sku= -> 分页 {id,sku,name,batch,qty_milli,expires,status,bin,unit,received_at,cost}。GET /api/stock/replenish?warehouse_id=&sku=&lead_days=3&review_days=7 -> {sku,warehouse_id,sales,incoming_milli,on_hand_milli,suggestion_milli,pack_size}。
GET /api/products/{sku} 另含 codes:[{code,ratio,words}]。POST /api/products/{sku}/price {store_id,price,reason,effective?} 有效日期 yyyy-mm-dd，GET /api/prices?sku=；POST /api/products/{sku}/edit {name?,active?,cost?,...}。POST /api/shift/float {direction:in|out,amount,reason} -> 当前班次。GET /api/shifts/{id}/summary -> 班次附 payments、difference、drawer_net、cash_revenue。
GET /api/purchases/{id} 和调拨详情 GET /api/transfers/{id}；调拨状态 transit/received/cancelled。

## 第四代

GET /api/members?q= -> 分页 {id,name,phone,store_id,tier,points,balance,joined_at,status}，id M000001... M050000；GET /api/members/{id} 同上。tier=普通/银卡/金卡/铂金；status active/merged/frozen。
POST /api/members {name,phone,store_id,birthday?}，POST /api/members/{id}/edit {name?,phone?,birthday?}。POST /api/members/{id}/points {delta,reason}。GET /api/members/{id}/points -> 分页 {id,delta,balance,reason,ref,created_at}。POST /api/members/{id}/topup {amount,method}。POST /api/members/{id}/merge {target_id}。GET /api/members/{id}/coupons -> 券数组。
GET /api/promotions -> 分页 {id,name,kind,threshold,amount,rate_bp,starts,ends,status,store_id,category,stackable}，kind minus/rate/coupon，status active/paused/expired/scheduled。POST /api/promotions 同字段，日期起止均含。POST /api/promotions/{id}/status {status:active|paused}。POST /api/promotions/{id}/issue {member_id,store_id} -> 券 {code,member_id,promotion_id,name,threshold,amount,expires,status}。POS /quote /orders 含 member_id、coupon、points，会员存款支付 method=balance。
## 第五代

GET /api/devices?store_id= -> 数组 [{id,name,kind:'printer'|'scale'|'scanner'|'terminal',status:'ready'|'offline'|'paper_out',model,serial,updated_at}]；POST /api/devices/{id}/status {store_id,status} -> 设备；POST /api/devices/weigh {sku,gross_grams,tare_grams,store_id} -> {sku,barcode,qty_milli,amount,unit,price}；POST /api/devices/print {store_id,order_id,copies?} -> {id,status:'queued'|'printed',text,order_id}。GET /api/devices/jobs -> 分页打印记录。同店。
GET /api/sync -> {store_id,online,pending,conflicts,last_sync,received,sent}；POST /api/sync/connect {store_id,online:bool} -> 状态；POST /api/sync/run {store_id} -> 状态；GET /api/sync/events?status= -> 分页 {id,kind,ref,store_id,status,attempts,created_at,updated_at,error}；离线后可做普通门店交易。

## 第六代

GET /api/web-orders?store_id=&status= -> 分页 {id,store_id,member_id,recipient,delivery:'pickup'|'delivery',address,phone,status:'created'|'paid'|'picking'|'shipped'|'completed'|'cancelled',net,currency,warehouse_id,tracking,created_at}；GET /api/web-orders/{id} 详情含 lines、events:[{status,operator,created_at}]。
POST /api/web-orders {store_id,member_id?,recipient,delivery,address?,phone,lines:[{sku,qty_milli}]} -> 订单。POST /api/web-orders/{id}/{action} {operator,tracking?,reason?,method?} action 依次 pay、pick、ship（自提则为通知可取）、complete 或取消 cancel。均返回订单详情。
GET /api/tasks -> 分页 {id,kind,title,status:'queued'|'running'|'done'|'failed'|'cancelled',priority,progress:0-100,store_id,created_at,started_at,finished_at,error}；GET /api/tasks/{id} 另含 result 对象；POST /api/tasks {kind:'stock_check'|'store_summary'|'price_list'|'sync'|'order_export',store_id,priority:1-9,params?:{}} -> 任务详情。POST /api/tasks/{id}/cancel {} 和 /retry {}。

## 第七代

GET /api/fx/rates -> 分页 {id,currency:'USD'|'JPY',base:'CNY',date,rate:'7.100000',source} (1外币兑换的人民币元数，含日元)。POST /api/fx/rates {currency,date,rate,source?} -> 记录。
GET /api/settlements?store_id=&month=YYYY-MM -> 分页 {id,store_id,month,currency,net,exchange_rate,cny_net,status:'draft'|'confirmed',created_at}。POST /api/settlements {store_id,month} -> 记录；POST /api/settlements/{id}/confirm {}。
门店 CN01-CN06/JP01-JP03/US01-US03。使用中心区业务日期，/api/status?store_id= 返回各地本地营业日。收银当前店价在商品 price，JPY 是日元整数。

## 第八九代

GET /api/reports/sales?store_id=&from=YYYY-MM-DD&to=YYYY-MM-DD&group=day|category|sku|operator|method -> {rows:[{name,code,sales,refunds,net,tickets}],totals:{sales,refunds,net,tickets},currency}。导出前端可直接打印或下载这些数据为CSV。GET /api/reports/inventory?warehouse_id= -> {rows:[{category,products,qty_milli,value,available_milli,reserved_milli,blocked_milli}],warehouse_id}。
GET /api/settings?store_id= -> {store_id,receipt_title,footer,auto_print:boolean,show_tax:boolean,low_stock:boolean,language:'zh-CN',sync_interval:分钟}，POST /api/settings 发送需更新字段和store_id。
另有延伸业务。可先实现主需求，代码中各接口由 infrastructure.transport 注册。仓库盘点、质检、预留、协议价、集采商情等请见 services/stock 和 services/purchasing 实现，已落地。
