"""Executa UM experimento de desempenho em condições controladas e idênticas.

1. Apaga o banco de desempenho e sobe a API do zero (mesma massa de dados: os 5 serviços iniciais).
2. Aguarda a API responder.
3. Executa o k6 com o número de usuários virtuais informado (GET /services, 1 minuto).
4. Salva o resumo JSON e o relatório HTML do k6 em performance/results/
   e a saída do console em evidencias/desempenho/.
5. Encerra a API.

Uso (na raiz do projeto, com o ambiente virtual ativo):
    python performance/run_experiment.py 10     # Experimento A
    python performance/run_experiment.py 30     # Experimento B
    python performance/run_experiment.py 30 4   # Complementar: 30 usuários, API com 4 processos (workers)

O k6 é procurado no PATH; se não estiver, em tools/k6*/k6.exe; ou indique o caminho na variável K6.
"""
import os
import platform
import shutil
import subprocess
import sys
import time
import urllib.request
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "performance" / "results"
EVIDENCE = ROOT / "evidencias" / "desempenho"
DB = ROOT / "performance" / "perf.db"
URL = "http://127.0.0.1:8000/services"


def find_k6() -> str:
    k6 = os.getenv("K6") or shutil.which("k6") or next((str(p) for p in ROOT.glob("tools/k6*/k6.exe")), None)
    if not k6:
        sys.exit("k6 não encontrado. Instale (winget install k6 --source winget) ou defina a variável K6.")
    return k6


def wait_until_ready(server: subprocess.Popen) -> None:
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if server.poll() is not None:
            sys.exit("A API não iniciou (a porta 8000 já está em uso?).")
        try:
            with urllib.request.urlopen(URL, timeout=1) as response:
                if response.status == 200:
                    return
        except OSError:
            time.sleep(0.5)
    sys.exit("A API não respondeu em 30 s.")


def stop(server: subprocess.Popen) -> None:
    if os.name == "nt":  # no Windows, encerra também os processos filhos (workers)
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(server.pid)], capture_output=True, check=False)
    else:
        server.terminate()
    server.wait()


def main() -> None:
    vus = int(sys.argv[1])
    workers = int(sys.argv[2]) if len(sys.argv) > 2 else 1
    name = f"experiment_{vus}_users" + (f"_{workers}_workers" if workers > 1 else "")
    k6 = find_k6()
    try:  # garante que o k6 vai medir a API iniciada por este script, e não outra já em execução
        urllib.request.urlopen(URL, timeout=1)
        sys.exit("Já existe uma API na porta 8000. Encerre-a (Ctrl+C) antes de rodar o experimento.")
    except OSError:
        pass
    RESULTS.mkdir(parents=True, exist_ok=True)
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    DB.unlink(missing_ok=True)

    server = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000", "--no-access-log",
         "--workers", str(workers)],
        cwd=ROOT, env=os.environ | {"DATABASE_URL": f"sqlite:///{DB.as_posix()}"},
    )
    try:
        wait_until_ready(server)
        command = [k6, "run", "-e", f"VUS={vus}", "--summary-export", f"performance/results/{name}.json", "performance/k6_script.js"]
        k6_env = os.environ | {"K6_WEB_DASHBOARD": "true", "K6_WEB_DASHBOARD_EXPORT": f"performance/results/{name}.html"}
        started = datetime.now().astimezone().isoformat(timespec="seconds")
        result = subprocess.run(command, cwd=ROOT, env=k6_env, stdout=subprocess.PIPE, check=False)
    finally:
        stop(server)

    header = (
        f"# Experimento com {vus} usuários virtuais | início: {started}\n"
        f"# Comando: k6 run -e VUS={vus} --summary-export performance/results/{name}.json performance/k6_script.js\n"
        f"# Máquina: {platform.platform()} | {os.cpu_count()} CPUs lógicas | Python {platform.python_version()}\n"
        f"# API: uvicorn app.main:app ({workers} processo(s), sem access log), banco SQLite recriado antes do experimento\n\n"
    )
    (EVIDENCE / f"{name}.txt").write_bytes(header.encode() + result.stdout)
    sys.stdout.buffer.write(result.stdout)
    sys.exit(result.returncode)


if __name__ == "__main__":
    main()
