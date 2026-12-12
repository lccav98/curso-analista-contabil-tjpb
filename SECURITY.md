# Segurança e proteção do projeto

## Relato responsável

Não publique vulnerabilidades em issues. Envie uma descrição privada ao proprietário do repositório e inclua rota afetada, impacto, passos para reproduzir e evidência mínima. Não inclua senhas, tokens, dados de candidatos ou scans reais.

## Segredos

Nunca versionar `APP_API_KEY`, credenciais SMTP/Brevo, tokens do GitHub ou variáveis do Railway. Os segredos devem existir somente nas variáveis protegidas do Railway/GitHub Actions. Se um segredo aparecer no histórico, revogue-o imediatamente; apagar o arquivo não revoga o segredo.

## Propriedade intelectual

O repositório contém material autoral do curso. O acesso ao código público não concede licença para copiar, redistribuir, comercializar ou remover atribuição. O conteúdo exclusivo deve permanecer fora do repositório público e ser entregue pela aplicação autenticada. Para proteção efetiva contra clonagem do código e do banco, mantenha o repositório privado e conceda acesso somente a colaboradores necessários.

## Checklist operacional

- `APP_API_KEY` configurada no Railway com valor forte e rotacionada periodicamente.
- `ALLOW_UNAUTHENTICATED_API` ausente ou diferente de `1` em produção.
- Branch de produção protegida no GitHub, com revisão obrigatória e bloqueio de push direto.
- Dependabot e secret scanning habilitados no GitHub.
- Backups do banco e dos arquivos autorais mantidos fora do repositório.
- Logs e exports sem e-mails, respostas ou imagens de candidatos.

