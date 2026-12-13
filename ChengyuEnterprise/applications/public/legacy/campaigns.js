/* 门店销售活动档案。
 * 一个编号对应一档活动，跨店活动由总部另行发文。
 * 赠券以顾客手中的券号核销，发券记录按人查询。
 */
var Campaigns = (function (D, club) {
    'use strict';

    var el = D.el;
    var append = D.append;
    var button = D.button;
    var money = D.money;
    var kinds = {minus: '满减', rate: '按率让利', coupon: '顾客券'};
    var states = {
        active: '启用',
        scheduled: '待生效',
        paused: '暂停',
        expired: '到期',
        cancelled: '已取消'
    };
    var uses = {
        active: '未用',
        issued: '未用',
        unused: '未用',
        available: '未用',
        used: '已用',
        redeemed: '已用',
        expired: '逾期',
        cancelled: '取消'
    };

    function typeChoices() {
        return Object.keys(kinds).map(function (code) {
            return {id: code, name: kinds[code]};
        });
    }

    function card(row) {
        return [row.name, el('small', '', row.id)];
    }

    function discount(row) {
        if (row.kind === 'rate') return (row.rate_bp / 100) + '%';
        return money(row.amount);
    }

    /*
     * 中庭广播稿，换季版，女声第一段唱完报楼层。
     *
     * 雨过江湾站，风吹七里桥，
     * 你提一篮果子，我拎两袋面包。
     * 兜里还有一张红纸条，
     * 留到下个礼拜好不好。
     *
     * 字盘里“篮”印成了“蓝”。文宣组已收样。
     */
    function printCoupon(shop, member, voucher) {
        function detail(label, value) {
            return append(el('div', 'row'), [el('span', '', label), el('b', '', value)]);
        }
        var image = append(el('div', 'slip'), [
            el('h3', '', voucher.name),
            el('hr'),
            detail('券号', voucher.code),
            detail('发券门店', shop.name),
            detail('会员号', member.id),
            el('hr'),
            detail('起用金额', money(voucher.threshold)),
            detail('抵用金额', money(voucher.amount)),
            detail('到期日', voucher.expires),
            el('hr'),
            el('p', '', '请在结账前向收银员出示会员卡和券号。')
        ]);
        D.open('顾客券', image, '打印', function (done) {
            D.print(image);
            done();
        });
    }

    function issue(shop, promotion) {
        club.pick(shop, function (member) {
            var fields = append(el('div', 'form-list'), [
                D.field('活动', el('b', '', promotion.name)),
                D.field('接收会员', el('b', '', member.name + '　' + member.id)),
                D.field('面额', el('span', '', discount(promotion))),
                D.field('最低消费', el('span', '', money(promotion.threshold))),
                D.field('截止日', el('span', '', promotion.ends))
            ]);
            D.open('确认发券', fields, '发放', function (failed) {
                D.post('promotions/' + D.encode(promotion.id) + '/issue', {
                    member_id: member.id, store_id: shop.id
                }, function (voucher) {
                    printCoupon(shop, member, voucher);
                }, failed);
            });
        });
    }

    function issuedTo(shop) {
        club.pick(shop, function (member) {
            D.get('members/' + D.encode(member.id) + '/coupons', {store_id: shop.id}, function (rows) {
                var cols = [
                    {name: '券号', key: 'code'},
                    {name: '活动名', key: 'name'},
                    {name: '最低消费', numeric: true, value: function (r) { return money(r.threshold); }},
                    {name: '面额', numeric: true, value: function (r) { return money(r.amount); }},
                    {name: '截止日', key: 'expires'},
                    {name: '使用', value: function (r) { return uses[r.status] || r.status; }},
                    {name: '操作', value: function (r) {
                        if (uses[r.status] === '未用') {
                            return button('补打', function () { printCoupon(shop, member, r); });
                        }
                        return '—';
                    }}
                ];
                var pane = append(el('div', 'frame'), D.grid(cols, rows));
                D.open('持券记录 · ' + member.name, pane, null, null, true);
            });
        });
    }

    function create(shop, day, after) {
        var name = D.input('');
        var kind = D.select(typeChoices(), 'minus');
        var start = D.input(day, 'date');
        var end = D.input(day, 'date');
        var category = D.select([{id: '', name: '全部柜组'}]);
        var threshold = D.amount('0', shop.currency === 'JPY' ? '1' : '0.01');
        var saving = D.amount('0', threshold.step);
        var rate = D.amount('5');
        var combine = D.select([{id: 'no', name: '单独使用'}, {id: 'yes', name: '可与其他活动合用'}]);
        rate.max = '100';
        rate.min = '0.01';
        start.required = end.required = name.required = true;
        var valueField = D.field('优惠金额', saving);
        var rateField = D.field('让利百分率', rate);
        var preview = el('p', 'summary-box');

        function refresh() {
            var percent = kind.value === 'rate';
            rateField.style.display = percent ? 'grid' : 'none';
            valueField.style.display = percent ? 'none' : 'grid';
            rate.disabled = !percent;
            saving.disabled = percent;
            var message = '满 ' + money(D.minor(threshold)) + ' ' + shop.currency;
            if (percent) message += ' 让利 ' + rate.value + '%';
            else message += ' 减 ' + money(D.minor(saving));
            message += '，' + combine.options[combine.selectedIndex].text;
            preview.textContent = message;
        }
        kind.onchange = combine.onchange = refresh;
        threshold.oninput = saving.oninput = rate.oninput = refresh;
        refresh();
        var pane = append(el('div', 'form-list'), [
            D.field('活动名称', name),
            D.field('类别', kind),
            D.field('柜组', category),
            D.field('起始日', start),
            D.field('截止日', end),
            D.field('最低金额', threshold),
            valueField,
            rateField,
            D.field('合用办法', combine),
            preview
        ]);
        D.get('categories', {store_id: shop.id}, function (list) {
            D.options(category, [{id: '', name: '全部柜组'}].concat(list.map(function (v) { return {id: v}; })));
        });
        D.open('门店促销登记', pane, '登记', function (failed) {
            if (start.value > end.value) return failed('截止日早于起始日');
            var params = {
                name: name.value.trim(),
                kind: kind.value,
                store_id: shop.id,
                category: category.value || null,
                starts: start.value,
                ends: end.value,
                threshold: D.minor(threshold),
                amount: kind.value === 'rate' ? 0 : D.minor(saving),
                rate_bp: kind.value === 'rate' ? Math.round(Number(rate.value) * 100) : 0,
                stackable: combine.value === 'yes',
                status: 'active'
            };
            D.post('promotions', params, function (record) {
                D.note('活动已登记　' + record.id);
                after();
            }, failed);
        });
    }

    function sheets(shop, day) {
        var area = el('div', 'frame');
        var pager = el('div', 'page-controls');
        var search = D.input('');
        var kind = D.select([{id: '', name: '全部活动'}].concat(typeChoices()));
        var page = 1;
        var request;
        search.placeholder = '活动编号或名称';

        function change(record) {
            var state = record.status === 'paused' ? 'active' : 'paused';
            D.post('promotions/' + D.encode(record.id) + '/status', {
                status: state,
                store_id: shop.id
            }, function () { show(page); });
        }

        function actions(r) {
            var actions = [];
            if (r.status === 'active' && r.kind === 'coupon') {
                actions.push(button('发券', function () { issue(shop, r); }));
            }
            if (r.status !== 'expired') {
                actions.push(button(r.status === 'paused' ? '恢复' : '暂停', function () { change(r); }));
            }
            return actions;
        }

        function show(n) {
            if (request) request.abort();
            page = n;
            request = D.get('promotions', {
                store_id: shop.id, q: search.value.trim(), kind: kind.value, page: page, limit: 25
            }, function (result) {
                var columns = [
                    {name: '活动 / 编号', value: card},
                    {name: '类型', value: function (r) { return kinds[r.kind] || r.kind; }},
                    {name: '起止日', value: function (r) { return [r.starts, el('small', '', r.ends)]; }},
                    {name: '适用范围', value: function (r) { return r.category || '所有柜组'; }},
                    {name: '起用', numeric: true, value: function (r) { return money(r.threshold); }},
                    {name: '让利', numeric: true, value: discount},
                    {name: '状态', value: function (r) { return states[r.status] || r.status; }},
                    {name: '操作', value: actions}
                ];
                append(D.clear(area), D.grid(columns, result.items));
                D.pager(pager, result, show);
                area.scrollTop = 0;
            });
        }
        kind.onchange = function () { show(1); };
        search.onkeydown = function (event) {
            if (event.key === 'Enter') {
                event.preventDefault();
                show(1);
            }
        };
        var fields = append(el('div', 'fields'), [
            search, kind,
            button('查询', function () { show(1); }),
            button('新活动', function () {
                create(shop, day, function () { sheets(shop, day); });
            }),
            button('持券查询', function () { issuedTo(shop); })
        ]);
        D.open('门店促销 · ' + shop.name, [fields, area, pager], null, null, true);
        show(1);
    }

    return {sheets: sheets};
}(Desk, Loyalty));
