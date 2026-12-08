"""Gera postman/AgendaFacil.postman_collection.json (rode: python postman/build_collection.py)."""
import json
from pathlib import Path

ITEMS = []


def req(name, method, path, tests, body=None, prerequest=None, query=None):
    url_raw = "{{baseUrl}}" + path
    url = {"raw": url_raw, "host": ["{{baseUrl}}"], "path": [p for p in path.split("?")[0].strip("/").split("/")]}
    if query:
        url["raw"] += "?" + "&".join(f"{k}={v}" for k, v in query)
        url["query"] = [{"key": k, "value": v} for k, v in query]
    request = {"method": method, "header": [], "url": url}
    if body is not None:
        request["header"] = [{"key": "Content-Type", "value": "application/json"}]
        request["body"] = {"mode": "raw", "raw": json.dumps(body, ensure_ascii=False, indent=2),
                           "options": {"raw": {"language": "json"}}}
    events = [{"listen": "test", "script": {"type": "text/javascript", "exec": tests.strip().splitlines()}}]
    if prerequest:
        events.insert(0, {"listen": "prerequest",
                          "script": {"type": "text/javascript", "exec": prerequest.strip().splitlines()}})
    ITEMS.append({"name": name, "event": events, "request": request})


def appt(name="Ana Souza", contact="ana@email.com", service="{{serviceId}}", hour="14:00"):
    body = {"client_name": name, "client_contact": contact, "service_id": service,
            "start_at": "{{date}}T" + hour + ":00"}
    return body


req("01 RF01 - Listar serviços", "GET", "/services", r"""
pm.test("Status 200", () => pm.response.to.have.status(200));
const services = pm.response.json();
pm.test("Retorna os 5 serviços iniciais", () => pm.expect(services.length).to.be.at.least(5));
pm.test("Cada serviço tem nome, descrição, preço e duração", () => {
    services.forEach(s => pm.expect(s).to.include.all.keys("id", "name", "description", "price", "duration_minutes"));
});
const massagem = services.find(s => s.name === "Massagem relaxante");
pm.collectionVariables.set("serviceId", massagem.id);
""", prerequest=r"""
// Data futura aleatória (2030-2035) para a coleção poder ser executada várias vezes sem conflito.
const d = new Date(Date.UTC(2030, 0, 1) + Math.floor(Math.random() * 6 * 365) * 86400000);
pm.collectionVariables.set("date", d.toISOString().slice(0, 10));
""")

req("02 RF05 - Disponibilidade (14:00 livre)", "GET", "/appointments/availability", r"""
pm.test("Status 200", () => pm.response.to.have.status(200));
const slots = pm.response.json().available_slots.map(s => s.start_at);
pm.test("Horário das 14:00 está livre", () => pm.expect(slots.some(s => s.startsWith(pm.collectionVariables.get("date") + "T14:00"))).to.be.true);
""", query=[("service_id", "{{serviceId}}"), ("date", "{{date}}")])

req("03 RF02 - Criar agendamento", "POST", "/appointments", r"""
pm.test("Status 201", () => pm.response.to.have.status(201));
const a = pm.response.json();
pm.test("Agendamento ativo", () => pm.expect(a.status).to.eql("active"));
pm.test("Fim calculado pela duração (60 min)", () => pm.expect(a.end_at).to.include("T15:00"));
pm.collectionVariables.set("appointmentId", a.id);
""", body=appt())

req("04 RN04 - Mesmo horário (conflito)", "POST", "/appointments", r"""
pm.test("Status 409", () => pm.response.to.have.status(409));
pm.test("Código SLOT_UNAVAILABLE", () => pm.expect(pm.response.json().code).to.eql("SLOT_UNAVAILABLE"));
""", body=appt("Bruno Lima", "bruno@email.com"))

req("05 RN04 - Intervalo sobreposto (14:30)", "POST", "/appointments", r"""
pm.test("Status 409", () => pm.response.to.have.status(409));
pm.test("Código SLOT_UNAVAILABLE", () => pm.expect(pm.response.json().code).to.eql("SLOT_UNAVAILABLE"));
""", body=appt("Carla Dias", "carla@email.com", hour="14:30"))

req("06 RN01 - Cliente sem nome", "POST", "/appointments", r"""
pm.test("Status 422", () => pm.response.to.have.status(422));
pm.test("Código VALIDATION_ERROR", () => pm.expect(pm.response.json().code).to.eql("VALIDATION_ERROR"));
""", body=appt(name="", hour="09:00"))

