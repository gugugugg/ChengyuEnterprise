/* 门店工作站公用输入、清册和票样。
 * 栏位取数走柜组内的营业机构，报表中心另外指定门店。
 */
var Desk = (function () {
    'use strict';

    var noticeTimer;
    var store = null;
    var company = '';
    var overlay;
    var openingControl;

    function el(name, className, value) {
        var node = document.createElement(name);
        if (className) node.className = className;
        if (value !== undefined && value !== null) node.textContent = value;
        return node;
    }

    function id(key) {
        return document.getElementById(key);
    }

    function clear(node) {
        while (node.firstChild) node.removeChild(node.firstChild);
        return node;
    }

    function place(node, content) {
        if (content == null) return;
        if (Array.isArray(content)) {
            content.forEach(function (item) { place(node, item); });
        } else if (content.nodeType) {
            node.appendChild(content);
        } else {
            node.appendChild(document.createTextNode(String(content)));
        }
    }

    function append(parent, child) {
        place(parent, child);
        return parent;
    }

    function text(key, value) {
        id(key).textContent = value;
    }

    function button(caption, action, style) {
        var b = el('button', style, caption);
        b.type = 'button';
        b.onclick = action;
        return b;
    }

    function note(value, error) {
        var panel = id('service-note');
        clearTimeout(noticeTimer);
        panel.className = error ? 'notice-error' : '';
        panel.textContent = value;
        noticeTimer = setTimeout(function () {
            panel.textContent = '';
        }, error ? 6200 : 3400);
    }

    function query(params) {
        var pairs = [];
        Object.keys(params || {}).forEach(function (key) {
            var val = params[key];
            if (val !== undefined && val !== null && val !== '') {
                pairs.push(encodeURIComponent(key) + '=' + encodeURIComponent(val));
            }
        });
        return pairs.length ? '?' + pairs.join('&') : '';
    }

    function request(method, path, payload, done, failed) {
        var xhr = new XMLHttpRequest();
        var suffix = method === 'GET' ? query(payload) : '';
        xhr.open(method, '/api/' + path + suffix);
        xhr.setRequestHeader('Accept', 'application/json');
        if (method === 'POST') xhr.setRequestHeader('Content-Type', 'application/json');
        xhr.onload = function () {
            var response;
            try {
                response = JSON.parse(xhr.responseText);
            } catch (err) {
                reject('没有收到营业服务回单');
                return;
            }
            if (xhr.status >= 200 && xhr.status < 300) {
                done(response.data);
            } else {
                reject(response.error || '业务未完成，请核对单据');
            }
        };
        function reject(message) {
            if (failed) failed(message);
            else note(message, true);
        }
        xhr.onerror = function () {
            reject('营业服务未连接，请检查柜台网络');
        };
        xhr.send(method === 'POST' ? JSON.stringify(payload) : null);
        return xhr;
    }

    function get(path, data, success, failure) {
        return request('GET', path, data, success, failure);
    }

    function post(path, data, success, failure) {
        return request('POST', path, data, success, failure);
    }

    function encode(value) {
        return encodeURIComponent(value);
    }

    function close() {
        clear(id('modal-host'));
        overlay = null;
        if (openingControl && openingControl.isConnected) openingControl.focus();
        openingControl = null;
    }

    function open(title, body, primary, submit, large) {
        var host = clear(id('modal-host'));
        var shade = el('div', 'shade');
        var dialog = el('form', 'dialog' + (large ? ' large' : ''));
        var heading = el('h2', '', title);
        var dismiss = button('×', close);
        var content = el('div', 'dialog-body');
        var buttons = el('div', 'dialog-actions');
        var confirm;
        dismiss.setAttribute('aria-label', '关闭');
        heading.appendChild(dismiss);
        dialog.setAttribute('role', 'dialog');
        dialog.setAttribute('aria-modal', 'true');
        dialog.setAttribute('aria-label', title);
        append(content, body);
        buttons.appendChild(button(primary ? '取消' : '关闭', close));
        if (primary) {
            confirm = el('button', 'positive', primary);
            confirm.type = 'submit';
            buttons.appendChild(confirm);
        }
        dialog.onsubmit = function (event) {
            event.preventDefault();
            if (!submit || confirm.disabled) return;
            confirm.disabled = true;
            submit(function (message) {
                confirm.disabled = false;
                if (message) note(message, true);
            });
        };
        if (!overlay) openingControl = document.activeElement;
        overlay = dialog;
        append(dialog, [heading, content, buttons]);
        shade.appendChild(dialog);
        host.appendChild(shade);
        var initial = content.querySelector('input,select,button') || confirm || dismiss;
        initial.focus();
        if (initial.select) initial.select();
        return dialog;
    }

    function field(title, input) {
        return append(el('label'), [el('span', '', title), input]);
    }

    function input(value, type) {
        var control = el('input');
        control.type = type || 'text';
        control.autocomplete = 'off';
        control.value = value || '';
        return control;
    }

    function amount(value, step) {
        var control = input(value, 'number');
        control.min = '0';
        control.step = step || '0.01';
        control.required = true;
        return control;
    }

    function options(control, choices, selected) {
        clear(control);
        choices.forEach(function (choice) {
            var opt = el('option', '', choice.name || choice.id);
            opt.value = choice.id;
            opt.selected = choice.id === selected;
            control.appendChild(opt);
        });
        return control;
    }

    function select(choices, selected) {
        return options(el('select'), choices, selected);
    }

    function grid(columns, items, rowClick, empty) {
        var table = el('table');
        var headers = el('tr');
        var body = el('tbody');
        columns.forEach(function (c) {
            headers.appendChild(el('th', c.numeric ? 'num' : '', c.name));
        });
        table.appendChild(append(el('thead'), headers));
        if (!items.length) {
            var td = el('td', 'empty', empty || '没有符合条件的记录');
            td.colSpan = columns.length;
            body.appendChild(append(el('tr'), td));
        }
        items.forEach(function (item, index) {
            var tr = el('tr');
            columns.forEach(function (c) {
                var cell = el('td', c.numeric ? 'num' : '');
                var value = c.value ? c.value(item, index) : item[c.key];
                tr.appendChild(append(cell, value));
            });
            if (rowClick) tr.ondblclick = function (event) {
                if (!event.target.closest('button,input,select')) rowClick(item, index);
            };
            body.appendChild(tr);
        });
        table.appendChild(body);
        return table;
    }

    function pager(target, result, load) {
        var previous = button('上页', function () { load(result.page - 1); });
        var next = button('下页', function () { load(result.page + 1); });
        var count = Math.max(1, Math.ceil(result.total / result.limit));
        previous.disabled = result.page <= 1;
        next.disabled = result.page >= count;
        append(clear(target), [
            el('span', '', '共 ' + result.total + ' 条'),
            previous,
            el('span', '', result.page + ' / ' + count),
            next
        ]);
    }

    function putGrid(key, columns, result, load) {
        append(clear(id(key)), grid(columns, result.items));
        pager(id(key + '-nav'), result, load);
        id(key).scrollTop = 0;
    }

    function popupList(title, path, params, columns, limit) {
        var frame = el('div', 'frame');
        var nav = el('div', 'page-controls');
        function page(n) {
            params.page = n;
            params.limit = limit || 25;
            get(path, params, function (result) {
                append(clear(frame), grid(columns, result.items));
                pager(nav, result, page);
                frame.scrollTop = 0;
            });
        }
        open(title, [frame, nav], null, null, true);
        page(1);
    }

    function ratio(currency) {
        return (currency || store.currency) === 'JPY' ? 1 : 100;
    }

    function money(minor, currency) {
        var divisor = ratio(currency);
        return (Number(minor) / divisor).toFixed(divisor === 1 ? 0 : 2);
    }

    function minor(input, currency) {
        return Math.round(Number(input.value) * ratio(currency));
    }

    function units(milli) {
        return String(Number(milli) / 1000);
    }

    function qty(input) {
        return Math.round(Number(input.value) * 1000);
    }

    function stamp(value) {
        return value ? String(value).slice(0, 16).replace('T', ' ') : '—';
    }

    function name(row) {
        return [row.name, el('small', '', row.sku)];
    }

    function changeStore(target, status) {
        store = target;
        company = status.company;
        text('location', target.name + '　' + target.currency);
        text('trade-date', '营业日 ' + status.business_date);
        sessionStorage.setItem('counter.location', target.id);
    }

    function connect(ready, allow) {
        var target = sessionStorage.getItem('counter.location') || 'CN01';
        var chooser = id('store');
        function activate() {
            get('status', {store_id: target}, function (status) {
                var current = status.stores.filter(function (s) { return s.id === target; })[0] || status.store || status.stores[0];
                target = current.id;
                changeStore(current, status);
                if (chooser) options(chooser, status.stores, target);
                ready(status, current);
            });
        }
        if (chooser) chooser.onchange = function () {
            if (allow && !allow()) {
                chooser.value = target;
                return;
            }
            target = chooser.value;
            activate();
        };
        activate();
    }

    function keymap(codes) {
        document.addEventListener('keydown', function (event) {
            if (overlay) {
                if (event.key === 'Escape') close();
                if (event.key === 'Tab') {
                    var tabStops = overlay.querySelectorAll('button:enabled,input:enabled,select:enabled,textarea:enabled');
                    var first = tabStops[0];
                    var last = tabStops[tabStops.length - 1];
                    var current = document.activeElement;
                    if (event.shiftKey && current === first) {
                        event.preventDefault();
                        last.focus();
                    }
                    if (!event.shiftKey && current === last) {
                        event.preventDefault();
                        first.focus();
                    }
                }
                return;
            }
            if (event.repeat || event.isComposing || event.altKey || event.ctrlKey || event.metaKey) return;
            if (codes[event.key]) {
                event.preventDefault();
                codes[event.key]();
            }
        });
    }

    function printPanel(node) {
        append(clear(id('paper')), node.cloneNode(true));
        window.print();
    }

    return {
        el: el,
        id: id,
        text: text,
        append: append,
        clear: clear,
        button: button,
        note: note,
        get: get,
        post: post,
        encode: encode,
        open: open,
        close: close,
        input: input,
        amount: amount,
        field: field,
        select: select,
        options: options,
        grid: grid,
        pager: pager,
        putGrid: putGrid,
        popupList: popupList,
        money: money,
        minor: minor,
        qty: qty,
        units: units,
        stamp: stamp,
        name: name,
        connect: connect,
        keymap: keymap,
        print: printPanel,
        company: function () { return company; },
        store: function () { return store; }
    };
}());
