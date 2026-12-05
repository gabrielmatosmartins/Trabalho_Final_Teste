"""Gera as tabelas comparativas a partir dos JSONs exportados pelo k6 (nenhum número é digitado à mão).

Uso: python performance/compare.py
  Tabela 1 (obrigatória): Experimento A (10 VUs) x Experimento B (30 VUs).
  Tabela 2 (complementar, se existir): B x C (30 VUs com a API em 4 processos).
Valores arredondados com 2 casas (o console do k6 trunca, por isso pode diferir em 0,01).
"""
import json
from pathlib import Path

RESULTS = Path(__file__).parent / "results"


def load(stem: str) -> dict:
    metrics = json.loads((RESULTS / f"{stem}.json").read_text(encoding="utf-8"))["metrics"]
    duration = metrics["http_req_duration"]
    return {
        "Tempo médio de resposta (ms)": duration["avg"],
        "Mediana (ms)": duration["med"],
        "p90 (ms)": duration["p(90)"],
        "p95 (ms)": duration["p(95)"],
        "p99 (ms)": duration["p(99)"],
        "Máximo (ms)": duration["max"],
        "Requisições por segundo (RPS)": metrics["http_reqs"]["rate"],
        "Total de requisições": metrics["http_reqs"]["count"],
        "Taxa de erros (%)": metrics["http_req_failed"]["value"] * 100,
        "Checks aprovados (%)": metrics["checks"]["value"] * 100,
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
