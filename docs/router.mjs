// The browser build uses the same corpus, tokenization and cutoffs as model.py.
const stop = new Set('a an the on between at to of is are my i not for from did in after was and or'.split(' '));
const tokens = text => (text.toLowerCase().match(/[a-z0-9]+/g) ?? []).filter(t => !stop.has(t));

export function train(data) {
  const rows = Object.entries(data.train).flatMap(([label, examples]) =>
    examples.map(example => ({label, example})));
  const idf = new Map();
  for (const row of rows) {
    for (const term of new Set(tokens(row.example))) idf.set(term, (idf.get(term) || 0) + 1);
  }
  for (const [key, count] of idf) idf.set(key, 1 + Math.log((1 + rows.length) / (1 + count)));

  function vector(text) {
    const v = new Map();
    for (const t of tokens(text)) if (idf.has(t)) v.set(t, (v.get(t) || 0) + idf.get(t));
    const norm = Math.hypot(...v.values());
    for (const [term, value] of v) v.set(term, value / norm);
    return v;
  }

  for (const row of rows) row.vector = vector(row.example);

  function predict(text, threshold) {
    const query = vector(text);
    const best = new Map();
    for (const row of rows) {
      const shared = [...query.keys()].filter(k => row.vector.has(k));
      const score = Math.min(1, shared.reduce((sum, k) => sum + query.get(k) * row.vector.get(k), 0));
      if (!best.has(row.label) || best.get(row.label).score < score) {
        best.set(row.label, {label: row.label, example: row.example, score, shared});
      }
    }
    const ranked = [...best.values()].sort((a, b) => b.score - a.score);
    const [first, second] = ranked;
    const reason = !query.size ? 'no known terms' : first.score < threshold ? 'weak match'
      : first.score - second.score < 0.10 ? 'close scores' : 'match';
    return {label: reason === 'match' ? first.label : 'Review', reason, ranked};
  }

  function evaluate(threshold) {
    const cases = data.holdout.map(([expected, text]) =>
      ({expected, text, predicted: predict(text, threshold).label}));
    const routed = cases.filter(c => c.predicted !== 'Review');
    const correct = c => c.expected === c.predicted;
    return {cases, total: cases.length, routed: routed.length,
      correct: routed.filter(correct).length, exact: cases.filter(correct).length};
  }
  return {predict, evaluate};
}
