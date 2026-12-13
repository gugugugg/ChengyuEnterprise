/* 柜组终端附加设备与离线回传。
 * 件数以千分量送价，秤台读数按盘面标示，以克送后台。
 */
var CounterTools = (function (D) {
    'use strict';
    var el = D.el;
    var append = D.append;
    var button = D.button;
    var id = D.id;
    var names = {
        ready: '就绪',
        offline: '停机',
        paper_out: '缺纸',
        queued: '排队',
        printed: '已打印',
        failed: '未完成',
        error: '异常',
        sent: '已回传',
        pending: '待送',
        synced: '已同步',
        applied: '已应用',
        conflict: '冲突'
    };
    var types = {
        printer: '票据打印机',
        scanner: '条码阅读器',
        scale: '电子秤',
        terminal: '支付终端'
    };

    function pin(status) {
        var style = status === 'ready' || status === 'printed' ? 'incoming' : 'issue';
        return el('b', style, names[status] || status);
    }

    function location() {
        return D.store().id;
    }

    function openJobs() {
        var params = {store_id: location()};
        D.popupList('小票打印流水', 'devices/jobs', params, [
            {name: '登记时间', value: function (j) { return D.stamp(j.created_at); }},
            {name: '销售单', key: 'order_id'},
            {name: '份数', numeric: true, key: 'copies'},
            {name: '状态', value: function (j) { return pin(j.status); }},
            {name: '操作', value: function (j) {
                return button('查看', function () {
                    var pre = el('pre', 'slip', j.text || '打印任务还没有票据内容');
                    D.open('小票 ' + j.order_id, pre, '打印', function (done) {
                        D.print(pre);
                        done();
                    });
                });
            }}
        ]);
    }

    function print(order) {
        var count = D.amount('1', '1');
        count.min = '1';
        var pane = append(el('div', 'form-list'), [
            el('b', '', order.id),
            D.field('打印份数', count)
        ]);
        D.open('收银机打印', pane, '送印', function (failed) {
            D.post('devices/print', {
                order_id: order.id,
                copies: Number(count.value),
                store_id: location()
            }, function (record) {
                D.close();
                D.note('打印流水 ' + record.id + '　' + (names[record.status] || record.status));
            }, failed);
        });
    }

    function deviceList() {
        var panel = el('div', 'frame');
        var tools = append(el('div', 'toolbar'), [
            button('刷新设备', load),
            button('打印流水', openJobs)
        ]);
        function change(device, next) {
            D.post('devices/' + D.encode(device.id) + '/status', {store_id: location(), status: next}, load);
        }
        function actions(device) {
            var choices = [];
            if (device.status !== 'ready') choices.push(button('恢复', function () { change(device, 'ready'); }));
            if (device.status !== 'offline') choices.push(button('停机', function () { change(device, 'offline'); }));
            if (device.kind === 'printer' && device.status === 'ready') {
                choices.push(button('缺纸登记', function () { change(device, 'paper_out'); }));
            }
            return choices;
        }
        function load() {
            D.get('devices', {store_id: location()}, function (data) {
                var columns = [
                    {name: '设备', value: function (r) { return [r.name, el('small', '', types[r.kind])]; }},
                    {name: '型号', key: 'model'},
                    {name: '机号', key: 'serial'},
                    {name: '状态', value: function (r) { return pin(r.status); }},
                    {name: '变更时间', value: function (r) { return D.stamp(r.updated_at); }},
                    {name: '操作', value: actions}
                ];
                append(D.clear(panel), D.grid(columns, data));
            });
        }
        D.open('柜台设备 · ' + D.store().name, [tools, panel], null, null, true);
        load();
    }

    function scale(product, output) {
        var panel = el('details', 'summary-box');
        var gross = D.amount('', '1');
        var tare = D.amount(sessionStorage.getItem('scale.box') || '0', '1');
        var summary = el('p', 'grey', '请将容器连同商品放上秤盘。');
        gross.required = false;
        tare.required = false;
        var weigh = button('读取秤重', function () {
            if (!gross.value) {
                gross.focus();
                return;
            }
            var params = {
                sku: product.sku,
                store_id: location(),
                gross_grams: Number(gross.value),
                tare_grams: Number(tare.value)
            };
            D.post('devices/weigh', params, function (result) {
                sessionStorage.setItem('scale.box', tare.value);
                output.value = D.units(result.qty_milli);
                summary.textContent = [
                    '净重 ' + output.value + ' ' + product.unit,
                    '金额 ' + D.money(result.amount),
                    result.barcode
                ].join('　');
            });
        });
        append(panel, [
            el('summary', '', '电子秤录入'),
            append(el('div', 'form-list'), [
                D.field('毛重（克）', gross),
                D.field('皮重（克）', tare),
                weigh, summary
            ])
        ]);
        return panel;
    }

    function connected(online) {
        var control = id('sync');
        control.textContent = online ? '同步' : '离线作业';
        control.className = online ? '' : 'danger';
    }

    function history() {
        var header = el('div', 'summary-box');
        var controls = el('div', 'toolbar');
        var frame = el('div', 'frame');
        var pager = el('div', 'page-controls');
        var state = D.select([
            {id: '', name: '全部记录'},
            {id: 'pending', name: '待送'},
            {id: 'conflict', name: '冲突'},
            {id: 'sent', name: '已回传'}
        ]);
        function load(n) {
            var criteria = {store_id: location(), page: n, status: state.value};
            D.get('sync/events', criteria, function (data) {
                var fields = [
                    {name: '时间', value: function (r) { return D.stamp(r.created_at); }},
                    {name: '业务', key: 'kind'},
                    {name: '关联单', key: 'ref'},
                    {name: '结果', value: function (r) { return pin(r.status); }},
                    {name: '次数', numeric: true, key: 'attempts'},
                    {name: '信息', key: 'error'}
                ];
                append(D.clear(frame), D.grid(fields, data.items));
                D.pager(pager, data, load);
                frame.scrollTop = 0;
            });
        }
        function render(info) {
            connected(info.online);
            var label = info.online ? '切换为离线' : '恢复联机';
            var toggle = button(label, function () {
                D.post('sync/connect', {store_id: location(), online: !info.online}, render);
            });
            var sync = button('立即回传', function () {
                D.post('sync/run', {store_id: location()}, render);
            }, 'positive');
            sync.disabled = !info.online;
            append(D.clear(header), [
                el('b', info.online ? 'incoming' : 'issue', info.online ? '联机' : '离线'),
                '　待送 ' + info.pending,
                '　冲突 ' + info.conflicts,
                '　最后回传 ' + D.stamp(info.last_sync)
            ]);
            append(D.clear(controls), [toggle, sync, el('span', 'flex'), state]);
            load(1);
        }
        state.onchange = function () { load(1); };
        D.open('门店回传 · ' + D.store().name, [header, controls, frame, pager], null, null, true);
        D.get('sync', {store_id: location()}, render);
    }

    function init() {
        return {
            scale: scale,
            devices: deviceList,
            print: print,
            jobs: openJobs,
            history: history,
            connected: connected
        };
    }
    return {init: init};
}(Desk));
