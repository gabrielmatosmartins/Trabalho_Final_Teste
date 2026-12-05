# language: pt
Funcionalidade: Cancelar agendamento (RF04)
  Como cliente do AgendaFácil
  Quero cancelar um agendamento
  Para liberar o horário quando não puder comparecer

  Contexto:
    Dado que existe um agendamento ativo de "Massagem relaxante" para amanhã às 09:00

  @sucesso @regra_de_negocio @RN06
  Cenário: Cancelamento atualiza o status e libera o horário
    Quando o cliente solicita o cancelamento desse agendamento
    Então o sistema responde com o status 200
    E o agendamento passa a ter o status "canceled"
    E o agendamento está gravado no banco de dados como "canceled"
    E o horário de amanhã às 09:00 volta a aparecer como disponível para "Massagem relaxante"
    E outro cliente consegue agendar "Massagem relaxante" para amanhã às 09:00

  @falha @regra_de_negocio @RN05
  Cenário: Impedir o cancelamento de um agendamento já cancelado
    Dado que esse agendamento já foi cancelado
    Quando o cliente solicita o cancelamento desse agendamento
    Então o sistema responde com o status 409
    E o código de erro é "ALREADY_CANCELED"

  @falha @RN05
  Cenário: Impedir o cancelamento de um agendamento inexistente
    Quando o cliente solicita o cancelamento do agendamento 9999
    Então o sistema responde com o status 404
    E o código de erro é "APPOINTMENT_NOT_FOUND"
