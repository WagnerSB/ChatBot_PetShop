from datetime import timedelta
from decimal import Decimal
from io import StringIO
from types import SimpleNamespace
from unittest.mock import patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase, TestCase, override_settings
from django.utils import timezone

from . import catalog
from .agent import (
    SYSTEM_PROMPT,
    AgentUnavailable,
    Conversation,
    GeminiBrain,
    PetShopAgent,
    ToolCall,
    Turn,
    date_limits,
)
from .channels.console import format_reply, run_session
from .models import (
    HotelRate,
    HotelSize,
    Product,
    ProductCategory,
    Service,
    ServiceAddOn,
    ServicePrice,
)


def future_date(days=7):
    return (timezone.localdate() + timedelta(days=days)).isoformat()


def br_date(days=0):
    """Data futura no formato usado nas respostas: dd/mm/aaaa."""
    return (timezone.localdate() + timedelta(days=days)).strftime("%d/%m/%Y")


def fixed_now(hour=12, minute=0):
    """Horário fixo de hoje para testar recusa de horas já passadas."""
    return timezone.localtime().replace(
        hour=hour, minute=minute, second=0, microsecond=0
    )


def booking_turn(data, horario="10:00", resumo="Banho para Mel."):
    """Turno que tenta preparar um agendamento de banho."""
    return Turn(
        tool_calls=[
            ToolCall(
                "preparar_proposta",
                {
                    "tipo": "agendamento",
                    "resumo": resumo,
                    "dados": {
                        "tutor": "Ana",
                        "animal": "Mel",
                        "servico": "Banho",
                        "porte": "pequeno",
                    },
                    "data": data,
                    "horario": horario,
                },
            )
        ]
    )


class ScriptedBrain:
    """Brain de teste que devolve turnos pré-programados."""

    def __init__(self, *turns):
        self.turns = list(turns)
        self.calls = []

    def complete(self, messages, system_prompt, tools):
        self.calls.append(
            {
                "messages": [dict(message) for message in messages],
                "system_prompt": system_prompt,
                "tools": set(tools),
            }
        )
        if not self.turns:
            raise AssertionError("o modelo foi chamado além do script")
        return self.turns.pop(0)


class CatalogToolTests(TestCase):
    def setUp(self):
        category = ProductCategory.objects.create(name="Rações e alimentos")
        self.available = Product.objects.create(
            category=category,
            name="Ração Premium Frango 15 kg",
            brand="NutriPet",
            flavor="Frango",
            price=Decimal("189.90"),
            stock_quantity=10,
        )
        self.out_of_stock = Product.objects.create(
            category=category,
            name="Ração Filhotes 3 kg",
            price=Decimal("99.90"),
            stock_quantity=0,
        )

        service = Service.objects.create(
            name="Banho",
            service_type=Service.ServiceType.BATH,
            duration_minutes=60,
        )
        ServicePrice.objects.create(
            service=service,
            pet_size="small",
            price=Decimal("50.00"),
        )
        ServicePrice.objects.create(
            service=service,
            pet_size="medium",
            price=Decimal("70.00"),
        )
        add_on = ServiceAddOn.objects.create(
            name="Hidratação",
            price=Decimal("30.00"),
        )
        add_on.services.add(service)

        HotelRate.objects.create(pet_size=HotelSize.SMALL, daily_price=Decimal("120.00"))

    def test_search_ignores_accents_and_case(self):
        results = catalog.search_products("racao")

        names = [product["name"] for product in results]
        self.assertEqual(len(names), 2)
        self.assertIn("Ração Premium Frango 15 kg", names)

    def test_search_filters_by_category_and_availability(self):
        results = catalog.search_products(
            "", "racoes", only_available=True
        )

        self.assertEqual([product["id"] for product in results], [self.available.id])

    def test_list_services_includes_prices_and_add_ons(self):
        services = catalog.list_services()

        self.assertEqual(len(services), 1)
        service = services[0]
        self.assertEqual(
            sorted(price["pet_size"] for price in service["prices"]),
            ["medium", "small"],
        )
        self.assertEqual(service["add_ons"][0]["name"], "Hidratação")

    def test_hotel_info_reports_only_small_and_medium(self):
        info = catalog.hotel_info()

        self.assertEqual(info["portes_aceitos"], ["small", "medium"])
        self.assertEqual(info["diarias"][0]["daily_price"], "120.00")
        self.assertIn("grande", info["observacao"])


