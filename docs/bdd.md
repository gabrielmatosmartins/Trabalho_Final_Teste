# Desafio 1 — BDD: especificação e automação de cenários

## Abordagem

Os cenários foram escritos em **Gherkin em português** (`# language: pt`: `Funcionalidade`,
`Contexto`, `Cenário`, `Esquema do Cenário`, `Dado`, `Quando`, `Então`, `E`) e automatizados com
o **Behave**.

Os passos testam o **comportamento real** da aplicação:

- As ações são requisições HTTP de verdade à API FastAPI (cliente de teste em processo), que
  passam por validação, regras de negócio, tratamento de erros e banco.
- Quando o cenário fala em "banco de dados", o passo abre **uma sessão independente** do SQLite e
  confere o que foi de fato gravado (persistência), sem confiar apenas na resposta da API.
- Antes de cada cenário, o banco é recriado do zero com os 5 serviços iniciais
  (`tests/bdd/environment.py`). Assim os cenários são independentes e repetíveis.
- As datas são relativas ("amanhã", "ontem"), então os cenários não "vencem" com o passar do
  tempo.

## Arquivos

| Arquivo | Conteúdo |
|---|---|
| `tests/bdd/features/servicos.feature` | RF01 |
| `tests/bdd/features/agendamento.feature` | RF02, RF03, RF05, RN01–RN04 |
| `tests/bdd/features/cancelamento.feature` | RF04, RN05, RN06 |
| `tests/bdd/steps/agendafacil_steps.py` | Implementação dos passos |
| `tests/bdd/environment.py` | Banco temporário e cliente HTTP |
| `behave.ini` | Aponta o Behave para `tests/bdd` |

## Cenários implementados (11 execuções, 60 passos)

| # | Cenário | Tipo exigido pelo enunciado | Regras |
|---|---|---|---|
| 1 | Listar o catálogo com nome, descrição, preço e duração | Sucesso | RF01 |
| 2 | **Agendamento realizado com sucesso** | **Sucesso** | RF02, RF05 |
| 3 | **Impedir agendamento conflitante considerando a duração do serviço** | **Falha + regra de negócio** | RN04 |
| 4 | **Impedir agendamento em data passada** | **Falha + regra de negócio** | RN03 |
| 5–7 | Rejeitar agendamento sem dados obrigatórios ou com serviço inexistente (Esquema do Cenário, 3 exemplos) | Falha + regra de negócio | RN01, RN02 |
| 8 | Consultar um agendamento específico e a lista de agendamentos | Sucesso | RF03 |
| 9 | **Cancelamento atualiza o status e libera o horário** | **Sucesso + regra de negócio** | RF04, RN06 |
| 10 | Impedir o cancelamento de um agendamento já cancelado | Falha + regra de negócio | RN05 |
| 11 | Impedir o cancelamento de um agendamento inexistente | Falha | RN05 |

Os requisitos do enunciado (≥ 3 cenários, com ≥ 1 de sucesso, ≥ 1 de falha e ≥ 1 com regra de
negócio) estão cobertos. As tags (`@sucesso`, `@falha`, `@regra_de_negocio`, `@RN04`…) permitem
rodar grupos específicos, por exemplo `python -m behave --tags=@RN04`.

### Os quatro cenários principais

```gherkin
Cenário: Agendamento realizado com sucesso
  Dado que o horário de amanhã às 10:00 está disponível para o serviço "Massagem relaxante"
  Quando o cliente "Ana Souza" com contato "ana@email.com" agenda "Massagem relaxante" para amanhã às 10:00
  Então o sistema responde com o status 201
  E o agendamento é confirmado com status "active" das 10:00 às 11:00
  E o agendamento está gravado no banco de dados como "active"
  E o horário de amanhã às 10:00 deixa de aparecer como disponível para "Massagem relaxante"

Cenário: Impedir agendamento conflitante considerando a duração do serviço
  Dado que existe um agendamento ativo de "Massagem relaxante" para amanhã às 14:00
  Quando o cliente "Bruno Lima" com contato "(11) 97777-6666" agenda "Corte de cabelo" para amanhã às 14:30
  Então o sistema responde com o status 409
  E a mensagem informa que o horário está indisponível
  E existe apenas 1 agendamento ativo no banco de dados

Cenário: Impedir agendamento em data passada
  Quando o cliente "Carla Dias" com contato "carla@email.com" agenda "Massagem relaxante" para ontem às 10:00
  Então o sistema responde com o status 422
  E o código de erro é "PAST_DATE"
  E nenhum agendamento é gravado no banco de dados

Cenário: Cancelamento atualiza o status e libera o horário
  (Contexto) Dado que existe um agendamento ativo de "Massagem relaxante" para amanhã às 09:00
  Quando o cliente solicita o cancelamento desse agendamento
  Então o sistema responde com o status 200
  E o agendamento passa a ter o status "canceled"
  E o agendamento está gravado no banco de dados como "canceled"
  E o horário de amanhã às 09:00 volta a aparecer como disponível para "Massagem relaxante"
  E outro cliente consegue agendar "Massagem relaxante" para amanhã às 09:00
```

O cenário de conflito usa um serviço **diferente** (corte de 30 min) começando **no meio** da
massagem de 60 min. Assim, ele prova que a verificação considera a duração do serviço já
agendado, e não apenas o horário de início.

## Execução

```powershell
python -m behave                     # todos os cenários (saída "pretty")
python -m behave --tags=@sucesso     # somente cenários de sucesso
python -m behave --no-color --junit --junit-directory evidencias/bdd/junit   # gera evidências
```

## Resultado e evidências

Resultado da última execução: **3 funcionalidades, 11 cenários e 60 passos aprovados; 0 falhas**.

- Saída completa: [`evidencias/bdd/behave_execucao.txt`](../evidencias/bdd/behave_execucao.txt)
- Relatórios JUnit: [`evidencias/bdd/junit/`](../evidencias/bdd/junit/)
