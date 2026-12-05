# Desafio 3 — Teste de desempenho

## Objetivo

Avaliar como a API se comporta com 10 e com 30 usuários virtuais simultâneos, coletar tempo
médio, p95, requisições por segundo e taxa de erros, e analisar as limitações encontradas. Como o
enunciado não define uma meta mínima de desempenho, **não foram definidos critérios de
aprovação (thresholds)**: o objetivo é medir, comparar e explicar.

## Endpoint escolhido: `GET /services` (RF01)

- **Somente leitura:** os experimentos não alteram os dados. A massa de dados é a mesma no início
  e no fim de cada experimento, condição necessária para comparar A e B.
- **Representativo:** é o primeiro passo do fluxo do cliente (consultar o catálogo antes de
  agendar) e o endpoint mais acessado em um sistema real de agendamento.
- **Percorre todas as camadas:** HTTP → roteamento → sessão do banco → consulta SQL → ORM →
  serialização Pydantic → JSON.
- **Por que não `POST /appointments`:** cada requisição muda o estado. Depois do primeiro
  agendamento de um horário, as requisições seguintes recebem 409 e os horários se esgotam em
  segundos. O experimento mediria rejeições, não a operação, e A e B não seriam comparáveis.

## Ambiente

| Item | Valor |
|---|---|
| Máquina | Notebook Intel Core i5-1135G7 (4 núcleos / 8 threads lógicas), 7,7 GB RAM, Windows 11 |
| API | `uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log`, **1 processo** |
| Banco | SQLite em arquivo (`performance/perf.db`), **recriado antes de cada experimento** com os 5 serviços iniciais |
| Gerador de carga | k6 v2.4.0, na **mesma máquina** (via `127.0.0.1`) |
| Python | 3.11.5 |

O access log do Uvicorn foi desligado nos dois experimentos. Escrever uma linha no console por
requisição mediria a velocidade do terminal do Windows, não a da API.

## Metodologia

Script único e parametrizado: [`performance/k6_script.js`](../performance/k6_script.js).

- Executor `constant-vus`: N usuários durante **1 minuto**.
- **Sem think time:** cada usuário envia a próxima requisição assim que recebe a anterior. Isso
  mede a capacidade do servidor sob concorrência (modelo fechado).
- `check` em toda resposta: status 200 e lista com os 5 serviços. Isso garante que a resposta
  estava **correta**, não apenas rápida.
- **A única variável entre A e B é o número de usuários (`VUS`).** Endpoint, script, duração,
  massa de dados, máquina e configuração do servidor são os mesmos.

Para tornar as condições reproduzíveis, o protocolo inteiro foi automatizado em
[`performance/run_experiment.py`](../performance/run_experiment.py): (1) apaga o banco e sobe a
API do zero, (2) espera a API responder, (3) roda o k6, (4) salva o JSON, o HTML e a saída do
console, (5) encerra a API.

```powershell
python performance/run_experiment.py 10     # Experimento A
python performance/run_experiment.py 30     # Experimento B
python performance/compare.py               # tabela comparativa a partir dos JSONs
```

Os experimentos foram executados em sequência, em 05/12/2026 entre 13:29 e 13:31 (A, B e o
complementar C).

## Resultados

Tabela gerada por `performance/compare.py` a partir de `performance/results/*.json`. Nenhum
número foi digitado à mão. Os valores têm 2 casas decimais; o console do k6 trunca, por isso pode
diferir em 0,01.

| Métrica | A — 10 VUs | B — 30 VUs | Variação (B vs A) |
|---|---:|---:|---:|
| **Tempo médio de resposta (ms)** | **30,41** | **97,69** | **+221,2%** |
| Mediana (ms) | 27,12 | 91,06 | +235,8% |
| p90 (ms) | 46,43 | 138,69 | +198,7% |
| **p95 (ms)** | **53,17** | **154,57** | **+190,7%** |
| p99 (ms) | 66,42 | 185,28 | +179,0% |
| Máximo (ms) | 125,35 | 314,92 | +151,2% |
| **Requisições por segundo (RPS)** | **326,41** | **306,31** | **−6,2%** |
| Total de requisições em 1 min | 19.590 | 18.390 | −6,1% |
| **Taxa de erros** | **0,00%** | **0,00%** | — |
| Checks aprovados (status 200 + 5 serviços) | 100% | 100% | — |

