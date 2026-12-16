const test = require('node:test');
const assert = require('node:assert/strict');
const {
  items, days, createReview, recordForecast, recordDelayed, progressFor,
  practiceBlock, practiceComplete, recordBlock
} = require('../static/review.js');
const t = Date.UTC(2026, 11, 16);
const item = items[0];
const guided = q => recordForecast(q, createReview(q, q.answer, 'chute', ' Meu raciocínio. '), 0);
const correct = (q, r) => practiceBlock(q, progressFor(r)).map(x => x.answer);
const pass = (q, r, now = t) => recordBlock(q, r, correct(q, r), now);

test('erros e acertos inseguros entram na fila; acerto seguro não entra', () => {
  assert.equal(createReview(item, 0, 'certeza', '').needsReview, true);
  for (const confidence of ['duvida', 'chute'])
    assert.equal(createReview(item, item.answer, confidence, '').needsReview, true);
  assert.equal(createReview(item, item.answer, 'certeza', '').needsReview, false);
  assert.equal(guided(item).reason, 'Meu raciocínio.');
});

test('dois blocos de 3/3 avançam; um erro reinicia a sequência sem retornar de etapa', () => {
  let r = pass(item, guided(item));
  assert.equal(progressFor(r).streak, 1);
  const missed = correct(item, r);
  missed[0] = (missed[0] + 1) % 3;
  r = recordBlock(item, r, missed, t);
  assert.equal(progressFor(r).streak, 0);
  assert.equal(progressFor(r).last.score, 2);
  assert.equal(progressFor(r).last.mistakes.length, 1);
  r = pass(item, pass(item, r));
  assert.equal(progressFor(r).stage, 1);
  assert.equal(r.due, null);
  const wrong = correct(item, r).map(answer => (answer + 1) % 3);
  r = recordBlock(item, r, wrong, t);
  assert.equal(progressFor(r).stage, 1);
  assert.equal(progressFor(r).streak, 0);
});

test('D+7 começa no último bloco; não permite antecipar ou alterar o primeiro resultado', () => {
  for (const q of items) {
    let r = guided(q);
    assert.throws(() => recordDelayed(q, {...r, due:t}, q.delayedAnswer, t + days));
    for (let i=0; i<4; i++) r = pass(q, r, t + 1000 * i);
    assert.equal(practiceComplete(r), true);
    assert.equal(r.due, t + 3000 + days);
    assert.equal(q.variants.length, 5);
    assert.throws(() => recordDelayed(q, r, q.delayedAnswer, r.due - 1));
    const delayed = recordDelayed(q, r, q.delayedAnswer, r.due);
    assert.equal(delayed.delayedCorrect, true);
    assert.throws(() => recordDelayed(q, delayed, q.delayedAnswer, r.due));
    assert.notEqual(q.prompt, q.delayed);
  }
});

test('blocos consecutivos têm casos diferentes, sem duplicar opções', () => {
  for (const q of items) {
    for (const stage of [0, 1]) {
      const first = practiceBlock(q, { stage, attempt: 0 });
      const second = practiceBlock(q, { stage, attempt: 1 });
      assert.equal(new Set([...first, ...second].map(x => x.prompt)).size, 6);
      for (const x of [...first, ...second]) assert.equal(new Set(x.options).size, 3);
    }
  }
});

test('bloco incompleto e respostas inválidas não são registrados', () => {
  assert.throws(() => createReview(item, -1, 'chute', ''));
  assert.throws(() => createReview(item, 0, '', ''));
  assert.throws(() => recordForecast(item, createReview(item, 0, 'chute', ''), 3));
  assert.throws(() => recordBlock(item, guided(item), [0, 1], t));
});
