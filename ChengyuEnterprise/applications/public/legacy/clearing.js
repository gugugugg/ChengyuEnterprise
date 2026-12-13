/* 集团内勤原币清册。集团本位币 CNY，日元不设辅币。 */
(function (D) {
    'use strict';
    const {button, id, el, money, append, clear} = D;
    const currencyUnits = {USD: '美元', JPY: '日元', CNY: '人民币'};
    const byId = new Map();
    let date;
    let debits;
    let debitRead;
    let fxRead;
    let rateSheet;

    function currencyList(initial) {
        return D.select(['USD','JPY'].map(currency => ({
            id: currency, name: currencyUnits[currency] + ' ' + currency
        })), initial);
    }

    function highlight(row) {
        return el('b', row.status === 'confirmed' ? 'incoming' : 'issue',
            row.status === 'confirmed' ? '确认' : '草稿');
    }

    function translated(row) {
        return money(row.cny_net, 'CNY');
    }

    function bank(row) {
        return byId.has(row.store_id) ? byId.get(row.store_id).name : row.store_id;
    }

    function statement(parts) {
        const totals = {};
        let net = 0;
        let count = 0;
        for (const doc of parts) {
            if (doc.status !== 'confirmed') continue;
            totals[doc.currency] = (totals[doc.currency] || 0) + doc.net;
            net += doc.cny_net;
            count++;
        }
        const lines = el('div', 'ledger-totals');
        lines.appendChild(el('b', '', count + ' 张已确认'));
        Object.keys(totals).sort().forEach(currency => {
            lines.appendChild(el('span', '', currency + ' ' + money(totals[currency], currency)));
        });
        lines.appendChild(el('span', 'major', '本页折合 ' + money(net, 'CNY') + ' 元'));
        return lines;
    }

    function reconciliation(doc) {
        const rows = append(el('div', 'form-list'), [
            D.field('结算单号', el('b', '', doc.id)),
            D.field('营业机构', el('span', '', bank(doc))),
            D.field('申报账期', el('span', '', doc.month)),
            D.field('币种', el('span', '', currencyUnits[doc.currency])),
            D.field('原币净额', el('b', '', money(doc.net, doc.currency))),
            D.field('结算汇率', el('b', '', doc.exchange_rate)),
            D.field('人民币元', el('b', 'total', translated(doc))),
            D.field('日期', el('span', '', D.stamp(doc.created_at))),
            D.field('状态', highlight(doc))
        ]);
        if (doc.status === 'draft') {
            D.open('待确认结算单', rows, '确认结算', failed => {
                D.post('settlements/' + D.encode(doc.id) + '/confirm', {store_id: doc.store_id}, () => {
                    D.close();
                    reload();
                    D.note('结算单已确认　' + doc.id);
                }, failed);
            });
        } else {
            D.open('结算单', rows, '打印留存', done => {
                D.print(rows);
                done();
            });
        }
    }

    const columns = [
        {name: '机构', value: bank},
        {name: '账期', key: 'month'},
        {name: '原币', key: 'currency'},
        {name: '净额', numeric: true, value: r => money(r.net, r.currency)},
        {name: '汇率', numeric: true, key: 'exchange_rate'},
        {name: '折合人民币', numeric: true, value: translated},
        {name: '状态', value: highlight},
        {name: '操作', value: r => button('核对', () => reconciliation(r))}
    ];

    function readDocs(n) {
        if (debitRead) debitRead.abort();
        const query = {month: id('period').value, store_id: id('entity').value, page: n, limit: 25};
        debitRead = D.get('settlements', query, response => {
            debits = response;
            D.putGrid('documents', columns, response, readDocs);
            D.text('group-month', query.month || '全部期间');
            const totals = statement(response.items);
            totals.id = 'balance';
            id('balance').replaceWith(totals);
            id('print').disabled = !response.items.length;
        });
    }

    function printSheet() {
        const sheet = append(el('div'), [
            el('h2', '', '集团往来对账联'),
            el('p', '', '账期 ' + (id('period').value || '全部期间') + '　页码 ' + debits.page),
            D.grid(columns.slice(0, -1), debits.items),
            statement(debits.items),
            el('p', '', '复核 __________________　　　经办 __________________')
        ]);
        D.print(sheet);
    }

    function rates(n) {
        if (fxRead) fxRead.abort();
        const query = {currency: id('currency').value, page: n, limit: 25};
        fxRead = D.get('fx/rates', query, response => {
            rateSheet = response.items;
            D.putGrid('rates', [
                {name: '日期', key: 'date'},
                {name: '币种', key: 'currency'},
                {name: '汇率', numeric: true, key: 'rate'},
                {name: '来源', key: 'source'},
                {name: '操作', value: r => button('换算', () => convert(r))}
            ], response, rates);
        });
    }

    function convert(selected) {
        const initial = selected || (rateSheet && rateSheet[0]);
        const currency = currencyList(initial ? initial.currency : 'USD');
        const amount = D.amount('1');
        const rate = D.amount(initial ? String(initial.rate) : '', '0.000001');
        rate.min = '0.000001';
        const output = el('b', 'total');
        const fields = append(el('div', 'form-list'), [
            D.field('币种', currency),
            D.field('原币金额', amount),
            D.field('汇率', rate),
            D.field('人民币元', output)
        ]);
        function calculate() {
            amount.step = currency.value === 'JPY' ? '1' : '0.01';
            const dollars = Math.round(Number(amount.value) * 100);
            const cents = Math.round(dollars * Number(rate.value));
            output.textContent = money(cents, 'CNY');
        }
        currency.onchange = () => {
            const item = rateSheet.find(row => row.currency === currency.value);
            if (item) rate.value = item.rate;
            calculate();
        };
        amount.oninput = rate.oninput = calculate;
        calculate();
        D.open('人民币换算', fields);
    }

    function newRate() {
        const currency = currencyList(id('currency').value || 'USD');
        const value = D.amount('', '0.000001');
        value.min = '0.000001';
        const when = D.input(date, 'date');
        when.required = true;
        const source = D.input('集团财务');
        const fields = append(el('div', 'form-list'), [
            D.field('牌价日期', when),
            D.field('原币币种', currency),
            D.field('每单位人民币', value),
            D.field('数据来源', source)
        ]);
        D.open('登记牌价', fields, '登记', failed => {
            const data = {
                date: when.value,
                currency: currency.value,
                rate: value.value,
                source: source.value.trim()
            };
            D.post('fx/rates', data, () => {
                D.close();
                id('currency').value = data.currency;
                rates(1);
            }, failed);
        });
    }

    function draft() {
        const shop = D.select(Array.from(byId.values()), id('entity').value);
        const month = D.input(id('period').value, 'month');
        month.required = true;
        const fields = append(el('div', 'form-list'), [
            D.field('往来机构', shop),
            D.field('账期', month)
        ]);
        D.open('开立集团结算单', fields, '开单', failed => {
            D.post('settlements', {store_id: shop.value, month: month.value}, doc => {
                id('entity').value = shop.value;
                id('period').value = month.value;
                readDocs(1);
                reconciliation(doc);
            }, failed);
        });
    }

    function reload() {
        readDocs(1);
        rates(1);
    }

    id('period').onchange = () => readDocs(1);
    id('entity').onchange = () => readDocs(1);
    id('currency').onchange = () => rates(1);
    id('refresh').onclick = reload;
    id('create').onclick = draft;
    id('print').onclick = printSheet;
    id('check').onclick = () => convert();
    id('new-rate').onclick = newRate;
    D.connect(status => {
        status.stores.forEach(row => byId.set(row.id, row));
        date = status.business_date;
        id('period').value = date.slice(0, 7);
        D.options(id('entity'), [{id: '', name: '全部机构'}].concat(status.stores), '');
        reload();
    });
}(Desk));
