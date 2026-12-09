# Checklist de conformidade com o enunciado

Conferimos cada item de `Trabalho_Final_Teste_de_Software.pdf` antes da entrega. Só marcamos
um item como **Atendido** quando há um arquivo ou uma execução registrada que o comprove.

## Desenvolvimento da aplicação

| Exigência do professor | Evidência no projeto | Situação |
|---|---|---|
| API REST para o AgendaFácil | `app/`; [`evidencias/api/demonstracao_api_real.txt`](../evidencias/api/demonstracao_api_real.txt) (servidor real + curl) | Atendido |
| Persistência dos dados | SQLite em arquivo (`app/database.py`); testes leem o banco por sessão independente; a demonstração mostra o agendamento depois de **reiniciar o servidor** | Atendido |
| Funcionalidades escolhidas do catálogo | RF01–RF05: todos implementados ([`requisitos.md`](requisitos.md)) | Atendido |
| Regras de negócio consideradas e documentadas | RN01–RN07 + RN08 adicionada, com decisões justificadas ([`regras_de_negocio.md`](regras_de_negocio.md)) | Atendido |
| Validações e tratamento de erros | Pydantic + tratamento centralizado com formato único (`app/main.py`); testes de cada código de erro | Atendido |
| Demonstração da API (Swagger/Postman) | Swagger em `/docs`, com descrições e modelos de erro por rota | Atendido |
| Interface gráfica, autenticação, pagamento, notificações | Não exigidos pelo enunciado | Não aplicável |

## Desafio 1 — BDD

| Exigência do professor | Evidência no projeto | Situação |
|---|---|---|
| Pelo menos 3 cenários BDD automatizados | 11 cenários em `tests/bdd/features/*.feature` | Atendido |
| Pelo menos 1 cenário de sucesso | "Agendamento realizado com sucesso", "Cancelamento atualiza o status…", entre outros | Atendido |
| Pelo menos 1 cenário de falha | "Impedir agendamento em data passada", "…já cancelado", "…inexistente", Esquema do Cenário | Atendido |
| Pelo menos 1 cenário com regra de negócio | RN01–RN06 (tags `@regra_de_negocio`) | Atendido |
| Estrutura Dado / Quando / Então | Gherkin em português (`# language: pt`) | Atendido |
| Entregável 1: descrição dos cenários | [`bdd.md`](bdd.md) | Atendido |
| Entregável 2: código dos testes | `tests/bdd/steps/agendafacil_steps.py`, `tests/bdd/environment.py` | Atendido |
| Entregável 3: evidências da execução | [`evidencias/bdd/behave_execucao.txt`](../evidencias/bdd/behave_execucao.txt) (11/11 cenários, 60/60 passos), `evidencias/bdd/junit/` | Atendido |

## Desafio 2 — Fault Injection

| Exigência do professor | Evidência no projeto | Situação |
|---|---|---|
| Escolher funcionalidade(s) e ponto(s) de injeção | RF02, RF03, RF04, RF05; pontos descritos em [`fault_injection.md`](fault_injection.md) | Atendido |
| Pelo menos 2 cenários automatizados, com falhas distintas | 4 cenários (escrita, leitura, defeito inesperado, atualização); 8 execuções | Atendido |
| Por cenário: falha definida e comportamento esperado descrito | Tabelas FI-01 a FI-04 | Atendido |
| Por cenário: verificar resposta **e consistência dos dados** | `assert_safe_error` + comparação do banco antes/depois + teste de recuperação | Atendido |
| "Não basta provocar uma exceção" | Os testes provam que a falha ocorreu, verificam código HTTP, ausência de vazamento, integridade do banco, preservação da RN04/RN06/RN07 e recuperação | Atendido |
| Entregável 1: descrição dos pontos de injeção | [`fault_injection.md`](fault_injection.md) | Atendido |
| Entregável 2: código dos testes | `tests/fault_injection/test_fault_injection.py` | Atendido |
| Entregável 3: evidências das falhas e resultados | [`evidencias/fault_injection/pytest_fault_injection.txt`](../evidencias/fault_injection/pytest_fault_injection.txt) (respostas observadas + logs do servidor; 8/8 aprovados) | Atendido |
| Entregável 4: análise e melhorias | Seções "Comportamento observado", "Resumo" e "Melhorias propostas" | Atendido |