## Análise

### 1. Comparação entre 10 e 30 usuários

Com o triplo de usuários, a API **não atendeu mais requisições**: o RPS ficou praticamente
estável, ~326 → ~306 req/s. Já o **tempo de resposta aproximadamente triplicou**: média de
30 → 98 ms e p95 de 53 → 155 ms.

### 2. Aumento do tempo de resposta e da taxa de erros

- **Tempo de resposta:** aumentou entre 2,5× e 3,4× em todas as estatísticas (média, mediana,
  p90, p95, p99).
- **Erros:** nenhum. 0% de falhas HTTP e 100% dos checks aprovados nos dois experimentos. A API
  ficou **mais lenta, mas continuou correta**.

### 3. A aplicação apresentou limitações? Sim: saturação de throughput

Os números seguem a **Lei de Little** (usuários em atendimento = vazão × tempo de resposta):

| | VUs | RPS × tempo médio | Resultado |
|---|---:|---|---:|
| A | 10 | 326,41 req/s × 0,03041 s | ≈ 9,9 |
| B | 30 | 306,31 req/s × 0,09769 s | ≈ 29,9 |

Como a vazão ficou parada em ~300 req/s, cada usuário a mais só aumenta a fila. Cada requisição
ocupa ~3,3 ms de processamento que não roda em paralelo (1 / ~306 req/s). Com 30 usuários, uma
requisição espera em média ~29 outras. Ou seja, **o servidor já estava no limite com 10
usuários**, e o experimento B mostrou o custo disso: a latência cresceu na proporção da
concorrência.

O RPS um pouco menor em B (−6%) indica que mais concorrência dentro de um único processo Python
só adiciona disputa: as threads competem pelo GIL e o sistema gasta mais com troca de contexto.

**Gargalo identificado: um único processo Python.** As rotas síncronas do FastAPI rodam em um pool
de threads, mas o trabalho de CPU (roteamento, ORM, validação e serialização do Pydantic, geração
de JSON) é serializado pelo GIL. Portanto, a API usa efetivamente **um núcleo**, mesmo em uma
máquina com 4 núcleos.

**Por que não houve erros:** no modelo fechado, o número de requisições em andamento nunca passa
de 30. Isso está bem abaixo dos limites do servidor (pool de 40 threads, fila de conexões de
2048), então o excesso vira **espera**, não erro. Com chegadas em taxa constante acima de
~300 req/s (modelo aberto), a fila cresceria sem limite e apareceriam timeouts. Esse seria o
próximo experimento para encontrar o ponto de ruptura.

### 4. Verificação da hipótese: experimento complementar C (fora do escopo obrigatório)

Para confirmar o gargalo sem ficar só na suposição, repetimos o experimento B com a API em
**4 processos** (`--workers 4`), mudando apenas essa variável:
`python performance/run_experiment.py 30 4`.

| Métrica | B — 30 VUs, 1 processo | C — 30 VUs, 4 processos | Variação |
|---|---:|---:|---:|
| Tempo médio (ms) | 97,69 | 37,11 | −62,0% |
| Mediana (ms) | 91,06 | 14,29 | −84,3% |
| p95 (ms) | 154,57 | 123,09 | −20,4% |
| p99 (ms) | 185,28 | 173,63 | −6,3% |
| Máximo (ms) | 314,92 | 430,37 | +36,7% |
| RPS | 306,31 | **798,17** | **+160,6%** |
| Taxa de erros | 0,00% | 0,00% | — |

Com mais processos, a vazão subiu 2,6×, o que **confirma o gargalo de processo único**. A cauda
(p95/p99/máximo) melhorou bem menos que a média. Isso é coerente com 4 processos da API mais o
próprio k6 disputando os mesmos 4 núcleos físicos.

