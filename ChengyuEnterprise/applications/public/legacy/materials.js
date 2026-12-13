/* 配货与进货单的通用行编辑器。
 * 只对同一个单据内的重复货号合计，实收栏按本次到货填写。
 */
var Materials = (function (D) {
    'use strict';
    var el = D.el;
    var append = D.append;
    var button = D.button;
    var money = D.money;
    var units = D.units;

    function sign(n) {
        return el('span', n < 0 ? 'issue' : 'incoming', (n > 0 ? '+' : '') + units(n));
    }

    function queryBox(site, path, pick) {
        var wrap = el('div', 'sku-entry');
        var search = D.input('');
        search.placeholder = '货号 / 品名';
        var results = el('div', 'search-results');
        var submit = button('检索货号', find);
        append(wrap, [
            append(el('div', 'fields'), [append(el('label', 'flex'), search), submit]),
            results
        ]);
        function choose(item) {
            pick(item);
            search.value = '';
            D.clear(results);
            search.focus();
        }
        function find() {
            var criteria = {q: search.value.trim(), limit: 12};
            if (path === 'stock') criteria.warehouse_id = site;
            else criteria.store_id = site;
            D.get(path, criteria, function (data) {
                var cols = [
                    {name: '货号', key: 'sku'},
                    {name: '品名', key: 'name'},
                    {name: '单位', key: 'unit'}
                ];
                if (path === 'stock') {
                    cols.push({name: '可用', numeric: true, value: function (p) { return units(p.available_milli); }});
                }
                cols.push({name: '选取', value: function (p) {
                    return button('加入', function () { choose(p); });
                }});
                if (criteria.q && data.total === 1) choose(data.items[0]);
                else append(D.clear(results), D.grid(cols, data.items, choose));
            });
        }
        search.onkeydown = function (event) {
            if (event.key === 'Enter') {
                event.preventDefault();
                find();
            }
        };
        return wrap;
    }

    function createEditor(site, purchase, currency) {
        var lines = [];
        var panel = el('div', 'stacked');
        var container = el('div', 'frame row-editor');
        var summary = el('div', 'document-total');
        var search = queryBox(site, purchase ? 'products' : 'stock', pick);
        append(panel, [search, container, summary]);

        function pick(product) {
            var match = lines.filter(function (r) { return r.sku === product.sku; })[0];
            if (match) {
                match.qty_milli += 1000;
            } else {
                lines.push({
                    sku: product.sku,
                    name: product.name,
                    unit: product.unit,
                    cost: product.cost,
                    qty_milli: 1000,
                    available_milli: product.available_milli
                });
            }
            draw();
            container.scrollTop = container.scrollHeight;
        }

        function rowAmount(row) {
            return Math.round(row.qty_milli * row.cost / 1000);
        }

        function refresh() {
            var total = 0;
            var quantity = 0;
            lines.forEach(function (row) {
                quantity += row.qty_milli;
                total += rowAmount(row);
            });
            summary.textContent = '共 ' + lines.length + ' 个品种，数量 ' + units(quantity);
            if (purchase) summary.textContent += '，进货金额 ' + money(total, currency) + ' ' + currency;
        }

        function qtyEdit(r) {
            var input = D.amount(units(r.qty_milli), '0.001');
            input.min = '0.001';
            input.className = 'col-qty';
            input.setAttribute('aria-label', r.name + ' 数量');
            input.oninput = function () {
                r.qty_milli = D.qty(input);
                update(r);
            };
            return input;
        }

        function costEdit(r) {
            var cost = D.amount(money(r.cost, currency), currency === 'JPY' ? '1' : '0.01');
            cost.className = 'col-qty';
            cost.setAttribute('aria-label', r.name + ' 进价');
            cost.oninput = function () {
                r.cost = D.minor(cost, currency);
                update(r);
            };
            return cost;
        }

        function update(row) {
            if (row.sum) row.sum.textContent = money(rowAmount(row), currency);
            refresh();
        }

        function draw() {
            var cols = [
                {name: '品名 / 货号', value: D.name},
                {name: '单位', key: 'unit'},
                {name: '数量', numeric: true, value: qtyEdit}
            ];
            if (purchase) {
                cols.push({name: '进价', numeric: true, value: costEdit});
                cols.push({name: '小计', numeric: true, value: function (r) {
                    r.sum = el('span', '', money(rowAmount(r), currency));
                    return r.sum;
                }});
            } else {
                cols.push({name: '可用数量', numeric: true, value: function (r) {
                    return units(r.available_milli);
                }});
            }
            cols.push({name: '操作', value: function (r, i) {
                return button('移除', function () {
                    lines.splice(i, 1);
                    draw();
                }, 'danger');
            }});
            append(D.clear(container), D.grid(cols, lines, null, '检索货号后将商品加入本单'));
            refresh();
        }

        function payload() {
            return lines.map(function (r) {
                var line = {sku: r.sku, qty_milli: r.qty_milli};
                if (purchase) line.cost = r.cost;
                return line;
            });
        }

        draw();
        return {body: panel, lines: payload};
    }

    function receive(purchase, success) {
        var rows = purchase.lines.filter(function (r) { return r.qty_milli > r.received_milli; });
        var panel = el('div', 'stacked');
        var total = el('p', 'document-total');
        var fields = [];

        function summarize() {
            var qty = fields.reduce(function (sum, row) { return sum + D.qty(row.count); }, 0);
            total.textContent = '本次收货合计 ' + units(qty);
        }

        function fill(all) {
            fields.forEach(function (row) {
                row.count.value = all ? units(row.openQty) : '0';
            });
            summarize();
        }

        rows.forEach(function (r) {
            var count = D.amount(units(r.qty_milli - r.received_milli), '0.001');
            count.setAttribute('aria-label', r.name + ' 实收');
            count.className = 'col-qty';
            count.max = units(r.qty_milli - r.received_milli);
            count.oninput = summarize;
            var batch = D.input('');
            batch.className = 'col-batch';
            batch.setAttribute('aria-label', r.name + ' 批次号');
            var day = D.input('', 'date');
            day.setAttribute('aria-label', r.name + ' 到期日');
            fields.push({
                sku: r.sku,
                name: r.name,
                openQty: r.qty_milli - r.received_milli,
                purchased: r.qty_milli,
                count: count,
                batch: batch,
                expires: day
            });
        });
        var cols = [
            {name: '商品', value: D.name},
            {name: '订货数', numeric: true, value: function (r) { return units(r.purchased); }},
            {name: '待收', numeric: true, value: function (r) { return units(r.openQty); }},
            {name: '本次实收', numeric: true, key: 'count'},
            {name: '供货批次', key: 'batch'},
            {name: '到期日', key: 'expires'}
        ];
        var controls = append(el('div', 'doc-head'), [
            el('b', '', purchase.supplier_name),
            el('span', 'flex', purchase.id),
            button('全部到货', function () { fill(true); }),
            button('清空实收', function () { fill(false); })
        ]);
        append(panel, [
            controls,
            append(el('div', 'frame'), D.grid(cols, fields)),
            total
        ]);
        summarize();
        D.open('进货验收', panel, '验收入库', function (failed) {
            var lots = fields.filter(function (row) { return D.qty(row.count) > 0; });
            var records = lots.map(function (row, index) {
                return {
                    sku: row.sku,
                    qty_milli: D.qty(row.count),
                    batch: fields[index].batch.value.trim() || undefined,
                    expires: fields[index].expires.value || undefined
                };
            });
            if (!records.length) return failed('请填写本次到货数量');
            D.post('purchases/' + D.encode(purchase.id) + '/receive', {lines: records}, function (updated) {
                D.close();
                success(updated);
            }, failed);
        }, true);
    }

    function detail(item, currency, receiveNow) {
        var cols = [
            {name: '品名 / 货号', value: D.name},
            {name: '订货数', numeric: true, value: function (r) { return units(r.qty_milli); }},
            {name: '已收', numeric: true, value: function (r) { return units(r.received_milli); }},
            {name: '余数', numeric: true, value: function (r) { return units(r.qty_milli - r.received_milli); }},
            {name: '进价', numeric: true, value: function (r) { return money(r.cost, currency); }},
            {name: '小计', numeric: true, value: function (r) {
                return money(Math.round(r.qty_milli * r.cost / 1000), currency);
            }}
        ];
        var panel = append(el('div', 'stacked'), [
            append(el('div', 'doc-head'), [
                el('b', '', item.supplier_name),
                el('span', '', item.id),
                el('span', '', D.stamp(item.created_at))
            ]),
            append(el('div', 'frame'), D.grid(cols, item.lines)),
            el('p', 'document-total', '进货金额 ' + money(item.total, currency) + ' ' + currency)
        ]);
        var open = item.status === 'ordered' || item.status === 'partial';
        if (open) panel.appendChild(button('登记收货', receiveNow));
        D.open('采购单明细', panel, '打印单据', function (done) {
            D.print(panel);
            done();
        }, true);
    }

    return {
        sign: sign,
        editor: createEditor,
        receive: receive,
        detail: detail
    };
}(Desk));
