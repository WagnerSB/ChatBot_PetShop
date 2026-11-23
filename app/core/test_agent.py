from decimal import Decimal
from io import StringIO
from types import SimpleNamespace
from unittest.mock import patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase, TestCase, override_settings

from . import catalog
from .agent import (
    SYSTEM_PROMPT,
    AgentUnavailable,
    Conversation,
    GeminiBrain,
    PetShopAgent,
    ToolCall,
    Turn,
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

    def test_proposal_is_registered_as_pending(self):
        brain = ScriptedBrain(
            Turn(
                tool_calls=[
                    ToolCall(
                        "registrar_proposta",
                        {
                            "tipo": "agendamento",
                            "resumo": "Banho para Mel, sábado às 10h.",
                            "dados": {"tutor": "Ana", "porte": "pequeno"},
                        },
                    )
                ]
            ),
            Turn(text="Deixei a proposta registrada. Um atendente confirma."),
        )
        conversation = Conversation()

        reply = PetShopAgent(brain=brain).respond(conversation, "pode agendar")

        self.assertEqual(len(conversation.proposals), 1)
        proposal = conversation.proposals[0]
        self.assertEqual(proposal.kind, "agendamento")
        self.assertEqual(proposal.status, "pendente")
        self.assertEqual(reply.proposals, [proposal])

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
            Turn(tool_calls=[ToolCall("registrar_proposta", {"tipo": "venda", "resumo": "x"})]),
            Turn(text="Não consegui registrar."),
        )
        conversation = Conversation()

        PetShopAgent(brain=brain).respond(conversation, "quero comprar")

        self.assertEqual(conversation.proposals, [])
        self.assertIn("erro", conversation.messages[2]["result"])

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
        self.assertIn("porte: pequeno", rendered)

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
