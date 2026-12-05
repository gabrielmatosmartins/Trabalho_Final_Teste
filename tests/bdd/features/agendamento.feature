# language: pt
Funcionalidade: Realizar e consultar agendamentos (RF02, RF03, RF05)
  Como cliente do AgendaFácil
  Quero agendar um serviço em um horário livre
  Para ser atendido sem conflito com outros clientes

  Contexto:
    Dado que existe o serviço "Massagem relaxante" com duração de 60 minutos

  @sucesso @RF02 @RF05
  Cenário: Agendamento realizado com sucesso
    Dado que o horário de amanhã às 10:00 está disponível para o serviço "Massagem relaxante"
    Quando o cliente "Ana Souza" com contato "ana@email.com" agenda "Massagem relaxante" para amanhã às 10:00
    Então o sistema responde com o status 201
    E o agendamento é confirmado com status "active" das 10:00 às 11:00
    E o agendamento está gravado no banco de dados como "active"
    E o horário de amanhã às 10:00 deixa de aparecer como disponível para "Massagem relaxante"

  @regra_de_negocio @falha @RN04
  Cenário: Impedir agendamento conflitante considerando a duração do serviço
    Dado que existe um agendamento ativo de "Massagem relaxante" para amanhã às 14:00
    Quando o cliente "Bruno Lima" com contato "(11) 97777-6666" agenda "Corte de cabelo" para amanhã às 14:30
    Então o sistema responde com o status 409
    E a mensagem informa que o horário está indisponível
    E existe apenas 1 agendamento ativo no banco de dados

  @regra_de_negocio @falha @RN03
  Cenário: Impedir agendamento em data passada
    Quando o cliente "Carla Dias" com contato "carla@email.com" agenda "Massagem relaxante" para ontem às 10:00
    Então o sistema responde com o status 422
    E o código de erro é "PAST_DATE"
    E nenhum agendamento é gravado no banco de dados

  @regra_de_negocio @falha @RN01 @RN02
  Esquema do Cenário: Rejeitar agendamento sem dados obrigatórios ou com serviço inexistente
    Quando o cliente envia um agendamento com nome "<nome>", contato "<contato>" e serviço <servico> para amanhã às 09:00
    Então o sistema responde com o status 422
    E o código de erro é "<codigo>"
    E nenhum agendamento é gravado no banco de dados

    Exemplos:
      | nome      | contato       | servico | codigo            |
      |           | ana@email.com | 1       | VALIDATION_ERROR  |
      | Ana Souza |               | 1       | VALIDATION_ERROR  |
      | Ana Souza | ana@email.com | 999     | SERVICE_NOT_FOUND |

  @sucesso @RF03
  Cenário: Consultar um agendamento específico e a lista de agendamentos
    Dado que existe um agendamento ativo de "Corte de cabelo" para amanhã às 11:00
    Quando o cliente consulta esse agendamento pelo identificador
    Então o sistema responde com o status 200
    E os dados retornados correspondem ao agendamento gravado
    E o agendamento aparece na lista de agendamentos com status "active"
