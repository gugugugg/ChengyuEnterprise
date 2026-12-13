/* 集中售后柜台。跨店办理时售后单记录接待门店，引用原销售小票。 */
var AfterSales = (function (D) {
    'use strict';
    var el = D.el;
    var append = D.append;
    var button = D.button;
    var money = D.money;
    var units = D.units;

    var tenderName = {
        cash: '现金',
        card: '银行卡',
        gift: '储值卡',
        wallet: '移动支付',
        balance: '会员储值'
    };
    var reasonOptions = [
        '商品质量',
        '商品及规格不符',
        '重复购买',
        '少发或漏发',
        '顾客退货',
        '退差价重开',
        '其他'
    ];

    function detail(order, after) {
        var pane = el('div', 'stacked');
        var header = append(el('div', 'doc-head'), [
            el('b', '', order.id),
            el('span', '', D.stamp(order.created_at)),
            el('span', '', '柜员 ' + order.operator),
            el('span', '', '原店 ' + order.store_id),
            el('span', '', '会员 ' + (order.member_id || '无'))
        ]);
        var body = D.grid([
            {name: '商品', value: D.name},
            {name: '实售数', numeric: true, value: function (r) { return units(r.qty_milli); }},
            {name: '退货数', numeric: true, value: function (r) { return units(r.returned_milli || 0); }},
            {name: '单价', numeric: true, value: function (r) { return money(r.price, order.currency); }},
            {name: '让利', numeric: true, value: function (r) { return money(r.discount, order.currency); }},
            {name: '实收', numeric: true, value: function (r) { return money(r.net, order.currency); }},
            {name: '税额', numeric: true, value: function (r) { return money(r.tax, order.currency); }}
        ], order.lines);
        var pay = append(el('div', 'doc-head'), [el('b', '', '付款')]);
        order.payments.forEach(function (p) {
            var label = (tenderName[p.method] || p.method) + ' ' + money(p.amount, order.currency);
            pay.appendChild(el('span', '', label));
        });
        if (order.change) pay.appendChild(el('span', '', '找零 ' + money(order.change, order.currency)));
        var summary = el('div', 'document-total');
        append(summary, [
            el('span', '', '实收 ' + money(order.net, order.currency) + '　'),
            el('span', '', '已退 ' + money(order.refunded, order.currency) + '　'),
            el('b', '', '净额 ' + money(order.net - order.refunded, order.currency) + ' ' + order.currency)
        ]);
        append(pane, [header, append(el('div', 'frame'), body), pay, summary]);
        if (order.status === 'paid' || order.status === 'partial') {
            pane.appendChild(button('办理退货', function () { returnGoods(order, after); }));
        }
        D.open('销售单据', pane, '打印', function (done) {
            D.print(pane);
            done();
        }, true);
    }

    function returnGoods(order, success) {
        var rows = order.lines.filter(function (r) {
            return r.qty_milli > (r.returned_milli || 0);
        });
        if (!rows.length) return D.note('本小票无剩余可退数量');
        var reason = D.select(reasonOptions.map(function (s) { return {id: s}; }));
        var method = D.select([
            {id: '', name: '按原单处理'},
            {id: 'cash', name: '现金'},
            {id: 'card', name: '银行卡'},
            {id: 'wallet', name: '移动支付'}
        ]);
        var explanation = D.input();
        explanation.placeholder = '其他说明';
        var estimate = el('strong');
        var heading = append(el('div', 'doc-head'), [
            el('b', '', order.id),
            el('span', '', '原销售店 ' + order.store_id),
            el('span', '', '接待店 ' + D.store().name)
        ]);
        function refresh() {
            var expected = 0;
            rows.forEach(function (r) {
                var part = Math.round(r.net * D.qty(r.editor) / r.qty_milli);
                expected += part;
                r.subtotal.textContent = money(part, order.currency);
            });
            estimate.textContent = '预计退款 ' + money(expected, order.currency) + ' ' + order.currency;
        }
        function fill(whole) {
            rows.forEach(function (r) {
                r.editor.value = whole ? units(r.qty_milli - (r.returned_milli || 0)) : '0';
            });
            refresh();
        }
        rows.forEach(function (r) {
            var quantity = r.qty_milli - (r.returned_milli || 0);
            var box = D.amount('0', '0.001');
            box.max = units(quantity);
            box.className = 'col-qty';
            box.setAttribute('aria-label', r.name + ' 本次退货数');
            box.oninput = refresh;
            r.editor = box;
            r.subtotal = el('b');
        });
        var table = D.grid([
            {name: '商品', value: D.name},
            {name: '成交数', numeric: true, value: function (r) { return units(r.qty_milli); }},
            {name: '剩余可退', numeric: true, value: function (r) {
                return units(r.qty_milli - (r.returned_milli || 0));
            }},
            {name: '成交额', numeric: true, value: function (r) { return money(r.net, order.currency); }},
            {name: '本次退货数', numeric: true, key: 'editor'},
            {name: '估计金额', numeric: true, key: 'subtotal'}
        ], rows);
        var controls = append(el('div', 'doc-head'), [
            button('全部退回', function () { fill(true); }),
            button('重填', function () { fill(false); }),
            el('span', 'flex'),
            estimate
        ]);
        var foot = append(el('div', 'doc-head'), [
            D.field('退货原因', reason), explanation,
            D.field('退款方式', method)
        ]);
        var panel = append(el('div', 'stacked'), [
            heading, append(el('div', 'frame'), table), controls, foot
        ]);
        refresh();
        D.open('办理退货', panel, '确认退货', function (failed) {
            var lines = [];
            rows.forEach(function (r) {
                var n = D.qty(r.editor);
                if (n > 0) lines.push({sku: r.sku, qty_milli: n});
            });
            if (!lines.length) return failed('请指定要退回的商品数量');
            var form = {
                store_id: D.store().id,
                lines: lines,
                reason: [reason.value, explanation.value.trim()].join(' ').trim(),
                method: method.value || undefined
            };
            D.post('orders/' + D.encode(order.id) + '/refund', form, function (slip) {
                success(slip);
                refundSlip(slip);
            }, failed);
        }, true);
    }

    function refundSlip(slip) {
        var rows = (slip.lines || []).map(function (row) {
            return append(el('div', 'row'), [el('span', '', row.name || row.sku), units(row.qty_milli)]);
        });
        var note = append(el('div', 'slip'), [
            el('h3', '', '售后退货凭证'),
            el('p', '', '退货单 ' + slip.id),
            el('p', '', '原小票 ' + slip.order_id),
            el('p', '', '办理店 ' + slip.store_id),
            el('p', '', D.stamp(slip.created_at)),
            el('hr'), rows, el('hr'),
            el('p', '', slip.reason),
            el('p', 'total', '退款 ' + money(slip.amount, slip.currency))
        ]);
        D.open('退货凭证', note, '打印凭证', function (done) {
            D.print(note);
            done();
        });
    }

    function show(id, callback) {
        D.get('orders/' + D.encode(id), {store_id: D.store().id}, function (o) {
            detail(o, callback);
        });
    }

    return {show: show, slip: refundSlip, tenderName: tenderName};
}(Desk));
