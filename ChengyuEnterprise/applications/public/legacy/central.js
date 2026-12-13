/* 营业内勤。单据按营业日检索；每页独立核对与签字。 */
(function (D, sales) {
    'use strict';
    var id = D.id;
    var el = D.el;
    var button = D.button;
    var append = D.append;
    var money = D.money;
    var store;
    var workday;
    var page = 1;
    var current = 'orders';
    var view;
    var request;
    var records;
    var status = {
        paid: '已收款',
        partial: '部分退回',
        refunded: '已退清',
        open: '营业中',
        closed: '已结账',
        valid: '有效',
        cancelled: '已撤销'
    };

    function state(row) {
        return status[row.status] || row.status;
    }

    function when(row) {
        return D.stamp(row.created_at);
    }

    function net(row) {
        return money(row.net - row.refunded, row.currency);
    }

    function sum(field) {
        return function (list) {
            var value = list.reduce(function (n, row) { return n + row[field]; }, 0);
            return '本页合计 ' + money(value) + ' ' + store.currency;
        };
    }

    function amount(name) {
        return function (r) {
            return money(r[name], r.currency);
        };
    }

    function openOrder(row) {
        return button('明细', function () {
            sales.show(row.id, function () { load(page); });
        });
    }

    function byPeriod(report) {
        var info = append(el('div', 'form-list'), [
            D.field('门店', el('b', '', report.store_id)),
            D.field('结算周期', el('b', '', report.period === 'day' ? '日结' : '月结')),
            D.field('账期', el('span', '', report.date)),
            D.field('销售票数', el('span', '', report.tickets)),
            D.field('销售合计', el('span', '', money(report.sales))),
            D.field('退款合计', el('span', '', money(report.refunds))),
            D.field('税额', el('span', '', money(report.tax))),
            D.field('净额', el('b', 'total', money(report.net) + ' ' + report.currency)),
            D.field('结账号', el('span', '', report.id))
        ]);
        D.open('结账单', info, '打印', function (done) {
            D.print(info);
            done();
        });
    }

    function closePeriod(period) {
        var month = period === 'month';
        var when = id('when').value;
        if (!when) return D.note('请先选择营业日期', true);
        var form = append(el('div', 'form-list'), [
            D.field('门店', el('b', '', store.name)),
            D.field('结账期', el('b', '', month ? when.slice(0, 7) : when)),
            el('p', '', '确认本期所有销售、退货和现金交接已经办理完毕。')
        ]);
        D.open(month ? '月末结账' : '日终结账', form, '结账', function (failed) {
            D.post('finance/close', {store_id: store.id, date: when, period: period}, function (report) {
                choose('closings');
                byPeriod(report);
            }, failed);
        });
    }

    function summary() {
        D.get('dashboard', {store_id: store.id}, function (data) {
            var stats = append(el('div', 'doc-head'), [
                el('b', '', store.name + '　' + workday),
                el('span', '', '销售 ' + money(data.sales)),
                el('span', '', '退款 ' + money(data.refunds)),
                el('span', '', '票数 ' + data.tickets),
                el('span', '', '低库存 ' + data.stock_alerts)
            ]);
            var trends = D.grid([
                {name: '营业日', key: 'date'},
                {name: '票数', numeric: true, key: 'tickets'},
                {name: '销售', numeric: true, value: amount('sales')}
            ], data.trend);
            var hot = D.grid([
                {name: '品名', value: D.name},
                {name: '销售数量', numeric: true, value: function (r) { return D.units(r.qty_milli); }},
                {name: '销售金额', numeric: true, value: amount('sales')}
            ], data.top);
            var pane = append(el('div', 'stacked'), [
                stats,
                el('h3', '', '销售趋势'), append(el('div', 'frame'), trends),
                el('h3', '', '畅销品种'), append(el('div', 'frame'), hot)
            ]);
            D.open('经营简报', pane, '打印', function (done) {
                D.print(pane);
                done();
            }, true);
        });
    }

    function balanceSheet(rows) {
        var totals = rows.reduce(function (v, r) {
            v.debit += r.debit;
            v.credit += r.credit;
            return v;
        }, {debit: 0, credit: 0});
        return '本页借 ' + money(totals.debit) + '　贷 ' + money(totals.credit);
    }

    function summaryRows(row, pay) {
        var pane = append(el('div', 'stacked'), [
            append(el('div', 'doc-head'), [el('b', '', row.id), row.operator,
                D.stamp(row.opened_at), ' 至 ', D.stamp(row.closed_at)]),
            append(el('div', 'frame'), D.grid([
                {name: '渠道', value: function (r) { return sales.tenderName[r.method] || r.method; }},
                {name: '笔数', numeric: true, key: 'tickets'},
                {name: '金额', numeric: true, value: amount('amount')}
            ], pay)),
            append(el('div', 'money'), [
                '开班备用金', el('b', '', money(row.opening)),
                '现金净收', el('b', '', money(row.cash_revenue)),
                '现金存入', el('b', '', money(row.cash_in)),
                '现金取出', el('b', '', money(row.cash_out)),
                '应有现金', el('b', '', money(row.expected_cash)),
                '实有现金', el('b', '', row.actual_cash == null ? '未交班' : money(row.actual_cash)),
                '盘点差额', el('b', row.difference ? 'issue' : '', money(row.difference))
            ]),
            el('p', 'document-total', '营业额 ' + money(row.turnover))
        ]);
        D.open('交接清单', pane, '打印', function (done) {
            D.print(pane);
            done();
        });
    }

    function shiftDetails(row) {
        D.get('shifts/' + D.encode(row.id) + '/summary', {store_id: store.id}, function (data) {
            summaryRows(data, data.payments);
        });
    }

    function movementDetails(row) {
        D.popupList('现金进出 · ' + row.id, 'shift/float',
            {store_id: store.id, shift_id: row.id}, [
                {name: '时间', value: when},
                {name: '经办', key: 'operator'},
                {name: '收支', value: function (r) { return r.direction === 'in' ? '存入' : '支取'; }},
                {name: '金额', numeric: true, value: amount('amount')},
                {name: '摘要', key: 'reason'},
                {name: '附单', key: 'receipt'}
            ]);
    }

    function labels(row) {
        var count = D.amount('1', '1');
        count.min = '1';
        var pane = append(el('div', 'form-list'), [
            el('b', '', row.name + '　' + row.sku),
            el('p', '', '门店价 ' + money(row.price) + ' ' + store.currency),
            D.field('价签数量', count)
        ]);
        D.open('新开价签单', pane, '提交制签', function (failed) {
            D.post('labels', {store_id: store.id, sku: row.sku, quantity: Number(count.value)}, function (result) {
                D.close();
                D.note('已登记　' + result.id);
            }, failed);
        });
    }

    function adjustPrice(row) {
        var price = D.amount(money(row.price), store.currency === 'JPY' ? '1' : '0.01');
        var day = D.input(workday, 'date');
        var reason = D.input('');
        reason.required = true;
        day.required = true;
        var fields = append(el('div', 'form-list'), [
            el('p', '', row.sku + '　' + row.name + '　' + row.unit),
            D.field('当前价', el('b', '', money(row.price) + ' ' + store.currency)),
            D.field('调整后', price),
            D.field('生效日', day),
            D.field('调价原因', reason)
        ]);
        D.open('门店调价', fields, '调价登记', function (failed) {
            var payload = {
                store_id: store.id,
                price: D.minor(price),
                effective: day.value,
                reason: reason.value.trim()
            };
            D.post('products/' + D.encode(row.sku) + '/price', payload, function (change) {
                D.close();
                D.note('价格调整 ' + change.id + '　' + change.effective + ' 生效');
                load(page);
            }, failed);
        });
    }

    function history(row) {
        D.popupList(row.name + ' · 调价流水', 'prices', {store_id: store.id, sku: row.sku}, [
            {name: '调价单', key: 'id'},
            {name: '登记日', value: when},
            {name: '生效日', key: 'effective'},
            {name: '原价', numeric: true, value: amount('old_price')},
            {name: '调整后', numeric: true, value: amount('price')},
            {name: '原因', key: 'reason'},
            {name: '状态', value: function (r) { return status[r.state] || r.state; }}
        ]);
    }

    var views = {
        orders: {
            path: 'orders', name: '销售单据', hint: '按原销售日查询，可在销售明细办理退货。',
            prompt: '原销售单号、会员号或收银员',
            statuses: ['paid', 'partial', 'refunded'],
            cols: [
                {name: '销售单号', key: 'id'},
                {name: '日期', value: when},
                {name: '收银员', key: 'operator'},
                {name: '会员', key: 'member_id'},
                {name: '实收', numeric: true, value: amount('net')},
                {name: '已退', numeric: true, value: amount('refunded')},
                {name: '保留金额', numeric: true, value: net},
                {name: '状态', value: state},
                {name: '操作', value: openOrder}
            ],
            total: sum('net')
        },
        refunds: {
            path: 'refunds', name: '退款登记', prompt: '退款单或原销售单',
            hint: '退货查询采用办理退货的日期。',
            cols: [
                {name: '退货单', key: 'id'},
                {name: '退货时间', value: when},
                {name: '销售单', key: 'order_id'},
                {name: '原因', key: 'reason'},
                {name: '退款金额', numeric: true, value: amount('amount')},
                {name: '操作', value: function (r) {
                    return [
                        button('看原单', function () { sales.show(r.order_id, function () { load(page); }); }),
                        button('凭证', function () { sales.slip(r); })
                    ];
                }}
            ],
            total: sum('amount')
        },
        shifts: {
            path: 'shifts', name: '交班核对', prompt: '经办工号或姓名', key: 'operator',
            hint: '现金清点按开班日期查找，进出款在现金流水查看。',
            cols: [
                {name: '班号', key: 'id'},
                {name: '收银员', key: 'operator'},
                {name: '开班', value: function (r) { return D.stamp(r.opened_at); }},
                {name: '交班', value: function (r) { return D.stamp(r.closed_at); }},
                {name: '销售票数', numeric: true, key: 'tickets'},
                {name: '应有', numeric: true, value: amount('expected_cash')},
                {name: '实有', numeric: true, value: function (r) {
                    return r.actual_cash == null ? '待交班' : money(r.actual_cash);
                }},
                {name: '操作', value: function (r) {
                    return [
                        button('交接清单', function () { shiftDetails(r); }),
                        button('现金流水', function () { movementDetails(r); })
                    ];
                }}
            ]
        },
        ledger: {
            path: 'ledger', name: '账务分录', prompt: '原始单据编号',
            hint: '借贷金额按门店币种显示，核对一笔业务时在检索栏输入原始单号。',
            cols: [
                {name: '日期', value: when},
                {name: '单据', key: 'ref'},
                {name: '科目', key: 'account'},
                {name: '借方', numeric: true, value: amount('debit')},
                {name: '贷方', numeric: true, value: amount('credit')},
                {name: '摘要', key: 'memo'},
                {name: '币别', key: 'currency'}
            ],
            total: balanceSheet
        },
        closings: {
            path: 'finance/closings', name: '结账记录', prompt: '结账单号',
            hint: '日结与月结分别显示。以门店营业日期归集业务数据。',
            cols: [
                {name: '结账号', key: 'id'},
                {name: '账期', key: 'date'},
                {name: '类型', value: function (r) { return r.period === 'day' ? '日结' : '月结'; }},
                {name: '票数', numeric: true, key: 'tickets'},
                {name: '销售', numeric: true, value: amount('sales')},
                {name: '退货', numeric: true, value: amount('refunds')},
                {name: '税额', numeric: true, value: amount('tax')},
                {name: '净额', numeric: true, value: amount('net')},
                {name: '操作', value: function (r) {
                    return button('结账单', function () { byPeriod(r); });
                }}
            ]
        },
        prices: {
            path: 'products', name: '门店价目', prompt: '品名或货号',
            hint: '价目采用当日门店零售价，查阅以往变更请选调价流水。',
            cols: [
                {name: '品名 / 货号', value: D.name},
                {name: '条形码', key: 'barcode'},
                {name: '柜组', key: 'category'},
                {name: '单位', key: 'unit'},
                {name: '目录价', numeric: true, value: amount('list_price')},
                {name: '零售价', numeric: true, value: amount('price')},
                {name: '操作', value: function (r) {
                    return [
                        button('调价', function () { adjustPrice(r); }),
                        button('调价流水', function () { history(r); }),
                        button('制签', function () { labels(r); })
                    ];
                }}
            ]
        }
    };

    function quote(value) {
        var part = String(value == null ? '' : value).replace(/"/g, '""');
        if (/^[+@=-]/.test(part) && !/^-?\d+(\.\d+)?$/.test(part)) part = "'" + part;
        return '"' + part + '"';
    }

    function exportPage() {
        var columns = view.cols.filter(function (c) { return c.name !== '操作'; });
        var data = [columns.map(function (c) { return c.name; }).join(',')];
        records.forEach(function (r) {
            var line = columns.map(function (c) {
                var v = c.value ? c.value(r) : r[c.key];
                if (Array.isArray(v)) v = v[0];
                return quote(v);
            });
            data.push(line.join(','));
        });
        var blob = new Blob(['\ufeff', data.join('\r\n')], {type: 'text/csv;charset=utf-8'});
        var file = el('a');
        file.download = [view.name, store.id, id('when').value || '全部', page].join('-') + '.csv';
        file.href = URL.createObjectURL(blob);
        file.click();
        URL.revokeObjectURL(file.href);
    }

    function load(n) {
        if (request) request.abort();
        page = n;
        var params = {store_id: store.id, page: n, limit: 40};
        if (view.statuses) params.status = id('status').value;
        if (current !== 'prices') params.date = id('when').value;
        params[view.key || 'q'] = id('ref').value.trim();
        id('download').disabled = true;
        request = D.get(view.path, params, function (data) {
            records = data.items;
            D.putGrid('list', view.cols, data, load);
            D.text('sum', view.total ? view.total(records) : '');
            id('download').disabled = !records.length;
        });
    }

    function choose(key) {
        current = key;
        view = views[key];
        document.querySelectorAll('[data-view]').forEach(function (tab) {
            tab.setAttribute('aria-pressed', String(tab.dataset.view === key));
        });
        id('ref').placeholder = view.prompt;
        id('ref').value = '';
        id('status-box').style.display = view.statuses ? 'inline-flex' : 'none';
        if (view.statuses) {
            var opts = view.statuses.map(function (key) { return {id: key, name: status[key]}; });
            D.options(id('status'), [{id: '', name: '全部'}].concat(opts), '');
        }
        D.text('hint', view.hint);
        load(1);
    }

    id('find').onsubmit = function (event) {
        event.preventDefault();
        load(1);
    };
    id('today').onclick = function () { id('when').value = workday; load(1); };
    id('any').onclick = function () { id('when').value = ''; load(1); };
    id('when').onchange = function () { load(1); };
    id('status').onchange = function () { load(1); };
    id('close-day').onclick = function () { closePeriod('day'); };
    id('close-month').onclick = function () { closePeriod('month'); };
    id('totals').onclick = summary;
    id('loyalty').onclick = function () {
        Loyalty.index(store, function () {
            D.note('会籍已更新');
            load(page);
        });
    };
    id('campaigns').onclick = function () { Campaigns.sheets(store, workday); };
    id('download').onclick = exportPage;
    document.querySelectorAll('[data-view]').forEach(function (tab) {
        tab.onclick = function () { choose(tab.dataset.view); };
    });
    D.keymap({
        F2: function () { id('ref').select(); }
    });
    D.connect(function (status, selected) {
        store = selected;
        workday = status.business_date;
        id('when').value = workday;
        choose(current);
    });
}(Desk, AfterSales));
