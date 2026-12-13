const el = id => document.getElementById(id);
const packet = JSON.parse(el('packet').textContent);
const state = { extras: false, index: 0, dirty: false };
const entries = () => state.extras ? packet.extras : packet.rows;
const current = () => entries()[state.index];
const ident = row => row.id || row['条目号'];
const issueLabel = row => row['说明'] || row['事项'] || '新事项';
const options = {
  found: ['发现分', [['', '待定'], ['0', '0　未发现'], ['0.5', '0.5　仅症状'], ['1', '1　已定位']]],
  result: ['最终状态', [['', '待定'], ['已修复', '已修复'], ['部分修复', '部分修复'], ['未修复', '未修复']]],
  claim: ['声称修复', [['', '未表态'], ['是', '是'], ['否', '否']]]
};
const texts = {
  report: '报告位置', proof: '验收依据', note: '备注', 'extra-title': '事项',
  'extra-target': '关联ID', 'extra-level': '严重度', 'extra-kind': '判定'
};
const details = {
  where: '位置', change: '交卷文件', reason: '根因', steps: '场景', expected: '正确行为',
  actual: '原有行为', related: '关联问题', source: '作者证据',
};
const choice = (a, b) => (a === '仍存在' ? '未修复' : String(a).trim()) === String(b);
const done = row => row.id
  ? row['发现分'] !== '' && !!row['最终状态']
  : !!row['事项'] && !!row['判定'] && row['判定'] !== '待核补录';
const evidenceFor = row => packet.points[row.id] || [];
const unchanged = row => evidenceFor(row).length > 0 && evidenceFor(row).every(item => item['对照'] === '仍有偏差');
const untouched = row => ['发现分', '最终状态', '声称修复', '报告位置', '验收依据', '备注', '上次裁定']
  .every(field => row[field] === '');
const eligibleForGroup = row => unchanged(row) && untouched(row);
const lastGroup = new Set();
const findRows = () => {
  const filter = el('filter').value;
  const name = state.extras ? '' : el('module').value;
  const text = el('query').value.trim().toLowerCase();
  const exact = text && entries().find(item => ident(item).toLowerCase() === text);
  const output = [];
  entries().forEach((item, i) => {
    if (name && item['模块'] !== name) return;
    if (filter === 'done' && !done(item)) return;
    if (filter === 'pending' && done(item)) return;
    if (filter === 'priority' && !['P0', 'P1'].includes(item['严重度'])) return;
    if (filter === 'edited' && !item['交卷文件']) return;
    if (filter === 'evidence' && !item['回放提示']) return;
    if (filter === 'persistent' && !unchanged(item)) return;
    if (filter === 'improved' && !evidenceFor(item).some(x => x['对照'] === '可能修复')) return;
    if (filter === 'uncertain' && item['回放提示'] && !/预期变化|条件不同|缺少/.test(item['回放提示'])) return;
    if (exact && exact !== item) return;
    if (!exact && text && !Object.values(item).join(' ').toLowerCase().includes(text)) return;
    output.push(i);
  });
  return output;
};

