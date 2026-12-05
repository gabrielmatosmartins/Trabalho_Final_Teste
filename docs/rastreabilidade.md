# Matriz de rastreabilidade

Mostra onde cada requisito e cada regra foi implementado e **como foi comprovado**.
Arquivos de teste: `tests/unit/test_business_rules.py` (U), `tests/integration/test_api.py` (I),
`tests/fault_injection/test_fault_injection.py` (FI), `tests/bdd/features/*.feature` (BDD).

## Requisitos funcionais

| Requisito | Endpoint | Implementação | Testes pytest | Cenários BDD | Fault Injection | Desempenho |
|---|---|---|---|---|---|---|
| RF01 Consultar serviços | `GET /services` | `api.list_services` → `business.list_services` → `repository.list_services` | I: `test_rf01_lista_servicos_com_nome_descricao_preco_e_duracao` | `servicos.feature`: Listar o catálogo… | — | **Experimentos A e B** (`performance/k6_script.js`) + complementar C |
| (extra) Cadastrar serviço | `POST /services` | `business.create_service` | I: `test_cadastro_de_servico_e_nome_duplicado`, `test_cadastro_de_servico_rejeita_dados_invalidos` | — | — | — |
| RF02 Realizar agendamento | `POST /appointments` | `business.create_appointment` | I: `test_rf02_agendamento_valido_e_confirmado_e_persistido`, `test_rf02_horario_com_offset_e_convertido_para_horario_local` | `agendamento.feature`: Agendamento realizado com sucesso | **FI-01** (falha de escrita), **FI-03** (erro na validação) | — |
| RF03 Consultar agendamentos | `GET /appointments`, `GET /appointments/{id}` | `business.list_appointments`, `business.get_appointment` | I: `test_rf03_consulta_lista_filtros_e_agendamento_especifico`, `test_rf03_agendamento_inexistente_retorna_404`, `test_rf03_filtro_de_status_invalido_e_rejeitado` | `agendamento.feature`: Consultar um agendamento específico… | **FI-02** (listar, detalhar) | — |
| RF04 Cancelar agendamento | `PATCH /appointments/{id}/cancel` | `business.cancel_appointment` | I: `test_rf04_cancelamento_atualiza_status_e_persiste` | `cancelamento.feature`: Cancelamento atualiza o status… | **FI-04** (falha na atualização) | — |
| RF05 Verificar disponibilidade | `GET /appointments/availability` | `business.get_availability`, `business.free_slots` | I: `test_rf05_disponibilidade_considera_duracao_e_agendamentos_ativos`, `test_rf05_dia_passado_nao_tem_horarios_disponiveis`, `test_rf05_parametros_invalidos`; U: `test_free_slots_*` | `agendamento.feature`: passos "está disponível" / "deixa de aparecer como disponível" | **FI-02** (disponibilidade) | — |

## Regras de negócio

| Regra | Implementação | Testes pytest | Cenários BDD | Fault Injection |
|---|---|---|---|---|
| RN01 Nome e contato obrigatórios | `schemas.RequiredText`, `AppointmentCreate` | I: `test_rn01_nome_e_contato_sao_obrigatorios` (4 casos), `test_rn01_campos_ausentes_sao_todos_informados` | Esquema do Cenário "Rejeitar agendamento sem dados obrigatórios…" (2 exemplos) | — |
| RN02 Só serviços cadastrados | `business._require_service`, FK `appointments.service_id` | I: `test_rn02_servico_inexistente_nao_pode_ser_agendado` | Esquema do Cenário (exemplo serviço 999) | — |
| RN03 Sem datas passadas | `business.create_appointment` | I: `test_rn03_data_passada_e_rejeitada` (2 casos) | Impedir agendamento em data passada | — |
| RN04 Sem conflito, considerando a duração | `repository.find_active_overlapping`, `business.overlaps`, `_write_lock` | U: `test_overlaps_considera_intervalo_completo` (7 casos); I: `test_rn04_conflito_considera_a_duracao_dos_servicos` (6 casos), `test_rn04_servico_longo_bloqueia_horarios_seguintes`, `test_rn04_requisicoes_simultaneas_para_o_mesmo_horario_confirmam_apenas_uma` | Impedir agendamento conflitante considerando a duração do serviço | FI-02 e FI-04 verificam que a RN04 continua valendo após a falha |
| RN05 Só cancela existente e ativo | `business.cancel_appointment` | I: `test_rn05_nao_cancela_agendamento_ja_cancelado`, `test_rn05_nao_cancela_agendamento_inexistente` | Impedir o cancelamento de um agendamento já cancelado / inexistente | — |
| RN06 Cancelar libera o horário | Filtro `status = 'active'` em conflitos e disponibilidade | I: `test_rn06_cancelamento_libera_o_horario` | Cancelamento atualiza o status e libera o horário | FI-04 (o horário só é liberado quando o cancelamento é de fato gravado) |
| RN07 Confirmar só após validar | Validações antes da escrita + commit único em `business.create_appointment` | I: todos os testes de rejeição verificam `count() == 0` | Passos "nenhum agendamento é gravado no banco de dados" | **FI-01** (nada gravado se a escrita falha), **FI-03** (fail-closed se a validação falha) |
| RN08 Expediente 08:00–18:00 (adicionada) | `business.within_business_hours` | U: `test_within_business_hours` (5 casos); I: `test_rn08_atendimento_deve_caber_no_expediente` (3 casos) | — | — |

## Requisitos não funcionais tratados

| Aspecto | Implementação | Comprovação |
|---|---|---|
| Tratamento centralizado de erros | `app/main.py` (4 tratadores) | Todos os testes de erro verificam `code`; FI verifica que não há vazamento de detalhes |
| Não expor detalhes internos | Mensagens genéricas para 500/503 | `assert_safe_error` em todos os cenários de FI |
| Proteção de dados pessoais nos logs | `hide_parameters=True` no engine | FI-01 (`CLIENT_NAME not in caplog.text`) |
| Fuso horário consistente | `config.to_local`, `config.now` | U: `test_to_local_*`; I: `test_rf02_horario_com_offset_...` |
| Persistência real | SQLite em arquivo | Testes leem o banco por sessão independente; [`evidencias/api/demonstracao_api_real.txt`](../evidencias/api/demonstracao_api_real.txt) mostra o dado após reiniciar o servidor |
| Documentação da API | Swagger/OpenAPI do FastAPI | `http://127.0.0.1:8000/docs` |
