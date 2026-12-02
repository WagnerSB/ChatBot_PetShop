"""Testes de aceitação das regras de negócio do pet shop (RN01–RN27).

A suíte existente em ``test_agent.py`` cobre o fluxo principal do agente. Este
arquivo complementa a cobertura com uma classe por grupo de regras, além de
testes de contrato do prompt, catálogo, formatação, modelos e fluxos completos.
As validações de estoque, espécie, serviço e valor do hotel são feitas também
pelo servidor, sem depender do comportamento do modelo.
"""

from datetime import date, timedelta
from decimal import Decimal
from io import StringIO
from types import SimpleNamespace
from unittest.mock import patch

from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.test import SimpleTestCase, TestCase
from django.utils import timezone

from . import catalog
from .agent import (
    FALLBACK_TEXT,
    MAX_TOOL_ROUNDS,
    OPERATION_KINDS,
    SYSTEM_PROMPT,
    Conversation,
    PetShopAgent,
    ToolCall,
    Turn,
    date_limits,
    one_year_later,
)
from .channels.console import BANNER, HELP_TEXT, format_reply
from .formatting import as_text, format_brl, format_details, inline, label
from .models import (
    HotelRate,
    HotelSize,
    PetSize,
    Product,
    ProductCategory,
    Service,
    ServiceAddOn,
    ServicePrice,
)

# Datas fixas usadas nos testes de horário. O relógio é sempre substituído por
# ``patch("core.agent._now", ...)`` para que o resultado não dependa do dia real.
WEDNESDAY = date(2026, 12, 2)
FRIDAY = date(2026, 12, 4)
SATURDAY = date(2026, 12, 5)
SUNDAY = date(2026, 12, 6)


def br(day):
    """Data no formato usado pelo agente."""
    return day.strftime("%d/%m/%Y")


def iso(day):
    return day.isoformat()


def at(day, hour=7, minute=0):
    """Data e hora fixas no fuso local, para substituir ``_now``."""
    return timezone.localtime().replace(
        year=day.year,
        month=day.month,
        day=day.day,
        hour=hour,
        minute=minute,
        second=0,
        microsecond=0,
    )


def next_weekday(days=1):
    """Próxima data em dia útil, para agendamentos válidos."""
    day = timezone.localdate() + timedelta(days=days)
    while day.weekday() >= 5:
        day += timedelta(days=1)
    return day


def hotel_dates(nights=3):
    """Entrada em dia útil e saída que não caia no domingo."""
    day = next_weekday(1)
    while (day + timedelta(days=nights)).weekday() == 6:
        day += timedelta(days=1)
    return day, day + timedelta(days=nights)


class ProgrammedBrain:
    """Brain de teste que devolve turnos pré-programados, sem rede."""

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


def booking_data(**overrides):
    data = {
        "tutor": "Ana",
        "animal": "Mel",
        "servico": "Banho",
        "porte": "pequeno",
    }
    data.update(overrides)
    return data


def hotel_data(**overrides):
    data = {
        "tutor": "Ana",
        "animal": "Mel",
        "porte": "pequeno",
        "comportamento": "Calma e sociável",
        "necessidades_especiais": "Nenhuma",
    }
    data.update(overrides)
    return data


def order_data(**overrides):
    data = {
        "tutor": "Ana",
        "itens": [
            {
                "produto": "Ração Premium Frango 15 kg",
                "quantidade": 1,
                "preco": "189,90",
            }
        ],
        "retirada": "na loja",
    }
    data.update(overrides)
    return data


def booking_call(day=None, horario="10:00", **overrides):
    day = day or next_weekday(3)
    payload = {
        "tipo": "agendamento",
        "resumo": "Banho para Mel.",
        "dados": booking_data(),
        "data": br(day),
        "horario": horario,
    }
    payload.update(overrides)
    return ToolCall("preparar_proposta", payload)


def hotel_call(day=None, **overrides):
    start, end = hotel_dates(3)
    day = day or start
    payload = {
        "tipo": "reserva",
        "resumo": "Hotel para Mel.",
        "dados": hotel_data(),
        "data": br(day),
        "data_fim": br(end if day == start else day + timedelta(days=3)),
    }
    payload.update(overrides)
    return ToolCall("preparar_proposta", payload)


def order_call(**overrides):
    payload = {
        "tipo": "pedido",
        "resumo": "Pedido da Ana.",
        "dados": order_data(),
    }
    payload.update(overrides)
    return ToolCall("preparar_proposta", payload)


class RuleTestBase(TestCase):
    """Base para testar as ferramentas do agente sem chamar o modelo."""

    def setUp(self):
        self.agent = PetShopAgent(brain=ProgrammedBrain())
        self.conversation = Conversation()
        self.tools = self.agent._build_tools(self.conversation)

    def prepare(self, **payload):
        return self.tools["preparar_proposta"].func(**payload)

    def valid_booking(self, **overrides):
        day = next_weekday(3)
        payload = {
            "tipo": "agendamento",
            "resumo": "Banho para Mel.",
            "dados": booking_data(),
            "data": br(day),
            "horario": "10:00",
        }
        payload.update(overrides)
        return payload

    def valid_hotel(self, **overrides):
        day, end = hotel_dates(3)
        payload = {
            "tipo": "reserva",
            "resumo": "Hotel para Mel.",
            "dados": hotel_data(),
            "data": br(day),
            "data_fim": br(end),
        }
        payload.update(overrides)
        return payload

    def valid_order(self, **overrides):
        payload = {
            "tipo": "pedido",
            "resumo": "Pedido da Ana.",
            "dados": order_data(),
        }
        payload.update(overrides)
        return payload


# ---------------------------------------------------------------------------
# RN01–RN03: atendimento inicial, identificação e linguagem
# ---------------------------------------------------------------------------


class PromptContractTests(SimpleTestCase):
    """O prompt é a primeira linha de defesa das regras conversacionais."""

    def test_rn01_prompt_apresenta_todas_as_opcoes_de_atendimento(self):
        for term in (
            "banho e tosa",
            "hotel",
            "produtos",
            "atendimento humano",
        ):
            with self.subTest(term=term):
                self.assertIn(term, SYSTEM_PROMPT)

    def test_rn01_banner_do_console_apresenta_as_opcoes(self):
        for term in ("Banho e tosa", "Hotel", "Produtos"):
            with self.subTest(term=term):
                self.assertIn(term, BANNER)

    def test_rn02_prompt_orienta_perguntar_porte(self):
        self.assertIn("porte", SYSTEM_PROMPT)
        self.assertNotRegex(SYSTEM_PROMPT.lower(), r"\bidade\b")

    def test_rn03_prompt_exige_linguagem_cordial_e_portugues(self):
        for term in ("cordial", "português do Brasil", "simples"):
            with self.subTest(term=term):
                self.assertIn(term, SYSTEM_PROMPT)

    def test_rn03_formato_proibe_markdown_json_e_emojis(self):
        for term in ("Não use tabelas", "markdown", "JSON", "emojis"):
            with self.subTest(term=term):
                self.assertIn(term, SYSTEM_PROMPT)

    def test_rn05_prompt_distingue_banho_tosa_e_banho_e_tosa(self):
        self.assertIn("apenas banho", SYSTEM_PROMPT)
        self.assertIn("apenas tosa", SYSTEM_PROMPT)
        self.assertIn("banho e tosa", SYSTEM_PROMPT)

    def test_rn06_prompt_oferece_adicionais(self):
        self.assertIn("hidratação", SYSTEM_PROMPT)
        self.assertIn("corte de unhas", SYSTEM_PROMPT)

    def test_rn08_prompt_exige_preco_estimado_e_avaliacao_presencial(self):
        self.assertIn("preço estimado", SYSTEM_PROMPT)
        self.assertIn("avaliação presencial", SYSTEM_PROMPT)

    def test_rn10_prompt_orienta_comportamento_e_necessidades(self):
        for term in ("comportamento", "necessidades especiais"):
            with self.subTest(term=term):
                self.assertIn(term, SYSTEM_PROMPT.lower())

    def test_rn13_prompt_proibe_afirmar_disponibilidade(self):
        self.assertIn("nunca afirme que há vaga", SYSTEM_PROMPT)
        self.assertIn("atendente humano", SYSTEM_PROMPT)

    def test_rn14_prompt_manda_confirmar_requisitos_de_hospedagem(self):
        for term in ("vacinação", "pulgas", "carteira de vacinação"):
            with self.subTest(term=term):
                self.assertIn(term, SYSTEM_PROMPT)

    def test_rn15_prompt_lista_as_categorias_de_produtos(self):
        for term in (
            "rações e alimentos",
            "petiscos",
            "brinquedos",
            "roupas e acessórios",
            "higiene",
            "outros",
        ):
            with self.subTest(term=term):
                self.assertIn(term, SYSTEM_PROMPT)

    def test_rn17_prompt_orienta_informar_caracteristicas_do_produto(self):
        for term in ("marca", "tamanho", "peso", "sabor", "indicação"):
            with self.subTest(term=term):
                self.assertIn(term, SYSTEM_PROMPT)

    def test_rn18_prompt_exige_conferir_estoque_e_sugerir_alternativa(self):
        self.assertIn("estoque", SYSTEM_PROMPT)
        self.assertIn("indisponível", SYSTEM_PROMPT)
        self.assertIn("alternativas", SYSTEM_PROMPT)

    def test_rn19_prompt_exige_retirada_na_loja_sem_entrega(self):
        self.assertIn("retirada", SYSTEM_PROMPT)
        self.assertIn("não há entrega", SYSTEM_PROMPT)

    def test_rn21_prompt_manda_confirmar_formas_de_pagamento(self):
        self.assertIn("formas de pagamento", SYSTEM_PROMPT)
        self.assertIn("atendente humano", SYSTEM_PROMPT)

    def test_rn22_prompt_exige_resumo_e_confirmacao_explicita(self):
        self.assertIn("resumo", SYSTEM_PROMPT)
        self.assertIn("confirmação explícita", SYSTEM_PROMPT)

    def test_rn23_prompt_proibe_afirmar_operacao_concluida(self):
        self.assertIn("Nunca afirme", SYSTEM_PROMPT)
        self.assertIn("pendente", SYSTEM_PROMPT)

    def test_rn24_prompt_proibe_inventar_dados(self):
        self.assertIn("Nunca invente", SYSTEM_PROMPT)
        self.assertIn("não estejam nos dados", SYSTEM_PROMPT)

    def test_rn25_prompt_trata_assunto_fora_do_escopo(self):
        self.assertIn("fora do pet shop", SYSTEM_PROMPT)
        self.assertIn("responda brevemente", SYSTEM_PROMPT)

    def test_rn26_prompt_encaminha_reclamacoes(self):
        self.assertIn("reclamar", SYSTEM_PROMPT)
        self.assertIn("encaminhar_para_atendente", SYSTEM_PROMPT)

    def test_rn27_prompt_permite_atendimento_humano(self):
        self.assertIn("pedir atendimento humano", SYSTEM_PROMPT)
        self.assertIn("avise que a conversa será encaminhada", SYSTEM_PROMPT)

    def test_help_do_console_explica_estado_pendente(self):
        self.assertIn("pendentes", HELP_TEXT)
        self.assertIn("aprovação de um atendente humano", HELP_TEXT)


