# Desafio 2 — Fault Injection (injeção de falhas)

## Objetivo e método

Avaliar se o AgendaFácil **responde de forma controlada** a falhas inesperadas e se **preserva as
regras de negócio e a consistência dos dados**. Não basta provocar uma exceção.

Arquivo: [`tests/fault_injection/test_fault_injection.py`](../tests/fault_injection/test_fault_injection.py)
(4 cenários, 8 execuções com a parametrização).

Todos os cenários seguem as mesmas seis etapas:

1. **Preparar** dados válidos pela API.
2. **Injetar** a falha em um ponto específico e **comprovar que ela ocorreu**: o teste registra
   cada comando interceptado e cada chamada da função defeituosa. Isso evita um "falso verde", em
   que o teste passa porque a falha nunca aconteceu.
3. **Executar** a operação por HTTP.
4. **Verificar a resposta:** código HTTP, corpo no formato padrão e **nenhum detalhe interno**
   exposto. O teste procura por `Traceback`, `sqlite3`, `SQLAlchemy`, `OperationalError`, SQL,
   mensagens do driver e nomes de arquivos `.py`.
5. **Verificar a consistência:** o teste lê o banco por uma sessão independente e compara com o
   estado anterior. Também confere se a RN04/RN06 continuam valendo.
6. **Remover a falha e repetir a operação:** ela precisa funcionar de novo. Isso prova que a falha
   não deixou sessão "envenenada", lock preso ou dado corrompido.

### Técnicas de injeção

| Técnica | Onde atua | Usada em |
|---|---|---|
| **Listener `before_cursor_execute` do SQLAlchemy** (`fail_sql`) | Fronteira aplicação ↔ banco: imediatamente antes de o driver executar o SQL, lança `sqlite3.OperationalError` com a mesma mensagem que o SQLite real produziria | FI-01 (INSERT), FI-04 (UPDATE) |
| **`monkeypatch` da camada de repositório** | Substitui uma função de consulta (`app/repository.py`) por outra que falha | FI-02 (leitura), FI-03 (bug inesperado) |

Nenhuma linha do código de produção foi alterada para permitir as injeções: os pontos de injeção
são as próprias fronteiras da arquitetura.

---

## FI-01 — Falha de escrita ao gravar o agendamento

| Item | Descrição |
|---|---|
| Funcionalidade | RF02 – Realizar agendamento (`POST /appointments`) |
| Ponto de injeção | Comando `INSERT INTO appointments`, durante o `commit` em `business.create_appointment` |
| Falha introduzida | `sqlite3.OperationalError`, com 3 condições reais do SQLite: `disk I/O error`, `database or disk is full`, `database is locked` |
| Comportamento esperado | 503 com mensagem genérica e `Retry-After`; nenhum agendamento gravado (RN07); horário continua livre; causa registrada no log **sem dados pessoais**; nova tentativa funciona |
| Comportamento observado | `503 {"code":"DATABASE_UNAVAILABLE","detail":"Serviço temporariamente indisponível. Tente novamente em instantes."}`; banco após a falha: `[]`; nova tentativa: `201` |
| Consistência | Mantida. O INSERT falhou dentro da transação, a sessão fez rollback e nenhum registro "meio confirmado" ficou no banco |
| Resultado | **Aprovado** nas 3 condições de falha |

Log do servidor no momento da falha (evidência): a causa técnica aparece, mas os parâmetros não.

```
ERROR agendafacil:main.py:60 Falha de banco em POST /appointments: (sqlite3.OperationalError) disk I/O error
[SQL: INSERT INTO appointments (client_name, client_contact, ...) VALUES (?, ?, ...)]
[SQL parameters hidden due to hide_parameters=True]
```

**Achado durante o desenvolvimento:** na primeira versão, esse log gravava os parâmetros SQL, ou
seja, o **nome e o contato do cliente** (dado pessoal, LGPD). A correção foi `hide_parameters=True`
no engine, e o teste passou a exigir que esses dados não apareçam no log. Com a opção desligada,
o teste falha, o que confirmamos ao desligá-la de propósito.

## FI-02 — Falha de leitura no acesso aos dados

| Item | Descrição |
|---|---|
| Funcionalidades | RF05 – Disponibilidade; RF03 – Listar agendamentos; RF03 – Detalhar agendamento |
| Ponto de injeção | `repository.find_active_overlapping`, `repository.list_appointments` e `repository.get_appointment` |
| Falha introduzida | `sqlalchemy.exc.OperationalError` com causa `unable to open database file` (banco inacessível) |
| Comportamento esperado | 503 genérico, sem SQL nem mensagem do driver; dados inalterados; consulta volta a funcionar quando o banco volta |
| Comportamento observado | `503 {"code":"DATABASE_UNAVAILABLE",...}` nos 3 endpoints; banco idêntico ao anterior (`True`); depois da recuperação: `200`, e o horário agendado continua fora da disponibilidade |
| Consistência | Mantida (uma consulta com falha não altera dados) |
| Resultado | **Aprovado** nos 3 endpoints |

