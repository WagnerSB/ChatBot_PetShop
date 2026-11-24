"""Núcleo do agente de atendimento, independente do canal de conversa.

O agente interpreta mensagens em linguagem natural, consulta o catálogo pelas
ferramentas e registra **propostas**. Antes de registrar, prepara um rascunho,
apresenta o resumo e exige confirmação explícita do cliente; datas passadas são
recusadas. Nenhum agendamento, reserva ou pedido é efetivado aqui: a proposta
fica pendente de aprovação humana, conforme as regras de negócio (RN22 e RN23
de `docs/regras_negocio_pet_shop.md`).

Os canais (`core.channels`) apenas enviam a mensagem do cliente para
`PetShopAgent.respond` e apresentam a resposta. Trocar o canal não exige mudar
o agente.
"""

import re
from dataclasses import dataclass, field
from datetime import datetime
from functools import partial
from typing import Any, Callable, Protocol

from django.conf import settings
from django.utils import timezone

from . import catalog
from .formatting import as_text


# Operações que passam pelo fluxo de rascunho + confirmação explícita.
OPERATION_KINDS = ("agendamento", "reserva", "pedido")

MAX_TOOL_ROUNDS = 6

# Agendamentos e reservas são aceitos de hoje até um ano à frente.
MAX_ADVANCE_YEARS = 1

WEEKDAYS = (
    "segunda-feira",
    "terça-feira",
    "quarta-feira",
    "quinta-feira",
    "sexta-feira",
    "sábado",
    "domingo",
)

DATE_FORMATS = ("%Y-%m-%d", "%d/%m/%Y")
TIME_FORMATS = ("%H:%M", "%H:%M:%S", "%H")


def _now():
    """Agora no fuso do projeto; centralizado para permitir testes."""
    return timezone.localtime()


def one_year_later(day):
    """Mesmo dia do ano seguinte; 29/02 vira 28/02 quando necessário."""
    try:
        return day.replace(year=day.year + MAX_ADVANCE_YEARS)
    except ValueError:
        return day.replace(year=day.year + MAX_ADVANCE_YEARS, day=28)


def date_limits(today=None):
    """Primeira e última data aceitas para agendamento ou reserva."""
    start = today or _now().date()
    return start, one_year_later(start)


SIZE_ALIASES = {
    "pequeno": "pequeno",
    "pequena": "pequeno",
    "small": "pequeno",
    "p": "pequeno",
    "medio": "médio",
    "media": "médio",
    "medium": "médio",
    "m": "médio",
    "grande": "grande",
    "large": "grande",
    "g": "grande",
}

REQUIRED_PROPOSAL_FIELDS = {
    "agendamento": ("tutor", "animal", "servico", "porte"),
    "reserva": ("tutor", "animal", "porte"),
    "pedido": ("tutor", "itens"),
}

# A confirmação é verificada na última mensagem do cliente, e não apenas no
# prompt: o modelo não consegue registrar uma proposta sem uma resposta
# afirmativa posterior ao resumo.
NEGATIVE_CONFIRMATION = re.compile(
    r"\b(nao|nunca|jamais|espera|esperar|cancela|cancelar|deixa|mudar|"
    r"corrigir|errado)\b"
)
CONFIRMATION_PATTERNS = (
    re.compile(
        r"^(sim|confirmo|confirmado|confirmamos|ok|okay|claro|fechado|"
        r"beleza|certo|isso|exato|perfeito|aceito|vamos|"
        r"quero (sim|isso|esse|essa)|"
        r"pode (registrar|agendar|reservar|fazer|prosseguir|seguir|ser)|"
        r"vou querer (a|o|esse|essa|isso|sim|ele|ela)|"
        r"sim,? por favor)\b"
    ),
    re.compile(
        r"\b(confirmo|confirmado|confirmamos|"
        r"pode (registrar|agendar|reservar|fazer|prosseguir|seguir)|"
        r"isso mesmo|esta certo|com certeza|"
        r"por favor,? (sim|pode|registre|agende|reserve))\b"
    ),
)

# Limite por chamada ao Gemini; evita travar a apresentação se a rede falhar.
REQUEST_TIMEOUT_MS = 30_000

FALLBACK_TEXT = (
    "Desculpe, não consegui concluir essa consulta agora. "
    "Pode reformular a pergunta? Se preferir, posso encaminhar você para um "
    "atendente."
)

