/* Revisão formativa. Este módulo não altera o simulado. */
(function () {
  const days = 7 * 24 * 60 * 60 * 1000;
  const key = 'atlas.revisao.bp.v1';
  const items = [
    {
      id: 'obrigacao', title: 'Baixa de obrigação',
      prompt: 'Uma empresa paga R$ 800 de uma dívida já reconhecida com um fornecedor, sem juros ou desconto. O que muda?',
      choices: ['Só o Caixa diminui.', 'O Caixa e o Passivo diminuem.', 'O Caixa diminui e o Passivo aumenta.'],
      answer: 1,
      cue: 'O dinheiro sai do Caixa (Ativo) e a dívida deixa de existir no mesmo valor (Passivo).',
      prediction: 'Esse pagamento reduz o resultado do período?',
      forecast: ['Sim, a saída de Caixa gera uma despesa.', 'Não, é apenas a liquidação de uma dívida reconhecida.'],
      correctForecast: 1,
      feedback: 'Pagar uma obrigação já reconhecida, sem encargos, não cria uma nova despesa. Ativo e Passivo caem pelo mesmo valor; o Patrimônio Líquido não muda.',
      delayed: 'Uma empresa transfere R$ 1.200 para quitar salários a pagar. A despesa salarial já foi reconhecida e não há encargos adicionais. Qual é o efeito da transferência?',
      variants: ['Caixa e salários a pagar diminuem; o resultado não muda.', 'Caixa diminui e a despesa salarial é reconhecida de novo.', 'Caixa e salários a pagar diminuem; o lucro aumenta.', 'Só o Caixa diminui, porque a dívida permanece registrada.', 'A obrigação aumenta pelo valor transferido.'],
      delayedAnswer: 0,
      delayedFeedback: 'A transferência baixa o Caixa e a obrigação. A despesa já foi reconhecida antes do pagamento.'
    },
    {
      id: 'compra', title: 'Troca entre contas do Ativo',
      prompt: 'Uma empresa compra à vista um equipamento para uso administrativo. Ignore tributos e custos adicionais. O que ocorre no reconhecimento inicial?',
      choices: ['O total do Ativo diminui pelo preço pago.', 'O Passivo aumenta pelo preço pago.', 'O Caixa diminui e o Imobilizado aumenta pelo mesmo valor.'],
      answer: 2,
      cue: 'Um recurso sai do Caixa e outro entra no Imobilizado, pelo mesmo valor.',
      prediction: 'Qual é o efeito imediato sobre o total do Ativo?',
      forecast: ['O total não muda.', 'O total aumenta.'],
      correctForecast: 0,
      feedback: 'É uma troca entre contas do Ativo. A compra não é uma despesa imediata; a depreciação é tratada separadamente ao longo da vida útil, quando aplicável.',
      delayed: 'Uma loja compra R$ 3.000 em mercadorias à vista e as mantém para revenda. Ignore tributos e custos adicionais. O que ocorre no momento da compra?',
      variants: ['O Ativo e o Passivo aumentam.', 'O estoque aumenta e o Caixa diminui; o total do Ativo não muda.', 'O Caixa diminui e o resultado cai R$ 3.000.', 'O estoque aumenta e surge um passivo com fornecedor.', 'O estoque só será registrado no momento da venda.'],
      delayedAnswer: 1,
      delayedFeedback: 'A compra troca Caixa por Estoque. O custo da mercadoria não é reconhecido como despesa só por ter sido paga.'
    },
    {
      id: 'emprestimo', title: 'Empréstimo não é receita',
      prompt: 'Uma entidade recebe em sua conta R$ 10.000 de um novo empréstimo bancário, sem custos no reconhecimento inicial. Que contas aumentam?',
      choices: ['Caixa e empréstimos a pagar.', 'Caixa e receita de vendas.', 'Caixa e capital social.'],
      answer: 0,
      cue: 'Entra dinheiro, mas também nasce uma obrigação de devolvê-lo.',
      prediction: 'Os R$ 10.000 recebidos aumentam o lucro no momento da entrada?',
      forecast: ['Sim, toda entrada de dinheiro aumenta o lucro.', 'Não, a contrapartida é uma obrigação.'],
      correctForecast: 1,
      feedback: 'Receber o principal do empréstimo aumenta Ativo e Passivo por igual. O valor recebido não é receita.',
      delayed: 'Uma empresa recebe R$ 5.000 de um cliente como adiantamento por um serviço que ainda não prestou. Naquele momento, o que ocorre?',
      variants: ['Caixa aumenta e o valor inteiro é receita do período.', 'Caixa aumenta e o Patrimônio Líquido aumenta diretamente.', 'Caixa aumenta e surge uma obrigação de cumprir o contrato.', 'Caixa aumenta e uma obrigação existente é baixada.', 'Não há registro até a prestação do serviço.'],
      delayedAnswer: 2,
      delayedFeedback: 'O recebimento antecipado aumenta o Caixa e gera um passivo contratual. A receita é reconhecida quando a obrigação de desempenho é satisfeita.'
    }
  ];


  const stages = ['Identificar as contas', 'Prever o efeito no patrimônio'];
  // Cada linha propõe um fato diferente dentro do mesmo fundamento.
  const situations = {
    obrigacao: [
      ['uma fatura vencida de energia', 'Energia a pagar'],
      ['aluguéis vencidos', 'Aluguéis a pagar'],
      ['uma parcela do principal de um financiamento bancário', 'Financiamentos a pagar'],
      ['uma fatura de serviços de manutenção', 'Serviços a pagar'],
      ['uma duplicata de fornecedor de mercadorias', 'Fornecedores'],
      ['impostos já apurados', 'Tributos a recolher']
    ],
    compra: [
      ['uma máquina industrial para uso na produção', 'Imobilizado'],
      ['um veículo de entrega para uso próprio', 'Imobilizado'],
      ['um lote de alimentos para revenda', 'Estoques'],
      ['móveis para uso administrativo', 'Imobilizado'],
      ['peças de reposição compradas para revenda', 'Estoques'],
      ['mercadorias para o estoque de uma loja', 'Estoques']
    ],
    emprestimo: [
      ['um empréstimo bancário de capital de giro', 'Empréstimos a pagar'],
      ['um financiamento de cooperativa de crédito', 'Financiamentos a pagar'],
      ['um adiantamento de cliente por mercadoria ainda não entregue', 'Adiantamentos de clientes'],
      ['um empréstimo de um sócio, formalizado para devolução', 'Empréstimos a pagar'],
      ['um adiantamento para um evento que a empresa ainda vai realizar', 'Adiantamentos de clientes'],
      ['um empréstimo de outra empresa, com devolução contratual', 'Empréstimos a pagar']
    ]
  };

  function practiceBlock(item, practice) {
    const { stage, attempt } = practice;
    const first = (attempt % 2) * 3;
    return situations[item.id].slice(first, first + 3).map(([event, account], i) => {
      const amount = (800 + attempt * 170 + i * 110 + stage * 50).toLocaleString('pt-BR');
      const facts = item.id === 'obrigacao'
        ? 'A empresa paga R$ ' + amount + ', à vista, para quitar ' + event +
          '. A obrigação já estava registrada. Não há juros nem desconto.'
        : item.id === 'compra'
          ? 'A empresa compra ' + event + ' por R$ ' + amount +
            ' à vista. Ignore tributos e custos adicionais.'
          : 'A empresa recebe em conta R$ ' + amount + ' referentes a ' + event +
            '. Não há custos nem encargos a reconhecer neste momento.';
      const difference = item.id === 'obrigacao' ? 'diminui' : 'aumenta';
      const plural = item.id === 'obrigacao' ? 'diminuem' : 'aumentam';
      const equity = item.id === 'compra' ? 'O total do Ativo e o Passivo não mudam.'
        : 'O Ativo e o Passivo ' + plural + ' pelo mesmo valor.';

      const options = stage === 0 ? [
        'Caixa e ' + account + '.',
        item.id === 'obrigacao' ? 'Caixa e Despesa do período.' : 'Caixa e Receita do período.',
        item.id === 'compra' ? 'Caixa e Fornecedores.' : 'Caixa e Capital social.'
      ] : [
        equity,
        item.id === 'compra' ? 'O total do Ativo diminui e o Passivo não muda.'
          : 'Somente o Ativo ' + difference + '; o Passivo não muda.',
        item.id === 'compra' ? 'O total do Ativo e o Passivo aumentam.'
          : 'Ativo e Patrimônio Líquido ' + plural + '; o Passivo não muda.'
      ];
      // Move a posição correta sem mudar as alternativas nem usar aleatoriedade.
      const patterns = [[1, 0, 2], [1, 2, 0], [0, 2, 2], [2, 0, 1]];
      const offset = patterns[(attempt + stage * 2 + Object.keys(situations).indexOf(item.id)) % patterns.length][i];
      return {
        prompt: facts + (stage === 0 ? ' Quais contas registram o fato?' : ' Qual é o efeito imediato?'),
        options: options.map((_, j) => options[(j - offset + 3) % 3]),
        answer: offset
      };
    });
  }

  function progressFor(review) {
    return review.practice ?? { stage: 0, attempt: 0, streak: 0, last: null };
  }

  function practiceComplete(review) {
    return progressFor(review).stage >= stages.length;
  }

  function recordBlock(item, review, answers, now) {
    const progress = progressFor(review);
    if (!review.needsReview || !Number.isInteger(review.forecast) || practiceComplete(review))
      throw new Error('Bloco indisponível.');
    const questions = practiceBlock(item, progress);
    if (!Array.isArray(answers) || answers.length !== questions.length ||
        answers.some((answer, i) => !Number.isInteger(answer) || answer < 0 || answer >= questions[i].options.length))
      throw new Error('Responda a todas as questões do bloco.');
    const mistakes = questions.flatMap((question, i) => answers[i] === question.answer
      ? [] : [{ number: i + 1, prompt: question.prompt, expected: question.options[question.answer] }]);
    const score = questions.length - mistakes.length;
    const streak = mistakes.length ? 0 : progress.streak + 1;
    const advancement = streak === 2;
    const stage = progress.stage + Number(advancement);
    const last = { score, mistakes, advancement };
    return { ...review,
      due: stage === stages.length ? now + days : null,
      practice: { stage, attempt: advancement ? 0 : progress.attempt + 1, streak: advancement ? 0 : streak, last }
    };
  }


  function createReview(item, selected, confidence, reason) {
    if (!Number.isInteger(selected) || selected < 0 || selected >= item.choices.length ||
        !['certeza', 'duvida', 'chute'].includes(confidence)) throw new Error('Resposta incompleta.');
    const correct = selected === item.answer;
    const needsReview = !correct || confidence !== 'certeza';
    return { correct, confidence, reason: reason.trim().slice(0, 180), needsReview, due: null };
  }

  function recordForecast(item, review, selected) {
    if (!review.needsReview || Number.isInteger(review.forecast) || !Number.isInteger(selected) ||
        selected < 0 || selected >= item.forecast.length) throw new Error('Previsão inválida.');
    return { ...review, forecast: selected, forecastCorrect: selected === item.correctForecast };
  }

  function recordDelayed(item, review, selected, now) {
    if (!review.needsReview || !practiceComplete(review) || !Number.isFinite(review.due) || now < review.due ||
        Number.isInteger(review.delayed) || !Number.isInteger(selected) || selected < 0 ||
        selected >= item.variants.length) throw new Error('Revisão indisponível.');
    return { ...review, delayed: selected, delayedCorrect: selected === item.delayedAnswer };
  }

  const api = { items, createReview, recordForecast, recordDelayed, days, progressFor, practiceBlock, recordBlock, practiceComplete };
  if (typeof module === 'object' && module.exports) module.exports = api;
  if (typeof document === 'undefined') return;

  const root = document.querySelector('#review-cards');
  const status = document.querySelector('#review-status');
  const summary = document.querySelector('#review-summary');
  const reset = document.querySelector('#review-reset');
  let reviews = Object.create(null);
  let storageFailed = false;
  const activeBlocks = new Set();
  try {
    const saved = JSON.parse(localStorage.getItem(key) || '{}');
    for (const item of items) {
      const entry = saved?.[item.id];
      if (entry && typeof entry.correct === 'boolean' && typeof entry.needsReview === 'boolean') reviews[item.id] = entry;
    }
  } catch { storageFailed = true; }

  function save() {
    try {
      localStorage.setItem(key, JSON.stringify(reviews));
      storageFailed = false;
    } catch { storageFailed = true; }
  }

  function add(parent, tag, value) {
    const el = document.createElement(tag);
    if (value) el.textContent = value;
    parent.append(el);
    return el;
  }

  function choices(form, question, options, name) {
    const field = add(form, 'fieldset');
    add(field, 'legend', question);
    options.forEach((option, i) => {
      const label = add(field, 'label');
      const input = add(label, 'input');
      input.type = 'radio';
      input.name = name;
      input.value = i;
      input.required = true;
      label.append(document.createTextNode(option));
    });
  }

  function formFor(section, item, step) {
    const form = add(section, 'form');
    if (step === 'initial') {
      choices(form, item.prompt, item.choices, 'answer');
      choices(form, 'Qual era sua confiança?', ['Certeza', 'Dúvida', 'Chute'], 'confidence');
      const label = add(form, 'label', 'Como você pensou? (opcional)');
      const input = add(label, 'textarea');
      input.name = 'reason';
      input.rows = 2;
      input.maxLength = 180;
    } else if (step === 'forecast') {
      choices(form, item.prediction, item.forecast, 'answer');
    } else {
      choices(form, item.delayed, item.variants, 'answer');
    }
    const button = add(form, 'button', step === 'initial' ? 'Conferir resposta' : 'Responder');
    button.type = 'submit';
    form.addEventListener('submit', event => {
      event.preventDefault();
      const data = new FormData(form);
      const selected = Number(data.get('answer'));
      if (step === 'initial') {
        reviews[item.id] = createReview(item, selected, ['certeza', 'duvida', 'chute'][Number(data.get('confidence'))],
                                       String(data.get('reason') || ''));
      } else if (step === 'forecast') {
        reviews[item.id] = recordForecast(item, reviews[item.id], selected);
      } else {
        reviews[item.id] = recordDelayed(item, reviews[item.id], selected, Date.now());
      }
      save();
      updateSummary();
      renderCard(section, item, true);
    });
  }

  function renderPractice(card, item, review) {
    const progress = progressFor(review);
    add(card, 'h3', 'Etapa ' + (progress.stage + 1) + ' de ' + stages.length + ': ' + stages[progress.stage]);
    add(card, 'p', progress.streak + '/2 blocos consecutivos com 3 de 3 acertos.');
    if (!activeBlocks.has(item.id)) {
      if (progress.last) {
        const last = progress.last;
        add(card, 'p', last.advancement ? 'Etapa anterior concluída.' : 'Bloco anterior: ' + last.score + '/3 acertos.');
        if (last.mistakes.length) {
          const list = add(card, 'ol');
          for (const mistake of last.mistakes)
            add(list, 'li', mistake.prompt + ' Resposta: ' + mistake.expected);
        }
      } else {
        if (review.reason) add(card, 'p', 'Seu raciocínio inicial: ' + review.reason);
        add(card, 'p', review.forecastCorrect ? 'Sua previsão está correta.' : 'Confira o raciocínio.');
        add(card, 'p', item.feedback);
      }
      const start = add(card, 'button', progress.attempt === 0 ? 'Começar bloco' : 'Próximo bloco');
      start.type = 'button';
      start.addEventListener('click', () => {
        activeBlocks.add(item.id);
        renderCard(card, item, true);
      });
      return;
    }

    const form = add(card, 'form');
    const questions = practiceBlock(item, progress);
    questions.forEach((q, i) => choices(form, (i + 1) + '. ' + q.prompt, q.options, 'practice-' + i));
    const submit = add(form, 'button', 'Corrigir bloco');
    submit.type = 'submit';
    form.addEventListener('submit', event => {
      event.preventDefault();
      const data = new FormData(form);
      const answers = questions.map((_, i) => data.has('practice-' + i) ? Number(data.get('practice-' + i)) : NaN);
      reviews[item.id] = recordBlock(item, review, answers, Date.now());
      activeBlocks.delete(item.id);
      save();
      updateSummary();
      renderCard(card, item, true);
    });
  }

  function updateSummary() {
    const entries = Object.values(reviews);
    const reviewed = entries.filter(e => e.needsReview);
    const delayed = reviewed.filter(e => Number.isInteger(e.delayed));
    summary.textContent = 'Diagnóstico: ' + entries.filter(e => e.correct).length + '/' + entries.length +
      ' acertos. Revisão D+7: ' + delayed.filter(e => e.delayedCorrect).length + '/' + delayed.length +
      ' acertos. Fundamentos para revisar: ' + (reviewed.length - delayed.length) + '.';
    status.textContent = storageFailed ? 'Não foi possível salvar neste navegador. Use a sessão atual, mas o progresso pode sumir ao fechar a página.' : '';
    reset.hidden = !entries.length;
  }

  function render() {
    updateSummary();
    root.replaceChildren();
    for (const item of items) renderCard(add(root, 'article'), item, false);
  }

  function renderCard(card, item, focus) {
    card.replaceChildren();
    const heading = add(card, 'h2', item.title);
    heading.tabIndex = -1;
    const review = reviews[item.id];
    if (!review) {
      formFor(card, item, 'initial');
    } else {
      add(card, 'p', review.correct ? 'Você acertou o diagnóstico.' : 'Este fundamento precisa de revisão.');
      if (!review.needsReview) {
        add(card, 'p', item.feedback);
      } else if (!Number.isInteger(review.forecast)) {
        add(card, 'p', item.cue);
        formFor(card, item, 'forecast');
      } else if (Number.isInteger(review.delayed)) {
        add(card, 'h3', 'Revisão D+7 concluída');
        add(card, 'p', (review.delayedCorrect ? 'Acertou. ' : 'Ainda vale revisar. ') + item.delayedFeedback);
      } else if (!practiceComplete(review)) {
        renderPractice(card, item, review);
      } else if (Date.now() >= review.due) {
        add(card, 'h3', 'Revisão D+7: um caso diferente');
        formFor(card, item, 'delayed');
      } else {
        const date = new Intl.DateTimeFormat('pt-BR', { dateStyle: 'short', timeStyle: 'short' }).format(review.due);
        add(card, 'p', 'Prática concluída: você acertou dois blocos seguidos em cada etapa.');
        add(card, 'p', 'O caso novo ficará disponível a partir de ' + date + '.');
      }
    }
    if (focus) heading.focus();
  }

  reset.addEventListener('click', () => {
    if (!window.confirm('Apagar todo o progresso da revisão neste navegador?')) return;
    reviews = Object.create(null);
    activeBlocks.clear();
    save();
    render();
    document.querySelector('h1').focus();
  });
  render();
})();
