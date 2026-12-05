# Regras de negócio

As sete regras sugeridas no enunciado (RN01–RN07) foram implementadas. A RN08 (horário de
funcionamento) foi **adicionada** pela equipe, porque a consulta de disponibilidade (RF05) precisa
de um expediente para listar horários livres, e agendar e consultar a disponibilidade têm que
seguir o mesmo expediente.

| Regra | Descrição | Onde é garantida | Resposta quando violada | Testes |
|---|---|---|---|---|
| RN01 | Todo agendamento deve ter nome e contato do cliente | `app/schemas.py` (`RequiredText`: obrigatório, sem espaços nas pontas, 1–100 caracteres) | 422 `VALIDATION_ERROR` | `test_rn01_*`, BDD "Rejeitar agendamento sem dados obrigatórios…" |
| RN02 | Só serviços cadastrados podem ser agendados | `business._require_service` + chave estrangeira no banco | 422 `SERVICE_NOT_FOUND` | `test_rn02_*`, BDD (exemplo com serviço 999) |
| RN03 | Não agendar para datas passadas | `business.create_appointment` (`start <= now`) | 422 `PAST_DATE` | `test_rn03_*`, BDD "Impedir agendamento em data passada" |
| RN04 | Não pode haver dois agendamentos ativos em horários sobrepostos, considerando a duração | `repository.find_active_overlapping` + lock em `business.create_appointment` | 409 `SLOT_UNAVAILABLE` | `test_rn04_*` (inclui concorrência), `test_overlaps_*`, BDD "Impedir agendamento conflitante…" |
| RN05 | Só agendamentos existentes e não cancelados podem ser cancelados | `business.cancel_appointment` | 404 `APPOINTMENT_NOT_FOUND` / 409 `ALREADY_CANCELED` | `test_rn05_*`, BDD (2 cenários) |
| RN06 | Cancelar libera o horário | Conflitos e disponibilidade consideram só `status = 'active'` | — | `test_rn06_*`, BDD "Cancelamento atualiza o status e libera o horário", FI-04 |
| RN07 | O agendamento só é confirmado depois de todas as validações | Validações primeiro; um único `commit` no final de `business.create_appointment` | Nada é gravado | FI-01, FI-03 |
| RN08 (adicionada) | O atendimento deve começar e terminar entre 08:00 e 18:00 do mesmo dia | `business.within_business_hours` | 422 `OUTSIDE_BUSINESS_HOURS` | `test_rn08_*`, `test_within_business_hours` |

## Decisões e interpretações documentadas

**RN03 – "data passada".** Vale a data **e o horário**: hoje às 08:00, quando já são 10:00,
também é passado. O sistema rejeita qualquer início que não seja posterior ao momento atual.

**RN04 – conflito considerando a duração.**
- O estabelecimento atende **um cliente por vez** (um único recurso). Por isso, um conflito vale
  entre quaisquer serviços, não apenas entre agendamentos do mesmo serviço.
- Cada agendamento ocupa o intervalo semiaberto `[início, fim)`, com `fim = início + duração`.
- Dois intervalos conflitam quando **cada um começa antes de o outro terminar**:
  `novo.início < existente.fim E existente.início < novo.fim`.
- Exemplo do enunciado: uma massagem de 60 min às 14:00 ocupa 14:00–15:00. Um corte às 14:30
  conflita (409). Um corte às 13:30 (13:30–14:00) ou às 15:00 **não** conflita, porque os
  intervalos apenas se encostam.
- O fim é gravado na criação (`end_at`). Se a duração do serviço mudar depois, os agendamentos
  já feitos mantêm a duração contratada.
- **Concorrência:** a sequência "verificar conflito + gravar" é protegida por um lock. Sem ele,
  duas requisições simultâneas poderiam passar juntas pela verificação. O teste
  `test_rn04_requisicoes_simultaneas_para_o_mesmo_horario_confirmam_apenas_uma` dispara 10
  requisições ao mesmo tempo e exige exatamente 1 × 201 e 9 × 409. Durante o desenvolvimento,
  removemos o lock de propósito e o teste falhou nas 3 execuções, com mais de um 201 para o
  mesmo horário. Isso mostra que o teste detecta a condição de corrida.

**RN05 – cancelar duas vezes** retorna 409 e preserva o `canceled_at` original.

**RN06 – liberação do horário.** Ao cancelar, o horário não é apagado: o status muda para
`canceled` e `canceled_at` é registrado (histórico preservado). Como conflitos e disponibilidade
só consideram agendamentos ativos, o horário volta imediatamente a ficar disponível.

**RN07 – confirmação só após validação.** Todas as validações (RN01–RN04, RN08) acontecem antes
de qualquer escrita. A gravação ocorre em uma única transação: se o banco falhar, a sessão faz
rollback e nenhum agendamento fica "meio confirmado". Isso foi comprovado com injeção de falhas
(ver [fault_injection.md](fault_injection.md)).

**Data, hora e fuso.** Ver [arquitetura.md](arquitetura.md#estratégia-de-data-hora-e-fuso-horário).