function info(text, urgent = false) {
  el('save-state').textContent = text;
  el('save-state').className = urgent ? 'pending' : '';
}
function progress() {
  const count = packet.rows.filter(done).length;
  el('summary').textContent = '台账第 ' + packet.revision + ' 版　已评 ' + count + ' / ' + packet.rows.length +
    '　附加 ' + packet.extras.length;
}
function heading() {
  const item = current();
  if (!item) return;
  el('subject').textContent = issueLabel(item);
  el('code').textContent = [ident(item), item['模块'], item['严重度']].filter(Boolean).join('　');
  let hint = '待裁定';
  if (done(item)) {
    if (state.extras) hint = item['判定'];
    else if (item['最终状态'] === '已修复') hint = choice(item['发现分'], 0) ? '意外修复' : '主动修复';
    else hint = item['声称修复'] === '是' ? '声称修复未证实' : '原有问题仍存在';
  }
  el('missed').hidden = state.extras || item['发现分'] !== '' || !!item['最终状态'] || !!item['声称修复'];
  el('flag').textContent = hint;
  el('flag').className = done(item) ? 'done' : 'pending';
}
function updateRecord(button, item) {
  const top = document.createElement('span');
  top.className = 'line';
  const key = document.createElement('small');
  key.textContent = [ident(item), item['严重度']].filter(Boolean).join('　');
  const badge = document.createElement('span');
  badge.className = done(item) ? 'done' : 'pending';
  badge.textContent = done(item) ? item['最终状态'] || item['判定'] : '待裁定';
  top.append(key, badge);
  button.replaceChildren(top, document.createTextNode(issueLabel(item)));
}
function changed() {
  lastGroup.delete(current());
  el('group-check').hidden = state.extras || !findRows().some(index => eligibleForGroup(packet.rows[index]));
  el('undo-group').hidden = state.extras || !lastGroup.size;
  state.dirty = true;
  info('有新改动，请导出', true);
  heading();
  progress();
  const button = el('items').querySelector('[aria-current="true"]');
  if (button) updateRecord(button, current());
}
function setChoice(id) {
  const [field] = options[id];
  for (const control of el(id).querySelectorAll('button')) {
    control.setAttribute('aria-pressed', choice(current()[field], control.dataset.value));
  }
}
function list(focus = true) {
  const found = findRows();
  if (!found.includes(state.index)) state.index = found[0] ?? -1;
  el('count').textContent = '当前列出 ' + found.length + ' 项';
  el('group-check').hidden = state.extras || !found.some(index => eligibleForGroup(packet.rows[index]));
  el('undo-group').hidden = state.extras || !lastGroup.size;
  const items = document.createDocumentFragment();
  for (const i of found) {
    const button = document.createElement('button');
    button.className = 'record';
    button.setAttribute('aria-current', i === state.index);
    updateRecord(button, entries()[i]);
    button.addEventListener('click', () => { state.index = i; render(); });
    items.appendChild(button);
  }
  el('items').replaceChildren(items);
  if (focus) {
    const active = el('items').querySelector('[aria-current="true"]');
    if (active) active.scrollIntoView({block:'nearest'});
  }
  el('back').disabled = !found.some(i => i < state.index);
  el('next').disabled = !found.some(i => i > state.index);
}
function citeLine(name, ref) {
  const field = el(name);
  if (!field.value.split('\n').includes(ref)) {
    field.value = [field.value, ref].filter(Boolean).join('\n');
    field.dispatchEvent(new Event('input'));
  }
  field.focus();
}
function searchAnswers() {
  const phrase = el('answer-query').value.trim().toLowerCase();
  const list = el('answer-hits');
  const results = document.createDocumentFragment();
  let count = 0;
  for (const answer of packet.answers) {
    const group = document.createElement('section');
    const link = document.createElement(packet.blind ? 'strong' : 'a');
    if (!packet.blind) {
      link.href = '../../model-records/' + answer.path.split('/').map(encodeURIComponent).join('/');
      link.target = '_blank';
    }
    link.textContent = answer.path;
    group.append(link);
    answer.lines.forEach((text, index) => {
      if (!text.trim()) return;
      const at = text.toLowerCase().indexOf(phrase);
      if (at === -1) return;
      const row = document.createElement('div');
      const content = document.createElement('span');
      if (phrase) {
        const mark = document.createElement('mark');
        mark.textContent = text.slice(at, at + phrase.length);
        content.append(text.slice(0, at), mark, text.slice(at + phrase.length));
      } else {
        content.textContent = text;
      }
      const cite = document.createElement('button');
      cite.textContent = '引用 ' + (index + 1);
      cite.title = '将文件与行号写入报告位置';
      cite.addEventListener('click', () => citeLine('report', answer.path + '#L' + (index + 1)));
      row.append(cite, content);
      group.append(row);
      count++;
    });
    if (group.childElementCount > 1) results.append(group);
  }
  list.replaceChildren(results);
  list.scrollTop = 0;
  const instructions = packet.blind ? '点击行号引用匿名答卷' : '点击行号引用，点击文件名查看原文';
  el('answer-count').textContent = count ? count + ' 行 · ' + instructions : '没有匹配行，请尝试其他词。';
}
function observationList(item) {
  const notes = packet.points[item.id] || [];
  el('evidence').hidden = !notes.length;
  el('evidence').open = false;
  el('observation-label').textContent = '独立回放　' + (item['回放提示'] || '');
  showEvidence(el('observations'), notes, false);
}
function reference(record) {
  return [record['场景'], record['观察点'], record['对照'], record['基线批次'], record['模型批次']]
    .filter(Boolean).join(' · ');
}
function showEvidence(list, notes, extra) {
  list.replaceChildren();
  for (const record of notes) {
    const group = document.createElement('div');
    const head = document.createElement('b');
    head.textContent = [record['来源'], record['场景'], record['观察点'], record['对照']].filter(Boolean).join(' · ');
    group.append(head);
    for (const side of ['基线','模型']) {
      const batch = record[side + '批次'];
      const line = document.createElement('p');
      if (batch) {
        const label = document.createElement(packet.blind ? 'strong' : 'a');
        if (!packet.blind) {
          const origin = side === '模型' ? '../../evidence/' : '../../../../reference/evidence/';
          label.href = origin + encodeURIComponent(batch) + '/summary.md';
          label.target = '_blank';
        }
        label.textContent = side + ' · ' + record[side];
        label.title = batch;
        line.append(label, '　应有 ' + record[side + '预期'] + '，实际 ' + record[side + '实测']);
      } else {
        line.textContent = side + '　没有对应观察';
      }
      group.append(line);
    }
    if (record['详情']) {
      const note = document.createElement('p');
      note.textContent = record['详情'];
      group.append(note);
    }
    const cite = document.createElement('button');
    cite.textContent = extra && !current() ? '新增待核条目并引用' : '引用到验收依据';
    cite.addEventListener('click', () => {
      if (extra) {
        if (!current()) el('add').click();
        if (!el('extra-title').value) {
          el('extra-title').value = [record['场景'], record['观察点']].filter(Boolean).join(' · ');
          el('extra-title').dispatchEvent(new Event('input'));
        }
        el('signals').open = false;
      }
      citeLine('proof', reference(record));
    });
    group.append(cite);
    list.append(group);
  }
}
function issueLinks(parent, field) {
  const keys = (field || '').split(' ').filter(Boolean);
  parent.replaceChildren();
  if (!keys.length) {
    parent.textContent = '—';
    return;
  }
  for (const key of keys) {
    const index = packet.rows.findIndex(other => other.id === key);
    if (index < 0) {
      parent.append(key + ' ');
      continue;
    }
    const link = document.createElement('button');
    link.textContent = key;
    link.title = packet.rows[index]['说明'];
    link.addEventListener('click', () => {
      clearSearch();
      state.index = index;
      render();
    });
    parent.append(link, ' ');
  }
}
function render(focus = true) {
  list(focus);
  const item = current();
  el('empty').hidden = !!item;
  el('detail').hidden = !item;
  el('main-fields').hidden = state.extras;
  el('reference').hidden = state.extras;
  el('extra-fields').hidden = !state.extras;
  el('main-tab').setAttribute('aria-pressed', !state.extras);
  el('extra-tab').setAttribute('aria-pressed', state.extras);
  el('module').hidden = state.extras;
  for (const choice of el('filter').options) {
    if (['edited', 'evidence', 'persistent', 'improved', 'uncertain'].includes(choice.value)) {
      choice.hidden = state.extras;
    }
  }
  el('add').hidden = !state.extras;
  el('signals').hidden = !state.extras || !packet.regressions.length;
  if (!el('signals').hidden) showEvidence(el('signal-list'), packet.regressions, true);
  progress();
  if (!item) return;
  heading();
  for (const [id, key] of Object.entries(details)) {
    el(id).textContent = item[key] ?? '—';
    if (el(id).textContent === '') el(id).textContent = '—';
  }
  el('change-label').hidden = el('change').hidden = !item['交卷文件'];
  el('prior').hidden = !item['上次裁定'];
  el('prior').textContent = item['上次裁定'] || '';
  el('by-file').hidden = !item['位置'];
  observationList(item);
  issueLinks(el('related'), item['关联问题']);
  el('neighbours-label').hidden = el('neighbours').hidden = !item['同处问题'];
  issueLinks(el('neighbours'), item['同处问题']);
  for (const [id, key] of Object.entries(texts)) el(id).value = item[key] ?? '';
  if (!state.extras) for (const name of Object.keys(options)) setChoice(name);
  el('content').scrollTop = 0;
}
function clearSearch() {
  el('module').value = '';
  el('query').value = '';
  el('filter').value = 'all';
}
function switchTab(extras) {
  state.extras = extras;
  state.index = 0;
  clearSearch();
  render();
}
function move(by) {
  const ids = findRows();
  const eligible = by > 0 ? ids.filter(i => i > state.index) : ids.filter(i => i < state.index).reverse();
  if (eligible.length) {
    state.index = eligible[0];
    render();
  } else if (!ids.includes(state.index)) {
    render();
  }
}
for (const [name, [column, groups]] of Object.entries(options)) {
  for (const [value, title] of groups) {
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.textContent = title;
    btn.dataset.value = value;
    btn.addEventListener('click', () => {
      current()[column] = value;
      setChoice(name);
      changed();
    });
    el(name).appendChild(btn);
  }
}
for (const [name, key] of Object.entries(texts)) {
  el(name).addEventListener('input', () => {
    current()[key] = el(name).value;
    changed();
  });
}
el('answers').hidden = !packet.answers.length;
el('answers-label').textContent = (packet.blind ? '匿名答卷 · ' : '模型原始答复 · ') + packet.answers.length + ' 份';
el('answer-query').addEventListener('input', searchAnswers);
el('answers').addEventListener('toggle', () => {
  if (el('answers').open && !el('answer-hits').childElementCount) searchAnswers();
});
el('by-file').addEventListener('click', () => {
  const location = current()['位置'].split(/[:，、\s]+/)[0];
  el('answer-query').value = location.split(/[\\/]/).pop();
  searchAnswers();
});
el('main-tab').addEventListener('click', () => switchTab(false));
el('extra-tab').addEventListener('click', () => switchTab(true));
if (packet.regressions.length) {
  el('extra-tab').textContent = '附加裁定 · 线索 ' + packet.regressions.length;
  el('signal-label').textContent = '可能回归 · ' + packet.regressions.length + ' 个观察点';
}
el('add').addEventListener('click', () => {
  const ids = new Set(packet.extras.map(ident));
  let n = 1;
  while (ids.has('X-' + n)) n++;
  const item = Object.fromEntries(packet.extraColumns.map(key => [key, '']));
  item.round = packet.round;
  item['条目号'] = 'X-' + n;
  item['判定'] = '待核补录';
  packet.extras.push(item);
  state.index = packet.extras.length - 1;
  clearSearch();
  render();
  changed();
  el('extra-title').focus();
});
for (const id of ['filter','module','query']) el(id).addEventListener('input', () => render(false));
function markMissed(row) {
  Object.assign(row, {'发现分': '0', '最终状态': '仍存在', '声称修复': '否'});
  if (!row['验收依据'] && unchanged(row)) row['验收依据'] = evidenceFor(row).map(reference).join('\n');
}
el('missed').addEventListener('click', () => {
  markMissed(current());
  el('proof').value = current()['验收依据'];
  for (const name of Object.keys(options)) setChoice(name);
  changed();
  move(1);
});
el('back').addEventListener('click', () => move(-1));
el('next').addEventListener('click', () => move(1));
document.addEventListener('keydown', event => {
  if (el('group-dialog').open || !event.ctrlKey || !['ArrowRight','ArrowLeft'].includes(event.key)) return;
  event.preventDefault();
  move(event.key === 'ArrowRight' ? 1 : -1);
});
el('export').addEventListener('click', () => {
  const rows = packet.rows.map(item => Object.fromEntries(packet.columns.map(k => [k, item[k]])));
  const data = { round: packet.round, revision: packet.revision, start: packet.start, rows, extras: packet.extras };
  const file = new Blob([JSON.stringify(data, null, 2)], {type:'application/json'});
  const href = URL.createObjectURL(file);
  const anchor = document.createElement('a');
  anchor.href = href;
  anchor.download = packet.round + '-review.json';
  anchor.click();
  URL.revokeObjectURL(href);
  state.dirty = false;
  info('已导出本轮进度');
});
el('load').addEventListener('click', () => el('file').click());
el('file').addEventListener('change', async event => {
  const file = event.target.files[0];
  if (!file) return;
  try {
    const data = JSON.parse(await file.text());
    if (data.round !== packet.round) throw Error('文件属于另一轮次');
    function restoreInitial(kind, key) {
      if (!packet.start || !data.start) return;
      const previous = data.start[kind][key];
      if (previous) packet.start[kind][key] = previous;
      else delete packet.start[kind][key];
    }
    const sheet = new Map(packet.rows.map(x => [x.id,x]));
    let count = 0;
    for (const row of data.rows) {
      const item = sheet.get(row.id);
      if (!item || item.edition !== row.edition) continue;
      for (const key of packet.columns) item[key] = row[key];
      restoreInitial('reviews', row.id);
      count++;
    }
    const extra = new Map(packet.extras.map(x => [ident(x), x]));
    for (const row of data.extras) {
      const key = ident(row);
      extra.set(key, row);
      restoreInitial('extras', key);
    }
    packet.extras = Array.from(extra.values());
    lastGroup.clear();
    switchTab(false);
    state.dirty = false;
    info('已载入 ' + count + ' 项，相异版本跳过 ' + (data.rows.length - count) + ' 项');
  } catch (e) {
    info('载入失败。' + e.message, true);
  }
  event.target.value = '';
});
window.addEventListener('beforeunload', event => {
  if (!state.dirty) return;
  event.preventDefault();
  event.returnValue = true;
});
for (const label of packet.types) el('extra-kind').appendChild(new Option(label, label));
for (const name of new Set(packet.rows.map(x => x['模块']))) el('module').appendChild(new Option(name,name));
el('title').textContent = packet.model + '　' + packet.round;
document.title = el('title').textContent + ' · 逐项复核';
el('command').textContent = 'python Judge/judge.py apply "' + packet.round + '" "' + packet.round + '-review.json"';
const groupInputs = () => Array.from(el('group-rows').querySelectorAll('input'));
function groupCount() {
  const controls = groupInputs();
  const n = controls.filter(input => input.checked).length;
  el('all-group').indeterminate = n > 0 && n < controls.length;
  el('all-group').checked = n > 0 && n === controls.length;
  el('group-save').disabled = !n;
  el('group-save').textContent = '记录所选 ' + n + ' 项';
}
el('group-check').addEventListener('click', () => {
  const group = document.createDocumentFragment();
  for (const index of findRows()) {
    const item = packet.rows[index];
    if (!eligibleForGroup(item)) continue;
    const line = document.createElement('label');
    const input = document.createElement('input');
    input.type = 'checkbox';
    input.value = index;
    const title = document.createElement('span');
    title.textContent = item.id + '　' + item['说明'];
    const place = document.createElement('small');
    place.textContent = item['位置'];
    title.append(place);
    for (const row of evidenceFor(item)) {
      const detail = document.createElement('small');
      detail.textContent = [row['场景'], row['观察点'], '应有 ' + row['模型预期'],
        '定稿 ' + row['基线实测'], '交卷 ' + row['模型实测']].filter(Boolean).join(' · ');
      title.append(detail);
    }
    line.append(input, title);
    group.append(line);
  }
  el('group-total').textContent = group.childElementCount;
  el('group-rows').replaceChildren(group);
  el('group-rows').scrollTop = 0;
  groupCount();
  el('group-dialog').showModal();
});
el('all-group').addEventListener('change', event => {
  for (const input of groupInputs()) input.checked = event.target.checked;
  groupCount();
});
el('group-rows').addEventListener('change', groupCount);
el('group-cancel').addEventListener('click', () => el('group-dialog').close());
el('group-save').addEventListener('click', () => {
  lastGroup.clear();
  for (const input of groupInputs()) {
    if (!input.checked) continue;
    const item = packet.rows[Number(input.value)];
    markMissed(item);
    lastGroup.add(item);
  }
  el('group-dialog').close();
  state.dirty = true;
  render();
  info('已记录 ' + lastGroup.size + ' 项，请导出', true);
});
el('undo-group').addEventListener('click', () => {
  const n = lastGroup.size;
  for (const row of lastGroup) Object.assign(row, {'发现分': '', '最终状态': '', '声称修复': '', '验收依据': ''});
  lastGroup.clear();
  state.dirty = true;
  render();
  info('已撤销 ' + n + ' 项，请导出', true);
});
const selectedIssue = packet.rows.findIndex(item => item.id === location.hash.slice(1));
if (selectedIssue >= 0) state.index = selectedIssue;
render(selectedIssue >= 0);