## Desafio 3 — Desempenho

| Exigência do professor | Evidência no projeto | Situação |
|---|---|---|
| Pelo menos 1 endpoint efetivamente implementado | `GET /services` (justificativa em [`desempenho.md`](desempenho.md)) | Atendido |
| Experimento A: 10 usuários, 1 minuto | `evidencias/desempenho_final/experiment_10_users.txt` (`max=10` VUs, steady stage de 1 min entre ramp-up e ramp-down de 15 s) | Atendido |
| Experimento B: 30 usuários, 1 minuto | `evidencias/desempenho_final/experiment_30_users.txt` (`max=30` VUs, steady stage de 1 min entre ramp-up e ramp-down de 15 s) | Atendido |
| Mesmo endpoint e condições equivalentes | Mesmo script; protocolo automatizado em `performance/run_experiment.py` (banco recriado, mesma API, mesma máquina) | Atendido |
| Métricas: tempo médio, p95, RPS, taxa de erros | Tabela gerada por `performance/compare.py` a partir dos JSONs ([`evidencias/desempenho_final/tabela_comparativa.txt`](../evidencias/desempenho_final/tabela_comparativa.txt)) | Atendido |
| Análise: resultados, comparação, aumentos, limitações, melhorias | [`desempenho.md`](desempenho.md), seções 1–5, "Limitações" e "Melhorias" | Atendido |
| Entregável 1: scripts | `performance/k6_script.js`, `run_experiment.py`, `compare.py` | Atendido |
| Entregáveis 2 e 3: evidências e métricas | `evidencias/desempenho_final/` (saída e relatório HTML do k6 e tabela comparativa da rodada oficial); novas execuções gravam em `evidencias/desempenho/` e `performance/results/`, sem alterar a pasta final | Atendido |
| Entregáveis 4 e 5: comparação, análise e melhorias | [`desempenho.md`](desempenho.md) (+ experimento complementar C validando o gargalo) | Atendido |

## Entregáveis finais

| Exigência do professor | Evidência no projeto | Situação |
|---|---|---|
| Código-fonte da aplicação | `app/` | Atendido |
| Documentação das funcionalidades | [`requisitos.md`](requisitos.md), [`arquitetura.md`](arquitetura.md), Swagger | Atendido |
| Regras de negócio consideradas | [`regras_de_negocio.md`](regras_de_negocio.md) | Atendido |
| Cenários e códigos dos testes BDD | `tests/bdd/` | Atendido |
| Testes automatizados de Fault Injection | `tests/fault_injection/` | Atendido |
| Scripts e resultados de desempenho | `performance/` (scripts); resultados oficiais em `evidencias/desempenho_final/` | Atendido |
| Evidências de execução dos testes | `evidencias/` (BDD, Fault Injection, todos os testes, desempenho, API real) | Atendido |
| Instruções de instalação, configuração e execução | [`README.md`](../README.md) (comandos verificados no PowerShell e em um ambiente virtual novo) | Atendido |
| Repositório organizado e reproduzível | Estrutura descrita no README; matriz em [`rastreabilidade.md`](rastreabilidade.md) | Atendido |
| Repositório Git publicado | Os arquivos estão na pasta do repositório, mas **ainda não foram commitados nem enviados** ao GitHub | **Pendente** (antes da entrega) |
| Vídeo demonstrativo (5 partes, com evidências reais) | Gravação do grupo | **Pendente** |
| Uso de Docker | Recomendado, mas não obrigatório; não foi utilizado | Não utilizado (opcional) |

## Pontos de atenção

1. **RN04 com vários processos:** o lock vale para um processo. Isso está documentado como
   limitação, com o caminho de evolução. A execução documentada (1 processo) é segura, e há um
   teste de concorrência que comprova isso.
2. **Variabilidade do desempenho:** os experimentos foram refeitos em 08/12/2026 (21:31 a 21:36), com ramp-up e
   ramp-down e em outra máquina, e os valores absolutos mudaram. Isso está declarado com transparência em
   [`desempenho.md`](desempenho.md#5-variabilidade-da-medição-transparência). A conclusão não muda.
3. **Um único endpoint no teste de carga:** atende ao mínimo do enunciado. Escrita sob carga
   ficou registrada como próximo experimento.