class AgentTests(TestCase):
    def test_text_reply_is_returned_and_stored(self):
        brain = ScriptedBrain(Turn(text="Olá! Como posso ajudar?"))
        conversation = Conversation()

        reply = PetShopAgent(brain=brain).respond(conversation, "oi")

        self.assertEqual(reply.text, "Olá! Como posso ajudar?")
        self.assertEqual(reply.proposals, [])
        self.assertEqual(
            [message["role"] for message in conversation.messages],
            ["user", "model"],
        )

    def test_tool_results_are_sent_back_to_the_model(self):
        brain = ScriptedBrain(
            Turn(tool_calls=[ToolCall("consultar_hotel")]),
            Turn(text="A diária para porte pequeno é R$ 120,00."),
        )
        conversation = Conversation()

        reply = PetShopAgent(brain=brain).respond(
            conversation, "quanto custa o hotel para um poodle?"
        )

        self.assertEqual(reply.text, "A diária para porte pequeno é R$ 120,00.")
        roles = [message["role"] for message in conversation.messages]
        self.assertEqual(roles, ["user", "model", "tool", "model"])
        tool_message = conversation.messages[2]
        self.assertEqual(tool_message["name"], "consultar_hotel")
        self.assertIn("diarias", tool_message["result"])

    def test_proposal_is_registered_only_after_explicit_confirmation(self):
        data = future_date()
        brain = ScriptedBrain(
            Turn(
                tool_calls=[
                    ToolCall(
                        "preparar_proposta",
                        {
                            "tipo": "agendamento",
                            "resumo": f"Banho para Mel em {data} às 10:00.",
                            "dados": {
                                "tutor": "Ana",
                                "animal": "Mel",
                                "servico": "Banho",
                                "porte": "pequeno",
                            },
                            "data": data,
                            "horario": "10:00",
                        },
                    )
                ]
            ),
            Turn(text="Posso registrar essa proposta?"),
            Turn(tool_calls=[ToolCall("registrar_proposta")]),
            Turn(text="Proposta registrada como pendente."),
        )
        agent = PetShopAgent(brain=brain)
        conversation = Conversation()

        first = agent.respond(conversation, "quero agendar banho para a Mel")

        self.assertEqual(first.proposals, [])
        self.assertEqual(conversation.proposals, [])
        self.assertIsNotNone(conversation.draft)
        self.assertIn("Posso registrar", first.text)

        second = agent.respond(conversation, "sim, pode registrar")

        self.assertEqual(len(conversation.proposals), 1)
        proposal = conversation.proposals[0]
        self.assertEqual(proposal.kind, "agendamento")
        self.assertEqual(proposal.status, "pendente")
        self.assertEqual(proposal.details["data"], br_date(7))
        self.assertEqual(proposal.details["horario"], "10:00")
        self.assertEqual(second.proposals, [proposal])
        self.assertIsNone(conversation.draft)

    def test_proposal_cannot_be_registered_in_the_same_turn(self):
        data = future_date()
        brain = ScriptedBrain(
            Turn(
                tool_calls=[
                    ToolCall(
                        "preparar_proposta",
                        {
                            "tipo": "reserva",
                            "resumo": "Hotel para Mel.",
                            "dados": {
                                "tutor": "Ana",
                                "animal": "Mel",
                                "porte": "pequeno",
                            },
                            "data": data,
                            "data_fim": future_date(10),
                        },
                    ),
                    ToolCall("registrar_proposta"),
                ]
            ),
            Turn(text="Preciso da sua confirmação para registrar."),
        )
        conversation = Conversation()

        PetShopAgent(brain=brain).respond(conversation, "quero reservar")

        self.assertEqual(conversation.proposals, [])
        self.assertIsNotNone(conversation.draft)
        self.assertIn(
            "ainda não foi apresentado",
            conversation.messages[3]["result"]["erro"],
        )

    def test_draft_is_not_confirmable_if_summary_was_not_presented(self):
        data = future_date()

        class FailingBrain:
            def __init__(self):
                self.calls = 0

            def complete(self, messages, system_prompt, tools):
                self.calls += 1
                if self.calls == 1:
                    return Turn(
                        tool_calls=[
                            ToolCall(
                                "preparar_proposta",
                                {
                                    "tipo": "agendamento",
                                    "resumo": "Banho para Mel.",
                                    "dados": {
                                        "tutor": "Ana",
                                        "animal": "Mel",
                                        "servico": "Banho",
                                        "porte": "pequeno",
                                    },
                                    "data": data,
                                    "horario": "10:00",
                                },
                            )
                        ]
                    )
                raise AgentUnavailable("falha de rede")

        conversation = Conversation()
        with self.assertRaises(AgentUnavailable):
            PetShopAgent(brain=FailingBrain()).respond(
                conversation, "quero banho"
            )

        self.assertIsNotNone(conversation.draft)
        self.assertFalse(conversation.draft.presented)

        brain = ScriptedBrain(
            Turn(tool_calls=[ToolCall("registrar_proposta")]),
            Turn(text="Preciso apresentar o resumo antes."),
        )
        PetShopAgent(brain=brain).respond(conversation, "sim")

        self.assertEqual(conversation.proposals, [])
        self.assertIn(
            "ainda não foi apresentado",
            conversation.messages[-2]["result"]["erro"],
        )

    def test_proposal_is_not_registered_without_explicit_confirmation(self):
        data = future_date()
        brain = ScriptedBrain(
            Turn(
                tool_calls=[
                    ToolCall(
                        "preparar_proposta",
                        {
                            "tipo": "agendamento",
                            "resumo": "Banho para Mel.",
                            "dados": {
                                "tutor": "Ana",
                                "animal": "Mel",
                                "servico": "Banho",
                                "porte": "pequeno",
                            },
                            "data": data,
                            "horario": "10:00",
                        },
                    )
                ]
            ),
            Turn(text="Posso registrar?"),
            Turn(tool_calls=[ToolCall("registrar_proposta")]),
            Turn(text="Preciso de um sim ou não."),
        )
        agent = PetShopAgent(brain=brain)
        conversation = Conversation()

        agent.respond(conversation, "quero banho")
        agent.respond(conversation, "quanto custa a tosa?")

        self.assertEqual(conversation.proposals, [])
        self.assertIsNotNone(conversation.draft)
        self.assertIn(
            "não é uma confirmação explícita",
            conversation.messages[6]["result"]["erro"],
        )

    def test_past_date_is_rejected(self):
        past = (timezone.localdate() - timedelta(days=1)).isoformat()
        brain = ScriptedBrain(
            Turn(
                tool_calls=[
                    ToolCall(
                        "preparar_proposta",
                        {
                            "tipo": "agendamento",
                            "resumo": "Banho para Mel.",
                            "dados": {
                                "tutor": "Ana",
                                "animal": "Mel",
                                "servico": "Banho",
                                "porte": "pequeno",
                            },
                            "data": past,
                            "horario": "10:00",
                        },
                    )
                ]
            ),
            Turn(text="Preciso de uma data futura."),
        )
        conversation = Conversation()

        PetShopAgent(brain=brain).respond(conversation, "quero banho")

        self.assertEqual(conversation.proposals, [])
        self.assertIsNone(conversation.draft)
        self.assertIn("já passou", conversation.messages[2]["result"]["erro"])

    def test_date_beyond_one_year_is_rejected(self):
        limit = date_limits()[1]
        beyond = (limit + timedelta(days=1)).isoformat()
        brain = ScriptedBrain(
            Turn(
                tool_calls=[
                    ToolCall(
                        "preparar_proposta",
                        {
                            "tipo": "agendamento",
                            "resumo": "Banho para Mel.",
                            "dados": {
                                "tutor": "Ana",
                                "animal": "Mel",
                                "servico": "Banho",
                                "porte": "pequeno",
                            },
                            "data": beyond,
                            "horario": "10:00",
                        },
                    )
                ]
            ),
            Turn(text="Só agendo até um ano à frente."),
        )
        conversation = Conversation()

        PetShopAgent(brain=brain).respond(conversation, "quero banho")

        self.assertIsNone(conversation.draft)
        self.assertIn(
            "limite de um ano", conversation.messages[2]["result"]["erro"]
        )

    def test_time_already_passed_today_is_rejected(self):
        with patch("core.agent._now", return_value=fixed_now(12, 0)):
            brain = ScriptedBrain(
                booking_turn(br_date(0), "11:00"),
                Turn(text="Esse horário já passou; escolha outro."),
            )
            conversation = Conversation()

            PetShopAgent(brain=brain).respond(
                conversation, "quero banho hoje às 11h"
            )

        self.assertIsNone(conversation.draft)
        self.assertIn("já passou", conversation.messages[2]["result"]["erro"])

    def test_future_time_today_is_accepted(self):
        with patch("core.agent._now", return_value=fixed_now(12, 0)):
            brain = ScriptedBrain(
                booking_turn(br_date(0), "13:00"),
                Turn(text="Posso registrar?"),
            )
            conversation = Conversation()

            PetShopAgent(brain=brain).respond(
                conversation, "quero banho hoje às 13h"
            )

        self.assertIsNotNone(conversation.draft)
        self.assertEqual(conversation.draft.details["horario"], "13:00")

    def test_invalid_time_is_rejected(self):
        with patch("core.agent._now", return_value=fixed_now(12, 0)):
            brain = ScriptedBrain(
                booking_turn(br_date(0), "de manhã"),
                Turn(text="Preciso do horário exato."),
            )
            conversation = Conversation()

            PetShopAgent(brain=brain).respond(conversation, "quero banho hoje")

        self.assertIsNone(conversation.draft)
        self.assertIn(
            "horário inválido", conversation.messages[2]["result"]["erro"]
        )

    def test_time_is_normalized_to_hh_mm(self):
        with patch("core.agent._now", return_value=fixed_now(9, 0)):
            brain = ScriptedBrain(
                booking_turn(br_date(0), "10h30"),
                Turn(text="Posso registrar?"),
            )
            conversation = Conversation()

            PetShopAgent(brain=brain).respond(
                conversation, "quero banho hoje às 10h30"
            )

        self.assertEqual(conversation.draft.details["horario"], "10:30")

    def test_current_datetime_tool_reports_window(self):
        agent = PetShopAgent(brain=ScriptedBrain())

        info = agent._build_tools(Conversation())["consultar_data_hora"].func()

        self.assertEqual(info["data"], br_date(0))
        self.assertEqual(info["limite"], date_limits()[1].strftime("%d/%m/%Y"))
        self.assertRegex(info["hora"], r"^\d{2}:\d{2}$")

    def test_draft_summary_is_plain_text_with_brazilian_dates(self):
        brain = ScriptedBrain(
            Turn(
                tool_calls=[
                    ToolCall(
                        "preparar_proposta",
                        {
                            "tipo": "agendamento",
                            "resumo": "Banho para Mel.",
                            "dados": {
                                "tutor": "Ana",
                                "animal": "Mel",
                                "servico": "Banho",
                                "porte": "pequeno",
                            },
                            "data": future_date(5),
                            "horario": "10:00",
                        },
                    )
                ]
            ),
            Turn(text="Posso registrar?"),
        )
        conversation = Conversation()

        PetShopAgent(brain=brain).respond(conversation, "quero banho")

        resumo = conversation.messages[2]["result"]["resumo_para_cliente"]
        self.assertIn(f"Data: {br_date(5)}", resumo)
        self.assertIn("Horário: 10:00", resumo)
        self.assertNotIn("{", resumo)
        self.assertNotIn("[", resumo)

    def test_hotel_rejects_large_size(self):
        brain = ScriptedBrain(
            Turn(
                tool_calls=[
                    ToolCall(
                        "preparar_proposta",
                        {
                            "tipo": "reserva",
                            "resumo": "Hotel para Mel.",
                            "dados": {
                                "tutor": "Ana",
                                "animal": "Mel",
                                "porte": "grande",
                            },
                            "data": future_date(),
                            "data_fim": future_date(10),
                        },
                    )
                ]
            ),
            Turn(text="O hotel não aceita porte grande."),
        )
        conversation = Conversation()

        PetShopAgent(brain=brain).respond(conversation, "quero reservar")

        self.assertEqual(conversation.proposals, [])
        self.assertIsNone(conversation.draft)
        self.assertIn(
            "porte grande", conversation.messages[2]["result"]["erro"]
        )

    def test_hotel_counts_the_daily_rate_period(self):
        data = future_date()
        data_fim = future_date(10)
        brain = ScriptedBrain(
            Turn(
                tool_calls=[
                    ToolCall(
                        "preparar_proposta",
                        {
                            "tipo": "reserva",
                            "resumo": "Hotel para Mel.",
                            "dados": {
                                "tutor": "Ana",
                                "animal": "Mel",
                                "porte": "pequeno",
                            },
                            "data": data,
                            "data_fim": data_fim,
                        },
                    )
                ]
            ),
            Turn(text="Posso registrar?"),
        )
        conversation = Conversation()

        PetShopAgent(brain=brain).respond(conversation, "quero reservar")

        self.assertIsNotNone(conversation.draft)
        self.assertEqual(conversation.draft.details["diarias"], 3)
        self.assertEqual(conversation.draft.details["data_inicio"], br_date(7))
        self.assertEqual(conversation.draft.details["data_fim"], br_date(10))

    def test_preparing_another_kind_requires_discarding(self):
        data = future_date()
        brain = ScriptedBrain(
            Turn(
                tool_calls=[
                    ToolCall(
                        "preparar_proposta",
                        {
                            "tipo": "reserva",
                            "resumo": "Hotel para Mel.",
                            "dados": {
                                "tutor": "Ana",
                                "animal": "Mel",
                                "porte": "pequeno",
                            },
                            "data": data,
                            "data_fim": future_date(10),
                        },
                    ),
                    ToolCall(
                        "preparar_proposta",
                        {
                            "tipo": "agendamento",
                            "resumo": "Banho para Mel.",
                            "dados": {
                                "tutor": "Ana",
                                "animal": "Mel",
                                "servico": "Banho",
                                "porte": "pequeno",
                            },
                            "data": data,
                            "horario": "10:00",
                        },
                    ),
                ]
            ),
            Turn(text="Vou cuidar de uma operação por vez."),
        )
        conversation = Conversation()

        PetShopAgent(brain=brain).respond(conversation, "quero hotel e banho")

        self.assertEqual(conversation.draft.kind, "reserva")
        self.assertIn(
            "já existe um rascunho pendente",
            conversation.messages[3]["result"]["erro"],
        )

    def test_discard_clears_the_draft(self):
        data = future_date()
        brain = ScriptedBrain(
            Turn(
                tool_calls=[
                    ToolCall(
                        "preparar_proposta",
                        {
                            "tipo": "reserva",
                            "resumo": "Hotel para Mel.",
                            "dados": {
                                "tutor": "Ana",
                                "animal": "Mel",
                                "porte": "pequeno",
                            },
                            "data": data,
                            "data_fim": future_date(10),
                        },
                    ),
                    ToolCall("descartar_rascunho"),
                ]
            ),
            Turn(text="Rascunho descartado."),
        )
        conversation = Conversation()

        PetShopAgent(brain=brain).respond(conversation, "quero reservar")

        self.assertIsNone(conversation.draft)
        self.assertEqual(conversation.proposals, [])
        self.assertEqual(
            conversation.messages[3]["result"]["status"], "descartado"
        )

    def test_correcting_a_draft_replaces_it(self):
        data = future_date()
        other = future_date(8)
        brain = ScriptedBrain(
            Turn(
                tool_calls=[
                    ToolCall(
                        "preparar_proposta",
                        {
                            "tipo": "agendamento",
                            "resumo": "Banho para Mel.",
                            "dados": {
                                "tutor": "Ana",
                                "animal": "Mel",
                                "servico": "Banho",
                                "porte": "pequeno",
                            },
                            "data": data,
                            "horario": "10:00",
                        },
                    ),
                    ToolCall(
                        "preparar_proposta",
                        {
                            "tipo": "agendamento",
                            "resumo": "Banho para Mel, novo horário.",
                            "dados": {
                                "tutor": "Ana",
                                "animal": "Mel",
                                "servico": "Banho",
                                "porte": "pequeno",
                            },
                            "data": other,
                            "horario": "11:00",
                        },
                    ),
                ]
            ),
            Turn(text="Atualizei o resumo."),
        )
        conversation = Conversation()

        PetShopAgent(brain=brain).respond(conversation, "quero banho")

        self.assertIsNotNone(conversation.draft)
        self.assertEqual(conversation.draft.details["data"], br_date(8))
        self.assertEqual(conversation.draft.details["horario"], "11:00")
        self.assertEqual(
            conversation.draft.summary, "Banho para Mel, novo horário."
        )

    def test_missing_agenda_fields_are_rejected(self):
        brain = ScriptedBrain(
            Turn(
                tool_calls=[
                    ToolCall(
                        "preparar_proposta",
                        {
                            "tipo": "agendamento",
                            "resumo": "Banho para Mel.",
                            "dados": {
                                "tutor": "Ana",
                                "animal": "Mel",
                                "servico": "Banho",
                                "porte": "pequeno",
                            },
                        },
                    )
                ]
            ),
            Turn(text="Preciso da data e do horário."),
        )
        conversation = Conversation()

        PetShopAgent(brain=brain).respond(conversation, "quero banho")

        self.assertIsNone(conversation.draft)
        error = conversation.messages[2]["result"]["erro"]
        self.assertIn("data", error)
        self.assertIn("horario", error)

    def test_human_handoff_creates_proposal(self):
        brain = ScriptedBrain(
            Turn(tool_calls=[ToolCall("encaminhar_para_atendente", {"motivo": "reclamação"})]),
            Turn(text="Vou encaminhar para um atendente."),
        )
        conversation = Conversation()

        PetShopAgent(brain=brain).respond(conversation, "quero reclamar")

        self.assertEqual(conversation.proposals[0].kind, "atendimento_humano")
        self.assertIn("motivo", conversation.proposals[0].details)

    def test_invalid_proposal_kind_is_rejected(self):
        brain = ScriptedBrain(
            Turn(
                tool_calls=[
                    ToolCall(
                        "preparar_proposta",
                        {"tipo": "venda", "resumo": "x"},
                    )
                ]
            ),
            Turn(text="Não consegui preparar."),
        )
        conversation = Conversation()

        PetShopAgent(brain=brain).respond(conversation, "quero comprar")

        self.assertEqual(conversation.proposals, [])
        self.assertIsNone(conversation.draft)
        self.assertIn(
            "tipo inválido", conversation.messages[2]["result"]["erro"]
        )

    def test_unknown_tool_returns_error_without_crashing(self):
        brain = ScriptedBrain(
            Turn(tool_calls=[ToolCall("consultar_estoque", {})]),
            Turn(text="Vou verificar."),
        )
        conversation = Conversation()

        reply = PetShopAgent(brain=brain).respond(conversation, "tem ração?")

        self.assertEqual(reply.text, "Vou verificar.")
        self.assertIn("desconhecida", conversation.messages[2]["result"]["erro"])

    def test_loop_stops_after_the_round_limit(self):
        calls = [Turn(tool_calls=[ToolCall("consultar_hotel")]) for _ in range(10)]
        conversation = Conversation()

        reply = PetShopAgent(brain=ScriptedBrain(*calls)).respond(
            conversation, "oi"
        )

        self.assertIn("atendente humano", reply.text)

    def test_system_prompt_forbids_confirming_operations(self):
        self.assertIn("PROPÕE", SYSTEM_PROMPT)
        self.assertIn("Nunca afirme", SYSTEM_PROMPT)
        self.assertIn("porte grande não são aceitos", SYSTEM_PROMPT)
        self.assertIn("confirmação explícita", SYSTEM_PROMPT)
        self.assertIn("preparar_proposta", SYSTEM_PROMPT)

    def test_system_prompt_includes_current_date(self):
        brain = ScriptedBrain(Turn(text="Olá!"))
        PetShopAgent(brain=brain).respond(Conversation(), "oi")

        prompt = brain.calls[0]["system_prompt"]
        self.assertIn(timezone.localdate().strftime("%d/%m/%Y"), prompt)
        self.assertIn(date_limits()[1].strftime("%d/%m/%Y"), prompt)
        self.assertRegex(prompt, r"\d{2}:\d{2}")
        self.assertIn("horário precisa ser depois de", prompt)

    def test_confirmation_detection_is_strict(self):
        self.assertTrue(PetShopAgent._is_confirmation("sim, pode registrar"))
        self.assertTrue(PetShopAgent._is_confirmation("Confirmo"))
        self.assertTrue(PetShopAgent._is_confirmation("pode reservar"))
        self.assertFalse(PetShopAgent._is_confirmation("não, quero mudar"))
        self.assertFalse(PetShopAgent._is_confirmation("quero saber o preço"))
        self.assertFalse(PetShopAgent._is_confirmation("acho que sim"))