# ---------------------------------------------------------------------------
# RN04–RN06, RN12, RN15–RN18: catálogo e dados consultáveis
# ---------------------------------------------------------------------------


class CatalogRuleTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed", stdout=StringIO())

    def services(self):
        return {service["name"]: service for service in catalog.list_services()}

    @staticmethod
    def prices(service):
        return {price["pet_size"]: price["price"] for price in service["prices"]}

    def test_rn04_precos_de_banho_por_porte(self):
        self.assertEqual(
            self.prices(self.services()["Banho"]),
            {"small": "50.00", "medium": "70.00", "large": "90.00"},
        )

    def test_rn04_precos_de_tosa_por_porte(self):
        self.assertEqual(
            self.prices(self.services()["Tosa"]),
            {"small": "60.00", "medium": "80.00", "large": "100.00"},
        )

    def test_rn04_precos_de_banho_e_tosa_por_porte(self):
        self.assertEqual(
            self.prices(self.services()["Banho e tosa"]),
            {"small": "100.00", "medium": "130.00", "large": "160.00"},
        )

    def test_rn04_preco_inativo_nao_e_oferecido(self):
        ServicePrice.objects.filter(
            service__name="Banho", pet_size=PetSize.SMALL
        ).update(is_active=False)

        self.assertNotIn("small", self.prices(self.services()["Banho"]))

    def test_rn04_servico_inativo_nao_e_oferecido(self):
        Service.objects.filter(name="Tosa").update(is_active=False)

        self.assertNotIn("Tosa", self.services())

    def test_rn05_catalogo_tem_apenas_os_servicos_cadastrados(self):
        self.assertEqual(
            set(self.services()),
            {"Banho", "Tosa", "Banho e tosa", "Hotel"},
        )

    def test_rn06_adicionais_tem_precos_do_catalogo(self):
        add_ons = {
            add_on["name"]: add_on
            for service in catalog.list_services()
            for add_on in service["add_ons"]
        }

        self.assertEqual(add_ons["Hidratação"]["price"], "30.00")
        self.assertEqual(add_ons["Corte de unhas"]["price"], "20.00")

    def test_rn06_hidratacao_so_aparece_em_banho_e_banho_e_tosa(self):
        services = self.services()

        self.assertIn(
            "Hidratação",
            {add_on["name"] for add_on in services["Banho"]["add_ons"]},
        )
        self.assertIn(
            "Hidratação",
            {add_on["name"] for add_on in services["Banho e tosa"]["add_ons"]},
        )
        self.assertNotIn(
            "Hidratação",
            {add_on["name"] for add_on in services["Tosa"]["add_ons"]},
        )

    def test_rn06_corte_de_unhas_aparece_em_todos_os_servicos_de_banho_tosa(self):
        services = self.services()

        for name in ("Banho", "Tosa", "Banho e tosa"):
            with self.subTest(service=name):
                self.assertIn(
                    "Corte de unhas",
                    {add_on["name"] for add_on in services[name]["add_ons"]},
                )

    def test_rn12_diarias_do_hotel_por_porte(self):
        info = catalog.hotel_info()
        rates = {
            rate["pet_size"]: rate["daily_price"] for rate in info["diarias"]
        }

        self.assertEqual(rates, {"small": "120.00", "medium": "150.00"})

    def test_rn13_hotel_informa_que_disponibilidade_depende_de_atendente(self):
        info = catalog.hotel_info()

        self.assertEqual(info["disponibilidade"], "a confirmar com atendente")
        self.assertIn("não consulta a agenda", info["observacao"])

    def test_rn09_hotel_informa_que_so_aceita_pequeno_e_medio(self):
        info = catalog.hotel_info()

        self.assertEqual(info["portes_aceitos"], ["small", "medium"])
        self.assertIn("grande não são aceitos", info["observacao"])

    def test_rn11_hotel_informa_que_nao_abre_ao_domingo(self):
        info = catalog.hotel_info()

        self.assertIn("não abre aos domingos", info["observacao"])

    def test_rn15_seed_cria_as_seis_categorias(self):
        self.assertEqual(
            set(
                ProductCategory.objects.values_list("name", flat=True)
            ),
            {
                "Rações e alimentos",
                "Petiscos",
                "Brinquedos",
                "Roupas e acessórios",
                "Produtos de higiene",
                "Outros",
            },
        )

    def test_rn15_ferramenta_de_produtos_devolve_as_categorias(self):
        tools = PetShopAgent(brain=ProgrammedBrain())._build_tools(
            Conversation()
        )

        result = tools["consultar_produtos"].func()

        self.assertEqual(
            set(result["categorias"]),
            set(ProductCategory.objects.values_list("name", flat=True)),
        )

    def test_rn15_busca_por_categoria_ignora_acentos(self):
        results = catalog.search_products("", "racoes")

        self.assertEqual(len(results), 2)
        self.assertTrue(
            all(product["category"]["name"] == "Rações e alimentos" for product in results)
        )

    def test_rn15_cada_categoria_tem_ao_menos_um_produto(self):
        for category in ProductCategory.objects.all():
            with self.subTest(category=category.name):
                self.assertTrue(
                    catalog.search_products("", category.name, only_available=True)
                )

    def test_rn16_precos_dos_produtos_do_seed(self):
        prices = {
            product["name"]: product["price"]
            for product in catalog.search_products()
        }

        self.assertEqual(prices["Ração Premium Frango 15 kg"], "189.90")
        self.assertEqual(prices["Ração Gatos Castrados 3 kg"], "99.90")
        self.assertEqual(prices["Petisco Osso Sabor Frango"], "19.90")
        self.assertEqual(prices["Brinquedo Bola Mordedor"], "29.90")
        self.assertEqual(prices["Coleira Ajustável"], "49.90")
        self.assertEqual(prices["Shampoo Neutro 500 ml"], "34.90")
        self.assertEqual(prices["Areia Sanitária 4 kg"], "24.90")

    def test_rn17_busca_por_marca_sabor_indicacao_e_descricao(self):
        cases = {
            "NutriPet": 2,
            "Salmão": 1,
            "gatos castrados": 1,
            "borracha": 1,
        }
        for term, expected in cases.items():
            with self.subTest(term=term):
                self.assertEqual(
                    len(catalog.search_products(term)), expected
                )

    def test_rn17_produto_traz_caracteristicas_para_consulta(self):
        product = catalog.search_products("Ração Premium")[0]

        self.assertEqual(product["brand"], "NutriPet")
        self.assertEqual(product["size"], "15 kg")
        self.assertEqual(product["weight_kg"], "15.000")
        self.assertEqual(product["flavor"], "Frango")
        self.assertEqual(product["indication"], "Cães adultos")

    def test_rn18_estoque_zero_remove_produto_da_lista_disponivel(self):
        Product.objects.filter(name="Ração Premium Frango 15 kg").update(
            stock_quantity=0
        )

        available = catalog.search_products(
            "Ração Premium", only_available=True
        )

        self.assertEqual(available, [])
        self.assertFalse(
            Product.objects.get(name="Ração Premium Frango 15 kg").is_available
        )

    def test_rn18_produto_inativo_nao_aparece_nem_no_detalhe(self):
        product = Product.objects.get(name="Ração Premium Frango 15 kg")
        Product.objects.filter(pk=product.pk).update(is_active=False)

        self.assertEqual(catalog.search_products("Ração Premium"), [])
        self.assertIsNone(catalog.product_by_id(product.pk))

    def test_rn18_produto_esgotado_continua_visivel_sem_estoque(self):
        product = Product.objects.get(name="Ração Premium Frango 15 kg")
        Product.objects.filter(pk=product.pk).update(stock_quantity=0)

        results = catalog.search_products("Ração Premium")

        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["stock_quantity"], 0)
        self.assertFalse(results[0]["is_available"])

    def test_busca_respeita_o_limite(self):
        self.assertEqual(len(catalog.search_products("", limit=2)), 2)

    def test_normalize_tolera_acentos_caixa_e_none(self):
        self.assertEqual(catalog.normalize("  Ração PREMIUM  "), "racao premium")
        self.assertEqual(catalog.normalize(None), "")

    def test_produto_inexistente_nao_e_inventado(self):
        self.assertEqual(catalog.search_products("produto que não existe"), [])
        self.assertIsNone(catalog.product_by_id(999999))


