# Arquitetura e decisões técnicas

## Tecnologias e justificativa

| Camada | Tecnologia | Por que |
|---|---|---|
| API REST | **FastAPI** 0.165 + **Uvicorn** 0.55 | Gera Swagger/OpenAPI automaticamente (demonstração da API sem interface gráfica), valida a entrada com Pydantic e tem um cliente de teste em processo |
| Validação | **Pydantic** 2.14 | Garante a RN01 e os formatos de data já na fronteira da API, com mensagens por campo |
| Persistência | **SQLite** + **SQLAlchemy** 2.1 | Banco real em arquivo, sem servidor para instalar; o SQLAlchemy dá transações, restrições e um ponto de interceptação (`before_cursor_execute`) usado na injeção de falhas |
| Testes unitários/integração | **Pytest** 9.2 | Fixtures, parametrização e `monkeypatch` (usado no Fault Injection) |
| BDD | **Behave** 1.3 (Gherkin em português) | Cenários `Dado/Quando/Então` executáveis, no mesmo idioma do enunciado |
| Fault Injection | Pytest + eventos do SQLAlchemy + `monkeypatch` | Injeta falhas reais do driver SQLite e falhas na camada de repositório, sem alterar o código de produção |
| Desempenho | **k6** 2.4 | Usuários virtuais simultâneos, duração fixa, exportação JSON e relatório HTML |
| Fuso horário | **tzdata** | O Windows não traz a base IANA; sem ela, `ZoneInfo("America/Sao_Paulo")` falha |

Docker é recomendado pelo enunciado, mas não é obrigatório, e não foi utilizado: o projeto
roda com Python + um ambiente virtual, sem serviços externos.

## Camadas

```
HTTP ──► app/api.py          rotas: traduzem HTTP <-> negócio, sem regras
          │
          ▼
        app/business.py      regras de negócio RN01–RN08, transações, lock de concorrência
          │
          ▼
        app/repository.py    consultas ao banco (única camada que monta SQL)
          │
          ▼
        app/models.py        tabelas + restrições (CHECK, FOREIGN KEY, UNIQUE)
        app/database.py      engine, sessão por requisição, carga inicial
        app/schemas.py       contratos de entrada/saída (Pydantic)
        app/config.py        DATABASE_URL, fuso, expediente, grade de horários
        app/main.py          criação do app + tratamento centralizado de erros
```

O fluxo de um `POST /appointments`:

1. O Pydantic valida o corpo (RN01) e normaliza o fuso de `start_at`. Se falhar → 422.
2. `business.create_appointment` verifica se o serviço existe (RN02), se o início é futuro (RN03)
   e se o atendimento cabe no expediente (RN08).
3. Com o lock adquirido: consulta conflitos com agendamentos ativos (RN04), cria o registro e faz
   **um único commit** (RN07).
4. Qualquer exceção sobe até o tratador central, que devolve o JSON padronizado. A sessão do
   banco é fechada e, se não houve commit, sofre rollback.

## Estratégia de data, hora e fuso horário

- **Fuso único:** todos os horários são do estabelecimento, `America/Sao_Paulo`
  (`app/config.py`).
- **Entrada:** `start_at` sem offset (`2030-01-15T14:00:00`) já é horário local. Com offset
  (`...Z`, `...-03:00`), é convertido para o horário local antes de qualquer validação
  (`config.to_local`). Ex.: `13:00Z` → `10:00`.
- **Armazenamento e saída:** horário local sem offset (ISO 8601). Como todo valor passa pelo mesmo
  tipo `DateTime` do SQLAlchemy, as comparações de intervalo no SQLite são consistentes.
- **"Agora":** `config.now()` sempre no fuso do estabelecimento, então a RN03 não depende do fuso
  do servidor.
- **Expediente:** 08:00–18:00, todos os dias; grade de disponibilidade de 30 minutos.

## Persistência e consistência

- **Uma sessão por requisição** (`database.get_db`). Ao final, mesmo com exceção, a sessão é
  fechada e qualquer transação não confirmada sofre rollback.
- **Um commit por operação de escrita.** Validar primeiro e gravar no final evita estados
  intermediários (RN07).
- **Restrições no banco** como defesa extra: `end_at > start_at`, `status IN ('active','canceled')`,
  preço ≥ 0, duração > 0, nome de serviço único, chave estrangeira para o serviço
  (`PRAGMA foreign_keys=ON`).
- **Dinheiro em centavos** (`price_cents` inteiro), para evitar erro de arredondamento de ponto
  flutuante. A API expõe `price` em reais.
- **Índice** `(status, start_at)` para a consulta de conflitos.
- **Concorrência:** um `threading.Lock` serializa "verificar conflito + gravar" e o cancelamento.
  Essa garantia vale para **um processo**, que é a forma de execução documentada. Ver limitações.

## Tratamento centralizado de erros (`app/main.py`)

| Exceção | HTTP | O cliente recebe | O servidor registra |
|---|---|---|---|
| `BusinessError` (regra violada) | 404 / 409 / 422 | `code` + mensagem da regra | — |
| `RequestValidationError` (entrada inválida) | 422 | `VALIDATION_ERROR` + lista de campos | — |
| `sqlalchemy.exc.OperationalError` (banco travado, indisponível, erro de E/S, disco cheio) | 503 + `Retry-After: 5` | Mensagem genérica | Causa técnica (sem os valores da consulta) |
| Qualquer outra exceção | 500 | Mensagem genérica | Stack trace completo |

O engine usa `hide_parameters=True`, então os logs de erro **não** registram nome e contato do
cliente. O teste FI-01 verifica isso. Com essa opção desligada, o teste falha, o que foi
conferido durante o desenvolvimento.

## Configuração

| Variável | Padrão | Uso |
|---|---|---|
| `DATABASE_URL` | `sqlite:///./agendafacil.db` | Banco da aplicação. Os testes e o experimento de desempenho usam bancos próprios |

Fuso, expediente e grade são constantes de negócio em `app/config.py`, não variáveis de ambiente.

## Limitações conhecidas e evolução

| Limitação | Impacto | Evolução proposta |
|---|---|---|
| Lock de concorrência local ao processo | Com `uvicorn --workers N` ou várias instâncias, duas requisições simultâneas em processos diferentes poderiam reservar o mesmo horário | Trocar por bloqueio no banco: `BEGIN IMMEDIATE` (SQLite) ou constraint `EXCLUDE USING gist` sobre o intervalo (PostgreSQL) |
| SQLite (um escritor por vez) | Escrita não escala horizontalmente | PostgreSQL com pool de conexões |
| Tabelas criadas com `create_all` | Sem versionamento de esquema | Migrações com Alembic |
| Sem paginação em `GET /appointments` | A resposta cresce com o histórico | Paginação por `limit`/`offset` ou cursor |
| Sem retry/timeout automáticos para falhas de banco | O cliente precisa repetir a requisição (orientado por `Retry-After`) | Ver [fault_injection.md](fault_injection.md#melhorias-propostas) |
