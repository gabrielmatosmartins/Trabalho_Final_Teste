// Desafio 3 — Teste de desempenho do endpoint GET /services (RF01).
//
// O MESMO script é usado nos dois experimentos; a única variável é o número de
// usuários virtuais simultâneos (VUS). Cada experimento tem 3 estágios:
//   ramp-up:      15 s, de 0 até VUS usuários
//   steady stage: 1 minuto com VUS usuários (é esse trecho que comparamos)
//   ramp-down:    15 s, de VUS até 0
// Sem think time: cada usuário envia a próxima requisição assim que recebe a anterior.
//
//   Experimento A: k6 run -e VUS=10 --summary-export performance/results/experiment_10_users.json performance/k6_script.js
//   Experimento B: k6 run -e VUS=30 --summary-export performance/results/experiment_30_users.json performance/k6_script.js
//
// Cada requisição recebe a tag "fase" (ramp_up, steady, ramp_down). Os thresholds abaixo não
// definem meta (o enunciado não pede uma): eles só fazem o k6 mostrar no resumo as métricas
// do steady stage separadas do total.
import http from 'k6/http';
import { check } from 'k6';
import exec from 'k6/execution';

const BASE_URL = __ENV.BASE_URL || 'http://127.0.0.1:8000';
const VUS = Number(__ENV.VUS || 10);
const RAMP_UP_S = 15;
const STEADY_S = 60;

export const options = {
  scenarios: {
    carga: {
      executor: 'ramping-vus',
      startVUs: 0,
      stages: [
        { duration: `${RAMP_UP_S}s`, target: VUS }, // ramp-up
        { duration: `${STEADY_S}s`, target: VUS },  // steady stage
        { duration: '15s', target: 0 },             // ramp-down
      ],
      gracefulRampDown: '0s',
    },
  },
  thresholds: {
    'http_req_duration{fase:steady}': ['max>=0'],
    'http_reqs{fase:steady}': ['count>=0'],
    'http_req_failed{fase:steady}': ['rate>=0'],
    'checks{fase:steady}': ['rate>=0'],
  },
  summaryTrendStats: ['avg', 'min', 'med', 'max', 'p(90)', 'p(95)', 'p(99)'],
};

function faseAtual() {
  const decorrido = (Date.now() - exec.scenario.startTime) / 1000;
  if (decorrido < RAMP_UP_S) return 'ramp_up';
  if (decorrido < RAMP_UP_S + STEADY_S) return 'steady';
  return 'ramp_down';
}

export default function () {
  const fase = faseAtual();
  const res = http.get(`${BASE_URL}/services`, { tags: { name: 'GET /services', fase } });
  check(res, {
    'status é 200': (r) => r.status === 200,
    'retorna os 5 serviços': (r) => r.status === 200 && r.json().length === 5,
  }, { fase });
}
