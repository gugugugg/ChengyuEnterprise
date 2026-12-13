(() => {
  const element = id => document.getElementById(id);
  const shell = text => "'" + text.replaceAll("'", "''") + "'";
  const process = element('process');
  const saved = element('saved-run');
  const directory = element('workspace');
  const preview = element('command');
  const help = element('command-guide');
  const defaults = {
    issue: ['工作区', 'ChengyuEnterprise', '新工作区只含公开工程。向模型提供工具和统一提示词，保留裁判目录。'],
    handin: ['答卷文件', '最终答复.md', '按实际文件位置调整。若还附有发现记录，可在第一条命令最后追加另一个文件路径。'],
    verify: ['', '', '账套和时钟默认沿用最近一次四套齐备的定稿验收。匿名页隐藏登记的模型名及答卷路径，原文与批注照录。'],
    review: ['裁判结果', '复核结果.json', '填入复核页导出的 JSON 路径，也可填入保留 sheet.json 和两张 CSV 的工作表目录。'],
    rule: ['裁定依据', '', '对照交卷文件和实际业务，在裁定依据中注明原职责的保留或替换情况。'],
    score: ['', '', '完成复核与合规判定后发布。未评完、待核补录或违规轮次单列。']
  };
  function update(resetPath = false) {
    const mode = process.value;
    const fresh = mode === 'issue';
    const run = fresh ? element('new-run').value : saved.value;
    const [caption, name, note] = defaults[mode];
    element('round-field').hidden = !fresh;
    element('saved-field').hidden = fresh;
    element('model-field').hidden = !fresh;
    element('ruling-field').hidden = mode !== 'rule';
    element('profile-field').hidden = mode !== 'verify';
    element('clock-field').hidden = mode !== 'verify';
    element('reviewer-field').hidden = mode !== 'rule' && mode !== 'review';
    element('path-field').hidden = !caption;
    element('path-title').textContent = caption;
    const root = fresh ? 'F:\\RetailRounds\\' + run : saved.selectedOptions[0]?.dataset.home;
    if (resetPath) directory.value = root && name ? root + '\\' + name : '';
    const id = shell(run);
    const file = shell(directory.value);
    const reviewer = element('reviewer').value.trim();
    const signer = reviewer ? ' --reviewer ' + shell(reviewer) : '';
    const clock = element('clock').value.trim();
    const conditions = ' --profile ' + element('profile').value + (clock ? ' --clock ' + shell(clock) : '');
    const actions = {
      issue: ['prepare ' + id + ' --model ' + shell(element('model').value) + ' --workspace ' + file],
      handin: ['response ' + id + ' ' + file, 'compare ' + id],
      verify: ['verify --round ' + id + conditions + ' --blind'],
      review: ['apply ' + id + ' ' + file + signer],
      rule: ['meta ' + id + ' --compliance ' + element('ruling').value +
        (directory.value ? ' --ruling ' + file : '') + signer],
      score: ['score ' + id, 'audit ' + id, 'report ' + id, 'rank']
    };
    preview.value = run ? [...actions[mode], 'desk'].map(item => 'python Judge/judge.py ' + item).join('\n') : '';
    preview.rows = Math.max(2, actions[mode].length + 1);
    help.textContent = run ? note : fresh ? '填写新轮次号。' : '登记轮次后，执行 desk 并刷新页面。';
    element('copy-command').disabled = !run;
  }
  for (const input of [process, saved, element('new-run')]) {
    input.addEventListener('input', () => update(true));
  }
  for (const input of [directory, element('model'), element('ruling'), element('profile'), element('clock'), element('reviewer')]) {
    input.addEventListener('input', () => update(false));
  }
  for (const button of document.querySelectorAll('.choose-run')) {
    button.addEventListener('click', () => {
      saved.value = button.dataset.id;
      process.value = 'handin';
      update(true);
      element('commands').scrollIntoView({block: 'center'});
      process.focus({preventScroll: true});
    });
  }
  for (const key of ['command', 'prompt']) {
    const button = element('copy-' + key);
    const original = button.textContent;
    button.addEventListener('click', async () => {
      const field = element(key);
      try {
        await navigator.clipboard.writeText(field.value);
        button.textContent = '已复制';
      } catch {
        field.focus();
        field.select();
        button.textContent = '请按 Ctrl+C';
      }
      setTimeout(() => { button.textContent = original; }, 2200);
    });
  }
  update(true);
})();
