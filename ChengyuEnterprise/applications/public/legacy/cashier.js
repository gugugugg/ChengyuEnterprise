/* 柜台销售。表头金额以营业服务的核价回单为准。
 * 周转金只在开班交班时采集，未收款销售不计入抽屉。
 */
(function (D) {
    'use strict';

    var el = D.el;
    var id = D.id;
    var button = D.button;
    var append = D.append;
    var money = D.money;
    var qty = D.units;
    var shop;
    var shift;
    var basket = [];
    var quote;
    var lastOrder;
    var searchJob;
    var pricingJob;
    var holdInfo = {};
    var station = CounterTools.init();
    var methods = {
        cash: '现金',
        card: '银行卡',
        wallet: '移动支付',
        gift: '储值卡',
        balance: '会员余额'
    };

    function info(message) {
        D.note(message, true);
    }

    function lookup(number, byCode) {
        var criteria = {
            store_id: shop.id,
            q: id('query').value.trim(),
            category: id('department').value,
            page: number,
            limit: 35
        };
        if (searchJob) searchJob.abort();
        searchJob = D.get('products', criteria, function (list) {
            var cols = [
                {name: '品名 / 编号', value: D.name},
                {name: '单位', key: 'unit'},
                {name: '单价', numeric: true, value: function (p) { return money(p.price); }},
                {name: '在库', numeric: true, value: function (p) { return qty(p.stock_milli); }},
                {name: '操作', value: function (p) {
                    var action = button('入单', function () { add(p); });
                    action.disabled = !p.active;
                    return action;
                }}
            ];
            var body = D.grid(cols, list.items, add, '请输入商品编号或条码重新检索');
            append(D.clear(id('shelf')), body);
            id('shelf').scrollTop = 0;
            D.pager(id('shelf-nav'), list, lookup);
            if (byCode && criteria.q) {
                var exact = list.items.filter(function (p) {
                    return p.sku === criteria.q.toUpperCase() || p.barcode === criteria.q;
                });
                if (exact.length === 1) {
                    id('query').select();
                    add(exact[0]);
                }
            }
        });
    }

    function add(product) {
        if (!product.active) return info('此商品未在本店上架');
        var row = basket.filter(function (r) { return r.sku === product.sku; })[0];
        if (product.weighted) {
            var weight = D.amount('', '0.001');
            weight.min = '0.001';
            D.open('称重入单', [
                el('p', '', product.name),
                el('p', '', '单价 ' + money(product.price) + ' / ' + product.unit),
                D.field('净重（' + product.unit + '）', weight),
                station.scale(product, weight)
            ], '入单', function () {
                put(product, row, D.qty(weight));
                D.close();
                scan();
            });
        } else {
            put(product, row, 1000);
        }
    }

    function put(product, row, amount) {
        if (row) row.qty_milli += amount;
        else basket.push({
            sku: product.sku,
            name: product.name,
            unit: product.unit,
            weighted: product.weighted,
            qty_milli: amount
        });
        reprice();
    }

    function edit(line) {
        var row = basket.filter(function (r) { return r.sku === line.sku; })[0];
        var amount = D.amount(qty(row.qty_milli), row.weighted ? '0.001' : '1');
        amount.min = row.weighted ? '0.001' : '1';
        var adjust = D.amount(String((row.discount_bp || 0) / 100), '0.01');
        adjust.max = '100';
        var remove = button('撤销此行', function () {
            basket.splice(basket.indexOf(row), 1);
            D.close();
            reprice();
        }, 'danger');
        var fields = append(el('div', 'form-list'), [
            el('p', '', line.name + '　' + line.sku),
            D.field('数量', amount),
            D.field('让利（%）', adjust),
            remove
        ]);
        D.open('修改销售行', fields, '应用', function () {
            row.qty_milli = D.qty(amount);
            row.discount_bp = Math.round(Number(adjust.value) * 100);
            D.close();
            reprice();
        });
    }

    function saleRequest() {
        return {
            store_id: shop.id,
            member_id: holdInfo.member_id || undefined,
            coupon: holdInfo.coupon || undefined,
            points: holdInfo.points || undefined,
            lines: basket.map(function (r) {
                return {sku: r.sku, qty_milli: r.qty_milli, discount_bp: r.discount_bp};
            })
        };
    }

    function reprice() {
        if (pricingJob) pricingJob.abort();
        updateMember();
        quote = null;
        id('charge').disabled = true;
        id('suspend').disabled = basket.length === 0;
        id('clear').disabled = basket.length === 0;
        if (basket.length === 0) {
            showLines({lines: [], net: 0, gross: 0, discount: 0});
            return;
        }
        D.text('amount', '…');
        pricingJob = D.post('quote', saleRequest(), function (result) {
            quote = result;
            showLines(result);
            id('charge').disabled = false;
        }, function (message) {
            D.text('amount', '—');
            var cols = [
                {name: '编号', key: 'sku'},
                {name: '数量', numeric: true, value: function (r) {
                    return button(qty(r.qty_milli), function () { edit(r); });
                }}
            ];
            append(D.clear(id('ribbon')), [el('p', 'empty', message), D.grid(cols, basket)]);
        });
    }

    function showLines(data) {
        var sum = 0;
        var cols = [
            {name: '销售商品', value: D.name},
            {name: '单价', numeric: true, value: function (r) { return money(r.price); }},
            {name: '数量', numeric: true, value: function (r) {
                sum += r.qty_milli;
                return button(qty(r.qty_milli), function () { edit(r); });
            }},
            {name: '实收', numeric: true, value: function (r) { return money(r.net); }}
        ];
        append(D.clear(id('ribbon')), D.grid(cols, data.lines, edit, '扫描商品条码或从商品清单入单'));
        D.text('amount', money(data.net));
        D.text('subtotal', money(data.gross));
        D.text('discount', money(data.discount));
        D.text('units', qty(sum));
    }

    function updateMember() {
        var panel = D.clear(id('identity'));
        var linked = !!holdInfo.member_id;
        id('benefit').disabled = !linked;
        if (!linked) return;
        append(panel, [
            el('b', '', holdInfo.nameOnCard || holdInfo.member_id),
            el('span', '', holdInfo.tier || ''),
            el('span', '', holdInfo.coupon || ''),
            el('span', '', holdInfo.points ? '抵扣 ' + holdInfo.points + ' 分' : ''),
            button('解除', function () {
                holdInfo = {};
                reprice();
            })
        ]);
    }

    function attach() {
        Loyalty.pick(shop, function (member) {
            holdInfo = {
                member_id: member.id,
                nameOnCard: member.name,
                tier: member.tier
            };
            reprice();
        });
    }

    function selectBenefit() {
        Loyalty.offers(shop, holdInfo, function (coupon, points) {
            holdInfo.coupon = coupon;
            holdInfo.points = points;
            reprice();
        });
    }

    function reset() {
        basket = [];
        holdInfo = {};
        reprice();
        scan();
    }

    function abandon() {
        if (!basket.length) return;
        D.open('撤销销售', el('p', '', '当前 ' + basket.length + ' 行商品将从柜台移除。'), '撤单', function () {
            D.close();
            reset();
        });
    }

    function suspend() {
        if (!basket.length) return;
        var name = D.input('');
        name.required = true;
        name.placeholder = '顾客称呼或取单号';
        D.open('登记挂单', D.field('取单标识', name), '挂单', function (failed) {
            var data = saleRequest();
            data.name = name.value.trim();
            D.post('holds', data, function (record) {
                D.close();
                reset();
                D.note('已挂单　' + record.name);
            }, failed);
        });
    }

    /*
     * 暂存区只负责排队。老周在需求单上连写了三遍：
     * 柜台不要记价格、柜台不要记价格、柜台不要记价格。
     * 调出来刷一次牌价，顾客原来的优惠自然就都有了。
     *
     * 营业课来电话问退回的篮子挂在哪里。
     * 我说挂右边。他说右边是左边还是右边。
     * 我们下楼，才发现他站在柜台里面。
     */
    function recall(record) {
        D.post('holds/' + D.encode(record.id) + '/take', {store_id: shop.id}, function (saved) {
            basket = saved.lines.map(function (line) {
                return {
                    sku: line.sku,
                    qty_milli: line.qty_milli,
                    weighted: line.qty_milli % 1000 !== 0
                };
            });
            holdInfo = saved;
            D.close();
            reprice();
        });
    }

    function resume() {
        if (basket.length) return info('当前销售还没有收款，请先挂单或撤单');
        D.popupList('取回挂单', 'holds', {store_id: shop.id}, [
            {name: '取单标识', key: 'name'},
            {name: '登记时间', value: function (r) { return D.stamp(r.created_at); }},
            {name: '商品行', numeric: true, value: function (r) { return r.lines.length; }},
            {name: '操作', value: function (r) { return button('取单', function () { recall(r); }); }}
        ]);
    }

    function refreshShift(current) {
        shift = current && current.status !== 'closed' ? current : null;
        id('begin').disabled = Boolean(shift);
        id('end').disabled = !shift;
        D.text('operator-state', shift ? '当班　' + shift.operator : '未开班');
    }

    function openShift(next) {
        var operator = D.input(localStorage.getItem('desk.clerk') || '');
        operator.required = true;
        operator.placeholder = '姓名或工号';
        var opening = D.amount('0');
        var fields = append(el('div', 'form-list'), [
            el('p', '', shop.name),
            D.field('当班员工', operator),
            D.field('备用金', opening)
        ]);
        D.open('开班登记', fields, '开班', function (failed) {
            var data = {
                store_id: shop.id,
                operator: operator.value.trim(),
                opening: D.minor(opening)
            };
            D.post('shift/open', data, function (record) {
                localStorage.setItem('desk.clerk', data.operator);
                refreshShift(record);
                D.close();
                if (next) next();
            }, failed);
        });
    }

    /*
     * 江湾通讯，第十七期副刊，《夜班》节选
     *
     * 闭店音乐放到第三遍，小尹才从糖果柜台下面爬出来。
     * 没找到那枚五角硬币，倒找到一把钥匙，系了根褪色的红线。
     * 值班经理叫她去门口登个记。门卫翻开失物招领簿，工工整整
     * 写着七年前的今天，有人丢了一把钥匙，系了根褪色的红线。
     * “这都能找着。”她说。门卫摘下眼镜，抬头看看她。
     * “你把你名字念一遍。”
     */
    function countCash(field) {
        var coins = shop.currency === 'JPY'
            ? [10000,5000,2000,1000,500,100,50,10,5,1]
            : [100,50,20,10,5,1,0.5,0.1];
        var wrap = el('details', 'summary-box');
        var totals = el('div', 'form-list');
        var inputs = [];
        function total() {
            var amount = 0;
            inputs.forEach(function (box) {
                amount += parseInt(box.dataset.face, 10) * Number(box.value);
            });
            field.value = amount.toFixed(shop.currency === 'JPY' ? 0 : 2);
        }
        coins.forEach(function (value) {
            var input = D.amount('', '1');
            input.required = false;
            input.dataset.face = value;
            input.placeholder = '张 / 枚';
            input.oninput = total;
            inputs.push(input);
            totals.appendChild(D.field(value + ' ×', input));
        });
        append(wrap, [el('summary', '', '按面额清点'), totals]);
        return wrap;
    }

    function closeShift() {
        if (!shift) return;
        if (basket.length) return info('请先处理当前销售单');
        D.get('shift', {store_id: shop.id}, function (current) {
            if (!current) return refreshShift(null);
            var cash = D.amount('');
            var summary = append(el('div', 'form-list'), [
                el('p', '', current.operator + '　' + D.stamp(current.opened_at) + ' 开班'),
                el('p', '', '交易 ' + current.tickets + ' 笔　销售 ' + money(current.sales) + '　退款 ' + money(current.refunds)),
                D.field('备用金', el('b', '', money(current.opening))),
                D.field('应有现金', el('b', '', money(current.expected_cash))),
                D.field('实有现金', cash),
                countCash(cash)
            ]);
            D.open('交班清点', summary, '确认交班', function (failed) {
                D.post('shift/close', {
                    store_id: shop.id,
                    actual_cash: D.minor(cash)
                }, function (record) {
                    D.close();
                    refreshShift(null);
                    D.note('已交班，现金差额 ' + money(record.actual_cash - record.expected_cash));
                }, failed);
            });
        });
    }

    function listShifts() {
        D.popupList('交班记录', 'shifts', {store_id: shop.id}, [
            {name: '员工', key: 'operator'},
            {name: '开班', value: function (r) { return D.stamp(r.opened_at); }},
            {name: '交班', value: function (r) { return D.stamp(r.closed_at); }},
            {name: '票数', numeric: true, key: 'tickets'},
            {name: '销售', numeric: true, value: function (r) { return money(r.sales); }},
            {name: '退款', numeric: true, value: function (r) { return money(r.refunds); }},
            {name: '实有现金', numeric: true, value: function (r) {
                return r.actual_cash == null ? '—' : money(r.actual_cash);
            }}
        ]);
    }

    function receipt(order) {
        function line(left, right) {
            return append(el('div', 'row'), [el('span', '', left), el('span', '', right)]);
        }
        function amount(value) {
            return money(value, order.currency);
        }
        var sheet = append(el('div', 'slip'), [
            el('h3', '', shop.name),
            el('hr'),
            line('单号', order.id),
            line('时间', D.stamp(order.created_at)),
            line('收银员', order.operator),
            el('hr')
        ]);
        order.lines.forEach(function (row) {
            sheet.appendChild(line(row.name, amount(row.net)));
            sheet.appendChild(line(row.sku, amount(row.price) + ' × ' + qty(row.qty_milli)));
        });
        append(sheet, [
            el('hr'),
            line('原价合计', amount(order.gross)),
            line('优惠', amount(order.discount)),
            line('实收 ' + order.currency, amount(order.net)),
            el('hr')
        ]);
        order.payments.forEach(function (p) {
            sheet.appendChild(line(methods[p.method], amount(p.amount)));
        });
        if (order.change) sheet.appendChild(line('找零', amount(order.change)));
        var actions = append(el('div', 'toolbar'), [
            button('收银机打印', function () { station.print(order); }),
            button('打印流水', station.jobs)
        ]);
        D.open('销售小票', [sheet, actions], '浏览器打印', function (done) {
            D.print(sheet);
            done();
        });
    }

    function settle() {
        if (!quote) return;
        if (!shift) return openShift(settle);
        var method = D.select(Object.keys(methods).filter(function (key) {
            return key !== 'balance' || holdInfo.member_id;
        }).map(function (key) {
            return {name: methods[key], id: key};
        }), 'cash');
        var total = quote.net;
        var value = D.amount(money(total), shop.currency === 'JPY' ? '1' : '0.01');
        var lines = [];
        var summary = el('div', 'summary-box');
        var balance = el('p', 'total');
        var cards = el('div');
        var split = button('增加付款', addPart);
        var due = el('p', 'total', '应收 ' + money(total) + ' ' + shop.currency);
        var fields = append(el('div', 'form-list'), [
            due,
            cards,
            D.field('付款方式', method),
            D.field('金额', value),
            split,
            append(summary, balance)
        ]);

        function remaining() {
            return lines.reduce(function (left, part) { return left - part.amount; }, total);
        }

        function showChange() {
            var left = remaining() - D.minor(value);
            balance.textContent = left > 0 ? '尚欠 ' + money(left) : '找零 ' + money(-left);
        }

        function renderParts() {
            D.clear(cards);
            lines.forEach(function (part, i) {
                var row = el('div', 'toolbar');
                append(row, [
                    el('span', 'flex', methods[part.method] + '　' + money(part.amount)),
                    button('撤回', function () {
                        lines.splice(i, 1);
                        renderParts();
                    })
                ]);
                cards.appendChild(row);
            });
            value.value = money(remaining());
            showChange();
        }

        function addPart() {
            var part = D.minor(value);
            if (part <= 0 || part >= remaining()) return info('请填写第一笔金额，最后一笔用确认收款');
            lines.push({method: method.value, amount: part});
            renderParts();
        }

        value.oninput = showChange;
        method.onchange = showChange;
        showChange();
        D.open('收款登记', fields, '确认收款', function (failed) {
            var data = saleRequest();
            if (D.minor(value) < remaining()) return failed('付款合计不足');
            if (method.value !== 'cash' && D.minor(value) > remaining()) return failed('非现金请按应收金额收取');
            data.payments = lines.concat([{method: method.value, amount: D.minor(value)}]);
            data.operator = shift.operator;
            D.post('orders', data, function (order) {
                lastOrder = order;
                id('last').disabled = false;
                D.close();
                reset();
                lookup(1);
                receipt(order);
            }, failed);
        });
        value.select();
    }

    function scan() {
        id('query').select();
    }

    id('find').onsubmit = function (e) {
        e.preventDefault();
        lookup(1, true);
    };
    id('department').onchange = function () { lookup(1); };
    id('begin').onclick = function () { openShift(); };
    id('end').onclick = closeShift;
    id('shifts').onclick = listShifts;
    id('suspend').onclick = suspend;
    id('resume').onclick = resume;
    id('clear').onclick = abandon;
    id('tools').onclick = station.devices;
    id('sync').onclick = station.history;
    id('member').onclick = attach;
    id('benefit').onclick = selectBenefit;
    id('last').onclick = function () { receipt(lastOrder); };
    id('charge').onclick = settle;
    D.keymap({F2: scan, F3: suspend, F4: resume, F7: attach, F8: settle});
    D.connect(function (status, selected) {
        shop = selected;
        lastOrder = null;
        id('last').disabled = true;
        refreshShift(status.shift);
        station.connected(status.online);
        D.get('categories', {store_id: shop.id}, function (list) {
            var departments = [{name: '全部柜组', id: ''}].concat(list.map(function (s) {
                return {name: s, id: s};
            }));
            D.options(id('department'), departments, '');
            lookup(1);
        });
        reset();
    }, function () {
        if (basket.length) info('先完成当前销售再更换门店');
        return !basket.length;
    });
}(Desk));
