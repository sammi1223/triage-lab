const el = id => document.getElementById(id);
const ticket = el('ticket'), cutoff = el('cutoff'), save = el('save');
let generation = 0, current, busy = false;

function node(tag, text) {
  const n = document.createElement(tag);
  n.textContent = text;
  return n;
}

async function api(url, options) {
  const response = await fetch(url, options);
  const data = await response.json();
  if (!response.ok) throw new Error(data.error);
  return data;
}

function displayReport(report) {
  const {total, routed, correct, exact, cases} = report;
  const stats = [
    ['Auto-routed', routed, total],
    ['Correct among routed', correct, routed],
    ['All labels incl. review', exact, total],
  ];
  el('metrics').replaceChildren(...stats.map(([name, a, b]) => {
    const box = node('div', '');
    box.append(node('small', name), node('b', b ? a + ' / ' + b : '—'));
    return box;
  }));
  el('cases').replaceChildren(...cases.map(row => {
    const tr = node('tr', '');
    if (row.predicted !== row.expected) tr.className = 'miss';
    const button = node('button', row.text);
    button.onclick = () => choose(row.text);
    const td = node('td', '');
    td.append(button);
    tr.append(td, node('td', row.expected), node('td', row.predicted));
    return tr;
  }));
}

function displayRoute(result) {
  el('queue').textContent = result.label;
  el('bars').replaceChildren(...result.ranked.map(item => {
    const row = node('div', item.label);
    const bar = node('progress', '');
    bar.value = item.score;
    bar.setAttribute('aria-label', item.label + ' similarity');
    row.append(bar, node('span', item.score.toFixed(2)));
    return row;
  }));
  const top = result.ranked[0];
  el('explain').textContent = top.score
    ? 'Closest example · “' + top.example + '” · ' + result.reason
    : 'No words matched the training vocabulary.';
  el('decision').value = result.decision?.label ?? result.label;
  el('notice').textContent = result.decision ? 'Saved locally · revision ' + result.decision.version : '';
}

function displayHistory(rows) {
  el('history').replaceChildren(...rows.map(row => {
    const button = node('button', row.label + ' · ' + row.text);
    button.onclick = () => choose(row.text);
    return button;
  }));
}

async function refresh(message = '') {
  const request = ++generation;
  current = null;
  save.disabled = true;
  const text = ticket.value.trim();
  el('queue').textContent = '…';
  el('notice').textContent = '';
  el('value').textContent = Number(cutoff.value).toFixed(2);
  const params = new URLSearchParams({threshold: cutoff.value});
  try {
    const [report, route] = await Promise.all([
      api('/api/evaluate?' + params),
      text ? api('/api/route?' + params + '&text=' + encodeURIComponent(text)) : null
    ]);
    if (request !== generation) return;
    displayReport(report);
    if (!route) {
      el('queue').textContent = '—';
      el('bars').replaceChildren();
      el('explain').textContent = 'Type a ticket to start.';
      return;
    }
    displayRoute(route);
    current = {text, version: route.decision?.version ?? 0};
    if (message) el('notice').textContent = message;
    save.disabled = busy;
  } catch (error) {
    if (request === generation) el('notice').textContent = error.message;
  }
}

function choose(text) {
  if (busy) return;
  ticket.value = text;
  ticket.focus();
  refresh();
}

save.onclick = async () => {
  if (busy || !current) return;
  busy = true;
  save.disabled = ticket.disabled = cutoff.disabled = el('decision').disabled = true;
  let message;
  try {
    displayHistory(await api('/api/decisions', {
      method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({...current, label: el('decision').value})
    }));
    message = 'Decision saved locally.';
  } catch (error) {
    message = error.message;
  } finally {
    busy = ticket.disabled = cutoff.disabled = el('decision').disabled = false;
    await refresh(message);
  }
};

ticket.oninput = cutoff.oninput = () => refresh();
const samples = ['My card was charged twice this month', 'Login or billing problem', 'Can I get a PDF for last month?'];
document.querySelectorAll('#samples button').forEach((button, i) => {
  button.onclick = () => choose(samples[i]);
});
api('/api/decisions').then(displayHistory).catch(error => {
  el('history').textContent = error.message;
});
refresh();