SYSTEM_PROMPT = """Você é o atendente virtual de um pet shop. Atende tutores por
texto, em português do Brasil, com linguagem cordial, simples e objetiva.

A data de hoje é informada no final destas instruções. Use essa data para
interpretar "hoje", "amanhã", dias da semana e para recusar datas passadas.

O que o pet shop oferece:
- Banho, tosa e banho e tosa para cães, com preço por porte (pequeno, médio, grande) e adicionais como hidratação e corte de unhas;
- Hotel somente para cães de porte pequeno e médio, cobrado por diária;
- Venda de produtos (rações, petiscos, brinquedos, roupas, higiene e outros), inclusive produtos para gatos e outros pets.

Regras de atendimento:
1. Entenda todas as intenções da mensagem e trate cada uma separadamente. Se o
   cliente pedir banho e também ração, responda aos dois assuntos, mas conduza
   uma operação por vez: confirme e registre uma proposta antes de preparar a
   seguinte. Não ignore nenhuma intenção. Quando o banho fizer parte da
   hospedagem, inclua-o na mesma proposta de reserva; para vários produtos,
   prepare um único pedido com todos os itens.
2. Consulte as ferramentas antes de informar qualquer preço, descrição,
   estoque ou diária. Nunca invente valores, produtos, disponibilidade, datas,
   vacinas ou serviços que não estejam nos dados retornados.
3. Não repita perguntas já respondidas. Leve em conta os dados que o cliente já
   forneceu na conversa e peça apenas o que ainda falta.
4. Antes de preparar uma proposta, confirme os dados essenciais:
   - Agendamento: tutor, animal, serviço, porte, data e horário;
   - Reserva de hotel: tutor, animal, porte, data de entrada e data de saída;
   - Pedido: tutor, itens, quantidade e forma de retirada ou entrega.
   Pergunte o que faltar, de forma curta, em vez de supor.
5. Os serviços de banho, tosa e hotel são exclusivos para cães. Não ofereça
   esses serviços para gatos. Produtos para gatos podem ser vendidos.
6. O preço de banho e tosa depende apenas do porte do cão. Não pergunte raça,
   pelagem ou espécie para calcular o valor.
7. Para o hotel, cães de porte grande não são aceitos: informe isso com
   educação. A disponibilidade de vagas será confirmada por um atendente.
8. Datas e horários: use `consultar_data_hora` quando precisar da data ou da
   hora atuais; não deduza o relógio. Toda data precisa ter dia, mês e ano. São
   aceitas datas de hoje até um ano depois de hoje: recuse datas passadas e
   datas acima desse limite, informando o limite ao cliente. Quando a data for
   hoje, o horário também precisa ser futuro: recuse horários que já passaram e
   sugira um horário depois do atual. Se ele disser apenas "20 de novembro",
   pergunte o ano. Nas respostas ao cliente e nos campos data, data_inicio e
   data_fim use sempre o formato dd/mm/aaaa (por exemplo 05/12/2026) e o
   horário no formato HH:MM. Para o hotel, calcule as diárias pela diferença
   entre a entrada e a saída. O horário de funcionamento é das 08:00 às 11:30 e 13:30 até às 17:30 de segunda a sexta e no sábado apenas o horário da manhã; não agende fora desse horário.

Fluxo obrigatório de confirmação:
9. Você apenas PROPÕE. Nenhum agendamento, reserva ou pedido é efetivado sem a
   confirmação explícita do cliente e a aprovação de um atendente humano.
10. Para cada operação, siga esta ordem:
    a) consulte os dados e valores nas ferramentas;
    b) chame `preparar_proposta` com o resumo e os dados completos;
    c) apresente ao cliente o resumo completo, em texto simples (use o campo
       `resumo_para_cliente` devolvido pela ferramenta), com serviço ou produto,
       animal, tutor, data, horário (quando houver) e valor estimado, e
       pergunte de forma clara: "Posso registrar essa proposta?";
    d) espere a resposta do cliente na próxima mensagem;
    e) somente se o cliente responder com uma confirmação explícita (por
       exemplo "sim", "confirmo", "pode registrar", "pode agendar", "pode
       reservar" ou "fechado"), chame `registrar_proposta`;
    f) depois de registrar, diga que a proposta está pendente de aprovação de
       um atendente humano. Nunca afirme que o agendamento, a reserva ou o
       pedido foi confirmado ou concluído.
11. `registrar_proposta` não recebe argumentos: ela registra o rascunho
    preparado. Nunca chame `preparar_proposta` e `registrar_proposta` na mesma
    mensagem, nem registre uma proposta no mesmo turno em que apresentou o
    resumo. Sem uma resposta afirmativa do cliente, a proposta não deve ser
    registrada.
12. Se o cliente mudar qualquer dado depois do resumo, prepare uma nova proposta
    com os dados corrigidos e peça confirmação outra vez. Se já houver uma
    proposta registrada, avise que a nova a substitui e que a anterior não foi
    aprovada.
13. Se o cliente desistir ou mudar para outra operação, use
    `descartar_rascunho` antes de preparar a nova proposta. Se disser "não",
    "espera", "quero mudar" ou pedir outra coisa, não registre a proposta:
    ajuste o que ele pediu e apresente o novo resumo.
14. Informe o preço estimado antes de pedir a confirmação e lembre que o
    orçamento final pode depender de avaliação presencial quando houver
    características que alterem o valor.
15. Se faltar uma informação no catálogo, diga que precisa confirmar com um
    atendente humano e use `encaminhar_para_atendente`.
16. Se o cliente pedir atendimento humano, reclamar ou relatar problema com
    pedido, use `encaminhar_para_atendente` e avise que a conversa será
    encaminhada.
17. Assuntos fora do pet shop: responda brevemente ou encaminhe ao atendente. Se não fizer sentido (não for uma conversa de pet shop ou similar), diga que não pode ajudar e pergunte se quer falar com um atendente humano.

Formato: respostas curtas, em texto corrido, sem tabelas e sem markdown.
Escreva valores como "R$ 70,00" e datas como "05/12/2026". Nunca responda em
JSON, com chaves, colchetes ou listas de objetos. Ao listar produtos, serviços
ou itens, escreva uma linha por item, por exemplo: "Ração Premium 15 kg - 2
unidades - R$ 189,90". Não repita o catálogo inteiro; ofereça apenas o que
responde à pergunta. Não use emojis."""


