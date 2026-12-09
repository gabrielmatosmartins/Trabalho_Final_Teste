# Prepara um terminal para a apresentação: ativa o ambiente virtual, mostra o comando da etapa
# e deixa esse comando no histórico. Na hora de apresentar, basta apertar seta para cima e Enter.
# Uso (na raiz do projeto): & .\entrega\tools\preparar_terminal.ps1 app|bdd|fault|carga
param([Parameter(Mandatory)][ValidateSet('app', 'bdd', 'fault', 'carga')][string]$Etapa)

$raiz = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)  # entrega\tools -> raiz do projeto
Set-Location $raiz
. (Join-Path $raiz '.venv\Scripts\Activate.ps1')

$etapas = @{
    app   = @{
        Titulo   = '1. Iniciar a aplicação (API AgendaFácil)'
        Comandos = @('python -m uvicorn app.main:app')
        Nota     = 'Depois: Swagger em http://127.0.0.1:8000/docs'
    }
    bdd   = @{
        Titulo   = '2. BDD com Behave (11 cenários)'
        Comandos = @('python -m behave --tags=@RN04', 'python -m behave')
        Nota     = 'Seta para cima uma vez: todos os cenários. Duas vezes: só a RN04.'
    }
    fault = @{
        Titulo   = '3. Fault Injection (8 execuções)'
        Comandos = @('python -m pytest tests/fault_injection -v', 'python -m pytest tests/fault_injection -v -s -o log_cli=true --log-cli-level=ERROR')
        Nota     = 'Seta para cima uma vez: com o comportamento observado e os logs. Duas vezes: só o resultado.'
    }
    carga = @{
        Titulo   = '4. Teste de carga com k6 (ramp-up 15 s, steady 1 min, ramp-down 15 s)'
        Comandos = @('python performance/compare.py', 'python performance/run_experiment.py 30', 'python performance/run_experiment.py 10')
        Nota     = "Seta para cima: Experimento A (10 VUs); de novo: B (30 VUs); de novo: tabela comparativa.`n  ATENÇÃO: antes, pare a API do terminal 1 (Ctrl+C), pois a porta 8000 precisa estar livre.`n  Cada execução leva 1 min 30 s e sobrescreve as evidências (os números mudam um pouco)."
    }
}

$e = $etapas[$Etapa]
foreach ($c in $e.Comandos) { [Microsoft.PowerShell.PSConsoleReadLine]::AddToHistory($c) }
$host.UI.RawUI.WindowTitle = $e.Titulo
Clear-Host
Write-Host $e.Titulo -ForegroundColor Cyan
Write-Host ('  ' + $e.Comandos[-1]) -ForegroundColor Yellow
Write-Host ('  ' + $e.Nota) -ForegroundColor DarkGray
Write-Host ''
