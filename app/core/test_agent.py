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
    BUSINESS_HOURS_TEXT,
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
from .skills import SKILLS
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


def bookable_date(days=1):
    """Data futura em dia útil, para respeitar o horário de funcionamento."""
    day = timezone.localdate() + timedelta(days=days)
    while day.weekday() >= 5:
        day += timedelta(days=1)
    return day


def bookable_iso(days=1):
    return bookable_date(days).isoformat()


def bookable_br(days=1):
    return bookable_date(days).strftime("%d/%m/%Y")


# Quarta-feira fixa, para os testes de horário não dependerem do dia real.
FIXED_DAY = (2026, 12, 2)


def fixed_now(hour=12, minute=0):
    """Horário fixo de uma quarta-feira para testar recusa de horas passadas."""
    return timezone.localtime().replace(
        year=FIXED_DAY[0],
        month=FIXED_DAY[1],
        day=FIXED_DAY[2],
        hour=hour,
        minute=minute,
        second=0,
        microsecond=0,
    )


def fixed_br():
    return f"{FIXED_DAY[2]:02d}/{FIXED_DAY[1]:02d}/{FIXED_DAY[0]}"


def next_sunday():
    day = timezone.localdate() + timedelta(days=1)
    while day.weekday() != 6:
        day += timedelta(days=1)
    return day


