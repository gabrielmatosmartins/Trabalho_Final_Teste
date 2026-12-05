# Requisitos funcionais implementados

Os **cinco** requisitos funcionais do catálogo do enunciado foram implementados. Também há um
endpoint de cadastro de serviços, que não consta no catálogo, mas completa o ciclo
"cadastrar → consultar → agendar".

| ID | Requisito (enunciado) | Endpoint | Implementação | Situação |
|---|---|---|---|---|
| RF01 | Consultar serviços disponíveis (nome, descrição, preço, duração) | `GET /services` | `app/api.py` → `business.list_services` → `repository.list_services` | Implementado e testado |
| RF02 | Realizar agendamento (cliente, serviço, data e horário) | `POST /appointments` | `business.create_appointment` | Implementado e testado |
| RF03 | Consultar os agendamentos cadastrados | `GET /appointments` (filtros `status`, `date`) e `GET /appointments/{id}` | `business.list_appointments`, `business.get_appointment` | Implementado e testado |
| RF04 | Cancelar um agendamento existente | `PATCH /appointments/{id}/cancel` | `business.cancel_appointment` | Implementado e testado |
| RF05 | Verificar disponibilidade, impedindo conflitos | `GET /appointments/availability?service_id=&date=` | `business.get_availability` + `business.free_slots` | Implementado e testado |
| Extra | Cadastrar serviço | `POST /services` | `business.create_service` | Implementado e testado |

## Contrato da API

Documentação interativa (Swagger/OpenAPI): `http://127.0.0.1:8000/docs` com a aplicação em execução.

### Serviço

```json
{ "id": 4, "name": "Massagem relaxante", "description": "Sessão de massagem corporal relaxante.",
  "price": 120.0, "duration_minutes": 60 }
```

Serviços cadastrados automaticamente na primeira execução (`app/database.py`, `SEED_SERVICES`):

| id | Serviço | Duração | Preço |
|---|---|---|---|
| 1 | Corte de cabelo | 30 min | R$ 50,00 |
| 2 | Barba | 30 min | R$ 35,00 |
| 3 | Manicure | 45 min | R$ 40,00 |
| 4 | Massagem relaxante | 60 min | R$ 120,00 |
| 5 | Coloração | 90 min | R$ 150,00 |

As durações são diferentes de propósito, para exercitar a RN04 com serviços longos e curtos.

### Agendamento

Requisição (`POST /appointments`):

```json
{ "client_name": "Ana Souza", "client_contact": "ana@email.com", "service_id": 4, "start_at": "2030-01-15T14:00:00" }
```

Resposta `201 Created`:

```json
{ "id": 1, "client_name": "Ana Souza", "client_contact": "ana@email.com", "service_id": 4,
  "start_at": "2030-01-15T14:00:00", "end_at": "2030-01-15T15:00:00", "status": "active",
  "created_at": "2029-12-01T10:00:00.123456", "canceled_at": null }
```

- `end_at` é calculado pelo sistema: início + duração do serviço.
- `status`: `active` (confirmado) ou `canceled`.

### Disponibilidade

`GET /appointments/availability?service_id=4&date=2030-01-15` devolve os horários de início (em
uma grade de 30 minutos) em que o serviço **cabe inteiro** no expediente, está no futuro e não se
sobrepõe a nenhum agendamento ativo:

```json
{ "service_id": 4, "date": "2030-01-15", "duration_minutes": 60,
  "available_slots": [ { "start_at": "2030-01-15T08:00:00", "end_at": "2030-01-15T09:00:00" } ] }
```

### Formato único de erro

Todas as falhas usam o mesmo corpo, produzido pelo tratamento centralizado de erros (`app/main.py`):

```json
{ "code": "SLOT_UNAVAILABLE", "detail": "Horário indisponível: conflita com outro agendamento ativo." }
```

| HTTP | `code` | Quando |
|---|---|---|
| 422 | `VALIDATION_ERROR` | Corpo ou parâmetros inválidos (inclui a lista `errors` com campo e motivo) — RN01 |
| 422 | `SERVICE_NOT_FOUND` | Serviço informado não existe — RN02 |
| 422 | `PAST_DATE` | Início no passado — RN03 |
| 422 | `OUTSIDE_BUSINESS_HOURS` | Atendimento não cabe entre 08:00 e 18:00 — RN08 |
| 409 | `SLOT_UNAVAILABLE` | Conflito com agendamento ativo — RN04 |
| 404 | `APPOINTMENT_NOT_FOUND` | Agendamento inexistente — RN05 |
| 409 | `ALREADY_CANCELED` | Agendamento já cancelado — RN05 |
| 409 | `SERVICE_ALREADY_EXISTS` | Cadastro de serviço com nome repetido |
| 503 | `DATABASE_UNAVAILABLE` | Falha transitória de banco (com cabeçalho `Retry-After: 5`) |
| 500 | `INTERNAL_ERROR` | Erro inesperado (sem expor detalhes internos) |

## Fora do escopo (conforme o enunciado)

Interface gráfica, autenticação, pagamento, notificações e integrações externas não foram
implementados: o enunciado não os exige e eles não contribuem para os três desafios.
