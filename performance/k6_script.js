// Desafio 3 — Teste de desempenho do endpoint GET /services (RF01).
//
// O MESMO script é usado nos dois experimentos; a única variável é o número de
// usuários virtuais simultâneos (VUS). Duração fixa de 1 minuto, sem think time:
// cada usuário envia a próxima requisição assim que recebe a resposta anterior.
//
//   Experimento A: k6 run -e VUS=10 --summary-export performance/results/experiment_10_users.json performance/k6_script.js
//   Experimento B: k6 run -e VUS=30 --summary-export performance/results/experiment_30_users.json performance/k6_script.js
//
// Não há thresholds: o enunciado não define meta de desempenho; o objetivo é medir e comparar.
import http from 'k6/http';
import { check } from 'k6';

const BASE_URL = __ENV.BASE_URL || 'http://127.0.0.1:8000';
const VUS = Number(__ENV.VUS || 10);

export const options = {
  scenarios: {
    carga_constante: { executor: 'constant-vus', vus: VUS, duration: '1m' },
  },
  summaryTrendStats: ['avg', 'min', 'med', 'max', 'p(90)', 'p(95)', 'p(99)'],
};

export default function () {
  const res = http.get(`${BASE_URL}/services`, { tags: { name: 'GET /services' } });
  check(res, {
    'status é 200': (r) => r.status === 200,
    'retorna os 5 serviços': (r) => r.status === 200 && r.json().length === 5,
  });
}
