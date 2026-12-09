# Desafio 3 — Teste de desempenho

## Objetivo

Avaliar como a API se comporta com 10 e com 30 usuários virtuais simultâneos, coletar tempo
médio, p95, requisições por segundo e taxa de erros, e analisar as limitações encontradas. Como o
enunciado não define uma meta mínima de desempenho, **não foram definidos critérios de
aprovação**: o objetivo é medir, comparar e explicar. Os `thresholds` do script não são metas:
servem só para o k6 mostrar no resumo as métricas do steady stage separadas.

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
| Máquina | Notebook Intel Core i7-10750H (6 núcleos / 12 threads lógicas), 15,8 GB RAM, Windows 11 |
| API | `uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log`, **1 processo** |
| Banco | SQLite em arquivo (`performance/perf.db`), **recriado antes de cada experimento** com os 5 serviços iniciais |
| Gerador de carga | k6 v2.4.0, na **mesma máquina** (via `127.0.0.1`) |
| Python | 3.14.3 |

O access log do Uvicorn foi desligado nos dois experimentos. Escrever uma linha no console por
requisição mediria a velocidade do terminal do Windows, não a da API.

## Metodologia

Script único e parametrizado: [`performance/k6_script.js`](../performance/k6_script.js).

- Executor `ramping-vus` com **três estágios**:

  | Estágio | Duração | Usuários |
  |---|---|---|
  | Ramp-up | 15 s | de 0 até N |
  | **Steady stage** | **1 minuto** | N constantes |
  | Ramp-down | 15 s | de N até 0 |

  O ramp-up aquece a API (conexões, cache do SQLite, primeiras importações) e evita medir o
  "choque" de N usuários chegando no mesmo instante. O ramp-down encerra a carga aos poucos.
- **As métricas comparadas são as do steady stage.** Cada requisição recebe a tag `fase`
  (`ramp_up`, `steady`, `ramp_down`) e o k6 exporta as métricas `{fase:steady}` separadas. O RPS
  é o total de requisições do steady stage dividido por 60 s (o `rate` do k6 divide pelo tempo
  total do teste, que inclui as rampas).
- **Sem think time:** cada usuário envia a próxima requisição assim que recebe a anterior. Isso
  mede a capacidade do servidor sob concorrência (modelo fechado).
- `check` em toda resposta: status 200 e lista com os 5 serviços. Isso garante que a resposta
  estava **correta**, não apenas rápida.
- **A única variável entre A e B é o número de usuários (`VUS`).** Endpoint, script, estágios,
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

Uma nova execução grava os resultados em `evidencias/desempenho/` e `performance/results/`. Os
resultados oficiais ficam em [`evidencias/desempenho_final/`](../evidencias/desempenho_final/),
pasta que não é alterada por novas execuções.

Os experimentos oficiais foram executados em sequência, em 08/12/2026 entre 21:31 e 21:36 (A, B e
o complementar C).

## Resultados

Tabela gerada por `performance/compare.py` a partir dos JSONs exportados pelo k6 na rodada oficial
(cópia em [`evidencias/desempenho_final/`](../evidencias/desempenho_final/); métricas do steady
stage). Nenhum número foi digitado à mão. Os valores têm 2 casas decimais; o console do k6
arredonda de outro jeito, por isso pode diferir em 0,01.

| Métrica | A — 10 VUs | B — 30 VUs | Variação (B vs A) |
|---|---:|---:|---:|
| **Tempo médio de resposta (ms)** | **16,21** | **48,10** | **+196,7%** |
| Mediana (ms) | 15,69 | 44,15 | +181,3% |
| p90 (ms) | 20,73 | 66,38 | +220,2% |
| **p95 (ms)** | **22,82** | **76,20** | **+233,9%** |
| p99 (ms) | 27,95 | 102,50 | +266,7% |
| Máximo (ms) | 47,34 | 228,00 | +381,6% |
| **Requisições por segundo (RPS)** | **613,03** | **622,45** | **+1,5%** |
| Total de requisições no steady stage (1 min) | 36.782 | 37.347 | +1,5% |
| **Taxa de erros** | **0,00%** | **0,00%** | — |
| Checks aprovados (status 200 + 5 serviços) | 100% | 100% | — |

## Análise

### 1. Comparação entre 10 e 30 usuários

