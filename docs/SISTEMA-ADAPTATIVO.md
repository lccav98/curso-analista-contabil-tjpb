# Sistema adaptativo

## Regras implementadas

- Cada questão pertence a uma habilidade (`skill`) e tem dificuldade de 1 a 5.
- Toda resposta é registrada por aluno, questão, habilidade e acerto/erro.
- Uma questão já respondida não volta para o mesmo aluno enquanto houver outra disponível para a habilidade.
- Após erro, `answer()` retorna a explicação e a próxima questão do mesmo fundamento; a questão é diferente.
- O aluno progride de dificuldade conforme o histórico recente. Domínio é definido por pelo menos cinco tentativas recentes com 80% ou mais de acerto.
- A prova é montada por habilidades disponíveis e respeita o histórico individual.
- E-mail fica em modo prévia por padrão. O envio real exige `--send` e as variáveis SMTP.

## Execução

```bash
python -m unittest discover -s tests -v
python -m src.adaptive_course student "Ana" ana@example.com
python -m src.adaptive_course seed
python -m src.adaptive_course next 1 balanco_patrimonial
python -m src.adaptive_course answer 1 bp-01 B
python -m src.adaptive_course exam 1 --count 10
python -m src.adaptive_course email 1 --count 10
python -m src.web_app
```

Para envio real, configure `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD` e opcionalmente `SMTP_FROM`, então use `email ... --send`. Nunca grave essas variáveis em arquivos ou no Git.

## Próxima camada de produção

O núcleo está pronto para ser conectado a uma interface web e a um provedor transacional. A publicação em Railway e a configuração do Brevo exigem autenticação do usuário e variáveis secretas no painel desses serviços; o repositório não contém credenciais.

## Railway e Brevo

O `Dockerfile` e o `railway.json` permitem publicar o serviço HTTP no Railway. Configure no serviço:

```text
APP_API_KEY=<chave forte para proteger a API>
DB_PATH=data/course.db
SMTP_HOST=smtp-relay.brevo.com
SMTP_PORT=587
SMTP_USER=<login SMTP do Brevo>
SMTP_PASSWORD=<chave SMTP do Brevo>
SMTP_FROM=<remetente verificado no Brevo>
```

O endpoint `/health` não exige chave. Os demais endpoints exigem o cabeçalho `X-API-Key` quando `APP_API_KEY` estiver definido. O envio real ocorre somente no comando CLI com `--send`; a API oferece prévia em `/api/email-preview`.

## Piloto de revisão guiada (Balanço Patrimonial)

Depois do simulado, abra **Revisar meus erros** (em Receber e devolver → Receba a avaliação, ou diretamente em `/revisao`). O diagnóstico de três fundamentos é independente: não lê o scan nem altera a nota, o gabarito ou o histórico oficial.

- O candidato marca a resposta e a confiança; pode registrar uma justificativa curta. A confiança é usada para encaminhar erros e acertos inseguros à revisão.
- A revisão apresenta uma pista contábil, pede uma previsão e só então revela a explicação. Depois da explicação, o candidato treina em duas etapas: identificar as contas e prever o efeito no patrimônio. São blocos de três questões sem dicas, com correção ao final. Dois blocos consecutivos de 3/3 concluem cada etapa; um erro reinicia a sequência sem invalidar uma etapa anterior. Sete dias após concluir a última etapa, abre um caso inédito com cinco alternativas, sem dica.
- O navegador guarda o progresso localmente. Não há sincronização, lembrete automático ou envio de justificativas. O próprio candidato pode apagar o progresso.
- Para avaliar o piloto, compare a proporção de acertos em casos inéditos em D+7 entre candidatos com a revisão guiada e candidatos com a revisão usual, para os mesmos fundamentos e com critérios iguais. Registre também quantos voltaram em D+7; as taxas de diagnóstico e D+7 da tela cobrem conjuntos diferentes e não demonstram, sozinhas, ganho de aprendizado.
