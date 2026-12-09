"""Executa UM experimento de desempenho em condições controladas e idênticas.

1. Apaga o banco de desempenho e sobe a API do zero (mesma massa de dados: os 5 serviços iniciais).
2. Aguarda a API responder.
3. Executa o k6 com o número de usuários virtuais informado (GET /services: 15 s de ramp-up,
   1 minuto de steady stage e 15 s de ramp-down).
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
import re
import shutil
import subprocess
import sys
import threading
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
    deadline = time.monotonic() + 90  # com 4 processos e a máquina ocupada, a subida pode demorar
    while time.monotonic() < deadline:
        if server.poll() is not None:
            sys.exit("A API não iniciou (a porta 8000 já está em uso?).")
        try:
            with urllib.request.urlopen(URL, timeout=1) as response:
                if response.status == 200:
                    return
        except OSError:
            time.sleep(0.5)
    sys.exit("A API não respondeu em 90 s.")


def stop(server: subprocess.Popen) -> None:
    if os.name == "nt":  # no Windows, encerra também os processos filhos (workers)
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(server.pid)], capture_output=True, check=False)
    else:
        server.terminate()
    server.wait()


class Progress:
    """Mostra no terminal uma barra até 100% e, na linha de baixo, a última ação.

    Só desenha quando a saída é um terminal; redirecionada para arquivo, fica em silêncio até o fim.
    """

    PCT = re.compile(rb"\[\s*(\d+)%\s*\]")

    def __init__(self) -> None:
        self.live = sys.stdout.isatty()
        self.pct, self.msg, self.drawn, self.closed = 0, "", False, False
        self.lock = threading.Lock()
        if self.live and os.name == "nt":
            os.system("")  # liga as sequências ANSI no console do Windows

    def log(self, msg: str, pct: int | None = None) -> None:
        with self.lock:
            self.msg = msg.strip()
            if pct is not None:
                self.pct = max(self.pct, min(pct, 100))
            if not self.live or self.closed:
                return
            # as duas linhas nunca podem passar da largura do terminal: se uma quebrasse em duas,
            # o "sobe uma linha" não voltaria para a barra e cada atualização desenharia uma barra nova
            cols = shutil.get_terminal_size((80, 24)).columns
            width = max(10, min(40, cols - 8))
            filled = width * self.pct // 100
            bar = "█" * filled + "░" * (width - filled)
            msg = self.msg.replace("\t", " ")[: max(10, cols - 3)]
            up = "\x1b[1A" if self.drawn else ""  # volta para a linha da barra
            sys.stdout.write(f"{up}\r\x1b[2K[{bar}] {self.pct:3d}%\n\x1b[2K  {msg}")
            sys.stdout.flush()
            self.drawn = True

    def k6_line(self, line: bytes) -> None:
        """Interpreta uma linha de progresso do k6 (ex.: 'carga [ 45% ] 30/30 VUs  0m40.0s/1m30.0s')."""
        m = self.PCT.search(line)
        if m:
            self.log(f"k6: {line.decode(errors='replace').strip()}", int(m.group(1)))
        elif line.startswith(b"running ("):
            self.log(f"k6: {line.decode(errors='replace').strip()}")

    def finish(self) -> None:
        with self.lock:  # depois daqui, mensagens atrasadas (ex.: log da API encerrando) não redesenham a barra
            done, self.closed = self.closed, True
        if self.live and self.drawn and not done:
            sys.stdout.write("\n\n")
            sys.stdout.flush()


def drain(stream, on_line, keep: list | None = None) -> threading.Thread:
    """Lê um pipe linha a linha numa thread (para o processo nunca travar com o pipe cheio)."""
    def run() -> None:
        for line in iter(stream.readline, b""):
            if keep is not None:
                keep.append(line)
            on_line(line)
    t = threading.Thread(target=run, daemon=True)
    t.start()
    return t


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
    progress = Progress()
    DB.unlink(missing_ok=True)
    progress.log("Banco de desempenho apagado; a API vai recriá-lo com os 5 serviços iniciais")

    server = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000", "--no-access-log",
         "--workers", str(workers),
         # com vários processos, cada um tem só 5 s (padrão) para ficar pronto; com a máquina ocupada
         # (ex.: gravando a tela) isso estoura e o Uvicorn derruba a API
         "--timeout-worker-healthcheck", "60"],
        cwd=ROOT, env=os.environ | {"DATABASE_URL": f"sqlite:///{DB.as_posix()}"},
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        # no Windows, o Uvicorn encerra os processos com Ctrl+Break; num grupo próprio, esse sinal
        # não chega ao terminal de quem rodou o script (o PowerShell entraria no modo de depuração)
        creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0,
    )
    drain(server.stdout, lambda line: progress.log(f"API: {line.decode(errors='replace')}"))
    progress.log(f"Subindo a API ({workers} processo(s))...")
    k6_out: list[bytes] = []
    k6_err: list[bytes] = []
    try:
        wait_until_ready(server)
        progress.log("API respondendo; iniciando o k6 (ramp-up 15 s, steady 1 min, ramp-down 15 s)")
        command = [k6, "run", "-e", f"VUS={vus}", "--summary-export", f"performance/results/{name}.json", "performance/k6_script.js"]
        # período de 1 s no relatório HTML: com o padrão (10 s), o ramp-up e o ramp-down de 15 s quase não aparecem
        k6_env = os.environ | {"K6_WEB_DASHBOARD": "true", "K6_WEB_DASHBOARD_PERIOD": "1s",
                               "K6_WEB_DASHBOARD_EXPORT": f"performance/results/{name}.html"}
        started = datetime.now().astimezone().isoformat(timespec="seconds")
        k6_proc = subprocess.Popen(command, cwd=ROOT, env=k6_env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        readers = [drain(k6_proc.stdout, progress.k6_line, k6_out), drain(k6_proc.stderr, lambda line: None, k6_err)]
        returncode = k6_proc.wait()
        for t in readers:
            t.join()
        progress.log("k6 terminou; encerrando a API e salvando as evidências", 100)
    except SystemExit:  # a API não subiu: fecha a barra antes de mostrar a mensagem de erro
        progress.finish()
        raise
    except KeyboardInterrupt:
        progress.finish()
        print("Execução interrompida (Ctrl+C). Os arquivos .txt em evidencias/desempenho/ não foram alterados.")
        sys.exit(130)
    finally:
        stop(server)
    progress.finish()

    stdout = b"".join(k6_out)
    header = (
        f"# Experimento com {vus} usuários virtuais | início: {started}\n"
        f"# Comando: k6 run -e VUS={vus} --summary-export performance/results/{name}.json performance/k6_script.js\n"
        f"# Máquina: {platform.platform()} | {os.cpu_count()} CPUs lógicas | Python {platform.python_version()}\n"
        f"# API: uvicorn app.main:app ({workers} processo(s), sem access log), banco SQLite recriado antes do experimento\n\n"
    )
    (EVIDENCE / f"{name}.txt").write_bytes(header.encode() + stdout)
    # no terminal, só o resultado: as linhas de progresso já foram mostradas pela barra (e ficam no arquivo de evidência)
    result = b"".join(line for line in k6_out if not (line.startswith(b"running (") or Progress.PCT.search(line)))
    sys.stdout.buffer.write(result)
    if returncode != 0:
        sys.stderr.buffer.write(b"".join(k6_err))
    print(f"\nEvidências: evidencias/desempenho/{name}.txt | performance/results/{name}.json e .html")
    sys.exit(returncode)


if __name__ == "__main__":
    main()
