# AgendaFácil — API REST de agendamento de serviços

Trabalho Final da disciplina de **Teste de Software**. O AgendaFácil é uma API REST simplificada
para agendar serviços (salão, barbearia, clínica) **sem conflitos de horário**. Ela é a base para
aplicar três técnicas de teste:

1. **BDD**: cenários em Gherkin automatizados com Behave → [docs/bdd.md](docs/bdd.md)
2. **Fault Injection**: falhas provocadas de propósito no banco e no repositório → [docs/fault_injection.md](docs/fault_injection.md)
3. **Teste de desempenho**: experimentos com 10 e 30 usuários virtuais no k6 → [docs/desempenho.md](docs/desempenho.md)

## Resumo dos resultados

| Item | Resultado (última execução registrada em `evidencias/`; desempenho: rodada oficial em `evidencias/desempenho_final/`) |
|---|---|
| Testes Pytest (unitários + integração + fault injection) | **62 aprovados**, 0 falhas |
| BDD (Behave) | **11 cenários / 60 passos aprovados**, 0 falhas |
| Fault Injection | **4 cenários (8 execuções) aprovados**: respostas 503/500 controladas, nenhum dado inconsistente |
| Desempenho A — 10 VUs (steady stage de 1 min) | média **16,21 ms**, p95 **22,82 ms**, **613,03 req/s**, erros **0%** |
| Desempenho B — 30 VUs (steady stage de 1 min) | média **48,10 ms**, p95 **76,20 ms**, **622,45 req/s**, erros **0%** |

## Objetivo do sistema

Permitir que um cliente consulte os serviços oferecidos, veja os horários livres, agende um
atendimento e o cancele. O sistema garante que dois atendimentos ativos nunca ocupem o mesmo
intervalo de tempo, considerando a duração de cada serviço.

## Funcionalidades implementadas

| Requisito | Endpoint |
|---|---|
| RF01 – Consultar serviços (nome, descrição, preço, duração) | `GET /services` |
| RF02 – Realizar agendamento | `POST /appointments` |
| RF03 – Consultar agendamentos | `GET /appointments` (filtros `status`, `date`) e `GET /appointments/{id}` |
| RF04 – Cancelar agendamento | `PATCH /appointments/{id}/cancel` |
| RF05 – Verificar disponibilidade | `GET /appointments/availability?service_id=&date=` |
| Extra – Cadastrar serviço | `POST /services` |

Detalhes, exemplos de requisição/resposta e códigos de erro: [docs/requisitos.md](docs/requisitos.md).

## Regras de negócio

| | Regra |
|---|---|
| RN01 | Todo agendamento deve ter nome e contato do cliente |
| RN02 | Somente serviços cadastrados podem ser agendados |
| RN03 | Não são permitidos agendamentos para datas/horários passados |
| RN04 | Não pode haver dois agendamentos ativos com intervalos sobrepostos, considerando a duração dos serviços |
| RN05 | Somente agendamentos existentes e não cancelados podem ser cancelados |
| RN06 | O cancelamento libera o horário |
| RN07 | O agendamento só é confirmado depois de todas as validações (uma transação) |
| RN08 | *(adicionada)* O atendimento deve começar e terminar entre 08:00 e 18:00 |

Decisões e interpretações (fuso, intervalos semiabertos, concorrência): [docs/regras_de_negocio.md](docs/regras_de_negocio.md).

## Tecnologias

| Camada | Tecnologia | Justificativa |
|---|---|---|
| API | Python 3.11, FastAPI, Uvicorn | Swagger automático, validação integrada, cliente de teste em processo |
| Validação | Pydantic | RN01 e formatos validados na entrada |
| Persistência | SQLite + SQLAlchemy | Banco real sem servidor; transações, restrições e ganchos de evento (usados no Fault Injection) |
| Testes | Pytest | Fixtures, parametrização, `monkeypatch` |
| BDD | Behave (Gherkin em português) | Cenários `Dado/Quando/Então` executáveis |
| Desempenho | k6 | Usuários virtuais, exportação JSON e relatório HTML |
| Documentação da API | Swagger/OpenAPI | `http://127.0.0.1:8000/docs` |

## Arquitetura

```
app/
├── main.py         criação do app + tratamento centralizado de erros (422/404/409/503/500)
├── api.py          rotas HTTP (sem regra de negócio)
├── business.py     regras RN01–RN08, transações, lock de concorrência
├── repository.py   consultas ao banco
├── models.py       tabelas e restrições (CHECK, FK, UNIQUE)
├── schemas.py      contratos de entrada/saída (Pydantic)
├── database.py     engine, sessão por requisição, serviços iniciais
└── config.py       DATABASE_URL, fuso (America/Sao_Paulo), expediente
```

Fluxo: `api` → `business` → `repository` → SQLite. Explicação completa, estratégia de data/hora e
limitações: [docs/arquitetura.md](docs/arquitetura.md).

## Estrutura do repositório

```
├── app/                      código-fonte da API
├── tests/
│   ├── unit/                 regras de horário (funções puras)
│   ├── integration/          API + banco reais (inclui teste de concorrência)
│   ├── fault_injection/      Desafio 2
│   └── bdd/                  Desafio 1 (features/, steps/, environment.py)
├── performance/              Desafio 3 (k6_script.js, run_experiment.py, compare.py, results/)
├── evidencias/               saídas reais das execuções (bdd, fault_injection, testes, desempenho, api)
├── docs/                     documentação, rastreabilidade e conformidade
├── requirements.txt
├── pytest.ini · behave.ini
└── README.md
```

## Pré-requisitos