> **Atenção:** esse modo **não é seguro para escrita no estado atual**: o lock que garante a RN04 vale
> apenas dentro de um processo. O experimento C só é válido porque `GET /services` é somente
> leitura. Antes de usar vários processos em produção, é preciso mover o controle de concorrência
> para o banco (ver [arquitetura.md](arquitetura.md#limitações-conhecidas-e-evolução)).

### 5. Variabilidade da medição (transparência)

Antes da rodada oficial, A e B foram executados uma vez com uma versão anterior do script de
execução. O script mudou depois só em dois pontos: a forma de encerrar a API e o parâmetro opcional
de workers (padrão 1, igual ao comportamento anterior). A rodada oficial sobrescreveu os arquivos
daquela execução. Por isso, os valores abaixo **não têm arquivo de evidência**: foram
anotados do console. Naquela rodada, A teve ~286 req/s (média ~34,8 ms, p95 ~57,0 ms) e B teve
~311 req/s (média ~96,4 ms, p95 ~155,4 ms).

A vazão de A variou ~14% entre as rodadas. Em um notebook, turbo boost, temperatura e processos
em segundo plano afetam a medição. **A conclusão não muda**: nas duas rodadas o RPS ficou na faixa
de ~290–330 req/s e a latência cresceu ~3× com o triplo de usuários. Para um estudo mais rigoroso,
seria preciso repetir cada configuração algumas vezes e relatar média e desvio.

## Limitações dos experimentos

- O k6 e a API rodaram na **mesma máquina** e disputaram CPU. Os números são conservadores.
- A rede é `localhost`, sem latência real de rede.
- Foi uma execução oficial por configuração, de 1 minuto (sem teste de longa duração).
- CPU e memória do servidor não foram monitoradas durante o teste.
- Apenas um endpoint, somente leitura.

## Melhorias propostas para o desempenho

| # | Melhoria | Efeito esperado | Observação |
|---|---|---|---|
| 1 | **Vários processos** (`uvicorn --workers N`, ou Gunicorn + workers Uvicorn no Linux) | Usa todos os núcleos; **+160% de RPS medido** no experimento C | Exige antes o controle de concorrência da RN04 no banco |
| 2 | **Cache do catálogo** (`GET /services`), em memória e invalidado no `POST /services`, ou `Cache-Control`/`ETag` | Elimina banco, ORM e serialização na maior parte das requisições | O catálogo muda raramente |
| 3 | Reduzir CPU por requisição: serialização JSON mais rápida (ex.: `orjson`) e rotas `async` sem passar pelo pool de threads | Menos ms de CPU por requisição → mais RPS por processo | — |
| 4 | Gerador de carga em **outra máquina** e monitoramento de CPU/memória | Medição mais fiel e diagnóstico direto do recurso saturado | — |
| 5 | Próximos experimentos: `constant-arrival-rate` (ponto de ruptura), teste de longa duração e repetições | Mede o limite real e a estabilidade | — |
| 6 | PostgreSQL com pool de conexões para cargas de escrita | Escritas concorrentes sem o limite de um escritor do SQLite | — |

## Evidências

| Arquivo | Conteúdo |
|---|---|
| [`performance/results/experiment_10_users.json`](../performance/results/experiment_10_users.json) | Resumo exportado pelo k6 — Experimento A |
| [`performance/results/experiment_30_users.json`](../performance/results/experiment_30_users.json) | Resumo exportado pelo k6 — Experimento B |
| `performance/results/experiment_*_users.html` | Relatório gráfico do k6 (abrir no navegador) |
| `evidencias/desempenho/experiment_*_users.txt` | Saída do console do k6, com data, comando e máquina |
| [`evidencias/desempenho/tabela_comparativa.txt`](../evidencias/desempenho/tabela_comparativa.txt) | Saída do `compare.py` |
| `*_4_workers.*` | Experimento complementar C |
