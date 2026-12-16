const test = require('node:test');
const assert = require('node:assert/strict');
const { items, days, createReview, recordForecast, recordDelayed } = require('../static/review.js');
const t = Date.UTC(2026, 11, 16);
const item = items[0];

test('erros e acertos inseguros entram na fila; acerto seguro não entra', () => {
  assert.equal(createReview(item, 0, 'certeza', '', t).due, t + days);
  for (const confidence of ['duvida', 'chute']) {
    assert.equal(createReview(item, item.answer, confidence, '', t).due, t + days);
  }
  assert.equal(createReview(item, item.answer, 'certeza', '', t).due, null);
});

test('caso novo só após a previsão e sete dias; a primeira resposta é preservada', () => {
  const original = createReview(item, 0, 'duvida', ' Meu raciocínio. ', t);
  assert.equal(original.reason, 'Meu raciocínio.');
  assert.throws(() => recordDelayed(item, original, item.delayedAnswer, t + days));
  const guided = recordForecast(item, original, 0);
  assert.equal(guided.forecastCorrect, false);
  assert.throws(() => recordDelayed(item, guided, item.delayedAnswer, t + days - 1));
  const delayed = recordDelayed(item, guided, item.delayedAnswer, t + days);
  assert.equal(delayed.delayedCorrect, true);
  assert.equal(delayed.correct, false);
  assert.throws(() => recordDelayed(item, delayed, item.delayedAnswer, t + days));
  assert.notEqual(item.prompt, item.delayed);
});

test('respostas ausentes ou fora das alternativas não são registradas', () => {
  assert.throws(() => createReview(item, -1, 'chute', '', t));
  assert.throws(() => createReview(item, 0, '', '', t));
  assert.throws(() => recordForecast(item, createReview(item, 0, 'chute', '', t), 3));
});