class GeminiBrainTests(SimpleTestCase):
    @override_settings(GEMINI_API_KEY="")
    def test_missing_api_key_raises_agent_unavailable(self):
        brain = GeminiBrain()

        with self.assertRaises(AgentUnavailable):
            brain.complete([], SYSTEM_PROMPT, {})

    def test_parses_text_and_function_calls(self):
        from google.genai import types

        response = SimpleNamespace(
            candidates=[
                SimpleNamespace(
                    content=SimpleNamespace(
                        parts=[
                            types.Part.from_text(text="Um instante."),
                            types.Part.from_function_call(
                                name="consultar_hotel", args={"x": 1}
                            ),
                        ]
                    )
                )
            ]
        )

        turn = GeminiBrain._to_turn(response)

        self.assertEqual(turn.text, "Um instante.")
        self.assertEqual(turn.tool_calls, [ToolCall("consultar_hotel", {"x": 1})])

    def test_preserves_thought_signature_when_returning_tool_call(self):
        from google.genai import types

        call = types.Part.from_function_call(
            name="consultar_produtos",
            args={"categoria": "Brinquedos"},
        )
        call.thought_signature = b"assinatura-do-modelo"
        content = types.Content(role="model", parts=[call])
        response = SimpleNamespace(
            candidates=[SimpleNamespace(content=content)],
        )

        turn = GeminiBrain._to_turn(response)

        self.assertIs(turn.raw, content)
        self.assertEqual(turn.raw.parts[0].thought_signature, b"assinatura-do-modelo")

        contents = GeminiBrain._to_contents(
            [
                {
                    "role": "model",
                    "text": "",
                    "tool_calls": [
                        {"name": "consultar_produtos", "args": {}},
                    ],
                    "raw": turn.raw,
                },
                {
                    "role": "tool",
                    "name": "consultar_produtos",
                    "result": {"produtos": []},
                },
            ],
            types,
        )

        self.assertIs(contents[0], content)
        self.assertEqual(
            contents[0].parts[0].thought_signature,
            b"assinatura-do-modelo",
        )

    def test_converts_transcript_to_gemini_contents(self):
        from google.genai import types

        messages = [
            {"role": "user", "text": "oi"},
            {"role": "model", "text": "", "tool_calls": [{"name": "consultar_hotel", "args": {}}]},
            {"role": "tool", "name": "consultar_hotel", "result": {"diarias": []}},
        ]

        contents = GeminiBrain._to_contents(messages, types)

        self.assertEqual([content.role for content in contents], ["user", "model", "user"])
        self.assertEqual(
            contents[1].parts[0].function_call.name, "consultar_hotel"
        )
        self.assertEqual(
            contents[2].parts[0].function_response.name, "consultar_hotel"
        )


