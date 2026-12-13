/* 门店会籍操作。收银机与服务台采用同一套会员查询。 */
var Loyalty = (function (D) {
    'use strict';
    var el = D.el;
    var button = D.button;
    var append = D.append;

    var states = {
        active: '正常',
        frozen: '冻结',
        merged: '已合并'
    };
    var levels = ['普通', '银卡', '金卡', '铂金'];

    function code(row) {
        return [row.name, el('small', '', row.id)];
    }

    function create(shop, update) {
        var name = D.input('');
        var phone = D.input('', 'tel');
        var birth = D.input('', 'date');
        name.required = true;
        phone.required = true;
        var fields = append(el('div', 'form-list'), [
            el('p', '', shop.name),
            D.field('姓名', name),
            D.field('手机号', phone),
            D.field('生日', birth)
        ]);
        D.open('新会员登记', fields, '登记', function (failed) {
            var params = {
                store_id: shop.id,
                name: name.value.trim(),
                phone: phone.value.trim(),
                birthday: birth.value || undefined
            };
            D.post('members', params, function (item) {
                D.close();
                update(item);
            }, failed);
        });
    }

    function pick(shop, use) {
        var input = D.input('');
        input.placeholder = '会员编号 / 手机号 / 姓名';
        var result = el('div', 'frame');
        var pager = el('div', 'page-controls');
        var controls = append(el('div', 'fields'), [
            append(el('label', 'flex'), [input]),
            button('查找', function () { find(1); }),
            button('开卡', function () { create(shop, use); })
        ]);
        var job;
        function find(page) {
            if (job) job.abort();
            job = D.get('members', {q: input.value.trim(), page: page, limit: 12}, function (members) {
                append(D.clear(result), D.grid([
                    {name: '姓名 / 会员号', value: code},
                    {name: '手机号', key: 'phone'},
                    {name: '等级', key: 'tier'},
                    {name: '积分', numeric: true, key: 'points'},
                    {name: '余额', numeric: true, value: function (m) { return D.money(m.balance); }},
                    {name: '选择', value: function (m) {
                        if (m.status !== 'active') return states[m.status] || m.status;
                        return button('使用', function () { D.close(); use(m); });
                    }}
                ], members.items));
                result.scrollTop = 0;
                D.pager(pager, members, find);
            });
        }
        D.open('会员识别', [controls, result, pager], null, null, true);
        input.onkeydown = function (e) {
            if (e.key === 'Enter') {
                e.preventDefault();
                find(1);
            }
        };
        find(1);
    }

    function couponDescription(coupon) {
        return [
            coupon.name, '满' + D.money(coupon.threshold) + '减' + D.money(coupon.amount),
            '至' + coupon.expires, coupon.code
        ].join('　');
    }

    function offers(shop, info, update) {
        var ref = 'members/' + D.encode(info.member_id);
        D.get(ref, {store_id: shop.id}, function (member) {
            D.get(ref + '/coupons', {store_id: shop.id}, function (coupons) {
                var points = D.amount(String(info.points || 0), '1');
                points.max = member.points;
                var now = D.id('trade-date').textContent.slice(-10);
                var list = coupons.filter(function (coupon) {
                    return ['active', 'issued', 'available', 'unused'].indexOf(coupon.status) >= 0 &&
                        coupon.expires > now;
                }).map(function (c) {
                    return {id: c.code, name: couponDescription(c)};
                });
                var code = D.select([{id: '', name: '本次不用券'}].concat(list), info.coupon);
                var pane = append(el('div', 'form-list'), [
                    el('p', '', member.name + '　' + member.tier + '　可用 ' + member.points + ' 分'),
                    D.field('优惠券', code),
                    D.field('积分抵扣', points),
                    el('p', 'grey', '抵扣额以本单核价结果为准。')
                ]);
                D.open('会员优惠', pane, '使用', function () {
                    D.close();
                    update(code.value, Number(points.value));
                });
            });
        });
    }

    function edit(row, update) {
        var name = D.input(row.name);
        var phone = D.input(row.phone, 'tel');
        var birthday = D.input(row.birthday, 'date');
        phone.required = true;
        name.required = true;
        var pane = append(el('div', 'form-list'), [
            el('p', '', row.id + '　入会日 ' + D.stamp(row.joined_at)),
            D.field('姓名', name),
            D.field('手机号', phone),
            D.field('生日', birthday)
        ]);
        D.open('会员资料变更', pane, '更新资料', function (failed) {
            D.post('members/' + D.encode(row.id) + '/edit', {
                name: name.value.trim(), phone: phone.value.trim(), birthday: birthday.value || null
            }, function (item) {
                D.close();
                update(item);
            }, failed);
        });
    }

    function adjust(row, update) {
        var direction = D.select([{id: 'in', name: '增加'}, {id: 'out', name: '扣减'}]);
        var units = D.amount('', '1');
        units.min = '1';
        var note = D.input('');
        note.required = true;
        var after = el('b');
        var pane = append(el('div', 'form-list'), [
            el('p', '', row.id + '　' + row.name),
            D.field('当前积分', el('span', '', row.points)),
            D.field('记账方向', direction),
            D.field('调整分数', units),
            D.field('调整后', after),
            D.field('变动说明', note)
        ]);
        function signed() {
            return (direction.value === 'in' ? 1 : -1) * Number(units.value);
        }
        function refresh() {
            after.textContent = String(row.points + signed());
        }
        units.oninput = refresh;
        direction.onchange = refresh;
        refresh();
        D.open('积分调整', pane, '确认调整', function (failed) {
            D.post('members/' + D.encode(row.id) + '/points', {
                store_id: D.store().id,
                delta: signed(),
                reason: note.value.trim()
            }, function () {
                D.close();
                update(row);
            }, failed);
        });
    }

    function addValue(member, after) {
        var amount = D.amount('', D.store().currency === 'JPY' ? '1' : '0.01');
        amount.min = amount.step;
        var method = D.select([
            {id: 'cash', name: '现金'},
            {id: 'card', name: '银行卡'},
            {id: 'wallet', name: '移动支付'}
        ]);
        var fields = append(el('div', 'form-list'), [
            el('p', '', member.id + '　' + member.name),
            D.field('储值余额', el('b', '', D.money(member.balance) + ' ' + D.store().currency)),
            D.field('续存金额', amount),
            D.field('付款方式', method)
        ]);
        D.open('会员储值', fields, '确认收款', function (failed) {
            D.post('members/' + D.encode(member.id) + '/topup', {
                amount: D.minor(amount),
                method: method.value,
                store_id: D.store().id
            }, function (updated) {
                D.close();
                after(updated);
            }, failed);
        });
    }

    function points(member) {
        D.popupList('积分流水 · ' + member.name, 'members/' + D.encode(member.id) + '/points', {}, [
            {name: '时间', value: function (r) { return D.stamp(r.created_at); }},
            {name: '变动', numeric: true, value: function (r) {
                return el('b', r.delta < 0 ? 'issue' : 'incoming', (r.delta > 0 ? '+' : '') + r.delta);
            }},
            {name: '余额', numeric: true, key: 'balance'},
            {name: '事由', key: 'reason'},
            {name: '关联单', key: 'ref'}
        ]);
    }

    function index(shop, update) {
        var search = D.input('');
        search.placeholder = '姓名、会员号或手机号';
        var tier = D.select([{id: '', name: '所有等级'}].concat(levels.map(function (v) { return {id: v}; })));
        var frame = el('div', 'frame');
        var pager = el('div', 'page-controls');
        var head = append(el('div', 'fields'), [
            search, tier,
            button('查询', function () { find(1); }),
            button('新会员', function () { create(shop, update); })
        ]);
        var page = 1;
        function actions(row) {
            var list = [button('积分流水', function () { points(row); })];
            if (row.status === 'active') {
                list.push(button('资料', function () { edit(row, update); }));
                list.push(button('调分', function () { adjust(row, update); }));
                list.push(button('储值', function () { addValue(row, update); }));
            }
            return list;
        }
        function find(n) {
            page = n;
            var params = {page: page, limit: 20, q: search.value.trim()};
            D.get('members', params, function (result) {
                var list = result.items.filter(function (r) { return !tier.value || r.tier === tier.value; });
                var cols = [
                    {name: '姓名 / 卡号', value: code},
                    {name: '联系电话', key: 'phone'},
                    {name: '等级', key: 'tier'},
                    {name: '积分', key: 'points', numeric: true},
                    {name: '储值', value: function (r) { return D.money(r.balance); }, numeric: true},
                    {name: '状态', value: function (r) { return states[r.status] || r.status; }},
                    {name: '操作', value: actions}
                ];
                append(D.clear(frame), D.grid(cols, list));
                D.pager(pager, result, find);
                frame.scrollTop = 0;
            });
        }
        search.onkeydown = function (e) {
            if (e.key === 'Enter') {
                e.preventDefault();
                find(1);
            }
        };
        tier.onchange = function () { find(1); };
        D.open('会籍服务', [head, frame, pager], null, null, true);
        find(1);
    }

    return {pick: pick, offers: offers, index: index};
}(Desk));