# ---------------------------------------------------------------------------
# RN02, RN04, RN05, RN07–RN12, RN19–RN20: validação das propostas
# ---------------------------------------------------------------------------


class ProposalValidationTests(RuleTestBase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed", stdout=StringIO())

    def test_rn07_campos_obrigatorios_do_agendamento(self):
        for field in ("tutor", "animal", "servico", "porte"):
            with self.subTest(field=field):
                data = booking_data()
                data.pop(field)
                result = self.prepare(
                    tipo="agendamento",
                    resumo="Banho para Mel.",
                    dados=data,
                    data=br(next_weekday(3)),
                    horario="10:00",
                )

                self.assertIn(field, result["erro"])
                self.assertEqual(self.conversation.drafts, [])

    def test_rn07_agendamento_exige_data_e_horario(self):
        result = self.prepare(
            tipo="agendamento",
            resumo="Banho para Mel.",
            dados=booking_data(),
        )

        self.assertIn("data", result["erro"])
        self.assertIn("horario", result["erro"])

    def test_rn02_placeholders_nao_contam_como_dado_preenchido(self):
        for placeholder in (
            "Não informado",
            "A definir",
            "Desconhecido",
            "Sem informação",
        ):
            with self.subTest(placeholder=placeholder):
                result = self.prepare(
                    **self.valid_booking(
                        dados=booking_data(tutor=placeholder)
                    )
                )

                self.assertIn("tutor", result["erro"])
                self.assertEqual(self.conversation.drafts, [])

    def test_rn04_aliases_de_porte_sao_normalizados(self):
        cases = {
            "P": "pequeno",
            "pequena": "pequeno",
            "small": "pequeno",
            "M": "médio",
            "media": "médio",
            "medium": "médio",
            "G": "grande",
            "large": "grande",
        }
        for raw, expected in cases.items():
            with self.subTest(raw=raw):
                result = self.prepare(
                    **self.valid_booking(dados=booking_data(porte=raw))
                )

                self.assertEqual(result["status"], "rascunho")
                self.assertEqual(self.conversation.draft.details["porte"], expected)

    def test_rn04_porte_invalido_e_recusado(self):
        result = self.prepare(
            **self.valid_booking(dados=booking_data(porte="gigante"))
        )

        self.assertIn("porte inválido", result["erro"])
        self.assertIsNone(self.conversation.draft)

    def test_rn09_hotel_recusa_porte_grande_em_todas_as_grafias(self):
        for raw in ("grande", "G", "large"):
            with self.subTest(raw=raw):
                result = self.prepare(
                    **self.valid_hotel(dados=hotel_data(porte=raw))
                )

                self.assertIn("porte grande", result["erro"])
                self.assertEqual(self.conversation.drafts, [])

    def test_rn09_hotel_aceita_pequeno_e_medio(self):
        for raw, expected in (
            ("pequeno", "pequeno"),
            ("P", "pequeno"),
            ("medio", "médio"),
            ("M", "médio"),
        ):
            with self.subTest(raw=raw):
                result = self.prepare(
                    **self.valid_hotel(dados=hotel_data(porte=raw))
                )

                self.assertEqual(result["status"], "rascunho")
                self.assertEqual(self.conversation.draft.details["porte"], expected)
                self.conversation.drafts.clear()

    def test_rn10_hotel_exige_tutor_animal_porte_comportamento_e_necessidades(self):
        for field in (
            "tutor",
            "animal",
            "porte",
            "comportamento",
            "necessidades_especiais",
        ):
            with self.subTest(field=field):
                data = hotel_data()
                data.pop(field)
                result = self.prepare(
                    **self.valid_hotel(dados=data)
                )

                self.assertIn(field, result["erro"])
                self.assertEqual(self.conversation.drafts, [])

    def test_rn11_hotel_exige_entrada_e_saida(self):
        for field in ("data", "data_fim"):
            with self.subTest(field=field):
                payload = self.valid_hotel()
                payload.pop(field)
                result = self.prepare(**payload)

                self.assertIn(field, result["erro"])
                self.assertEqual(self.conversation.drafts, [])

    def test_rn11_hotel_recusa_saida_igual_ou_anterior_a_entrada(self):
        day = next_weekday(3)
        for end in (day, day - timedelta(days=1)):
            with self.subTest(end=end):
                result = self.prepare(
                    **self.valid_hotel(data=br(day), data_fim=br(end))
                )

                self.assertIn("posterior", result["erro"])
                self.assertEqual(self.conversation.drafts, [])

    def test_rn11_hotel_recusa_entrada_e_saida_no_domingo(self):
        with patch("core.agent._now", return_value=at(FRIDAY, 7, 0)):
            for label, start, end in (
                ("entrada", SUNDAY, SUNDAY + timedelta(days=1)),
                ("saída", SATURDAY, SUNDAY),
            ):
                with self.subTest(data=label):
                    result = self.prepare(
                        **self.valid_hotel(data=br(start), data_fim=br(end))
                    )

                    self.assertIn("domingo", result["erro"])
                    self.assertIsNone(self.conversation.draft)

    def test_rn11_hotel_recusa_data_invalida_ou_sem_ano(self):
        for invalid in ("31/02/2027", "05/12"):
            with self.subTest(invalid=invalid):
                result = self.prepare(
                    **self.valid_hotel(data=invalid, data_fim=br(next_weekday(10)))
                )

                self.assertIn("inválidas", result["erro"])
                self.assertEqual(self.conversation.drafts, [])

    def test_rn11_hotel_calcula_as_diarias_pela_diferenca(self):
        day, end = hotel_dates(3)
        result = self.prepare(
            **self.valid_hotel(data=br(day), data_fim=br(end))
        )

        details = self.conversation.draft.details
        self.assertEqual(result["status"], "rascunho")
        self.assertEqual(details["diarias"], 3)
        self.assertEqual(details["data_inicio"], br(day))
        self.assertEqual(details["data_fim"], br(end))
        self.assertEqual(details["disponibilidade"], "a confirmar com atendente")

    def test_rn11_hotel_respeita_o_limite_de_um_ano(self):
        limit = date_limits()[1]
        result = self.prepare(
            **self.valid_hotel(
                data=br(limit),
                data_fim=br(limit + timedelta(days=1)),
            )
        )

        self.assertIn("limite de um ano", result["erro"])
        self.assertIsNone(self.conversation.draft)

    def test_rn12_valor_do_hotel_e_preservado_e_formatado(self):
        result = self.prepare(**self.valid_hotel(valor="360,00"))

        details = self.conversation.draft.details
        self.assertEqual(details["valor"], "R$ 360,00")
        self.assertEqual(self.conversation.draft.amount, Decimal("360.00"))
        self.assertIn("Valor: R$ 360,00", result["resumo_para_cliente"])

    def test_rn12_valor_do_hotel_e_calculado_quando_ausente(self):
        result = self.prepare(**self.valid_hotel())

        self.assertEqual(self.conversation.draft.amount, Decimal("360.00"))
        self.assertEqual(
            self.conversation.draft.details["valor"], "R$ 360,00"
        )
        self.assertIn("Valor: R$ 360,00", result["resumo_para_cliente"])

    def test_rn07_aceita_data_iso_e_brasileira(self):
        day = next_weekday(3)
        for value in (br(day), iso(day)):
            with self.subTest(value=value):
                result = self.prepare(
                    **self.valid_booking(data=value)
                )

                self.assertEqual(result["status"], "rascunho")
                self.assertEqual(self.conversation.draft.details["data"], br(day))
                self.conversation.drafts.clear()

    def test_rn07_recusa_data_sem_ano_ou_inexistente(self):
        for value in ("05/12", "31/02/2027", "2026-13-01", "amanhã"):
            with self.subTest(value=value):
                result = self.prepare(
                    **self.valid_booking(data=value)
                )

                self.assertIn("data inválida", result["erro"])
                self.assertIsNone(self.conversation.draft)

    def test_rn07_aceita_formatos_de_horario(self):
        cases = {"10:00": "10:00", "10h": "10:00", "10h30": "10:30", "10": "10:00"}
        for raw, expected in cases.items():
            with self.subTest(raw=raw):
                result = self.prepare(
                    **self.valid_booking(horario=raw)
                )

                self.assertEqual(result["status"], "rascunho")
                self.assertEqual(self.conversation.draft.details["horario"], expected)
                self.conversation.drafts.clear()

    def test_rn07_recusa_horario_invalido(self):
        for raw in ("de manhã", "25:00", "10:60"):
            with self.subTest(raw=raw):
                result = self.prepare(
                    **self.valid_booking(horario=raw)
                )

                self.assertIn("horário", result["erro"])
                self.assertIsNone(self.conversation.draft)

    def test_rn07_horario_vazio_conta_como_dado_faltante(self):
        result = self.prepare(**self.valid_booking(horario=""))

        self.assertIn("horario", result["erro"])
        self.assertIsNone(self.conversation.draft)

    def test_rn07_respeita_os_intervalos_de_funcionamento(self):
        accepted = ("08:00", "11:30", "13:30", "17:30")
        rejected = ("07:59", "11:31", "12:00", "13:29", "17:31", "18:00")

        with patch("core.agent._now", return_value=at(WEDNESDAY, 7, 0)):
            for raw in accepted:
                with self.subTest(accepted=raw):
                    result = self.prepare(
                        **self.valid_booking(data=br(WEDNESDAY), horario=raw)
                    )
                    self.assertEqual(result["status"], "rascunho")
                    self.conversation.drafts.clear()

            for raw in rejected:
                with self.subTest(rejected=raw):
                    result = self.prepare(
                        **self.valid_booking(data=br(WEDNESDAY), horario=raw)
                    )
                    self.assertIn("não atende", result["erro"])
                    self.assertIsNone(self.conversation.draft)

    def test_rn07_sabado_so_atende_pela_manha(self):
        with patch("core.agent._now", return_value=at(FRIDAY, 7, 0)):
            for raw in ("08:00", "11:30"):
                with self.subTest(accepted=raw):
                    result = self.prepare(
                        **self.valid_booking(data=br(SATURDAY), horario=raw)
                    )
                    self.assertEqual(result["status"], "rascunho")
                    self.conversation.drafts.clear()

            for raw in ("12:00", "13:30", "17:00"):
                with self.subTest(rejected=raw):
                    result = self.prepare(
                        **self.valid_booking(data=br(SATURDAY), horario=raw)
                    )
                    self.assertIn("não atende", result["erro"])
                    self.assertIsNone(self.conversation.draft)

    def test_rn07_domingo_nao_tem_atendimento(self):
        with patch("core.agent._now", return_value=at(SATURDAY, 7, 0)):
            result = self.prepare(
                **self.valid_booking(data=br(SUNDAY), horario="10:00")
            )

        self.assertIn("não atende domingo", result["erro"])
        self.assertIsNone(self.conversation.draft)

    def test_rn07_hoje_exige_horario_futuro(self):
        with patch("core.agent._now", return_value=at(WEDNESDAY, 12, 0)):
            for raw in ("11:59", "12:00"):
                with self.subTest(raw=raw):
                    result = self.prepare(
                        **self.valid_booking(data=br(WEDNESDAY), horario=raw)
                    )
                    self.assertIn("já passou", result["erro"])
                    self.assertIsNone(self.conversation.draft)

            result = self.prepare(
                **self.valid_booking(data=br(WEDNESDAY), horario="13:30")
            )
            self.assertEqual(result["status"], "rascunho")

    def test_rn07_data_passada_e_recusada(self):
        past = timezone.localdate() - timedelta(days=1)
        result = self.prepare(
            **self.valid_booking(data=br(past), horario="10:00")
        )

        self.assertIn("já passou", result["erro"])
        self.assertIsNone(self.conversation.draft)

    def test_rn07_data_acima_de_um_ano_e_recusada(self):
        beyond = date_limits()[1] + timedelta(days=1)
        result = self.prepare(
            **self.valid_booking(data=br(beyond), horario="10:00")
        )

        self.assertIn("limite de um ano", result["erro"])
        self.assertIsNone(self.conversation.draft)

    def test_rn08_resumo_do_agendamento_tem_todos_os_dados(self):
        result = self.prepare(**self.valid_booking(valor="50,00"))
        resumo = result["resumo_para_cliente"]

        for term in (
            "Tutor: Ana",
            "Animal: Mel",
            "Serviço: Banho",
            "Porte: pequeno",
            "Data:",
            "Horário: 10:00",
            "Valor: R$ 50,00",
        ):
            with self.subTest(term=term):
                self.assertIn(term, resumo)

        self.assertNotIn("{", resumo)
        self.assertNotIn("[", resumo)

    def test_rn07_produtos_nao_entram_em_agendamento_ou_reserva(self):
        items = [{"produto": "Ração", "quantidade": 1}]
        for payload in (
            self.valid_booking(dados=booking_data(itens=items)),
            self.valid_hotel(dados=hotel_data(itens=items)),
        ):
            with self.subTest(tipo=payload["tipo"]):
                result = self.prepare(**payload)

                self.assertIn("não inclua produtos", result["erro"])
                self.assertIn("pedido separado", result["erro"])
                self.assertEqual(self.conversation.drafts, [])

    def test_rn19_pedido_exige_tutor_e_itens(self):
        for field in ("tutor", "itens"):
            with self.subTest(field=field):
                data = order_data()
                data.pop(field)
                result = self.prepare(
                    **self.valid_order(dados=data)
                )

                self.assertIn(field, result["erro"])
                self.assertEqual(self.conversation.drafts, [])

    def test_rn19_pedido_aceita_varios_itens(self):
        items = [
            {"produto": "Ração", "quantidade": 1, "preco": "99,90"},
            {"produto": "Petisco", "quantidade": 2, "preco": "19,90"},
            {"produto": "Brinquedo", "quantidade": 1, "preco": "29,90"},
        ]
        result = self.prepare(
            **self.valid_order(
                dados=order_data(itens=items),
                valor="169,60",
            )
        )

        self.assertEqual(result["status"], "rascunho")
        self.assertEqual(self.conversation.draft.details["itens"], items)

    def test_rn20_resumo_do_pedido_e_texto_simples(self):
        result = self.prepare(
            **self.valid_order(
                dados=order_data(
                    itens=[
                        {
                            "produto": "Ração Premium 15 kg",
                            "quantidade": 2,
                            "preco": "189,90",
                        }
                    ]
                ),
                valor="379,80",
            )
        )
        resumo = result["resumo_para_cliente"]

        self.assertIn("Produto: Ração Premium 15 kg", resumo)
        self.assertIn("Quantidade: 2", resumo)
        self.assertIn("Preço: 189,90", resumo)
        self.assertIn("Valor: R$ 379,80", resumo)
        self.assertNotIn("{", resumo)
        self.assertNotIn("}", resumo)

    def test_tipo_de_operacao_invalido_e_recusado(self):
        result = self.prepare(tipo="venda", resumo="x", dados={})

        self.assertIn("tipo inválido", result["erro"])
        self.assertEqual(self.conversation.drafts, [])

    def test_resumo_vazio_e_recusado(self):
        result = self.prepare(
            tipo="agendamento",
            resumo="   ",
            dados=booking_data(),
            data=br(next_weekday(3)),
            horario="10:00",
        )

        self.assertIn("resumo", result["erro"])
        self.assertEqual(self.conversation.drafts, [])

    def test_valor_aceita_formatos_brasileiros(self):
        cases = {
            "50": Decimal("50.00"),
            "50,00": Decimal("50.00"),
            "R$ 1.234,56": Decimal("1234.56"),
            "1.234,56": Decimal("1234.56"),
            50: Decimal("50.00"),
        }
        for raw, expected in cases.items():
            with self.subTest(raw=raw):
                self.assertEqual(PetShopAgent._parse_amount(raw), expected)

    def test_valor_invalido_ou_negativo_e_ignorado(self):
        for raw in (None, True, "", "abc", -1, "-0,01"):
            with self.subTest(raw=raw):
                self.assertIsNone(PetShopAgent._parse_amount(raw))


# ---------------------------------------------------------------------------
# RN22–RN23, RN26–RN27: confirmação, registro e atendimento humano
# ---------------------------------------------------------------------------


class ConfirmationFlowTests(TestCase):
    def test_rn22_registra_somente_apos_resumo_e_confirmacao(self):
        brain = ProgrammedBrain(
            Turn(tool_calls=[booking_call()]),
            Turn(text="Posso registrar essa proposta?"),
            Turn(tool_calls=[ToolCall("registrar_proposta")]),
            Turn(text="Proposta registrada como pendente."),
        )
        agent = PetShopAgent(brain=brain)
        conversation = Conversation()

        first = agent.respond(conversation, "quero banho para a Mel")
        self.assertEqual(first.proposals, [])
        self.assertIsNotNone(conversation.draft)

        second = agent.respond(conversation, "sim, pode registrar")
        self.assertEqual(len(conversation.proposals), 1)
        self.assertEqual(conversation.proposals[0].kind, "agendamento")
        self.assertEqual(conversation.proposals[0].status, "pendente")
        self.assertEqual(second.proposals, conversation.proposals)

    def test_rn22_resumo_nao_apresentado_nao_pode_ser_confirmado(self):
        brain = ProgrammedBrain(
            Turn(tool_calls=[booking_call()]),
            Turn(text=""),
            Turn(tool_calls=[ToolCall("registrar_proposta")]),
            Turn(text="Ainda preciso apresentar o resumo."),
        )
        conversation = Conversation()
        PetShopAgent(brain=brain).respond(conversation, "quero banho")

        self.assertFalse(conversation.draft.presented)

        PetShopAgent(brain=brain).respond(conversation, "sim")

        self.assertEqual(conversation.proposals, [])
        self.assertIn(
            "ainda não foi apresentado",
            conversation.messages[-2]["result"]["erro"],
        )

    def test_rn22_preparar_e_registrar_no_mesmo_turno_e_bloqueado(self):
        brain = ProgrammedBrain(
            Turn(
                tool_calls=[
                    booking_call(),
                    ToolCall("registrar_proposta"),
                ]
            ),
            Turn(text="Preciso da sua confirmação."),
        )
        conversation = Conversation()

        PetShopAgent(brain=brain).respond(conversation, "quero banho")

        self.assertEqual(conversation.proposals, [])
        self.assertIn(
            "ainda não foi apresentado",
            conversation.messages[3]["result"]["erro"],
        )

    def test_rn22_confirmacao_negativa_ou_com_ressalva_nao_registra(self):
        for answer in (
            "não, quero mudar",
            "sim, mas troca o horário",
            "sim, quero 11h",
            "espera",
            "deixa pra lá",
        ):
            with self.subTest(answer=answer):
                brain = ProgrammedBrain(
                    Turn(tool_calls=[booking_call()]),
                    Turn(text="Posso registrar essa proposta?"),
                    Turn(tool_calls=[ToolCall("registrar_proposta")]),
                    Turn(text="Preciso de uma confirmação explícita."),
                )
                conversation = Conversation()
                agent = PetShopAgent(brain=brain)

                agent.respond(conversation, "quero banho")
                agent.respond(conversation, answer)

                self.assertEqual(conversation.proposals, [])
                self.assertIsNotNone(conversation.draft)
                self.assertIn(
                    "não é uma confirmação explícita",
                    conversation.messages[-2]["result"]["erro"],
                )

    def test_rn22_confirmacao_parcial_nao_registra_todas(self):
        brain = ProgrammedBrain(
            Turn(tool_calls=[booking_call(), hotel_call()]),
            Turn(text="Preparei banho e hotel. Posso registrar?"),
            Turn(tool_calls=[ToolCall("registrar_proposta")]),
            Turn(text="Confirma as duas propostas?"),
        )
        conversation = Conversation()
        agent = PetShopAgent(brain=brain)

        agent.respond(conversation, "banho e hotel")
        agent.respond(conversation, "só o banho, pode registrar")

        self.assertEqual(conversation.proposals, [])
        self.assertEqual(len(conversation.drafts), 2)
        self.assertIn(
            "apenas parte das propostas",
            conversation.messages[-2]["result"]["erro"],
        )

    def test_rn22_tres_operacoes_sao_apresentadas_com_total_e_registradas(self):
        brain = ProgrammedBrain(
            Turn(
                tool_calls=[
                    booking_call(valor="50,00"),
                    hotel_call(valor="360,00"),
                    order_call(valor="169,60"),
                ]
            ),
            Turn(text="Preparei as três propostas. Posso registrar?"),
            Turn(tool_calls=[ToolCall("registrar_proposta")]),
            Turn(text="As três propostas estão pendentes."),
        )
        conversation = Conversation()
        agent = PetShopAgent(brain=brain)

        first = agent.respond(conversation, "banho, hotel e ração")

        self.assertEqual(len(conversation.drafts), 3)
        self.assertIn("Total estimado: R$ 579,60", first.text)

        second = agent.respond(conversation, "sim, pode registrar as três")

        self.assertEqual(len(conversation.proposals), 3)
        self.assertEqual(
            {proposal.kind for proposal in conversation.proposals},
            {"agendamento", "reserva", "pedido"},
        )
        self.assertTrue(
            all(proposal.status == "pendente" for proposal in conversation.proposals)
        )
        self.assertEqual(conversation.drafts, [])
        self.assertEqual(len(second.proposals), 3)

    def test_rn22_total_nao_entra_em_pergunta_de_dados(self):
        brain = ProgrammedBrain(
            Turn(
                tool_calls=[
                    booking_call(valor="50,00"),
                    order_call(valor="169,60"),
                ]
            ),
            Turn(text="Qual é o porte do cão para o banho?"),
        )
        conversation = Conversation()

        reply = PetShopAgent(brain=brain).respond(
            conversation, "banho e ração"
        )

        self.assertNotIn("Total estimado", reply.text)

    def test_rn22_total_e_omitido_quando_falta_valor(self):
        brain = ProgrammedBrain(
            Turn(
                tool_calls=[
                    booking_call(valor="50,00"),
                    order_call(),
                ]
            ),
            Turn(text="Posso registrar as propostas?"),
        )
        conversation = Conversation()

        reply = PetShopAgent(brain=brain).respond(
            conversation, "banho e ração"
        )

        self.assertNotIn("Total estimado", reply.text)
        results = [
            message["result"]
            for message in conversation.messages
            if message.get("name") == "preparar_proposta"
        ]
        self.assertNotIn("total_estimado", results[-1])

    def test_rn23_falso_relato_de_registro_e_corrigido(self):
        brain = ProgrammedBrain(
            Turn(tool_calls=[booking_call()]),
            Turn(text="Posso registrar essa proposta?"),
            Turn(text="Sua proposta foi registrada como pendente."),
        )
        conversation = Conversation()
        agent = PetShopAgent(brain=brain)

        agent.respond(conversation, "quero banho")
        reply = agent.respond(conversation, "vai lá")

        self.assertEqual(conversation.proposals, [])
        self.assertIn("Correção: nenhuma proposta foi registrada", reply.text)

    def test_rn23_registro_sem_rascunho_retorna_erro(self):
        brain = ProgrammedBrain(
            Turn(tool_calls=[ToolCall("registrar_proposta")]),
            Turn(text="Não há proposta preparada."),
        )
        conversation = Conversation()

        PetShopAgent(brain=brain).respond(conversation, "sim")

        self.assertEqual(conversation.proposals, [])
        self.assertIn(
            "nenhuma proposta preparada",
            conversation.messages[-2]["result"]["erro"],
        )

    def test_rn26_reclamacao_encaminha_com_motivo(self):
        brain = ProgrammedBrain(
            Turn(
                tool_calls=[
                    ToolCall(
                        "encaminhar_para_atendente",
                        {"motivo": "reclamação sobre pedido atrasado"},
                    )
                ]
            ),
            Turn(text="Vou encaminhar sua reclamação."),
        )
        conversation = Conversation()

        PetShopAgent(brain=brain).respond(
            conversation, "meu pedido atrasou e ninguém responde"
        )

        proposal = conversation.proposals[0]
        self.assertEqual(proposal.kind, "atendimento_humano")
        self.assertIn("reclamação", proposal.details["motivo"])

    def test_rn27_atendimento_humano_descarta_rascunhos_e_nao_registra_banho(self):
        brain = ProgrammedBrain(
            Turn(tool_calls=[booking_call()]),
            Turn(text="Posso registrar essa proposta?"),
            Turn(
                tool_calls=[
                    ToolCall(
                        "encaminhar_para_atendente",
                        {"motivo": "cliente pediu atendimento humano"},
                    )
                ]
            ),
            Turn(text="Vou encaminhar você para um atendente."),
            Turn(tool_calls=[ToolCall("registrar_proposta")]),
            Turn(text="O rascunho já foi descartado."),
        )
        conversation = Conversation()
        agent = PetShopAgent(brain=brain)

        agent.respond(conversation, "quero banho")
        agent.respond(conversation, "quero falar com um atendente humano")

        self.assertEqual(conversation.drafts, [])
        self.assertEqual(conversation.proposals[0].kind, "atendimento_humano")

        agent.respond(conversation, "sim")

        kinds = [proposal.kind for proposal in conversation.proposals]
        self.assertEqual(kinds, ["atendimento_humano"])
        self.assertIn(
            "nenhuma proposta preparada",
            conversation.messages[-2]["result"]["erro"],
        )

    def test_rn27_motivo_vazio_nao_encaminha(self):
        brain = ProgrammedBrain(
            Turn(
                tool_calls=[
                    ToolCall("encaminhar_para_atendente", {"motivo": "  "})
                ]
            ),
            Turn(text="Preciso do motivo do encaminhamento."),
        )
        conversation = Conversation()

        PetShopAgent(brain=brain).respond(conversation, "me ajuda")

        self.assertEqual(conversation.proposals, [])
        self.assertIn(
            "motivo do encaminhamento é obrigatório",
            conversation.messages[-2]["result"]["erro"],
        )

    def test_rn22_descartar_rascunho_nao_registra_nada(self):
        brain = ProgrammedBrain(
            Turn(tool_calls=[booking_call(), order_call()]),
            Turn(text="Posso registrar as propostas?"),
            Turn(tool_calls=[ToolCall("descartar_rascunho")]),
            Turn(text="Rascunhos descartados."),
        )
        conversation = Conversation()
        agent = PetShopAgent(brain=brain)

        agent.respond(conversation, "banho e ração")
        agent.respond(conversation, "deixa pra lá")

        self.assertEqual(conversation.drafts, [])
        self.assertEqual(conversation.proposals, [])
        self.assertEqual(
            conversation.messages[-2]["result"]["status"], "descartado"
        )
        self.assertEqual(
            set(conversation.messages[-2]["result"]["tipos"]),
            {"agendamento", "pedido"},
        )

    def test_rn22_nova_proposta_do_mesmo_animal_substitui_a_pendente(self):
        day = next_weekday(3)
        brain = ProgrammedBrain(
            Turn(tool_calls=[booking_call(day=day, horario="10:00")]),
            Turn(text="Posso registrar?"),
            Turn(tool_calls=[ToolCall("registrar_proposta")]),
            Turn(text="Proposta pendente."),
            Turn(tool_calls=[booking_call(day=day, horario="11:00")]),
            Turn(text="Posso registrar?"),
            Turn(tool_calls=[ToolCall("registrar_proposta")]),
            Turn(text="Proposta pendente."),
        )
        conversation = Conversation()
        agent = PetShopAgent(brain=brain)

        agent.respond(conversation, "banho às 10h")
        agent.respond(conversation, "sim")
        agent.respond(conversation, "muda para 11h")
        agent.respond(conversation, "sim")

        first, second = conversation.proposals
        self.assertEqual(first.status, "substituida")
        self.assertEqual(second.status, "pendente")
        self.assertEqual(second.details["horario"], "11:00")

    def test_rn22_nova_proposta_de_outro_animal_nao_substitui(self):
        day = next_weekday(3)
        brain = ProgrammedBrain(
            Turn(tool_calls=[booking_call(day=day, horario="10:00")]),
            Turn(text="Posso registrar?"),
            Turn(tool_calls=[ToolCall("registrar_proposta")]),
            Turn(text="Proposta pendente."),
            Turn(
                tool_calls=[
                    booking_call(
                        day=day,
                        horario="11:00",
                        dados=booking_data(animal="Rex", porte="grande"),
                    )
                ]
            ),
            Turn(text="Posso registrar?"),
            Turn(tool_calls=[ToolCall("registrar_proposta")]),
            Turn(text="Proposta pendente."),
        )
        conversation = Conversation()
        agent = PetShopAgent(brain=brain)

        agent.respond(conversation, "banho para a Mel às 10h")
        agent.respond(conversation, "sim")
        agent.respond(conversation, "agora banho para o Rex às 11h")
        agent.respond(conversation, "sim")

        self.assertEqual(
            [proposal.status for proposal in conversation.proposals],
            ["pendente", "pendente"],
        )
        self.assertEqual(
            [proposal.details["animal"] for proposal in conversation.proposals],
            ["Mel", "Rex"],
        )

    def test_rn22_novo_pedido_nao_substitui_pedido_anterior(self):
        brain = ProgrammedBrain(
            Turn(tool_calls=[order_call()]),
            Turn(text="Posso registrar?"),
            Turn(tool_calls=[ToolCall("registrar_proposta")]),
            Turn(text="Proposta pendente."),
            Turn(
                tool_calls=[
                    order_call(
                        dados=order_data(
                            itens=[
                                {
                                    "produto": "Petisco Osso Sabor Frango",
                                    "quantidade": 2,
                                    "preco": "19,90",
                                }
                            ]
                        )
                    )
                ]
            ),
            Turn(text="Posso registrar?"),
            Turn(tool_calls=[ToolCall("registrar_proposta")]),
            Turn(text="Proposta pendente."),
        )
        conversation = Conversation()
        agent = PetShopAgent(brain=brain)

        agent.respond(conversation, "quero ração")
        agent.respond(conversation, "sim")
        agent.respond(conversation, "quero petisco também")
        agent.respond(conversation, "sim")

        self.assertEqual(
            [proposal.status for proposal in conversation.proposals],
            ["pendente", "pendente"],
        )

    def test_rn22_dois_agendamentos_do_mesmo_tipo_no_mesmo_turno_prevalece_o_ultimo(self):
        day = next_weekday(3)
        brain = ProgrammedBrain(
            Turn(
                tool_calls=[
                    booking_call(day=day, horario="10:00"),
                    booking_call(day=day, horario="11:00"),
                ]
            ),
            Turn(text="Posso registrar?"),
        )
        conversation = Conversation()

        PetShopAgent(brain=brain).respond(conversation, "banho às 11h")

        self.assertEqual(len(conversation.drafts), 1)
        self.assertEqual(conversation.draft.details["horario"], "11:00")

    def test_rn22_uma_proposta_de_cada_tipo_coexiste(self):
        brain = ProgrammedBrain(
            Turn(tool_calls=[hotel_call(), booking_call()]),
            Turn(text="Posso registrar as duas?"),
        )
        conversation = Conversation()

        PetShopAgent(brain=brain).respond(conversation, "hotel e banho")

        self.assertEqual(
            {draft.kind for draft in conversation.drafts},
            {"agendamento", "reserva"},
        )


# ---------------------------------------------------------------------------
# RN13, RN21, RN23–RN24: guardas contra dados não cadastrados
# ---------------------------------------------------------------------------


class UnsupportedClaimsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed", stdout=StringIO())

    def respond(self, text):
        brain = ProgrammedBrain(Turn(text=text))
        return PetShopAgent(brain=brain).respond(Conversation(), "mensagem")

    def test_rn21_formas_de_pagamento_sem_cadastro_sao_corrigidas(self):
        for text in (
            "Aceitamos Pix.",
            "Aceitamos cartão de crédito e débito.",
            "Aceitamos dinheiro.",
            "O pagamento pode ser por boleto.",
        ):
            with self.subTest(text=text):
                reply = self.respond(text)
                self.assertIn(
                    "Correção: não tenho o cadastro das formas de pagamento",
                    reply.text,
                )

    def test_rn13_afirmacao_de_vaga_sem_agenda_e_corrigida(self):
        for text in (
            "Temos vagas para o período.",
            "Há disponibilidade para porte pequeno.",
            "As vagas estão disponíveis.",
        ):
            with self.subTest(text=text):
                reply = self.respond(text)
                self.assertIn(
                    "Correção: o sistema não consulta a agenda", reply.text
                )

    def test_rn13_e_rn21_recebem_as_duas_correcoes(self):
        reply = self.respond("Aceitamos Pix e temos vagas.")

        self.assertIn("formas de pagamento", reply.text)
        self.assertIn("não consulta a agenda", reply.text)

    def test_rn13_aviso_verdadeiro_sobre_disponibilidade_nao_e_corrigido(self):
        text = (
            "A disponibilidade de vagas precisa ser confirmada por um "
            "atendente humano."
        )
        reply = self.respond(text)

        self.assertEqual(reply.text, text)

    def test_rn21_negativa_sobre_pagamento_nao_e_corrigida(self):
        text = (
            "Não tenho o cadastro das formas de pagamento; um atendente "
            "humano pode confirmar se aceitamos Pix."
        )
        reply = self.respond(text)

        self.assertEqual(reply.text, text)

    def test_rn24_produto_inexistente_nao_aparece_no_catalogo(self):
        self.assertEqual(catalog.search_products("creche para cachorro"), [])

    def test_rn18_pedido_acima_do_estoque_e_recusado(self):
        """O servidor recusa quantidade acima do estoque disponível."""
        agent = PetShopAgent(brain=ProgrammedBrain())
        conversation = Conversation()
        tools = agent._build_tools(conversation)

        result = tools["preparar_proposta"].func(
            tipo="pedido",
            resumo="Pedido acima do estoque.",
            dados=order_data(
                itens=[
                    {
                        "produto": "Ração Premium Frango 15 kg",
                        "quantidade": 999,
                        "preco": "189,90",
                    }
                ]
            ),
        )

        self.assertIn("estoque", result.get("erro", ""))
        self.assertIn("10", result.get("erro", ""))

    def test_rn09_servico_para_gato_e_recusado(self):
        """Espécie diferente de cão é recusada no agendamento e na reserva."""
        agent = PetShopAgent(brain=ProgrammedBrain())
        conversation = Conversation()
        tools = agent._build_tools(conversation)
        day, end = hotel_dates(3)

        cases = (
            {
                "tipo": "agendamento",
                "resumo": "Banho para a gata Mimi.",
                "dados": booking_data(animal="Mimi", especie="gato"),
                "data": br(day),
                "horario": "10:00",
            },
            {
                "tipo": "reserva",
                "resumo": "Hotel para a gata Mimi.",
                "dados": hotel_data(animal="Mimi", especie="gato"),
                "data": br(day),
                "data_fim": br(end),
            },
        )
        for payload in cases:
            with self.subTest(tipo=payload["tipo"]):
                result = tools["preparar_proposta"].func(**payload)

                self.assertIn("cães", result.get("erro", ""))
                self.assertEqual(conversation.drafts, [])

    def test_rn05_servico_fora_do_catalogo_e_recusado(self):
        """O campo ``servico`` é conferido contra o catálogo ativo."""
        agent = PetShopAgent(brain=ProgrammedBrain())
        conversation = Conversation()
        tools = agent._build_tools(conversation)
        day = next_weekday(3)

        result = tools["preparar_proposta"].func(
            tipo="agendamento",
            resumo="Creche para o Rex.",
            dados=booking_data(servico="Creche"),
            data=br(day),
            horario="10:00",
        )

        self.assertIn("catálogo", result.get("erro", ""))
        self.assertEqual(conversation.drafts, [])

    def test_rn19_pedido_sem_retirada_recebe_retirada_na_loja(self):
        """O servidor fixa a retirada: o pedido não tem opção de entrega."""
        agent = PetShopAgent(brain=ProgrammedBrain())
        conversation = Conversation()
        tools = agent._build_tools(conversation)

        data = order_data()
        data.pop("retirada")

        result = tools["preparar_proposta"].func(
            tipo="pedido",
            resumo="Pedido da Ana.",
            dados=data,
        )

        self.assertEqual(result["detalhes"]["retirada"], "na loja")
        self.assertNotIn("retirada_ou_entrega", result["detalhes"])
        self.assertNotIn("taxa de entrega", result["resumo_para_cliente"])

    def test_rn12_valor_do_hotel_medio_e_calculado_quando_ausente(self):
        """O servidor calcula diária do porte × diárias quando falta o valor."""
        agent = PetShopAgent(brain=ProgrammedBrain())
        conversation = Conversation()
        tools = agent._build_tools(conversation)
        day, end = hotel_dates(3)

        result = tools["preparar_proposta"].func(
            tipo="reserva",
            resumo="Hotel para Mel.",
            dados=hotel_data(porte="médio"),
            data=br(day),
            data_fim=br(end),
        )

        self.assertEqual(result.get("detalhes", {}).get("valor"), "R$ 450,00")

    def test_rn23_falso_relato_sem_rascunho_e_corrigido(self):
        """A guarda corrige o falso relato mesmo sem rascunho aberto."""
        brain = ProgrammedBrain(Turn(text="Seu agendamento foi confirmado."))
        reply = PetShopAgent(brain=brain).respond(
            Conversation(), "quero banho"
        )

        self.assertIn("Correção", reply.text)

    def test_rn02_dois_caes_na_mesma_proposta_sao_separados(self):
        """``animal`` com mais de um nome é recusado para exigir uma proposta por cão."""
        agent = PetShopAgent(brain=ProgrammedBrain())
        conversation = Conversation()
        tools = agent._build_tools(conversation)
        day = next_weekday(3)

        result = tools["preparar_proposta"].func(
            tipo="agendamento",
            resumo="Banho para Mel e Rex.",
            dados=booking_data(animal="Mel e Rex"),
            data=br(day),
            horario="10:00",
        )

        self.assertIn("um animal por proposta", result.get("erro", ""))
        self.assertEqual(conversation.drafts, [])

    def test_rn22_texto_generico_nao_marca_resumo_apresentado(self):
        """Só a pergunta de confirmação marca o rascunho como apresentado."""
        brain = ProgrammedBrain(
            Turn(tool_calls=[booking_call()]),
            Turn(text="Um instante, por favor."),
            Turn(tool_calls=[ToolCall("registrar_proposta")]),
            Turn(text="Proposta registrada como pendente."),
        )
        conversation = Conversation()
        agent = PetShopAgent(brain=brain)

        agent.respond(conversation, "quero banho")
        agent.respond(conversation, "sim")

        self.assertEqual(conversation.proposals, [])


# ---------------------------------------------------------------------------
# Internos do agente, formatação, modelos e console
# ---------------------------------------------------------------------------


class AgentInternalTests(SimpleTestCase):
    def test_build_tools_expoe_todas_as_capacidades(self):
        agent = PetShopAgent(brain=ProgrammedBrain())
        tools = agent._build_tools(Conversation())

        self.assertEqual(
            set(tools),
            {
                "consultar_servicos",
                "consultar_produtos",
                "consultar_hotel",
                "consultar_data_hora",
                "preparar_proposta",
                "registrar_proposta",
                "descartar_rascunho",
                "encaminhar_para_atendente",
            },
        )

    def test_esquema_de_preparar_proposta_exige_tipo_resumo_e_dados(self):
        agent = PetShopAgent(brain=ProgrammedBrain())
        tool = agent._build_tools(Conversation())["preparar_proposta"]

        self.assertEqual(
            tool.parameters["required"], ["tipo", "resumo", "dados"]
        )
        self.assertEqual(
            set(tool.parameters["properties"]["tipo"]["enum"]),
            set(OPERATION_KINDS),
        )

    def test_esquema_de_encaminhamento_exige_motivo(self):
        agent = PetShopAgent(brain=ProgrammedBrain())
        tool = agent._build_tools(Conversation())[
            "encaminhar_para_atendente"
        ]

        self.assertEqual(tool.parameters["required"], ["motivo"])

    def test_argumentos_invalidos_viram_erro_para_o_modelo(self):
        brain = ProgrammedBrain(
            Turn(tool_calls=[ToolCall("preparar_proposta", {})]),
            Turn(text="Faltaram dados."),
        )
        conversation = Conversation()

        PetShopAgent(brain=brain).respond(conversation, "quero banho")

        self.assertIn(
            "argumentos inválidos",
            conversation.messages[-2]["result"]["erro"],
        )

    def test_ferramenta_desconhecida_nao_derruba_o_agente(self):
        brain = ProgrammedBrain(
            Turn(tool_calls=[ToolCall("consultar_estoque", {})]),
            Turn(text="Vou verificar."),
        )
        conversation = Conversation()

        reply = PetShopAgent(brain=brain).respond(conversation, "tem ração?")

        self.assertEqual(reply.text, "Vou verificar.")
        self.assertIn(
            "desconhecida", conversation.messages[-2]["result"]["erro"]
        )

    def test_resposta_vazia_usa_texto_de_fallback(self):
        brain = ProgrammedBrain(Turn(text="   "))

        reply = PetShopAgent(brain=brain).respond(Conversation(), "oi")

        self.assertEqual(reply.text, FALLBACK_TEXT)

    def test_limite_de_rodadas_de_ferramentas(self):
        calls = [
            Turn(tool_calls=[ToolCall("consultar_hotel")])
            for _ in range(MAX_TOOL_ROUNDS + 2)
        ]
        conversation = Conversation()

        reply = PetShopAgent(brain=ProgrammedBrain(*calls)).respond(
            conversation, "oi"
        )

        self.assertIn("atendente humano", reply.text)
        tool_messages = [
            message for message in conversation.messages if message["role"] == "tool"
        ]
        self.assertEqual(len(tool_messages), MAX_TOOL_ROUNDS)

    def test_conversation_reset_limpa_tudo(self):
        conversation = Conversation()
        conversation.messages.append({"role": "user", "text": "oi"})
        conversation.proposals.append(
            # Um objeto simples basta para conferir a limpeza da lista.
            object()
        )
        conversation.drafts.append(object())
        conversation.prepared_count = 3

        conversation.reset()

        self.assertEqual(conversation.messages, [])
        self.assertEqual(conversation.proposals, [])
        self.assertEqual(conversation.drafts, [])
        self.assertEqual(conversation.prepared_count, 0)

    def test_limites_de_data_incluem_hoje_e_um_ano(self):
        today, limit = date_limits(date(2026, 12, 1))

        self.assertEqual(today, date(2026, 12, 1))
        self.assertEqual(limit, date(2027, 12, 1))

    def test_um_ano_depois_trata_29_de_fevereiro(self):
        self.assertEqual(one_year_later(date(2028, 2, 29)), date(2029, 2, 28))

    def test_parse_date_aceita_formatos_conhecidos(self):
        self.assertEqual(
            PetShopAgent._parse_date("02/12/2026"), date(2026, 12, 2)
        )
        self.assertEqual(
            PetShopAgent._parse_date("2026-12-02"), date(2026, 12, 2)
        )
        self.assertIsNone(PetShopAgent._parse_date("02/12"))
        self.assertIsNone(PetShopAgent._parse_date("31/02/2027"))
        self.assertIsNone(PetShopAgent._parse_date(None))

    def test_parse_time_aceita_formatos_conhecidos(self):
        cases = {
            "10:00": "10:00:00",
            "10:00:30": "10:00:30",
            "10h": "10:00:00",
            "10h30": "10:30:00",
            "10": "10:00:00",
        }
        for raw, expected in cases.items():
            with self.subTest(raw=raw):
                parsed = PetShopAgent._parse_time(raw)
                self.assertEqual(str(parsed), expected)
        self.assertIsNone(PetShopAgent._parse_time("de manhã"))
        self.assertIsNone(PetShopAgent._parse_time("25:00"))

    def test_normalize_size_reconhece_aliases(self):
        self.assertEqual(PetShopAgent._normalize_size("P"), "pequeno")
        self.assertEqual(PetShopAgent._normalize_size("média"), "médio")
        self.assertEqual(PetShopAgent._normalize_size("Large"), "grande")
        self.assertIsNone(PetShopAgent._normalize_size("gigante"))

    def test_filled_reconhece_placeholders_e_estruturas_vazias(self):
        for value in (
            None,
            "",
            "   ",
            "Não informado",
            "A definir",
            "Desconhecido",
            [],
            {},
        ):
            with self.subTest(value=value):
                self.assertFalse(PetShopAgent._filled(value))

        for value in ("Ana", 0, 1, ["item"], {"tutor": "Ana"}):
            with self.subTest(value=value):
                self.assertTrue(PetShopAgent._filled(value))

    def test_is_confirmation_aceita_formas_naturais(self):
        for text in (
            "sim",
            "sim, por favor",
            "confirmo",
            "pode registrar",
            "pode confirmar",
            "pode reservar",
            "fechou",
            "tá bom",
            "bora",
            "manda ver",
            "com certeza",
            "isso mesmo",
            "pode ser",
        ):
            with self.subTest(text=text):
                self.assertTrue(PetShopAgent._is_confirmation(text))

    def test_is_confirmation_recusa_negativas_e_ressalvas(self):
        for text in (
            "",
            "não",
            "não, quero mudar",
            "espera",
            "deixa pra lá",
            "sim, mas troca o horário",
            "sim, quero 11h",
            "acho que sim",
            "quanto custa?",
        ):
            with self.subTest(text=text):
                self.assertFalse(PetShopAgent._is_confirmation(text))

    def test_claims_registration_ignora_negacao(self):
        agent = PetShopAgent(brain=ProgrammedBrain())

        self.assertTrue(agent._claims_registration("A proposta foi registrada."))
        self.assertTrue(agent._claims_registration("Registrei sua proposta."))
        self.assertFalse(
            agent._claims_registration("A proposta não foi registrada.")
        )
        self.assertFalse(
            agent._claims_registration("Ainda não foi registrada a proposta.")
        )

    def test_guard_unsupported_claims_nao_altera_texto_verdadeiro(self):
        text = "Preciso confirmar as formas de pagamento com um atendente."

        self.assertEqual(
            PetShopAgent._guard_unsupported_claims(text), text
        )


class FormattingTests(SimpleTestCase):
    def test_format_brl(self):
        self.assertEqual(format_brl(0), "R$ 0,00")
        self.assertEqual(format_brl("50"), "R$ 50,00")
        self.assertEqual(format_brl(Decimal("1234.56")), "R$ 1.234,56")

    def test_as_text_de_agendamento(self):
        text = as_text(
            {
                "tutor": "Ana",
                "animal": "Mel",
                "servico": "Banho",
                "porte": "pequeno",
                "data": "02/12/2026",
                "horario": "10:00",
                "valor": "R$ 50,00",
            }
        )

        self.assertIn("Tutor: Ana", text)
        self.assertIn("Data: 02/12/2026", text)
        self.assertIn("Horário: 10:00", text)
        self.assertIn("Valor: R$ 50,00", text)
        self.assertNotIn("{", text)
        self.assertNotIn("[", text)

    def test_as_text_de_pedido_com_itens(self):
        text = as_text(
            {
                "tutor": "Ana",
                "itens": [
                    {
                        "produto": "Ração Premium 15 kg",
                        "quantidade": 2,
                        "preco": "189,90",
                    }
                ],
            }
        )

        self.assertIn("Itens:", text)
        self.assertIn("Produto: Ração Premium 15 kg", text)
        self.assertIn("Quantidade: 2", text)
        self.assertNotIn("{", text)
        self.assertNotIn("}", text)

    def test_format_details_ignora_valores_vazios(self):
        lines = format_details(
            {"tutor": "Ana", "animal": "", "porte": None, "itens": []}
        )

        self.assertEqual(lines, ["    - Tutor: Ana"])

    def test_inline_formata_dicionario_e_lista(self):
        self.assertEqual(
            inline({"produto": "Ração", "quantidade": 2}),
            "Produto: Ração; Quantidade: 2",
        )
        self.assertEqual(inline(["a", "b"]), "a; b")

    def test_label_tem_rotulo_amigavel(self):
        self.assertEqual(label("data_inicio"), "Data de entrada")
        self.assertEqual(label("campo_novo"), "Campo novo")


class ModelConstraintTests(TestCase):
    def setUp(self):
        self.category = ProductCategory.objects.create(name="Testes")
        self.service = Service.objects.create(
            name="Banho teste",
            service_type=Service.ServiceType.BATH,
        )

    def test_categoria_de_produto_e_unica(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            ProductCategory.objects.create(name="Testes")

    def test_nome_de_servico_e_unico(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Service.objects.create(
                name="Banho teste",
                service_type=Service.ServiceType.BATH,
            )

    def test_nome_de_adicional_e_unico(self):
        ServiceAddOn.objects.create(name="Hidratação teste", price=Decimal("10"))

        with self.assertRaises(IntegrityError), transaction.atomic():
            ServiceAddOn.objects.create(
                name="Hidratação teste", price=Decimal("20")
            )

    def test_preco_negativo_de_servico_e_rejeitado(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            ServicePrice.objects.create(
                service=self.service,
                pet_size=PetSize.SMALL,
                price=Decimal("-0.01"),
            )

    def test_preco_negativo_de_adicional_e_rejeitado(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            ServiceAddOn.objects.create(
                name="Adicional negativo", price=Decimal("-0.01")
            )

    def test_diaria_negativa_e_rejeitada(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            HotelRate.objects.create(
                pet_size=HotelSize.SMALL, daily_price=Decimal("-0.01")
            )

    def test_diaria_inativa_permite_novo_valor_ativo(self):
        HotelRate.objects.create(
            pet_size=HotelSize.SMALL,
            daily_price=Decimal("100.00"),
            is_active=False,
        )
        HotelRate.objects.create(
            pet_size=HotelSize.SMALL,
            daily_price=Decimal("120.00"),
            is_active=True,
        )

        self.assertEqual(
            HotelRate.objects.filter(pet_size=HotelSize.SMALL, is_active=True).count(),
            1,
        )

    def test_produto_nasce_sem_estoque_e_indisponivel(self):
        product = Product.objects.create(
            category=self.category,
            name="Produto sem estoque",
            price=Decimal("10.00"),
        )

        self.assertEqual(product.stock_quantity, 0)
        self.assertFalse(product.is_available)


class ConsoleFormattingTests(SimpleTestCase):
    def test_format_reply_mostra_propostas_pendentes(self):
        from .agent import Proposal

        reply = SimpleNamespace(
            text="Resumo.",
            proposals=[
                Proposal(
                    id=1,
                    kind="reserva",
                    summary="Hotel para Mel.",
                    details={"porte": "pequeno", "diarias": 2},
                )
            ],
        )

        rendered = format_reply(reply)

        self.assertIn("Atendente: Resumo.", rendered)
        self.assertIn("[proposta #1 - reserva - pendente]", rendered)
        self.assertIn("Porte: pequeno", rendered)
        self.assertIn("Confirmação pendente de um atendente humano.", rendered)