Por que **503** e não 500: banco travado ou inacessível é uma falha **transitória de
infraestrutura**. O 503 com `Retry-After` diz ao cliente que ele pode tentar de novo. Já o 500 fica
reservado para defeitos inesperados (FI-03).

## FI-03 — Erro inesperado durante a verificação de conflito

| Item | Descrição |
|---|---|
| Funcionalidade | RF02 + RN07 (a verificação de conflito da RN04 dentro do agendamento) |
| Ponto de injeção | `repository.find_active_overlapping`, chamado por `business.create_appointment` |
| Falha introduzida | `RuntimeError("bug simulado no cálculo de sobreposição")`: um defeito de programação, não de infraestrutura |
| Comportamento esperado | **Fail-closed**: se a regra de conflito não pôde ser verificada, o agendamento **não** é criado; 500 genérico, sem a mensagem interna; erro registrado no log |
| Comportamento observado | `500 {"code":"INTERNAL_ERROR","detail":"Erro interno inesperado. A operação não foi concluída."}`; banco: `[]`; stack trace completo apenas no log; nova tentativa sem a falha: `201` |
| Consistência | Mantida: o sistema não confirmou um agendamento sem validar a RN04 |
| Resultado | **Aprovado** |

Esse cenário verifica a falha mais perigosa para o negócio: uma validação que falha "em silêncio"
e deixa passar um agendamento conflitante. Como a gravação só acontece depois de todas as
validações (RN07), qualquer exceção na validação impede a gravação.

## FI-04 — Falha ao atualizar o status no cancelamento

| Item | Descrição |
|---|---|
| Funcionalidade | RF04 – Cancelar agendamento (`PATCH /appointments/{id}/cancel`) |
| Ponto de injeção | Comando `UPDATE appointments`, durante o `commit` em `business.cancel_appointment` |
| Falha introduzida | `sqlite3.OperationalError: database is locked` |
| Comportamento esperado | 503; o agendamento continua `active` e sem `canceled_at` (rollback); como continua ativo, o horário **continua bloqueado** (sem estado contraditório); depois da recuperação, o cancelamento funciona e libera o horário (RN06) |
| Comportamento observado | `503 {"code":"DATABASE_UNAVAILABLE",...}`; banco: `(1, 'Cliente Fault Injection', 4, 2026-12-06 15:00, 2026-12-06 16:00, 'active', None)`; novo agendamento no mesmo horário: 409; nova tentativa de cancelamento: `200 status=canceled`, e o horário volta a ficar disponível |
| Consistência | Mantida: status, `canceled_at` e disponibilidade continuam coerentes entre si |
| Resultado | **Aprovado** |

---

## Resumo

| Cenário | Natureza da falha | HTTP | Dados após a falha | Recuperação |
|---|---|---|---|---|
| FI-01 | Escrita (E/S, disco cheio, lock) | 503 | Nada gravado | Sim |
| FI-02 | Leitura (banco inacessível) | 503 | Inalterados | Sim |
| FI-03 | Defeito inesperado na validação | 500 | Nada gravado (fail-closed) | Sim |
| FI-04 | Atualização (lock) | 503 | Rollback, continua ativo | Sim |

Em todos os casos: nenhuma resposta expôs detalhes internos, os dados continuaram consistentes e
o sistema voltou a funcionar sem reinício.

## Melhorias propostas

1. **Retentativa automática com backoff** para `database is locked` (falha transitória). Antes de
   devolver 503, o servidor tentaria de novo algumas vezes, com espera crescente.
2. **Chave de idempotência** no `POST /appointments` (cabeçalho `Idempotency-Key`). Se a resposta
   se perder depois do commit, o cliente pode repetir sem criar um agendamento duplicado.
3. **Timeout de consulta** e **circuit breaker** para não acumular requisições presas quando o
   banco estiver lento. Hoje uma consulta lenta não tem limite de tempo na aplicação.
4. **Health check** (`GET /health`) que testa o banco, para o orquestrador ou balanceador retirar
   a instância com problema.
5. **Identificador de correlação** (`X-Request-ID`) na resposta de erro e no log, para o suporte
   relacionar a reclamação do cliente ao erro registrado sem expor detalhes ao cliente.
6. **Lock no banco em vez de lock de processo** (ver [arquitetura.md](arquitetura.md)), necessário
   para manter a RN04 com vários processos.

## Execução e evidências

```powershell
python -m pytest tests/fault_injection -v                                          # resultado
python -m pytest tests/fault_injection -v -s -o log_cli=true --log-cli-level=ERROR # + comportamento observado e logs
```

- Saída completa com o comportamento observado e os logs do servidor:
  [`evidencias/fault_injection/pytest_fault_injection.txt`](../evidencias/fault_injection/pytest_fault_injection.txt)
- Resultado da última execução: **8 aprovados, 0 falhas**.
