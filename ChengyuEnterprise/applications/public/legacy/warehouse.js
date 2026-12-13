/* 采购、库内数量调整及仓别调拨。
 * 账务站使用仓编号，柜台主档以所属门店取价。
 */
(function (D, M) {
    'use strict';
    var id = D.id;
    var el = D.el;
    var append = D.append;
    var button = D.button;
    var qty = D.units;
    var money = D.money;
    var store;
    var stores;
    var warehouse;
    var warehouses;
    var current = 'stock';
    var view;
    var page = 1;
    var pageRequest;
    var locations = {};
    var kinds = {
        opening: '期初',
        sale: '销售',
        purchase: '采购',
        receipt: '收货',
        refund: '退货',
        count: '盘点',
        transfer_in: '调入',
        transfer_out: '调出',
        reserve: '预占',
        release: '解占'
    };
    var labels = {
        ordered: '已订货',
        partial: '部分到货',
        received: '已收货',
        cancelled: '已取消',
        sent: '已出库',
        transit: '在途',
        in_transit: '在途',
        shipped: '已发运'
    };

    function operator() {
        return id('operator').value.trim();
    }

    function requireClerk() {
        if (operator()) {
            localStorage.setItem('wh.clerk', operator());
            return true;
        }
        D.note('请在经办栏填写工号或姓名', true);
        id('operator').focus();
        return false;
    }

    function depotName(key) {
        return locations[key] || key;
    }

    function statusLabel(row) {
        return labels[row.status] || row.status;
    }

    function priceAt(value) {
        return money(value, store.currency);
    }

    function stamp(row) {
        return D.stamp(row.created_at);
    }

    /*
     * 交接联用横纸。复写联放最底下时记得翻过来，蓝面朝下。
     *
     * 仓办说这条要留着。上次培训拿的还是三联纸，有人问为什么要翻，
     * 老葛从铁皮柜里端出一整箱放到投影仪上，膝盖还把插头碰掉了。
     * 后半场培训没有投影，大家也记住了要翻。
     */
    function printList() {
        var page = el('div');
        var copy = id('list').querySelector('table');
        if (!copy) return;
        var count = copy.querySelectorAll('tbody tr').length;
        append(page, [
            el('h2', '', view.name),
            el('p', '', depotName(warehouse) + '　经办 ' + operator() + '　' + count + ' 行'),
            copy.cloneNode(true)
        ]);
        D.print(page);
    }

    function movements(item) {
        var params = {sku: item.sku, warehouse_id: warehouse};
        D.popupList(item.name + ' · 出入库记录', 'stock/movements', params, movementColumns);
    }

    function lots(item) {
        D.popupList(item.name + ' · 库存批次', 'stock/lots', {
            warehouse_id: warehouse,
            sku: item.sku
        }, [
            {name: '批号', key: 'batch'},
            {name: '货位', key: 'bin'},
            {name: '收货日', value: function (r) { return D.stamp(r.received_at); }},
            {name: '到期日', value: function (r) { return r.expires || '长期'; }},
            {name: '数量', numeric: true, value: function (r) { return qty(r.qty_milli); }},
            {name: '进价', numeric: true, value: function (r) { return priceAt(r.cost); }},
            {name: '状态', value: function (r) {
                var words = {available: '可售', active: '正常', expired: '到期', held: '留置', empty: '用完'};
                return words[r.status] || r.status;
            }}
        ]);
    }

    function replenish(item) {
        var lead = D.amount('3', '1');
        var review = D.amount('7', '1');
        var result = el('div', 'summary-box');
        var controls = append(el('div', 'form-list'), [
            el('p', '', item.name + '　' + item.sku),
            D.field('供货期 / 天', lead),
            D.field('复核期 / 天', review),
            result
        ]);
        function calculate(done) {
            D.get('stock/replenish', {
                warehouse_id: warehouse,
                sku: item.sku,
                lead_days: lead.value,
                review_days: review.value
            }, function (plan) {
                append(D.clear(result), [
                    el('p', '', '现存 ' + qty(plan.on_hand_milli) + '　待收 ' + qty(plan.incoming_milli)),
                    el('p', '', '采购包装 ' + plan.pack_size + ' ' + item.unit),
                    el('p', 'total', '补货建议 ' + qty(plan.suggestion_milli) + ' ' + item.unit)
                ]);
                done();
            }, done);
        }
        D.open('补货测算', controls, '测算', calculate);
        calculate(function (err) { if (err) D.note(err, true); });
    }

    function count(item) {
        if (!requireClerk()) return;
        var physical = D.amount(qty(item.available_milli), '0.001');
        var reason = D.select([
            {id: '日常盘点', name: '日常盘点'},
            {id: '存货报损', name: '存货报损'},
            {id: '存货盘盈', name: '存货盘盈'},
            {id: '期末清盘', name: '期末清盘'}
        ]);
        var note = D.input();
        note.placeholder = '可填写库区或交接单据号';
        var gap = el('b');
        var card = append(el('div', 'form-list'), [
            el('p', '', item.name + '　' + item.sku + '　' + item.bin),
            D.field('账面数量', el('span', '', qty(item.on_hand_milli))),
            D.field('实盘数量', physical),
            D.field('差异', gap),
            D.field('盘点原因', reason),
            D.field('说明', note)
        ]);
        physical.oninput = function () {
            gap.textContent = qty(D.qty(physical) - item.on_hand_milli) + ' ' + item.unit;
        };
        physical.oninput();
        D.open('盘点录入', card, '入账', function (failed) {
            var payload = {
                warehouse_id: warehouse,
                sku: item.sku,
                count_milli: D.qty(physical),
                operator: operator(),
                reason: [reason.value, note.value.trim()].join(' ').trim()
            };
            D.post('stock/count', payload, function (movement) {
                D.close();
                D.note('已盘点　' + item.name + '　账面结余 ' + qty(movement.balance_milli));
                load(page);
            }, failed);
        });
    }

    function startTransfer() {
        if (!requireClerk()) return;
        var other = warehouses.filter(function (w) { return w.id !== warehouse; });
        if (!other.length) return D.note('没有其他仓可供调入', true);
        var target = D.select(other);
        var picker = M.editor(warehouse, false, store.currency);
        var header = append(el('div', 'doc-head'), [
            el('b', '', '调出 ' + depotName(warehouse)),
            D.field('调入', target),
            el('span', '', '经办 ' + operator())
        ]);
        D.open('调拨出库', [header, picker.body], '开单出库', function (failed) {
            var lines = picker.lines();
            if (!lines.length) return failed('调拨单尚无商品');
            D.post('stock/transfer', {
                warehouse_id: warehouse,
                to_warehouse_id: target.value,
                operator: operator(),
                lines: lines
            }, function (order) {
                D.close();
                choose('transfers');
                D.note('调拨单 ' + order.id + ' 已出库');
            }, failed);
        }, true);
    }

    function receiveTransfer(r) {
        if (!requireClerk()) return;
        var lines = r.lines || [];
        var table = D.grid([
            {name: '货号', key: 'sku'},
            {name: '数量', numeric: true, value: function (row) { return qty(row.qty_milli); }}
        ], lines);
        var text = depotName(r.warehouse_id) + '　调入　' + depotName(r.to_warehouse_id);
        var body = [el('p', '', text), el('p', '', '调拨单 ' + r.id + '　经办 ' + operator())];
        if (lines.length) body.push(append(el('div', 'frame'), table));
        D.open('调拨入库', body, '签收入库', function (failed) {
            D.post('transfers/' + D.encode(r.id) + '/receive', {operator: operator()}, function () {
                D.close();
                D.note('调拨单 ' + r.id + ' 已收货');
                load(page);
            }, failed);
        });
    }

    function startPurchase() {
        if (!requireClerk()) return;
        var editor = M.editor(store.id, true, store.currency);
        var supplier = D.select([]);
        var name = D.input('');
        name.placeholder = '查找供货单位';
        var finder = button('查单位', search);
        var heading = append(el('div', 'doc-head'), [
            name, finder,
            D.field('供货单位', supplier),
            el('span', '', '入库 ' + depotName(warehouse))
        ]);
        function search() {
            D.get('suppliers', {q: name.value.trim(), limit: 80}, function (list) {
                D.options(supplier, list.items);
                if (!list.items.length) D.note('请核对供货单位名称');
            });
        }
        name.onkeydown = function (event) {
            if (event.key === 'Enter') {
                event.preventDefault();
                search();
            }
        };
        supplier.required = true;
        D.open('采购开单', [heading, editor.body], '确认订货', function (failed) {
            var lines = editor.lines();
            if (!lines.length) return failed('请至少加入一个品种');
            var params = {
                warehouse_id: warehouse,
                supplier_id: supplier.value,
                operator: operator(),
                lines: lines
            };
            D.post('purchases', params, function (order) {
                D.close();
                choose('purchases');
                D.note('已开单　' + order.id);
            }, failed);
        }, true);
        search();
    }

    function purchase(row, receive) {
        D.get('purchases/' + D.encode(row.id), {}, function (order) {
            function register() {
                M.receive(order, function (result) {
                    D.note('收货完成　' + result.id);
                    load(page);
                });
            }
            if (receive) register();
            else M.detail(order, store.currency, register);
        });
    }

    function cancel(row) {
        var reason = D.input('');
        reason.required = true;
        D.open('取消采购', [
            el('p', '', row.supplier_name + '　' + row.id),
            D.field('取消原因', reason)
        ], '取消采购单', function (failed) {
            D.post('purchases/' + D.encode(row.id) + '/cancel', {reason: reason.value.trim()}, function () {
                D.close();
                load(page);
            }, failed);
        });
    }

    function actions(item) {
        var operations = [button('明细', function () { purchase(item); })];
        if (item.status === 'ordered' || item.status === 'partial') {
            operations.push(button('收货', function () { purchase(item, true); }));
        }
        if (item.status === 'ordered') operations.push(button('取消', function () { cancel(item); }));
        return operations;
    }

    function transferAction(item) {
        if (item.status === 'received' || item.status === 'cancelled') return statusLabel(item);
        if (item.to_warehouse_id !== warehouse) return '待对方签收';
        return button('收货', function () { receiveTransfer(item); });
    }

    var movementColumns = [
        {name: '时间', value: stamp},
        {name: '品名 / 货号', value: D.name},
        {name: '业务', value: function (r) { return kinds[r.kind] || r.kind; }},
        {name: '变动', numeric: true, value: function (r) { return M.sign(r.delta_milli); }},
        {name: '结存', numeric: true, value: function (r) { return qty(r.balance_milli); }},
        {name: '关联单号', key: 'ref'}
    ];

    var views = {
        stock: {
            name: '库存余额',
            path: 'stock',
            prompt: '货号或品名',
            help: '盘点以实物结存为准，预占的商品也在实物范围内。',
            cols: [
                {name: '品名 / 货号', value: D.name},
                {name: '货位', key: 'bin'},
                {name: '单位', key: 'unit'},
                {name: '结存', numeric: true, value: function (r) { return qty(r.on_hand_milli); }},
                {name: '预占', numeric: true, value: function (r) { return qty(r.reserved_milli); }},
                {name: '可用', numeric: true, value: function (r) {
                    var style = r.available_milli < r.reorder_milli ? 'issue' : '';
                    return el('b', style, qty(r.available_milli));
                }},
                {name: '补货点', numeric: true, value: function (r) { return qty(r.reorder_milli); }},
                {name: '进价', numeric: true, value: function (r) { return priceAt(r.cost); }},
                {name: '操作', value: function (r) {
                    return [
                        button('盘点', function () { count(r); }),
                        button('流水', function () { movements(r); }),
                        button('批次', function () { lots(r); }),
                        button('补货', function () { replenish(r); })
                    ];
                }}
            ]
        },
        movement: {
            name: '出入库记录',
            path: 'stock/movements',
            prompt: '货号或单号',
            help: '正数为调增，负数为调减。可按货号查看连续结存。',
            cols: movementColumns
        },
        purchases: {
            name: '采购收货',
            path: 'purchases',
            prompt: '采购单号',
            help: '分批到货时仅填写本次实收数量，未到货的行填 0。',
            cols: [
                {name: '采购单号', key: 'id'},
                {name: '供货单位', key: 'supplier_name'},
                {name: '订购日期', value: stamp},
                {name: '金额', numeric: true, value: function (r) { return priceAt(r.total); }},
                {name: '状态', value: statusLabel},
                {name: '操作', value: actions}
            ]
        },
        transfers: {
            name: '调拨登记',
            path: 'transfers',
            prompt: '调拨单号',
            help: '调出仓确认后，在调入仓选择对应单据签收。',
            cols: [
                {name: '调拨单号', key: 'id'},
                {name: '调出', value: function (r) { return depotName(r.warehouse_id); }},
                {name: '调入', value: function (r) { return depotName(r.to_warehouse_id); }},
                {name: '开单日期', value: stamp},
                {name: '状态', value: statusLabel},
                {name: '操作', value: transferAction}
            ]
        },
        suppliers: {
            name: '往来单位',
            path: 'suppliers',
            prompt: '供货单位名或编号',
            help: '采购单可以根据往来单位名称开具。',
            cols: [
                {name: '编号', key: 'id'},
                {name: '单位名称', key: 'name'},
                {name: '地区', key: 'region'},
                {name: '联系人', key: 'contact'},
                {name: '电话', key: 'phone'},
                {name: '结算条款', key: 'terms'}
            ]
        }
    };

    function load(n) {
        var criteria = {page: n, limit: 40, q: id('keyword').value.trim()};
        if (current !== 'suppliers') criteria.warehouse_id = warehouse;
        page = n;
        if (pageRequest) pageRequest.abort();
        pageRequest = D.get(view.path, criteria, function (list) {
            D.putGrid('list', view.cols, list, load);
        });
    }

    function choose(key) {
        current = key;
        view = views[key];
        document.querySelectorAll('[data-view]').forEach(function (tab) {
            tab.setAttribute('aria-pressed', String(tab.dataset.view === key));
        });
        id('keyword').value = '';
        id('keyword').placeholder = view.prompt;
        D.text('help', view.help);
        load(1);
    }

    function setWarehouse() {
        warehouse = id('depot').value;
        store = stores.filter(function (s) { return s.warehouse_id === warehouse; })[0] || D.store();
        D.text('location', depotName(warehouse) + '　' + store.currency);
        sessionStorage.setItem('wh.depot', warehouse);
        choose(current);
    }

    id('depot').onchange = setWarehouse;
    id('operator').value = localStorage.getItem('wh.clerk') || '';
    id('find').onsubmit = function (e) {
        e.preventDefault();
        load(1);
    };
    id('reload').onclick = function () { load(page); };
    id('new-transfer').onclick = startTransfer;
    id('new-purchase').onclick = startPurchase;
    id('print').onclick = printList;
    document.querySelectorAll('[data-view]').forEach(function (tab) {
        tab.onclick = function () { choose(tab.dataset.view); };
    });
    D.keymap({
        F2: function () { id('keyword').select(); },
        F4: startPurchase,
        F6: startTransfer
    });
    D.connect(function (status, selected) {
        warehouses = status.warehouses;
        stores = status.stores;
        warehouses.forEach(function (w) { locations[w.id] = w.name; });
        var location = sessionStorage.getItem('wh.depot') || selected.warehouse_id;
        D.options(id('depot'), warehouses, location);
        setWarehouse();
    });
}(Desk, Materials));
