/* 班组网单发运。大屏显示当前队列，手持扫码员操作同一出库单。
 * 合并拣货单只作现场分工，出库仍逐张确认。
 */
(function (D) {
    'use strict';
    const {button, append, id, el, clear, stamp, money, units} = D;
    const shop = () => D.store().id;
    const flow = {
        created: '待付款',
        paid: '待拣货',
        picking: '待发货',
        shipped: '已发货',
        completed: '已完成',
        cancelled: '已取消'
    };
    const results = {
        queued: '排队',
        running: '执行中',
        done: '完成',
        failed: '失败',
        cancelled: '已取消'
    };
    const routines = {
        stock_check: '核对库存',
        store_summary: '汇总门店',
        price_list: '门店价目',
        sync: '数据回传',
        order_export: '订单导出'
    };
    let currentOrder;
    let page = 1;
    let pageRequest;
    let orderRequest;
    let consignments = [];

    function stageName(data) {
        if (data.delivery === 'pickup' && data.status === 'shipped') return '待提货';
        return flow[data.status] || data.status;
    }

    function channel(v) {
        return v === 'pickup' ? '自提' : '配送';
    }

    function staff() {
        return id('staff').value.trim();
    }

    function requireStaff() {
        if (staff()) {
            localStorage.setItem('dispatch.operator', staff());
            return true;
        }
        D.note('请先填写发运经办人', true);
        id('staff').focus();
        return false;
    }

    function queueItem(order) {
        const item = button('', () => select(order.id), 'queue-item');
        item.dataset.ref = order.id;
        item.setAttribute('aria-pressed', String(currentOrder && currentOrder.id === order.id));
        append(item, [
            append(el('div', 'queue-line'), [
                el('b', '', order.id),
                el('span', 'route-tag ' + order.delivery, channel(order.delivery))
            ]),
            append(el('div', 'queue-line'), [
                el('span', '', order.recipient),
                el('b', '', money(order.net, order.currency))
            ]),
            append(el('div', 'queue-line'), [
                el('small', '', stamp(order.created_at)),
                el('small', '', stageName(order))
            ])
        ]);
        return item;
    }

    function queue(n, preferred) {
        if (pageRequest) pageRequest.abort();
        if (orderRequest) orderRequest.abort();
        const criteria = {
            store_id: shop(),
            q: id('term').value.trim(),
            status: id('stage').value,
            page: n,
            limit: 24
        };
        page = n;
        pageRequest = D.get('web-orders', criteria, response => {
            consignments = response.items;
            const area = clear(id('queue'));
            append(area, consignments.map(queueItem));
            D.pager(id('nav'), response, queue);
            id('bundle').disabled = !consignments.some(pickable);
            if (consignments.length) {
                const chosen = consignments.find(row => row.id === preferred) || consignments[0];
                select(chosen.id);
            } else {
                currentOrder = null;
                clear(id('buttons'));
                append(area, el('p', 'empty', '没有符合条件的订单'));
                append(clear(id('job')), el('p', 'empty', '请选择其他环节'));
            }
        });
    }

    function statusSteps(order) {
        const list = el('ol', 'job-notes');
        for (const event of order.events || []) {
            const when = el('time', '', stamp(event.created_at));
            when.dateTime = event.created_at;
            append(list, append(el('li'), [
                when,
                el('b', '', stageName({...event, delivery: order.delivery})),
                el('span', '', event.operator),
                event.reason
            ]));
        }
        return list;
    }

    function contact(order) {
        const panel = el('div', 'recipient');
        append(panel, [
            el('p', '', '收件人　' + order.recipient),
            el('p', '', '联系电话　' + order.phone),
            el('p', '', '履约仓　' + order.warehouse_id),
            el('p', '', '运单号码　' + (order.tracking || '—')),
            el('p', '', order.delivery === 'pickup'
                ? '自提门店　' + order.store_id
                : '收件地址　' + order.address)
        ]);
        return panel;
    }

    function detail(order, label) {
        const header = append(el('div', 'queue-line'), [
            el('h2', '', order.id),
            el('span', 'route-tag ' + order.delivery, channel(order.delivery))
        ]);
        const panel = el('section', label ? 'packing-slip' : '');
        const cols = [
            {name: '序号', numeric: true, value: (r, i) => i + 1},
            {name: '品名 / 货号', value: D.name},
            {name: '单位', key: 'unit'},
            {name: '数量', numeric: true, value: r => units(r.qty_milli)}
        ];
        if (label) cols.push({name: '复核', value: () => '□'});
        else cols.push({name: '单价', numeric: true, value: r => money(r.price, order.currency)});
        append(panel, [
            header,
            el('p', 'grey', stamp(order.created_at) + '　' + stageName(order)),
            contact(order),
            el('h3', '', '包裹明细'),
            append(el('div', 'frame'), D.grid(cols, order.lines))
        ]);
        if (label) {
            panel.appendChild(el('p', 'document-total', '拣货 __________　　核验 __________　　交接 __________'));
        } else {
            append(panel, [
                el('p', 'document-total', '订单总计 ' + money(order.net, order.currency) + ' ' + order.currency),
                el('h3', '', '操作记录'),
                statusSteps(order)
            ]);
        }
        return panel;
    }

    function select(key) {
        for (const button of id('queue').querySelectorAll('button')) {
            button.setAttribute('aria-pressed', String(button.dataset.ref === key));
        }
        if (orderRequest) orderRequest.abort();
        orderRequest = D.get('web-orders/' + D.encode(key), {store_id: shop()}, order => {
            currentOrder = order;
            append(clear(id('job')), detail(order, false));
            id('job').scrollTop = 0;
            renderActions(order);
        });
    }

    function actionText(order) {
        const pickup = order.delivery === 'pickup';
        switch (order.status) {
            case 'created': return ['pay', '登记付款'];
            case 'paid': return ['pick', '开始拣货'];
            case 'picking': return ['ship', pickup ? '通知提货' : '登记发运'];
            case 'shipped': return ['complete', pickup ? '顾客提货' : '确认签收'];
            default: return null;
        }
    }

    function renderActions(order) {
        const actions = clear(id('buttons'));
        const next = actionText(order);
        const print = button('打印装箱单', () => D.print(detail(order, true)));
        actions.appendChild(print);
        actions.appendChild(el('span', 'flex'));
        if (next) {
            if (order.status !== 'shipped') {
                actions.appendChild(button('取消订单', () => confirmAction(order, 'cancel', '取消订单'), 'danger'));
            }
            actions.appendChild(button(next[1], () => confirmAction(order, ...next), 'positive'));
        } else {
            actions.appendChild(el('b', '', stageName(order)));
        }
    }

    function confirmAction(order, action, label) {
        if (!requireStaff()) return;
        const panel = append(el('div', 'form-list'), [
            D.field('订单号', el('b', '', order.id)),
            D.field('收件人', el('b', '', order.recipient)),
            D.field('订单金额', el('b', '', money(order.net, order.currency) + ' ' + order.currency)),
            D.field('经办', el('b', '', staff()))
        ]);
        const tracking = D.input(order.tracking || '');
        const reason = D.input('');
        const method = D.select([{id:'wallet',name:'移动支付'},{id:'card',name:'银行卡'}]);
        if (action === 'ship' && order.delivery === 'delivery') {
            tracking.required = true;
            panel.appendChild(D.field('运单号码', tracking));
        }
        if (action === 'cancel') {
            reason.required = true;
            panel.appendChild(D.field('撤销原因', reason));
        }
        if (action === 'pay') panel.appendChild(D.field('支付方式', method));
        D.open(label, panel, '确认', failed => {
            const params = {
                store_id: shop(),
                operator: staff(),
                method: action === 'pay' ? method.value : undefined,
                reason: reason.value.trim() || undefined,
                tracking: tracking.value.trim() || undefined
            };
            D.post('web-orders/' + D.encode(order.id) + '/' + action, params, updated => {
                D.close();
                D.note(updated.id + '　' + stageName(updated));
                queue(page, updated.id);
            }, failed);
        });
    }

    function pickable(row) {
        return row.status === 'paid' || row.status === 'picking';
    }

    function collate(list) {
        const lines = new Map();
        for (const order of list) {
            for (const line of order.lines) {
                let group = lines.get(line.sku);
                if (!group) {
                    group = {sku: line.sku, name: line.name, unit: line.unit, total: 0, orders: []};
                    lines.set(line.sku, group);
                }
                group.total += Math.floor(line.qty_milli / 1000);
                group.orders.push(order.id + ' × ' + units(line.qty_milli));
            }
        }
        const fields = [
            {name: '商品 / 货号', value: D.name},
            {name: '出库单位', key: 'unit'},
            {name: '合计数量', numeric: true, key: 'total'},
            {name: '分件', value: r => r.orders.map(item => el('p', '', item))},
            {name: '实拣', value: () => '________'}
        ];
        const sorted = Array.from(lines.values()).sort((a,b) => a.sku.localeCompare(b.sku));
        const panel = append(el('div', 'packing-slip'), [
            el('h2', '', D.store().name + ' · 合并拣货'),
            el('p', 'pick-summary', list.length + ' 张销售单　' + sorted.length + ' 个品种　' + staff()),
            append(el('div', 'frame'), D.grid(fields, sorted))
        ]);
        D.open('合并拣货', panel, '打印', done => {
            D.print(panel);
            done();
        }, true);
    }

    function pickSheet() {
        if (!requireStaff()) return;
        const codes = el('div', 'sheet-codes');
        for (const order of consignments.filter(pickable)) {
            const check = el('input');
            check.type = 'checkbox';
            check.value = order.id;
            check.checked = true;
            append(codes, append(el('label'), [check, order.id, order.recipient]));
        }
        D.open('选择拣货单', [
            el('p', '', '本页已付款与拣货中的订单可合并打印。'),
            codes
        ], '生成清单', async failed => {
            const boxes = Array.from(codes.querySelectorAll(':checked'));
            if (!boxes.length) return failed('请选择至少一张单据');
            const reads = boxes.map(box => new Promise((resolve, reject) => {
                D.get('web-orders/' + D.encode(box.value), {store_id: shop()}, resolve, reject);
            }));
            try {
                collate(await Promise.all(reads));
            } catch (message) {
                failed(String(message));
            }
        }, true);
    }

    function openTasks() {
        const list = el('div', 'frame');
        const pager = el('div', 'page-controls');
        const taskState = D.select([{id: '', name: '全部状态'}].concat(
            Object.keys(results).map(key => ({id: key, name: results[key]}))
        ));
        const kind = D.select(Object.keys(routines).map(k => ({id: k, name: routines[k]})));
        const priority = D.amount('5', '1');
        priority.min = '1';
        priority.max = '9';
        priority.className = 'col-qty';
        let current = 1;
        function fire() {
            const payload = {store_id: shop(), kind: kind.value, priority: Number(priority.value)};
            D.post('tasks', payload, () => {
                taskState.value = '';
                load(1);
            });
        }
        function show(task) {
            D.get('tasks/' + D.encode(task.id), {store_id: shop()}, entry => {
                const result = entry.error || JSON.stringify(entry.result || {}, null, 2);
                const view = [
                    el('p', '', '登记 ' + stamp(entry.created_at)),
                    el('p', '', '开始 ' + stamp(entry.started_at)),
                    el('p', '', '完成 ' + stamp(entry.finished_at)),
                    el('pre', 'payload', result),
                    button('返回任务列表', openTasks)
                ];
                D.open(entry.title || entry.id, view);
            });
        }
        function update(task, action) {
            D.post('tasks/' + D.encode(task.id) + '/' + action, {store_id: shop()}, () => load(current));
        }
        function controls(r) {
            const buttons = [button('明细', () => show(r))];
            if (['queued','running'].includes(r.status)) buttons.push(button('取消', () => update(r, 'cancel')));
            if (['failed','cancelled'].includes(r.status)) buttons.push(button('重试', () => update(r, 'retry')));
            return buttons;
        }
        function load(n) {
            current = n;
            D.get('tasks', {store_id: shop(), page: n, status: taskState.value}, response => {
                append(clear(list), D.grid([
                    {name: '任务', value: r => [r.title, el('small', '', r.id)]},
                    {name: '提交时间', value: r => stamp(r.created_at)},
                    {name: '优先级', numeric: true, key: 'priority'},
                    {name: '状态', value: r => results[r.status] || r.status},
                    {name: '进度', numeric: true, value: r => r.progress + '%'},
                    {name: '操作', value: controls}
                ], response.items));
                D.pager(pager, response, load);
            });
        }
        const tools = append(el('div', 'fields'), [
            D.field('任务', kind), D.field('优先级', priority), button('提交', fire),
            el('span', 'flex'), taskState, button('刷新', () => load(current))
        ]);
        taskState.onchange = () => load(1);
        D.open('后台任务 · ' + D.store().name, [tools, list, pager], null, null, true);
        load(1);
    }

    id('staff').value = localStorage.getItem('dispatch.operator') || '';
    id('staff').onchange = () => localStorage.setItem('dispatch.operator', staff());
    id('term').value = '';
    id('refresh').onclick = () => queue(page, currentOrder && currentOrder.id);
    id('bundle').onclick = pickSheet;
    id('tasks').onclick = openTasks;
    id('find').onsubmit = event => {
        event.preventDefault();
        queue(1);
    };
    id('stage').onchange = () => queue(1);
    D.options(id('stage'), [{id: '', name: '全部环节'}].concat(
        Object.keys(flow).map(key => ({id: key, name: flow[key]}))
    ), '');
    D.keymap({F2: id('refresh').onclick});
    D.connect(() => queue(1));
}(Desk));
