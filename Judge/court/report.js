for (const select of document.querySelectorAll('[data-picker]')) {
  function choose() {
    const section = select.closest('section');
    for (const block of section.querySelectorAll('[data-group]')) {
      block.hidden = block.dataset.group !== select.value;
    }
  }
  select.addEventListener('change', choose);
  choose();
}

const search = document.querySelector('#issue-query');
if (search) {
  const state = document.querySelector('#issue-state');
  const rows = Array.from(document.querySelectorAll('#issues tbody tr'));
  function filter() {
    let count = 0;
    const input = search.value.trim().toLowerCase();
    for (const row of rows) {
      const bucket = row.dataset.states.split(' ');
      row.hidden = (state.value && !bucket.includes(state.value))
        || (input && !row.textContent.toLowerCase().includes(input));
      if (!row.hidden) count++;
    }
    document.querySelector('#visible').textContent = count;
  }
  state.addEventListener('change', filter);
  search.addEventListener('input', filter);
  filter();
  const revealIssue = () => {
    if (!location.hash.startsWith('#issue-')) return;
    const row = document.getElementById(decodeURIComponent(location.hash.slice(1)));
    if (!row) return;
    if (row.hidden) {
      search.value = '';
      state.value = '';
      filter();
    }
    const detail = row.querySelector('details');
    if (detail) detail.open = true;
    row.scrollIntoView({block:'center'});
  };
  window.addEventListener('load', revealIssue);
  window.addEventListener('hashchange', revealIssue);
}
document.querySelector('#print').addEventListener('click', () => window.print());
const inventory = document.querySelector('#inventory');
if (inventory) {
  const controls = Array.from(inventory.querySelectorAll('[data-find]'));
  const status = controls.find(control => control.dataset.find === 'status');
  const input = document.getElementById('inventory-query');
  const rows = Array.from(inventory.querySelectorAll('tbody tr'), row =>
    ({ row, text: row.textContent.toLowerCase() })
  );
  const applyFilters = () => {
    const query = input.value.trim().toLowerCase();
    const exact = query && document.getElementById('ref-' + query.toUpperCase());
    let matches = 0;
    for (const { row, text } of rows) {
      row.hidden = (exact ? row !== exact : !text.includes(query)) || controls.some(control =>
        control.value && row.dataset[control.dataset.find] !== control.value);
      if (!row.hidden) matches++;
    }
    document.getElementById('visible-count').textContent = matches;
    document.getElementById('no-matches').hidden = matches > 0;
  };
  const reset = () => {
    for (const control of controls) control.value = '';
    input.value = '';
    status.value = '有效';
    applyFilters();
  };
  input.addEventListener('input', applyFilters);
  for (const control of controls) control.addEventListener('input', applyFilters);
  document.getElementById('clear-inventory').addEventListener('click', reset);
  for (const details of inventory.querySelectorAll('details')) {
    details.addEventListener('toggle', () => {
      if (details.open && details.getBoundingClientRect().top > window.innerHeight / 2)
        details.closest('tr').scrollIntoView({block:'start'});
    });
  }
  for (const link of inventory.querySelectorAll('[data-go]')) {
    const row = document.getElementById('ref-' + link.dataset.go);
    if (!row) {
      link.disabled = true;
      link.title = '当前台账尚未收录';
      continue;
    }
    link.addEventListener('click', () => {
      if (row.hidden) {
        reset();
        status.value = row.dataset.status;
        applyFilters();
      }
      row.querySelector('details').open = true;
      row.querySelector('summary').focus({ preventScroll: true });
      row.scrollIntoView({block:'start'});
    });
  }
  reset();
}