class ConsoleChannelTests(SimpleTestCase):
    def test_format_reply_shows_pending_proposal(self):
        from .agent import Proposal

        reply = SimpleNamespace(
            text="Deixei registrado.",
            proposals=[
                Proposal(
                    id=1,
                    kind="reserva",
                    summary="Hotel para Mel, 2 diárias.",
                    details={"porte": "pequeno"},
                )
            ],
        )

        rendered = format_reply(reply)

        self.assertIn("Atendente: Deixei registrado.", rendered)
        self.assertIn("proposta #1", rendered)
        self.assertIn("pendente", rendered)
        self.assertIn("Porte: pequeno", rendered)

    def test_format_reply_renders_items_as_plain_text(self):
        from .agent import Proposal

        reply = SimpleNamespace(
            text="Segue o resumo do pedido.",
            proposals=[
                Proposal(
                    id=1,
                    kind="pedido",
                    summary="Pedido da Ana.",
                    details={
                        "tutor": "Ana",
                        "itens": [
                            {
                                "produto": "Ração Premium 15 kg",
                                "quantidade": 2,
                                "preco": "189,90",
                            }
                        ],
                        "data_inicio": "05/12/2026",
                    },
                )
            ],
        )

        rendered = format_reply(reply)

        self.assertNotIn("{", rendered)
        self.assertNotIn("}", rendered)
        self.assertIn("Produto: Ração Premium 15 kg", rendered)
        self.assertIn("Data de entrada: 05/12/2026", rendered)

    def test_session_ends_on_exit_command(self):
        brain = ScriptedBrain(Turn(text="Olá! Bem-vindo."))
        entry = iter(["oi", "/sair"])
        output = []

        conversation = run_session(
            PetShopAgent(brain=brain),
            read=lambda prompt: next(entry),
            write=output.append,
        )

        text = "\n".join(output)
        self.assertIn("Atendente: Olá! Bem-vindo.", text)
        self.assertIn("Atendimento encerrado.", text)
        self.assertEqual(len(conversation.proposals), 0)

    def test_reset_command_clears_the_conversation(self):
        brain = ScriptedBrain(Turn(text="Olá!"))
        entry = iter(["oi", "/limpar", "/sair"])
        output = []
        conversation = Conversation()

        returned = run_session(
            PetShopAgent(brain=brain),
            conversation=conversation,
            read=lambda prompt: next(entry),
            write=output.append,
        )

        self.assertIsNot(returned, conversation)
        self.assertEqual(returned.messages, [])

    def test_unavailable_provider_shows_error_and_keeps_session(self):
        class BrokenBrain:
            def complete(self, messages, system_prompt, tools):
                raise AgentUnavailable("sem chave")

        entry = iter(["oi", "/sair"])
        output = []

        run_session(
            PetShopAgent(brain=BrokenBrain()),
            read=lambda prompt: next(entry),
            write=output.append,
        )

        self.assertIn("[erro] sem chave", "\n".join(output))


class ChatCommandTests(SimpleTestCase):
    @override_settings(GEMINI_API_KEY="")
    def test_requires_api_key(self):
        with self.assertRaises(CommandError) as context:
            call_command("chat", stdout=StringIO())

        self.assertIn("GEMINI_API_KEY", str(context.exception))

    @override_settings(GEMINI_API_KEY="chave-de-teste")
    def test_runs_console_session(self):
        agent = PetShopAgent(brain=ScriptedBrain(Turn(text="Olá! Sou o atendente.")))
        output = StringIO()

        with (
            patch(
                "core.management.commands.chat.PetShopAgent", return_value=agent
            ),
            patch("builtins.input", side_effect=["oi", "/sair"]),
        ):
            call_command("chat", stdout=output, stderr=StringIO())

        self.assertIn("Atendente: Olá! Sou o atendente.", output.getvalue())