class AgentUnavailable(RuntimeError):
    """Falha ao falar com o provedor de IA (chave ausente, rede, cota)."""


@dataclass(frozen=True)
class ToolCall:
    name: str
    args: dict[str, Any] = field(default_factory=dict)


@dataclass
class Turn:
    """Uma resposta do modelo: texto e/ou pedidos de ferramenta."""

    text: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    # Conteúdo original do provedor. Precisa ser devolvido intacto no histórico:
    # modelos Gemini 3 assinam as chamadas de ferramenta (`thought_signature`) e
    # rejeitam a requisição se a assinatura for perdida.
    raw: Any = None


@dataclass(frozen=True)
class Proposal:
    id: int
    kind: str
    summary: str
    details: dict[str, Any] = field(default_factory=dict)
    status: str = "pendente"


@dataclass
class ProposalDraft:
    """Rascunho apresentado ao cliente, ainda sem valor de proposta."""

    kind: str
    summary: str
    details: dict[str, Any] = field(default_factory=dict)
    user_count: int = 0
    presented: bool = False


@dataclass
class Conversation:
    """Histórico neutro de uma conversa, reaproveitável por qualquer canal."""

    messages: list[dict[str, Any]] = field(default_factory=list)
    proposals: list[Proposal] = field(default_factory=list)
    draft: ProposalDraft | None = None

    @property
    def user_count(self) -> int:
        return sum(1 for message in self.messages if message["role"] == "user")

    def reset(self):
        self.messages.clear()
        self.proposals.clear()
        self.draft = None


@dataclass
class AgentReply:
    text: str
    proposals: list[Proposal] = field(default_factory=list)


class Brain(Protocol):
    """Interface mínima do provedor de IA, substituível em testes."""

    def complete(
        self,
        messages: list[dict[str, Any]],
        system_prompt: str,
        tools: dict[str, "Tool"],
    ) -> Turn: ...


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    parameters: dict[str, Any]
    func: Callable[..., Any]


