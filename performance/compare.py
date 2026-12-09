"""Gera as tabelas comparativas a partir dos JSONs exportados pelo k6 (nenhum número é digitado à mão).

Compara o steady stage de cada experimento (o minuto entre o ramp-up e o ramp-down).

Uso: python performance/compare.py
  Tabela 1 (obrigatória): Experimento A (10 VUs) x Experimento B (30 VUs).
  Tabela 2 (complementar, se existir): B x C (30 VUs com a API em 4 processos).
Valores arredondados com 2 casas (o console do k6 trunca, por isso pode diferir em 0,01).
"""
import json
from pathlib import Path

RESULTS = Path(__file__).parent / "results"


STEADY_S = 60  # duração do steady stage no k6_script.js


def load(stem: str) -> dict:
    """Métricas do steady stage (as requisições com a tag fase=steady)."""
    metrics = json.loads((RESULTS / f"{stem}.json").read_text(encoding="utf-8"))["metrics"]
    duration = metrics["http_req_duration{fase:steady}"]
    count = metrics["http_reqs{fase:steady}"]["count"]
    return {
        "Tempo médio de resposta (ms)": duration["avg"],
        "Mediana (ms)": duration["med"],
        "p90 (ms)": duration["p(90)"],
        "p95 (ms)": duration["p(95)"],
        "p99 (ms)": duration["p(99)"],
        "Máximo (ms)": duration["max"],
        # o "rate" do k6 divide pelo tempo total do teste; aqui dividimos só pelo minuto do steady stage
        "Requisições por segundo (RPS)": count / STEADY_S,
        "Total de requisições": count,
        "Taxa de erros (%)": metrics["http_req_failed{fase:steady}"]["value"] * 100,
        "Checks aprovados (%)": metrics["checks{fase:steady}"]["value"] * 100,
    }


def table(left: tuple[str, dict], right: tuple[str, dict]) -> None:
    (left_name, x), (right_name, y) = left, right
    print(f"| Métrica | {left_name} | {right_name} | Variação |")
    print("|---|---:|---:|---:|")
    for metric in x:
        variation = f"{(y[metric] - x[metric]) / x[metric] * 100:+.1f}%" if x[metric] else "—"
        fmt = "{:,.0f}" if metric == "Total de requisições" else "{:,.2f}"
        print(f"| {metric} | {fmt.format(x[metric])} | {fmt.format(y[metric])} | {variation} |")


def main() -> None:
    a = ("A — 10 VUs", load("experiment_10_users"))
    b = ("B — 30 VUs", load("experiment_30_users"))
    print("Tabela 1 — Experimentos obrigatórios (variação = B em relação a A)\n")
    table(a, b)
    if (RESULTS / "experiment_30_users_4_workers.json").exists():
        print("\nTabela 2 — Experimento complementar (variação = C em relação a B)\n")
        table(b, ("C — 30 VUs, 4 workers", load("experiment_30_users_4_workers")))


if __name__ == "__main__":
    main()