Com o triplo de usuários, a API apresentou **degradação graciosa** (*graceful degradation*), e
não falha catastrófica: o RPS subiu só 1,5% (~613 → ~622 req/s) e o **tempo de resposta
aproximadamente triplicou** (média de 16 → 48 ms e p95 de 23 → 76 ms), mas nenhuma requisição
falhou. A API ficou mais lenta, porém continuou correta e disponível.

### 2. Aumento do tempo de resposta e da taxa de erros

- **Tempo de resposta:** aumentou entre 2,8× e 4,8× em todas as estatísticas (média, mediana,
  p90, p95, p99, máximo). As caudas cresceram mais que a mediana (p99 3,7×, máximo 4,8×).
- **Erros:** nenhum. 0% de falhas HTTP e 100% dos checks aprovados nos dois experimentos. A API
  ficou **mais lenta, mas continuou correta**.

### 3. A aplicação apresentou limitações? Sim: saturação de throughput

Os números seguem a **Lei de Little** (usuários em atendimento = vazão × tempo de resposta):

| | VUs | RPS × tempo médio | Resultado |
|---|---:|---|---:|
| A | 10 | 613,03 req/s × 0,01621 s | ≈ 9,9 |
| B | 30 | 622,45 req/s × 0,04810 s | ≈ 29,9 |

Como a vazão ficou praticamente parada em ~620 req/s, cada usuário a mais só aumenta a fila. Cada
requisição ocupa ~1,6 ms de processamento que não roda em paralelo (1 / ~622 req/s). Com 30
usuários, uma requisição espera em média ~29 outras. Ou seja, **o servidor já estava perto do
limite com 10 usuários**, e o experimento B mostrou o custo disso: a latência cresceu na proporção
da concorrência.

**Gargalo identificado: um único processo Python.** As rotas síncronas do FastAPI rodam em um pool
de threads, mas o trabalho de CPU (roteamento, ORM, validação e serialização do Pydantic, geração
de JSON) é serializado pelo GIL. Portanto, a API usa efetivamente **um núcleo**, mesmo em uma
máquina com 6 núcleos.

**Por que não houve erros:** no modelo fechado, o número de requisições em andamento nunca passa
de 30. Isso está bem abaixo dos limites do servidor (pool de 40 threads, fila de conexões de
2048), então o excesso vira **espera**, não erro. Com chegadas em taxa constante acima de
~620 req/s (modelo aberto), a fila cresceria sem limite e apareceriam timeouts. Esse seria o
próximo experimento para encontrar o ponto de ruptura.

### 4. Verificação da hipótese: experimento complementar C (fora do escopo obrigatório)

Para confirmar o gargalo sem ficar só na suposição, repetimos o experimento B com a API em
**4 processos** (`--workers 4`), mudando apenas essa variável:
`python performance/run_experiment.py 30 4`.

| Métrica (steady stage) | B — 30 VUs, 1 processo | C — 30 VUs, 4 processos | Variação |
|---|---:|---:|---:|
| Tempo médio (ms) | 48,10 | 22,95 | −52,3% |
| Mediana (ms) | 44,15 | 22,02 | −50,1% |
| p95 (ms) | 76,20 | 32,85 | −56,9% |
| p99 (ms) | 102,50 | 42,59 | −58,4% |
| Máximo (ms) | 228,00 | 276,88 | +21,4% |
| RPS | 622,45 | **1.293,15** | **+107,8%** |
| Taxa de erros | 0,00% | 0,00% | — |

Com mais processos, a vazão mais que dobrou (2,1×, +108%) e o tempo de resposta caiu para cerca da
metade ou menos na média, na mediana e nos percentis (média de 48 → 23 ms, p95 de 76 → 33 ms), o
que **confirma o gargalo de processo único**. Pela Lei de Little, 1.293,15 req/s × 0,02295 s ≈ 29,7
usuários em atendimento, coerente com os 30 VUs. Só o máximo subiu (228 → 277 ms): é um pico
raro, já que 99% das requisições ficaram abaixo de 42,59 ms (p99). O ganho não chega a 4× porque
os 4 processos da API e o próprio k6 disputam a mesma CPU.