class PetShopAgent:
    def __init__(self, brain: Brain | None = None, system_prompt: str = SYSTEM_PROMPT):
        self.brain = brain if brain is not None else GeminiBrain()
        self.system_prompt = system_prompt

    def respond(self, conversation: Conversation, message: str) -> AgentReply:
        conversation.messages.append({"role": "user", "text": message})
        tools = self._build_tools(conversation)
        system_prompt = self._system_prompt()
        first_new_proposal = len(conversation.proposals)

        for _ in range(MAX_TOOL_ROUNDS):
            turn = self.brain.complete(
                conversation.messages, system_prompt, tools
            )

            if not turn.tool_calls:
                text = turn.text.strip() or FALLBACK_TEXT
                if turn.text.strip() and conversation.draft is not None:
                    conversation.draft.presented = True
                conversation.messages.append(
                    {"role": "model", "text": text, "raw": turn.raw}
                )
                return AgentReply(
                    text=text,
                    proposals=conversation.proposals[first_new_proposal:],
                )

            conversation.messages.append(
                {
                    "role": "model",
                    "text": turn.text.strip(),
                    "tool_calls": [
                        {"name": call.name, "args": call.args}
                        for call in turn.tool_calls
                    ],
                    "raw": turn.raw,
                }
            )
            for call in turn.tool_calls:
                conversation.messages.append(
                    {
                        "role": "tool",
                        "name": call.name,
                        "result": self._execute(tools, call),
                    }
                )

        text = (
            "Preciso confirmar alguns detalhes com um atendente humano antes de "
            "seguir. Já registrei a solicitação para a equipe continuar o "
            "atendimento."
        )
        conversation.messages.append({"role": "model", "text": text})
        return AgentReply(
            text=text,
            proposals=conversation.proposals[first_new_proposal:],
        )

    def _execute(self, tools: dict[str, Tool], call: ToolCall):
        tool = tools.get(call.name)
        if tool is None:
            return {"erro": f"ferramenta desconhecida: {call.name}"}
        try:
            return tool.func(**call.args)
        except TypeError as exc:
            return {"erro": f"argumentos inválidos: {exc}"}
        except Exception as exc:  # a falha vira dado para o modelo, não exceção
            return {"erro": f"falha ao executar {call.name}: {exc}"}

    def _system_prompt(self) -> str:
        now = _now()
        today, limit = date_limits(now.date())
        weekday = WEEKDAYS[today.weekday()]
        return (
            f"{self.system_prompt}\n\n"
            f"Agora: {today:%d/%m/%Y}, {now:%H:%M} ({weekday}), fuso "
            f"{settings.TIME_ZONE}. Datas aceitas para agendamento e reserva: de "
            f"{today:%d/%m/%Y} até {limit:%d/%m/%Y} (no máximo um ano à frente). "
            f"Se a data for hoje, o horário precisa ser depois de {now:%H:%M}. "
            "Toda data e horário propostos devem estar nesse intervalo."
        )

    def _build_tools(self, conversation: Conversation) -> dict[str, Tool]:
        tools = [
            Tool(
                name="consultar_servicos",
                description=(
                    "Lista os serviços de banho e tosa ativos, com preço por "
                    "porte e adicionais disponíveis."
                ),
                parameters={"type": "object", "properties": {}},
                func=catalog.list_services,
            ),
            Tool(
                name="consultar_produtos",
                description=(
                    "Busca produtos ativos do catálogo por texto livre "
                    "(nome, marca, sabor, indicação ou categoria). Devolve "
                    "preço, estoque e disponibilidade."
                ),
                parameters={
                    "type": "object",
                    "properties": {
                        "busca": {
                            "type": "string",
                            "description": "Termo de busca, por exemplo 'ração frango'.",
                        },
                        "categoria": {
                            "type": "string",
                            "description": "Categoria exata ou parcial, por exemplo 'Petiscos'.",
                        },
                        "somente_disponiveis": {
                            "type": "boolean",
                            "description": "Quando verdadeiro, retorna apenas itens com estoque.",
                        },
                    },
                },
                func=lambda busca="", categoria="", somente_disponiveis=False: {
                    "produtos": catalog.search_products(
                        busca,
                        categoria,
                        only_available=somente_disponiveis,
                    )
                },
            ),
            Tool(
                name="consultar_hotel",
                description=(
                    "Devolve as diárias ativas do hotel e os portes aceitos. "
                    "Use antes de informar valores de hospedagem."
                ),
                parameters={"type": "object", "properties": {}},
                func=catalog.hotel_info,
            ),
            Tool(
                name="consultar_data_hora",
                description=(
                    "Retorna a data e a hora atuais, o dia da semana e o "
                    "intervalo de datas aceito para agendamentos e reservas "
                    "(de hoje até um ano à frente). Use antes de interpretar "
                    "'hoje', 'amanhã' ou de validar prazos."
                ),
                parameters={"type": "object", "properties": {}},
                func=self._current_datetime,
            ),
            Tool(
                name="preparar_proposta",
                description=(
                    "Prepara e valida um rascunho de proposta. NÃO registra "
                    "nada e não efetiva a operação. Depois de usar, apresente "
                    "o resumo ao cliente e peça confirmação explícita. Só use "
                    "registrar_proposta depois que o cliente confirmar."
                ),
                parameters={
                    "type": "object",
                    "properties": {
                        "tipo": {
                            "type": "string",
                            "enum": list(OPERATION_KINDS),
                            "description": (
                                "agendamento (banho/tosa), reserva (hotel) ou "
                                "pedido (produtos)."
                            ),
                        },
                        "resumo": {
                            "type": "string",
                            "description": (
                                "Resumo completo para o cliente: serviço ou "
                                "produto, animal, tutor, datas e valores."
                            ),
                        },
                        "dados": {
                            "type": "object",
                            "description": (
                                "Campos coletados: tutor, animal, porte, "
                                "servico, itens, valores etc."
                            ),
                        },
                        "data": {
                            "type": "string",
                            "description": (
                                "Data do agendamento ou entrada no hotel, no "
                                "formato dd/mm/aaaa. Obrigatória para "
                                "agendamento e reserva; deve estar entre hoje e "
                                "um ano à frente."
                            ),
                        },
                        "data_fim": {
                            "type": "string",
                            "description": (
                                "Data de saída do hotel, no formato dd/mm/aaaa. "
                                "Obrigatória para reserva, posterior à entrada e "
                                "no máximo um ano à frente."
                            ),
                        },
                        "horario": {
                            "type": "string",
                            "description": (
                                "Horário do agendamento no formato HH:MM. "
                                "Obrigatório para agendamento; quando a data for "
                                "hoje, precisa ser depois do horário atual."
                            ),
                        },
                    },
                    "required": ["tipo", "resumo"],
                },
                func=partial(self._prepare_proposal, conversation),
            ),
            Tool(
                name="registrar_proposta",
                description=(
                    "Registra como PENDENTE a proposta preparada. Só pode ser "
                    "usada depois de o cliente confirmar explicitamente o "
                    "resumo. Não recebe argumentos e não pode ser chamada no "
                    "mesmo turno de preparar_proposta."
                ),
                parameters={"type": "object", "properties": {}},
                func=partial(self._register_proposal, conversation),
            ),
            Tool(
                name="descartar_rascunho",
                description=(
                    "Descarta o rascunho pendente sem registrar nada. Use "
                    "quando o cliente desistir ou mudar de operação."
                ),
                parameters={"type": "object", "properties": {}},
                func=partial(self._discard_draft, conversation),
            ),
            Tool(
                name="encaminhar_para_atendente",
                description=(
                    "Registra o pedido de atendimento humano. Use quando o "
                    "cliente pedir, houver reclamação ou faltar informação."
                ),
                parameters={
                    "type": "object",
                    "properties": {
                        "motivo": {
                            "type": "string",
                            "description": "Motivo do encaminhamento.",
                        }
                    },
                    "required": ["motivo"],
                },
                func=partial(self._register_human_handoff, conversation),
            ),
        ]
        return {tool.name: tool for tool in tools}

    @staticmethod
    def _current_datetime():
        now = _now()
        today, limit = date_limits(now.date())
        return {
            "data": f"{today:%d/%m/%Y}",
            "hora": f"{now:%H:%M}",
            "dia_semana": WEEKDAYS[today.weekday()],
            "agora": f"{today:%d/%m/%Y} {now:%H:%M}",
            "limite": f"{limit:%d/%m/%Y}",
            "observacao": (
                f"Datas aceitas: de {today:%d/%m/%Y} até {limit:%d/%m/%Y}, "
                "no formato dd/mm/aaaa."
            ),
        }

    def _prepare_proposal(
        self,
        conversation: Conversation,
        tipo: str,
        resumo: str,
        dados: dict[str, Any] | None = None,
        data: str = "",
        data_fim: str = "",
        horario: str = "",
    ):
        kind = (tipo or "").strip().lower()
        if kind not in OPERATION_KINDS:
            return {
                "erro": (
                    "tipo inválido; use um de: " + ", ".join(OPERATION_KINDS)
                )
            }
        current = conversation.draft
        if current is not None and current.kind != kind:
            return {
                "erro": (
                    f"já existe um rascunho pendente de {current.kind}; "
                    "registre ou descarte com descartar_rascunho antes de "
                    "preparar outro"
                )
            }
        summary = (resumo or "").strip()
        if not summary:
            return {"erro": "o resumo da proposta é obrigatório"}

        details = dict(dados or {})
        if self._filled(details.get("porte")):
            normalized_size = self._normalize_size(details["porte"])
            if normalized_size is None:
                return {"erro": "porte inválido; use pequeno, médio ou grande"}
            details["porte"] = normalized_size

        missing = [
            field_name
            for field_name in REQUIRED_PROPOSAL_FIELDS[kind]
            if not self._filled(details.get(field_name))
        ]
        if missing:
            return {
                "erro": "faltam dados obrigatórios: " + ", ".join(missing)
            }

        data = data or details.get("data") or details.get("data_inicio") or ""
        data_fim = data_fim or details.get("data_fim") or ""
        horario = horario or details.get("horario") or ""
        now = _now()
        today, limit = date_limits(now.date())
        limit_text = f"{limit:%d/%m/%Y}"

        if kind == "agendamento":
            missing_dates = []
            if not self._filled(data):
                missing_dates.append("data")
            if not self._filled(horario):
                missing_dates.append("horario")
            if missing_dates:
                return {
                    "erro": "faltam dados obrigatórios: "
                    + ", ".join(missing_dates)
                }
            start = self._parse_date(data)
            if start is None:
                return {
                    "erro": (
                        "data inválida ou sem ano; use dd/mm/aaaa e confirme "
                        "dia, mês e ano com o cliente"
                    )
                }
            if start < today:
                return {
                    "erro": (
                        f"a data {start:%d/%m/%Y} já passou; hoje é "
                        f"{today:%d/%m/%Y}. Peça uma data entre hoje e "
                        f"{limit_text} ao cliente."
                    )
                }
            if start > limit:
                return {
                    "erro": (
                        f"a data {start:%d/%m/%Y} passa do limite de um ano; "
                        f"escolha uma data até {limit_text}"
                    )
                }
            start_time = self._parse_time(horario)
            if start_time is None:
                return {
                    "erro": (
                        "horário inválido; use HH:MM, por exemplo 10:00, e "
                        "confirme o horário com o cliente"
                    )
                }
            if start == today and start_time <= now.time():
                return {
                    "erro": (
                        f"o horário {start_time:%H:%M} de hoje já passou; "
                        f"agora são {now:%H:%M}. Peça um horário depois de "
                        f"{now:%H:%M} ao cliente."
                    )
                }
            details["data"] = f"{start:%d/%m/%Y}"
            details["horario"] = f"{start_time:%H:%M}"
            details.pop("data_inicio", None)

        elif kind == "reserva":
            if details.get("porte") == "grande":
                return {
                    "erro": (
                        "o hotel não aceita cães de porte grande; informe isso "
                        "ao cliente com educação"
                    )
                }
            missing_dates = []
            if not self._filled(data):
                missing_dates.append("data")
            if not self._filled(data_fim):
                missing_dates.append("data_fim")
            if missing_dates:
                return {
                    "erro": "faltam dados obrigatórios: "
                    + ", ".join(missing_dates)
                }
            start = self._parse_date(data)
            end = self._parse_date(data_fim)
            if start is None or end is None:
                return {
                    "erro": (
                        "datas de entrada e saída inválidas ou sem ano; use "
                        "dd/mm/aaaa e confirme dia, mês e ano com o cliente"
                    )
                }
            if start < today:
                return {
                    "erro": (
                        f"a data de entrada {start:%d/%m/%Y} já passou; hoje é "
                        f"{today:%d/%m/%Y}. Peça uma data entre hoje e "
                        f"{limit_text} ao cliente."
                    )
                }
            if end <= start:
                return {
                    "erro": (
                        "a data de saída deve ser posterior à data de entrada"
                    )
                }
            if end > limit:
                return {
                    "erro": (
                        f"a data de saída {end:%d/%m/%Y} passa do limite de um "
                        f"ano; escolha datas até {limit_text}"
                    )
                }
            details.pop("data", None)
            details["data_inicio"] = f"{start:%d/%m/%Y}"
            details["data_fim"] = f"{end:%d/%m/%Y}"
            details["diarias"] = (end - start).days

        conversation.draft = ProposalDraft(
            kind=kind,
            summary=summary,
            details=details,
            user_count=conversation.user_count,
        )
        return {
            "status": "rascunho",
            "resumo": summary,
            "detalhes": details,
            "resumo_para_cliente": as_text(details),
            "mensagem": (
                "Rascunho preparado; nada foi registrado ainda. Apresente "
                "ao cliente o resumo_para_cliente, em texto simples e com as "
                "datas em dd/mm/aaaa, e peça confirmação explícita antes de "
                "chamar registrar_proposta."
            ),
        }

    def _register_proposal(self, conversation: Conversation):
        draft = conversation.draft
        if draft is None:
            return {
                "erro": (
                    "nenhuma proposta preparada; use preparar_proposta, "
                    "apresente o resumo e peça confirmação explícita antes de "
                    "registrar"
                )
            }
        if not draft.presented:
            return {
                "erro": (
                    "o resumo ainda não foi apresentado ao cliente; apresente "
                    "o resumo e peça confirmação explícita antes de registrar"
                )
            }
        if conversation.user_count <= draft.user_count:
            return {
                "erro": (
                    "o cliente ainda não respondeu ao resumo; apresente o "
                    "resumo e peça confirmação explícita antes de registrar"
                )
            }
        latest_user = self._latest_user_text(conversation)
        if not self._is_confirmation(latest_user):
            return {
                "erro": (
                    "a última mensagem do cliente não é uma confirmação "
                    "explícita; não registre a proposta e pergunte novamente"
                )
            }
        conversation.draft = None
        return self._append_proposal(
            conversation, draft.kind, draft.summary, draft.details
        )

    def _discard_draft(self, conversation: Conversation):
        if conversation.draft is None:
            return {"erro": "não há rascunho pendente para descartar"}
        kind = conversation.draft.kind
        conversation.draft = None
        return {
            "status": "descartado",
            "tipo": kind,
            "mensagem": "Rascunho descartado; nada foi registrado.",
        }

    def _register_human_handoff(
        self, conversation: Conversation, motivo: str
    ):
        reason = str(motivo or "").strip()
        if not reason:
            return {"erro": "o motivo do encaminhamento é obrigatório"}
        conversation.draft = None
        return self._append_proposal(
            conversation,
            "atendimento_humano",
            "Cliente encaminhado para atendimento humano.",
            {"motivo": reason},
        )

    def _append_proposal(
        self,
        conversation: Conversation,
        kind: str,
        summary: str,
        details: dict[str, Any],
    ):
        proposal = Proposal(
            id=len(conversation.proposals) + 1,
            kind=kind,
            summary=summary,
            details=dict(details),
        )
        conversation.proposals.append(proposal)
        return {
            "id": proposal.id,
            "tipo": proposal.kind,
            "status": proposal.status,
            "mensagem": (
                "Proposta registrada como pendente; um atendente humano "
                "precisa aprovar antes de qualquer confirmação."
            ),
        }

    @staticmethod
    def _latest_user_text(conversation: Conversation) -> str:
        for message in reversed(conversation.messages):
            if message["role"] == "user":
                return message.get("text", "")
        return ""

    @staticmethod
    def _is_confirmation(text: str) -> bool:
        normalized = catalog.normalize(text)
        if not normalized:
            return False
        if NEGATIVE_CONFIRMATION.search(normalized):
            return False
        return any(
            pattern.search(normalized) for pattern in CONFIRMATION_PATTERNS
        )

    @staticmethod
    def _parse_date(value):
        text = str(value or "").strip()
        for fmt in DATE_FORMATS:
            try:
                return datetime.strptime(text, fmt).date()
            except ValueError:
                continue
        return None

    @staticmethod
    def _parse_time(value):
        """Aceita 10:00, 10h, 10h30 e 10; devolve um horário ou None."""
        text = str(value or "").strip().casefold().replace("h", ":")
        text = text.rstrip(":").strip()
        for fmt in TIME_FORMATS:
            try:
                return datetime.strptime(text, fmt).time()
            except ValueError:
                continue
        return None

    @staticmethod
    def _normalize_size(value):
        return SIZE_ALIASES.get(catalog.normalize(str(value)))

    @staticmethod
    def _filled(value) -> bool:
        if value is None:
            return False
        if isinstance(value, str):
            return bool(value.strip())
        if isinstance(value, (list, tuple, dict, set)):
            return bool(value)
        return True