req("07 RN02 - Serviço inexistente", "POST", "/appointments", r"""
pm.test("Status 422", () => pm.response.to.have.status(422));
pm.test("Código SERVICE_NOT_FOUND", () => pm.expect(pm.response.json().code).to.eql("SERVICE_NOT_FOUND"));
""", body=appt(service=9999, hour="09:00"))

req("08 RN03 - Data no passado", "POST", "/appointments", r"""
pm.test("Status 422", () => pm.response.to.have.status(422));
pm.test("Código PAST_DATE", () => pm.expect(pm.response.json().code).to.eql("PAST_DATE"));
""", body={"client_name": "Ana Souza", "client_contact": "ana@email.com", "service_id": "{{serviceId}}",
           "start_at": "2020-01-15T10:00:00"})

req("09 RN08 - Fora do expediente (17:30 + 60 min)", "POST", "/appointments", r"""
pm.test("Status 422", () => pm.response.to.have.status(422));
pm.test("Código OUTSIDE_BUSINESS_HOURS", () => pm.expect(pm.response.json().code).to.eql("OUTSIDE_BUSINESS_HOURS"));
""", body=appt(hour="17:30"))

req("10 RF03 - Listar agendamentos ativos do dia", "GET", "/appointments", r"""
pm.test("Status 200", () => pm.response.to.have.status(200));
const ids = pm.response.json().map(a => a.id);
pm.test("Contém o agendamento criado", () => pm.expect(ids).to.include(Number(pm.collectionVariables.get("appointmentId"))));
""", query=[("status", "active"), ("date", "{{date}}")])

req("11 RF03 - Consultar agendamento por id", "GET", "/appointments/{{appointmentId}}", r"""
pm.test("Status 200", () => pm.response.to.have.status(200));
pm.test("É o agendamento criado", () => pm.expect(pm.response.json().id).to.eql(Number(pm.collectionVariables.get("appointmentId"))));
""")

req("12 RF04 - Cancelar agendamento", "PATCH", "/appointments/{{appointmentId}}/cancel", r"""
pm.test("Status 200", () => pm.response.to.have.status(200));
const a = pm.response.json();
pm.test("Status canceled", () => pm.expect(a.status).to.eql("canceled"));
pm.test("canceled_at preenchido", () => pm.expect(a.canceled_at).to.not.be.null);
""")

req("13 RN05 - Cancelar de novo", "PATCH", "/appointments/{{appointmentId}}/cancel", r"""
pm.test("Status 409", () => pm.response.to.have.status(409));
pm.test("Código ALREADY_CANCELED", () => pm.expect(pm.response.json().code).to.eql("ALREADY_CANCELED"));
""")

req("14 RN06 - Horário liberado após cancelamento", "GET", "/appointments/availability", r"""
pm.test("Status 200", () => pm.response.to.have.status(200));
const slots = pm.response.json().available_slots.map(s => s.start_at);
pm.test("14:00 voltou a ficar livre", () => pm.expect(slots.some(s => s.startsWith(pm.collectionVariables.get("date") + "T14:00"))).to.be.true);
""", query=[("service_id", "{{serviceId}}"), ("date", "{{date}}")])

req("15 Agendamento inexistente", "GET", "/appointments/999999", r"""
pm.test("Status 404", () => pm.response.to.have.status(404));
pm.test("Código APPOINTMENT_NOT_FOUND", () => pm.expect(pm.response.json().code).to.eql("APPOINTMENT_NOT_FOUND"));
""")

collection = {
    "info": {
        "name": "AgendaFácil API",
        "description": "Demonstração da API AgendaFácil (RF01–RF05, RN01–RN08). Suba a API com "
                       "`uvicorn app.main:app` e execute a coleção inteira no Runner, na ordem.",
        "schema": "https://schema.getpostman.com/json/collection/v2.1.0/collection.json",
    },
    "item": ITEMS,
    "variable": [
        {"key": "baseUrl", "value": "http://127.0.0.1:8000"},
        {"key": "date", "value": "2030-01-15"},
        {"key": "serviceId", "value": "4"},
        {"key": "appointmentId", "value": ""},
    ],
}

out = Path(__file__).with_name("AgendaFacil.postman_collection.json")
out.write_text(json.dumps(collection, ensure_ascii=False, indent=2), encoding="utf-8")
print(f"Gerado: {out}")