> **Atenção:** esse modo **não é seguro para escrita no estado atual**: o lock que garante a RN04 vale
> apenas dentro de um processo. O experimento C só é válido porque `GET /services` é somente
> leitura. Antes de usar vários processos em produção, é preciso mover o controle de concorrência
> para o banco (ver [arquitetura.md](arquitetura.md#limitações-conhecidas-e-evolução)).

### 5. Variabilidade da medição (transparência)

A primeira rodada oficial (05/12/2026) usou outro script e outra máquina: carga constante de
1 minuto, sem ramp-up nem ramp-down, em um notebook Intel Core i5-1135G7 (4 núcleos). Ela foi
refeita em 08/12/2026 com os três estágios e sobrescreveu os arquivos de evidência (o histórico
fica no Git). Naquela rodada, A teve 326,41 req/s (média 30,41 ms, p95 53,17 ms), B teve
306,31 req/s (média 97,69 ms, p95 154,57 ms) e C teve 798,17 req/s.

Houve ainda uma rodada anterior em 08/12/2026, das 20:56 às 21:01, já com os três estágios e na
mesma máquina da rodada oficial, depois substituída pela rodada das 21:31 às 21:36. Naquela rodada
anterior, A teve 689,37 req/s (média 14,41 ms, p95 19,04 ms), B teve 724,17 req/s (média 41,35 ms,
p95 55,47 ms) e C teve 1.716,77 req/s (média 17,29 ms), +137,1% de RPS em relação a B.

Os valores absolutos mudaram entre a rodada de 05/12 e as de 08/12 principalmente por causa da
máquina, que é mais rápida; entre as duas rodadas de 08/12, na mesma máquina, a diferença (por
exemplo, ~620 contra ~700 req/s com 1 processo) vem da carga da máquina em cada momento. Os relatórios HTML da rodada final mostram isso: a vazão
cai no meio do steady stage em alguns trechos (no B, por cerca de 15 s perto das 21:34:20, a ~350 req/s),
sem erros e sem mudança no número de usuários, o que indica disputa de CPU com outros programas. **A
conclusão não muda**: nas três rodadas o RPS ficou praticamente parado entre 10 e 30 usuários, a
latência média cresceu ~3× com o triplo de usuários e 4 processos multiplicaram a vazão por um
fator entre ~2,1 e ~2,6. Para um
estudo mais rigoroso, seria preciso repetir cada configuração algumas vezes e relatar média e desvio.

## Limitações dos experimentos

- O k6 e a API rodaram na **mesma máquina** e disputaram CPU. Os números são conservadores.
- A rede é `localhost`, sem latência real de rede.
- Foi uma execução oficial por configuração, com steady stage de 1 minuto (sem teste de longa duração).
- CPU e memória do servidor não foram monitoradas durante o teste.
- Apenas um endpoint, somente leitura.

## Melhorias propostas para o desempenho

| # | Melhoria | Efeito esperado | Observação |
|---|---|---|---|
| 1 | **Vários processos** (`uvicorn --workers N`, ou Gunicorn + workers Uvicorn no Linux) | Usa todos os núcleos; **+108% de RPS medido** no experimento C | Exige antes o controle de concorrência da RN04 no banco |
| 2 | **Cache do catálogo** (`GET /services`), em memória e invalidado no `POST /services`, ou `Cache-Control`/`ETag` | Elimina banco, ORM e serialização na maior parte das requisições | O catálogo muda raramente |
| 3 | Reduzir CPU por requisição: serialização JSON mais rápida (ex.: `orjson`) e rotas `async` sem passar pelo pool de threads | Menos ms de CPU por requisição → mais RPS por processo | — |
| 4 | Gerador de carga em **outra máquina** e monitoramento de CPU/memória | Medição mais fiel e diagnóstico direto do recurso saturado | — |
| 5 | Próximos experimentos: `constant-arrival-rate` (ponto de ruptura), teste de longa duração e repetições | Mede o limite real e a estabilidade | — |
| 6 | PostgreSQL com pool de conexões para cargas de escrita | Escritas concorrentes sem o limite de um escritor do SQLite | — |

## Evidências

Resultados oficiais (rodada de 08/12/2026, 21:31 a 21:36), em
[`evidencias/desempenho_final/`](../evidencias/desempenho_final/). Essa pasta não é alterada por
novas execuções do `run_experiment.py`, que gravam em `evidencias/desempenho/` e
`performance/results/`.

| Arquivo | Conteúdo |
|---|---|
| `evidencias/desempenho_final/experiment_*_users.html` | Relatório gráfico do k6 (abrir no navegador) |
| `evidencias/desempenho_final/experiment_*_users.txt` | Saída do console do k6, com data, comando e máquina |
| [`evidencias/desempenho_final/tabela_comparativa.txt`](../evidencias/desempenho_final/tabela_comparativa.txt) | Saída do `compare.py` |
| `evidencias/desempenho_final/*_4_workers.*` | Experimento complementar C |