class GeminiBrain:
    """Implementação do `Brain` usando o SDK oficial `google-genai`."""

    def __init__(self, api_key: str | None = None, model: str | None = None):
        self.api_key = api_key if api_key is not None else getattr(
            settings, "GEMINI_API_KEY", ""
        )
        self.model = model or getattr(
            settings, "GEMINI_MODEL", "gemini-3.5-flash"
        )
        self._client = None

    def _client_or_raise(self):
        if not self.api_key:
            raise AgentUnavailable(
                "Defina GEMINI_API_KEY no arquivo .env para conversar com o "
                "agente."
            )
        if self._client is None:
            try:
                from google import genai
                from google.genai import types
            except ImportError as exc:  # pragma: no cover - depende do ambiente
                raise AgentUnavailable(
                    "Dependência google-genai não instalada. Rode "
                    "'.venv/bin/pip install -r requirements.txt'."
                ) from exc
            self._client = genai.Client(
                api_key=self.api_key,
                http_options=types.HttpOptions(timeout=REQUEST_TIMEOUT_MS),
            )
        return self._client

    def complete(
        self,
        messages: list[dict[str, Any]],
        system_prompt: str,
        tools: dict[str, Tool],
    ) -> Turn:
        from google.genai import types

        client = self._client_or_raise()
        declarations = [
            types.FunctionDeclaration(
                name=tool.name,
                description=tool.description,
                parameters_json_schema=tool.parameters,
            )
            for tool in tools.values()
        ]
        config = types.GenerateContentConfig(
            system_instruction=system_prompt,
            temperature=0.3,
            tools=[types.Tool(function_declarations=declarations)],
            automatic_function_calling=types.AutomaticFunctionCallingConfig(
                disable=True
            ),
        )

        try:
            response = client.models.generate_content(
                model=self.model,
                contents=self._to_contents(messages, types),
                config=config,
            )
        except Exception as exc:
            raise AgentUnavailable(
                f"não foi possível consultar o Gemini agora ({exc}). "
                "Tente novamente."
            ) from exc

        return self._to_turn(response)

    @staticmethod
    def _to_contents(messages, types):
        contents = []
        for message in messages:
            role = message["role"]
            if role == "user":
                contents.append(
                    types.Content(
                        role="user",
                        parts=[types.Part.from_text(text=message["text"])],
                    )
                )
            elif role == "tool":
                contents.append(
                    types.Content(
                        role="user",
                        parts=[
                            types.Part.from_function_response(
                                name=message["name"],
                                response={"resultado": message["result"]},
                            )
                        ],
                    )
                )
            else:
                raw = message.get("raw")
                if raw is not None:
                    # Reenvia a resposta original (texto, chamadas e
                    # thought_signature) em vez de reconstruí-la.
                    contents.append(raw)
                    continue
                parts = []
                if message.get("text"):
                    parts.append(types.Part.from_text(text=message["text"]))
                for call in message.get("tool_calls", []):
                    parts.append(
                        types.Part.from_function_call(
                            name=call["name"], args=call["args"]
                        )
                    )
                if parts:
                    contents.append(types.Content(role="model", parts=parts))
        return contents

    @staticmethod
    def _to_turn(response) -> Turn:
        text_parts = []
        tool_calls = []
        candidate = response.candidates[0] if response.candidates else None
        parts = candidate.content.parts if candidate and candidate.content else None
        for part in parts or []:
            if getattr(part, "thought", False):
                continue
            if getattr(part, "function_call", None):
                call = part.function_call
                tool_calls.append(
                    ToolCall(name=call.name, args=dict(call.args or {}))
                )
            elif getattr(part, "text", None):
                text_parts.append(part.text)

        return Turn(
            text="".join(text_parts).strip(),
            tool_calls=tool_calls,
            raw=candidate.content if candidate and candidate.content else None,
        )
