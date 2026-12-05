# language: pt
Funcionalidade: Consultar serviços disponíveis (RF01)
  Como cliente do AgendaFácil
  Quero conhecer os serviços oferecidos
  Para escolher o que desejo agendar

  @sucesso @RF01
  Cenário: Listar o catálogo com nome, descrição, preço e duração
    Dado que o catálogo possui os serviços iniciais cadastrados
    Quando o cliente consulta os serviços disponíveis
    Então o sistema responde com o status 200
    E cada serviço apresenta nome, descrição, preço e duração
    E o serviço "Massagem relaxante" custa 120.00 reais e dura 60 minutos