def at_day(day, hour=9, minute=0):
    return timezone.localtime().replace(
        year=day.year,
        month=day.month,
        day=day.day,
        hour=hour,
        minute=minute,
        second=0,
        microsecond=0,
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
        self.assertEqual(info["disponibilidade"], "a confirmar com atendente")
        self.assertIn("não consulta a agenda", info["observacao"])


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
        data = bookable_iso(7)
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
        self.assertEqual(proposal.details["data"], bookable_br(7))
        self.assertEqual(proposal.details["horario"], "10:00")
        self.assertEqual(second.proposals, [proposal])
        self.assertIsNone(conversation.draft)

    def test_multiple_operations_are_prepared_and_registered_together(self):
        data = bookable_iso(1)
        data_fim = bookable_iso(4)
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
                            "horario": "16:00",
                        },
                    ),
                    ToolCall(
                        "preparar_proposta",
                        {
                            "tipo": "reserva",
                            "resumo": "Hotel para Mel.",
                            "dados": {
                                "tutor": "Ana",
                                "animal": "Mel",
                                "porte": "pequeno",
                                "comportamento": "Calma e sociável",
                                "necessidades_especiais": "Nenhuma",
                            },
                            "data": data,
                            "data_fim": data_fim,
                        },
                    ),
                ]
            ),
            Turn(text="Preparei as duas propostas. Posso registrar?"),
            Turn(tool_calls=[ToolCall("registrar_proposta")]),
            Turn(text="As duas propostas estão pendentes."),
        )
        agent = PetShopAgent(brain=brain)
        conversation = Conversation()

        first = agent.respond(conversation, "banho e hotel")

        self.assertEqual(first.proposals, [])
        self.assertEqual(len(conversation.drafts), 2)
        self.assertEqual(
            {draft.kind for draft in conversation.drafts},
            {"agendamento", "reserva"},
        )

        second = agent.respond(conversation, "sim, pode registrar as duas")

        self.assertEqual(len(conversation.proposals), 2)
        self.assertEqual(
            {proposal.kind for proposal in conversation.proposals},
            {"agendamento", "reserva"},
        )
        self.assertTrue(
            all(
                proposal.status == "pendente"
                for proposal in conversation.proposals
            )
        )
        self.assertEqual(conversation.drafts, [])
        self.assertEqual(len(second.proposals), 2)

    def test_partial_confirmation_does_not_register_all(self):
        data = bookable_iso(1)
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
                            "horario": "16:00",
                        },
                    ),
                    ToolCall(
                        "preparar_proposta",
                        {
                            "tipo": "reserva",
                            "resumo": "Hotel para Mel.",
                            "dados": {
                                "tutor": "Ana",
                                "animal": "Mel",
                                "porte": "pequeno",
                                "comportamento": "Calma e sociável",
                                "necessidades_especiais": "Nenhuma",
                            },
                            "data": data,
                            "data_fim": bookable_iso(4),
                        },
                    ),
                ]
            ),
            Turn(text="Preparei o banho e o hotel. Posso registrar?"),
            Turn(tool_calls=[ToolCall("registrar_proposta")]),
            Turn(text="Certo, preciso saber se confirma as duas."),
        )
        agent = PetShopAgent(brain=brain)
        conversation = Conversation()

        agent.respond(conversation, "banho e hotel")
        agent.respond(conversation, "só o banho, pode registrar")

        self.assertEqual(conversation.proposals, [])
        self.assertEqual(len(conversation.drafts), 2)
        results = [
            message["result"]
            for message in conversation.messages
            if message.get("name") == "registrar_proposta"
        ]
        self.assertIn("apenas parte das propostas", results[-1]["erro"])

    def _two_operations_with_values(self, hotel_value, banho_value=50):
        data = bookable_iso(1)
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
                        "horario": "16:00",
                        "valor": banho_value,
                    },
                ),
                ToolCall(
                    "preparar_proposta",
                    {
                        "tipo": "reserva",
                        "resumo": "Hotel para Mel.",
                        "dados": {
                            "tutor": "Ana",
                            "animal": "Mel",
                            "porte": "pequeno",
                            "comportamento": "Calma e sociável",
                            "necessidades_especiais": "Nenhuma",
                        },
                        "data": data,
                        "data_fim": bookable_iso(4),
                        "valor": hotel_value,
                    },
                ),
            ]
        )

    def test_estimated_total_is_summed_in_the_tool_result(self):
        brain = ScriptedBrain(
            self._two_operations_with_values("240,00"),
            Turn(text="Posso registrar as duas propostas?"),
        )
        conversation = Conversation()

        PetShopAgent(brain=brain).respond(conversation, "banho e hotel")

        results = [
            message["result"]
            for message in conversation.messages
            if message.get("name") == "preparar_proposta"
        ]
        self.assertNotIn("total_estimado", results[0])
        self.assertEqual(results[1]["total_estimado"], "R$ 290,00")
        self.assertEqual(conversation.drafts[0].details["valor"], "R$ 50,00")
        self.assertEqual(conversation.drafts[1].details["valor"], "R$ 240,00")

    def test_summary_ends_with_the_estimated_total(self):
        brain = ScriptedBrain(
            self._two_operations_with_values("240,00"),
            Turn(text="Posso registrar as duas propostas?"),
        )

        reply = PetShopAgent(brain=brain).respond(
            Conversation(), "banho e hotel"
        )

        self.assertTrue(
            reply.text.endswith(
                "Total estimado: R$ 290,00\n\nPosso registrar as duas "
                "propostas?"
            ),
            reply.text,
        )

    def test_total_line_is_not_duplicated(self):
        brain = ScriptedBrain(
            self._two_operations_with_values("240,00"),
            Turn(text="Total estimado: R$ 290,00. Posso registrar?"),
        )

        reply = PetShopAgent(brain=brain).respond(
            Conversation(), "banho e hotel"
        )

        self.assertEqual(reply.text.count("Total estimado"), 1)

    def test_total_is_omitted_when_a_proposal_has_no_value(self):
        brain = ScriptedBrain(
            self._two_operations_with_values(""),
            Turn(text="Posso registrar as duas propostas?"),
        )
        conversation = Conversation()

        reply = PetShopAgent(brain=brain).respond(
            conversation, "banho e hotel"
        )

        self.assertNotIn("Total estimado", reply.text)
        results = [
            message["result"]
            for message in conversation.messages
            if message.get("name") == "preparar_proposta"
        ]
        self.assertNotIn("total_estimado", results[-1])

    def test_value_accepts_brazilian_number_format(self):
        brain = ScriptedBrain(
            self._two_operations_with_values("R$ 1.234,56"),
            Turn(text="Posso registrar as duas propostas?"),
        )
        conversation = Conversation()

        PetShopAgent(brain=brain).respond(conversation, "banho e hotel")

        self.assertEqual(
            conversation.drafts[1].details["valor"], "R$ 1.234,56"
        )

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
                                "comportamento": "Calma e sociável",
                                "necessidades_especiais": "Nenhuma",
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
        data = bookable_iso()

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
        data = bookable_iso()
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
                booking_turn(fixed_br(), "11:00"),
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
                booking_turn(fixed_br(), "14:00"),
                Turn(text="Posso registrar?"),
            )
            conversation = Conversation()

            PetShopAgent(brain=brain).respond(
                conversation, "quero banho hoje às 14h"
            )

        self.assertIsNotNone(conversation.draft)
        self.assertEqual(conversation.draft.details["horario"], "14:00")

    def test_invalid_time_is_rejected(self):
        with patch("core.agent._now", return_value=fixed_now(12, 0)):
            brain = ScriptedBrain(
                booking_turn(fixed_br(), "de manhã"),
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
                booking_turn(fixed_br(), "10h30"),
                Turn(text="Posso registrar?"),
            )
            conversation = Conversation()

            PetShopAgent(brain=brain).respond(
                conversation, "quero banho hoje às 10h30"
            )

        self.assertEqual(conversation.draft.details["horario"], "10:30")

    def test_sunday_is_rejected(self):
        sunday = next_sunday()
        with patch(
            "core.agent._now",
            return_value=at_day(sunday - timedelta(days=1)),
        ):
            brain = ScriptedBrain(
                booking_turn(sunday.isoformat(), "10:00"),
                Turn(text="Domingo não há atendimento."),
            )
            conversation = Conversation()

            PetShopAgent(brain=brain).respond(
                conversation, "quero banho no domingo"
            )

        self.assertIsNone(conversation.draft)
        self.assertIn(
            "não atende domingo", conversation.messages[2]["result"]["erro"]
        )

    def test_lunch_break_is_rejected(self):
        with patch("core.agent._now", return_value=fixed_now(9, 0)):
            brain = ScriptedBrain(
                booking_turn(fixed_br(), "12:00"),
                Turn(text="Estamos em horário de almoço."),
            )
            conversation = Conversation()

            PetShopAgent(brain=brain).respond(
                conversation, "quero banho ao meio-dia"
            )

        self.assertIsNone(conversation.draft)
        self.assertIn(
            "não atende quarta-feira", conversation.messages[2]["result"]["erro"]
        )

    def test_after_hours_is_rejected(self):
        with patch("core.agent._now", return_value=fixed_now(9, 0)):
            brain = ScriptedBrain(
                booking_turn(fixed_br(), "18:00"),
                Turn(text="Já encerramos."),
            )
            conversation = Conversation()

            PetShopAgent(brain=brain).respond(
                conversation, "quero banho às 18h"
            )

        self.assertIsNone(conversation.draft)
        self.assertIn(
            "não atende quarta-feira", conversation.messages[2]["result"]["erro"]
        )

    def test_current_datetime_tool_reports_window(self):
        agent = PetShopAgent(brain=ScriptedBrain())

        info = agent._build_tools(Conversation())["consultar_data_hora"].func()

        self.assertEqual(info["data"], br_date(0))
        self.assertEqual(info["limite"], date_limits()[1].strftime("%d/%m/%Y"))
        self.assertRegex(info["hora"], r"^\d{2}:\d{2}$")
        self.assertIn("Funcionamento", info["observacao"])
        self.assertIn("Domingo não há atendimento", info["observacao"])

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
                            "data": bookable_iso(5),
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
        self.assertIn(f"Data: {bookable_br(5)}", resumo)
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
                                "comportamento": "Calma e sociável",
                                "necessidades_especiais": "Nenhuma",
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

    def test_appointment_rejects_product_items(self):
        brain = ScriptedBrain(
            Turn(
                tool_calls=[
                    ToolCall(
                        "preparar_proposta",
                        {
                            "tipo": "agendamento",
                            "resumo": "Banho e ração.",
                            "dados": {
                                "tutor": "Ana",
                                "animal": "Mel",
                                "servico": "Banho",
                                "porte": "pequeno",
                                "itens": [
                                    {"produto": "Ração", "quantidade": 2}
                                ],
                            },
                            "data": bookable_iso(1),
                            "horario": "10:00",
                        },
                    )
                ]
            ),
            Turn(text="Vou separar as propostas."),
        )
        conversation = Conversation()

        PetShopAgent(brain=brain).respond(conversation, "banho e ração")

        self.assertEqual(conversation.proposals, [])
        self.assertIsNone(conversation.draft)
        self.assertIn(
            "não inclua produtos", conversation.messages[2]["result"]["erro"]
        )
        self.assertIn(
            "pedido separado", conversation.messages[2]["result"]["erro"]
        )

    def test_appointment_rejects_placeholder_tutor(self):
        brain = ScriptedBrain(
            Turn(
                tool_calls=[
                    ToolCall(
                        "preparar_proposta",
                        {
                            "tipo": "agendamento",
                            "resumo": "Banho para Mel.",
                            "dados": {
                                "tutor": "Não informado",
                                "animal": "Mel",
                                "servico": "Banho",
                                "porte": "pequeno",
                            },
                            "data": bookable_iso(1),
                            "horario": "10:00",
                        },
                    )
                ]
            ),
            Turn(text="Qual é o nome do tutor?"),
        )
        conversation = Conversation()

        PetShopAgent(brain=brain).respond(conversation, "quero banho")

        self.assertEqual(conversation.proposals, [])
        self.assertIsNone(conversation.draft)
        self.assertIn(
            "tutor", conversation.messages[2]["result"]["erro"]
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
                                "comportamento": "Calma e sociável",
                                "necessidades_especiais": "Nenhuma",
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
        self.assertEqual(
            conversation.draft.details["disponibilidade"],
            "a confirmar com atendente",
        )
        self.assertIn(
            "não é verificada pelo sistema",
            conversation.messages[2]["result"]["aviso"],
        )

    def test_new_proposal_supersedes_previous_for_same_animal(self):
        data = bookable_iso()

        def agendar(horario):
            return Turn(
                tool_calls=[
                    ToolCall(
                        "preparar_proposta",
                        {
                            "tipo": "agendamento",
                            "resumo": f"Banho para Mel às {horario}.",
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

        brain = ScriptedBrain(
            agendar("10:00"),
            Turn(text="Posso registrar?"),
            Turn(tool_calls=[ToolCall("registrar_proposta")]),
            Turn(text="Proposta registrada como pendente."),
            agendar("11:00"),
            Turn(text="Posso registrar?"),
            Turn(tool_calls=[ToolCall("registrar_proposta")]),
            Turn(text="Proposta registrada como pendente."),
        )
        agent = PetShopAgent(brain=brain)
        conversation = Conversation()

        agent.respond(conversation, "quero banho às 10h")
        agent.respond(conversation, "sim")
        agent.respond(conversation, "muda para 11h")
        agent.respond(conversation, "sim")

        self.assertEqual(len(conversation.proposals), 2)
        first, second = conversation.proposals
        self.assertEqual(first.status, "substituida")
        self.assertEqual(second.status, "pendente")
        self.assertEqual(second.details["horario"], "11:00")
        register_results = [
            message["result"]
            for message in conversation.messages
            if message.get("name") == "registrar_proposta"
        ]
        self.assertEqual(register_results[-1]["substituidas"], [1])

    def test_false_registration_claim_is_corrected(self):
        data = bookable_iso()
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
            Turn(text="Posso registrar essa proposta?"),
            Turn(
                text=(
                    "Obrigado pela confirmação. A sua proposta foi registrada "
                    "como pendente."
                )
            ),
        )
        agent = PetShopAgent(brain=brain)
        conversation = Conversation()

        agent.respond(conversation, "quero banho")
        reply = agent.respond(conversation, "vai la")

        self.assertEqual(conversation.proposals, [])
        self.assertIsNotNone(conversation.draft)
        self.assertIn("Correção: nenhuma proposta foi registrada", reply.text)

    def test_payment_method_claim_is_corrected(self):
        brain = ScriptedBrain(
            Turn(text="Aceitamos dinheiro, cartão de crédito e Pix.")
        )

        reply = PetShopAgent(brain=brain).respond(
            Conversation(), "quais formas de pagamento?"
        )

        self.assertIn(
            "Correção: não tenho o cadastro das formas de pagamento",
            reply.text,
        )

    def test_availability_claim_is_corrected(self):
        brain = ScriptedBrain(
            Turn(text="Temos vagas para o porte pequeno no período.")
        )

        reply = PetShopAgent(brain=brain).respond(
            Conversation(), "tem vaga no hotel?"
        )

        self.assertIn(
            "Correção: o sistema não consulta a agenda", reply.text
        )

    def test_truthful_availability_disclaimer_is_kept(self):
        text = (
            "A disponibilidade de vagas precisa ser confirmada por um "
            "atendente humano."
        )
        brain = ScriptedBrain(Turn(text=text))

        reply = PetShopAgent(brain=brain).respond(
            Conversation(), "tem vaga no hotel?"
        )

        self.assertEqual(reply.text, text)

    def test_preparing_another_kind_keeps_both_drafts(self):
        data = bookable_iso(1)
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
                                "comportamento": "Calma e sociável",
                                "necessidades_especiais": "Nenhuma",
                            },
                            "data": data,
                            "data_fim": bookable_iso(4),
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
            Turn(text="Preparei o hotel e o banho. Posso registrar os dois?"),
        )
        conversation = Conversation()

        PetShopAgent(brain=brain).respond(conversation, "quero hotel e banho")

        self.assertEqual(
            {draft.kind for draft in conversation.drafts},
            {"agendamento", "reserva"},
        )
        self.assertNotIn("erro", conversation.messages[2]["result"])

    def test_preparing_same_kind_replaces_the_previous_draft(self):
        data = bookable_iso(1)
        brain = ScriptedBrain(
            Turn(
                tool_calls=[
                    ToolCall(
                        "preparar_proposta",
                        {
                            "tipo": "agendamento",
                            "resumo": "Banho para Mel às 10:00.",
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
                            "resumo": "Banho para Mel às 11:00.",
                            "dados": {
                                "tutor": "Ana",
                                "animal": "Mel",
                                "servico": "Banho",
                                "porte": "pequeno",
                            },
                            "data": data,
                            "horario": "11:00",
                        },
                    ),
                ]
            ),
            Turn(text="Preparei o banho às 11:00. Posso registrar?"),
        )
        conversation = Conversation()

        PetShopAgent(brain=brain).respond(conversation, "melhor às 11h")

        self.assertEqual(len(conversation.drafts), 1)
        self.assertEqual(conversation.draft.details["horario"], "11:00")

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
                                "comportamento": "Calma e sociável",
                                "necessidades_especiais": "Nenhuma",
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
        data = bookable_iso()
        other = bookable_iso(8)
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
        self.assertEqual(conversation.draft.details["data"], bookable_br(8))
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
        self.assertIn("formas de pagamento", SYSTEM_PROMPT)
        self.assertIn("nunca afirme que há vaga", SYSTEM_PROMPT)

    def test_user_message_includes_current_date(self):
        brain = ScriptedBrain(Turn(text="Olá!"))
        PetShopAgent(brain=brain).respond(Conversation(), "oi")

        message = brain.calls[0]["messages"][-1]["text"]
        self.assertIn(timezone.localdate().strftime("%d/%m/%Y"), message)
        self.assertIn(date_limits()[1].strftime("%d/%m/%Y"), message)
        self.assertRegex(message, r"\d{2}:\d{2}")
        self.assertIn("horário precisa ser depois de", message)
        self.assertIn(BUSINESS_HOURS_TEXT, SYSTEM_PROMPT)
        self.assertIn("Domingo não há atendimento", SYSTEM_PROMPT)

    def test_confirmation_detection_is_strict(self):
        self.assertTrue(PetShopAgent._is_confirmation("sim, pode registrar"))
        self.assertTrue(PetShopAgent._is_confirmation("Confirmo"))
        self.assertTrue(PetShopAgent._is_confirmation("pode reservar"))
        self.assertTrue(PetShopAgent._is_confirmation("pode confirmar"))
        self.assertTrue(PetShopAgent._is_confirmation("tá bom"))
        self.assertTrue(PetShopAgent._is_confirmation("fechou"))
        self.assertTrue(PetShopAgent._is_confirmation("bora"))
        self.assertFalse(PetShopAgent._is_confirmation("não, quero mudar"))
        self.assertFalse(PetShopAgent._is_confirmation("quero saber o preço"))
        self.assertFalse(PetShopAgent._is_confirmation("acho que sim"))
        self.assertFalse(
            PetShopAgent._is_confirmation("sim, mas troca o horário")
        )
        self.assertFalse(PetShopAgent._is_confirmation("sim, quero 11h"))


class SkillPromptTests(SimpleTestCase):
    def test_every_skill_is_indexed_with_header_and_link(self):
        for skill in SKILLS:
            with self.subTest(skill=skill.filename):
                self.assertTrue(skill.path.is_file())
                content = skill.path.read_text(encoding="utf-8")
                self.assertTrue(content.startswith(f"# Skill: {skill.name}"))
                self.assertIn("**Arquivo:**", content)
                self.assertIn("**Quando se aplica:**", content)
                self.assertIn("[Voltar ao índice](README.md)", content)
                self.assertIn(
                    f"[{skill.filename}](skills/{skill.filename})",
                    SYSTEM_PROMPT,
                )

    def test_static_prompt_stays_separate_from_dynamic_context(self):
        brain = ScriptedBrain(Turn(text="Olá!"))
        PetShopAgent(brain=brain).respond(Conversation(), "oi")

        prompt = brain.calls[0]["system_prompt"]
        message = brain.calls[0]["messages"][-1]["text"]
        self.assertEqual(prompt, SYSTEM_PROMPT)
        self.assertNotIn("Agora:", SYSTEM_PROMPT)
        self.assertTrue(message.startswith("oi"))
        self.assertIn("[Contexto atual:", message)
        self.assertTrue(message.endswith("nesse intervalo.]"))

    def test_static_prompt_is_the_same_for_every_agent(self):
        first = PetShopAgent(brain=ScriptedBrain(Turn(text="a"))).system_prompt
        second = PetShopAgent(brain=ScriptedBrain(Turn(text="b"))).system_prompt

        self.assertEqual(first, second)
        self.assertEqual(first, SYSTEM_PROMPT)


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