- **Python 3.11+** (testado com 3.11.5 no Windows 11)
- **k6** (somente para o Desafio 3). Instale de uma destas formas:
  - `winget install --id GrafanaLabs.k6 -e`, ou
  - baixe o `.zip` oficial em <https://github.com/grafana/k6/releases> e
    extraia em `tools/` (foi o que usamos, v2.4.0). O script de execução encontra `tools/k6-*/k6.exe` automaticamente.

## Instalação e configuração

PowerShell (Windows):

```powershell
git clone https://github.com/gabrielmatosmartins/Trabalho_Final_Teste.git
cd Trabalho_Final_Teste
python -m venv .venv
.\.venv\Scripts\Activate.ps1          # se bloquear: Set-ExecutionPolicy -Scope Process Bypass
pip install -r requirements.txt
```

No Linux/macOS, troque a ativação por `source .venv/bin/activate`.

Configuração (opcional), por variável de ambiente:

| Variável | Padrão | Descrição |
|---|---|---|
| `DATABASE_URL` | `sqlite:///./agendafacil.db` | Banco da aplicação (criado automaticamente, com 5 serviços iniciais) |

Os testes não usam esse banco: cada suíte cria o seu próprio banco temporário.

## Executar a aplicação

```powershell
uvicorn app.main:app
```

A API fica em `http://127.0.0.1:8000`. Para começar do zero, pare a API e apague `agendafacil.db`.

## Swagger

Com a API rodando, abra **<http://127.0.0.1:8000/docs>**. Cada rota tem *Try it out* e mostra os
formatos de sucesso e de erro. Exemplo de corpo para `POST /appointments`, usando uma data
futura:

```json
{ "client_name": "Ana Souza", "client_contact": "ana@email.com", "service_id": 4, "start_at": "2030-01-15T14:00:00" }
```

## Executar os testes

Todos os comandos rodam na raiz do projeto, com o ambiente virtual ativo.

| O que | Comando |
|---|---|
| Todos os testes Pytest (62) | `python -m pytest -v` |
| Unitários e integração | `python -m pytest tests/unit tests/integration -v` |
| **BDD** (11 cenários) | `python -m behave` |
| BDD por tag | `python -m behave --tags=@RN04` |
| **Fault Injection** (8) | `python -m pytest tests/fault_injection -v` |
| Fault Injection mostrando o comportamento observado e os logs | `python -m pytest tests/fault_injection -v -s -o log_cli=true --log-cli-level=ERROR` |

## Executar os experimentos de desempenho

O script `run_experiment.py` aplica o mesmo protocolo em todos os experimentos: recria o banco,
sobe a API (1 processo por padrão, ou o número de processos dado no 2º argumento, como no experimento C; sem access log), roda o k6 (15 s de ramp-up, 1 minuto de steady stage e
15 s de ramp-down), salva os resultados e encerra a API. As métricas comparadas são as do
steady stage. **A porta 8000 precisa estar livre**: pare a API se ela estiver rodando.

```powershell
python performance/run_experiment.py 10     # Experimento A — 10 usuários
python performance/run_experiment.py 30     # Experimento B — 30 usuários
python performance/compare.py               # tabela comparativa a partir dos JSONs
python performance/run_experiment.py 30 4   # (complementar) 30 usuários com a API em 4 processos
```

Uma nova execução grava a saída em `evidencias/desempenho/` e os JSON/HTML em `performance/results/`;
a pasta `evidencias/desempenho_final/` (resultados oficiais) não é alterada por novas execuções.

Para rodar o k6 manualmente contra uma API já em execução:
`k6 run -e VUS=10 performance/k6_script.js`.

## Resultados e evidências

| Onde | O quê |
|---|---|
| `evidencias/testes/pytest_todos_os_testes.txt`, `junit_pytest.xml` | Execução dos 62 testes Pytest |
| `evidencias/bdd/behave_execucao.txt`, `evidencias/bdd/junit/` | Execução dos cenários BDD |
| `evidencias/fault_injection/pytest_fault_injection.txt` | Respostas observadas, estado do banco e logs do servidor em cada falha |
| `evidencias/desempenho_final/experiment_*_users*.txt` | Saída do k6 da rodada oficial (data, comando, máquina) — 08/12/2026, 21:31 a 21:36 |
| `evidencias/desempenho_final/tabela_comparativa.txt` | Tabela comparativa da rodada oficial, gerada pelo `compare.py` a partir dos JSONs do k6 |
| `evidencias/desempenho_final/*.html` | Relatório gráfico do k6 da rodada oficial, com ramp-up, steady stage e ramp-down (abrir no navegador) |
| `evidencias/api/demonstracao_api_real.txt` | Todos os endpoints chamados com curl em um servidor real, incluindo persistência após reinício |

## Documentação

| Documento | Conteúdo |
|---|---|
| [docs/requisitos.md](docs/requisitos.md) | Requisitos, contrato da API, códigos de erro |
| [docs/regras_de_negocio.md](docs/regras_de_negocio.md) | Regras e decisões |
| [docs/arquitetura.md](docs/arquitetura.md) | Tecnologias, camadas, data/hora, consistência, erros, limitações |
| [docs/bdd.md](docs/bdd.md) | Desafio 1 |
| [docs/fault_injection.md](docs/fault_injection.md) | Desafio 2 |
| [docs/desempenho.md](docs/desempenho.md) | Desafio 3 |
| [docs/rastreabilidade.md](docs/rastreabilidade.md) | Matriz requisito → código → testes → evidências |
| [docs/conformidade.md](docs/conformidade.md) | Checklist item a item contra o enunciado |
