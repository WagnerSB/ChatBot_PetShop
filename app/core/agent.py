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
from datetime import datetime, time
from decimal import Decimal, InvalidOperation
from functools import partial
from typing import Any, Callable, Protocol

from django.conf import settings
from django.utils import timezone

from . import catalog
from .formatting import as_text, format_brl
from .skills import SYSTEM_PROMPT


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

# Horário de funcionamento por dia da semana (segunda = 0).
_WEEKDAY_HOURS = (
    (time(8, 0), time(11, 30)),
    (time(13, 30), time(17, 30)),
)
_SATURDAY_HOURS = ((time(8, 0), time(11, 30)),)
BUSINESS_HOURS = {
    0: _WEEKDAY_HOURS,
    1: _WEEKDAY_HOURS,
    2: _WEEKDAY_HOURS,
    3: _WEEKDAY_HOURS,
    4: _WEEKDAY_HOURS,
    5: _SATURDAY_HOURS,
    6: (),
}
BUSINESS_HOURS_TEXT = (
    "Atendemos de segunda a sexta das 08:00 às 11:30 e das 13:30 às 17:30, "
    "e no sábado das 08:00 às 11:30. Domingo não há atendimento."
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


# Valores usados pelo modelo quando o dado ainda não foi informado. Eles não
# contam como preenchidos: o agente precisa perguntar ao cliente.
PLACEHOLDER_VALUES = {
    "a definir",
    "desconhecido",
    "desconhecida",
    "nao informado",
    "nao informada",
    "nao informados",
    "nao informadas",
    "nao se aplica",
    "sem informacao",
}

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

# Banho, tosa e hotel são exclusivos para cães. A espécie é opcional nos dados,
# mas, quando informada, precisa ser de cão.
DOG_SPECIES = {
    "cao",
    "cachorro",
    "cachorra",
    "canino",
    "canina",
    "dog",
}

HOTEL_SIZE_BY_PORTE = {"pequeno": "small", "médio": "medium"}

# Separa "Mel e Rex", "Mel, Rex", "Mel & Rex" e "Mel + Rex".
MULTIPLE_ANIMALS = re.compile(r"[,;&+]|\s+(?:e|and)\s+", re.IGNORECASE)

REQUIRED_PROPOSAL_FIELDS = {
    "agendamento": ("tutor", "animal", "servico", "porte"),
    "reserva": (
        "tutor",
        "animal",
        "porte",
        "comportamento",
        "necessidades_especiais",
    ),
    "pedido": ("tutor", "itens"),
}

# A confirmação é verificada na última mensagem do cliente, e não apenas no
# prompt: o modelo não consegue registrar uma proposta sem uma resposta
# afirmativa posterior ao resumo. Ressalvas e pedidos de alteração bloqueiam o
# registro mesmo quando a frase começa com "sim".
NEGATIVE_CONFIRMATION = re.compile(
    r"\b(nao|nunca|jamais|espera|esperar|cancela|cancelar|deixa|mudar|muda|"
    r"corrigir|corrige|errado|troca|trocar|altera|alterar|em vez|porem|mas)\b"
)
# Quando há mais de uma proposta preparada, o cliente pode confirmar apenas
# parte delas ("só o banho"). Nesse caso o código não registra todas: pede ao
# modelo que confirme explicitamente cada operação.
PARTIAL_CONFIRMATION = re.compile(
    r"\b(so|somente|apenas)\b(?:\s+\w+){0,3}\s+"
    r"(banho|tosa|hotel|hospedagem|reserva|racao|produto|pedido|agendamento)\b"
)
CONFIRMATION_PATTERNS = (
    re.compile(
        r"^(sim|confirmo|confirmado|confirmamos|ok|okay|claro|fechado|fechou|"
        r"beleza|certo|isso|exato|perfeito|aceito|vamos|bora|combinado|"
        r"positivo|aham|uhum|"
        r"ta (bom|certo|ok)|tudo bem|"
        r"quero (sim|isso|esse|essa)|"
        r"pode (registrar|agendar|reservar|fazer|prosseguir|seguir|ser|"
        r"confirmar|mandar)|"
        r"manda( ver)?|"
        r"vou querer (a|o|esse|essa|isso|sim|ele|ela)|"
        r"sim,? por favor)\b"
    ),
    re.compile(
        r"\b(confirmo|confirmado|confirmamos|"
        r"pode (registrar|agendar|reservar|fazer|prosseguir|seguir|confirmar|"
        r"mandar)|"
        r"isso mesmo|esta certo|com certeza|pode ser|"
        r"por favor,? (sim|pode|registre|agende|reserve))\b"
    ),
)

# O modelo já relatou registro sem que nenhuma proposta existisse. A frase é
# detectada no código para que o cliente nunca receba essa informação falsa.
REGISTRATION_CLAIM = re.compile(
    r"\b(foi|foram|esta|estao) (devidamente )?"
    r"(registrad|confirmad|concluid|agendad|reservad)\w*|"
    r"\bproposta (foi )?registrada\b|"
    r"\bsolicita\w* (foi |esta )?(devidamente )?registrad\w*|"
    r"\b(registrei|agendei|reservei)\b"
)

# Um "sim" que já traz outro horário ou data é uma alteração, não uma
# confirmação do resumo apresentado.
CHANGED_DETAIL = re.compile(r"\b\d{1,2}(:\d{2}|h\b|/\d{1,2})")

# Dados que não existem no catálogo. Se o modelo os citar mesmo assim, a
# resposta recebe uma correção explícita antes de chegar ao cliente.
PAYMENT_METHOD = re.compile(
    r"\b(pix|cartao|cartoes|credito|debito|dinheiro|boleto|"
    r"transferencia|cheque)\b"
)
# Uma frase que nega ou apenas pede confirmação sobre pagamento não é uma
# afirmação: a correção só entra quando o modelo realmente afirma o método.
PAYMENT_HEDGE = re.compile(
    r"\b(nao|sem|confirm\w*|verific\w*|duvida|atendente|humano|"
    r"talvez|possivelmente|desconhec\w*|precis\w*)\b"
)
# A resposta só é considerada um resumo quando termina pedindo confirmação.
CONFIRMATION_QUESTION = re.compile(
    r"\b(posso|podemos) registrar\b|"
    r"\bregistrar (a|as|essa|essas|esta|estas) propostas?\b|"
    r"\bconfirm\w*\b"
)
AVAILABILITY_CLAIM = re.compile(
    r"\b(temos|tem|ha) (vagas?|disponibilidade)|"
    r"vagas? (disponiveis?|livres?|garantidas?)|"
    r"(esta|estao) disponiveis?\b"
)

# Limite por chamada ao Gemini; evita travar a apresentação se a rede falhar.
REQUEST_TIMEOUT_MS = 30_000

FALLBACK_TEXT = (
    "Desculpe, não consegui concluir essa consulta agora. "
    "Pode reformular a pergunta? Se preferir, posso encaminhar você para um "
    "atendente."
)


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


@dataclass
class Proposal:
    id: int
    kind: str
    summary: str
    details: dict[str, Any] = field(default_factory=dict)
    status: str = "pendente"
    amount: Decimal | None = None


@dataclass
class ProposalDraft:
    """Rascunho apresentado ao cliente, ainda sem valor de proposta."""

    kind: str
    summary: str
    details: dict[str, Any] = field(default_factory=dict)
    user_count: int = 0
    presented: bool = False
    amount: Decimal | None = None


@dataclass
class Conversation:
    """Histórico neutro de uma conversa, reaproveitável por qualquer canal."""

    messages: list[dict[str, Any]] = field(default_factory=list)
    proposals: list[Proposal] = field(default_factory=list)
    drafts: list[ProposalDraft] = field(default_factory=list)
    # Quantos rascunhos já foram preparados na conversa. Serve para o agente
    # saber se o resumo com o total estimado deve ser montado neste turno.
    prepared_count: int = 0

    @property
    def draft(self) -> ProposalDraft | None:
        """Último rascunho preparado, para leitura rápida do estado."""
        return self.drafts[-1] if self.drafts else None

    @property
    def user_count(self) -> int:
        return sum(1 for message in self.messages if message["role"] == "user")

    def reset(self):
        self.messages.clear()
        self.proposals.clear()
        self.drafts.clear()
        self.prepared_count = 0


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
        conversation.messages.append(
            {
                "role": "user",
                "text": self._user_message(message),
                "client_text": message,
            }
        )
        tools = self._build_tools(conversation)
        system_prompt = self._system_prompt()
        first_new_proposal = len(conversation.proposals)
        prepared_before = conversation.prepared_count

        for _ in range(MAX_TOOL_ROUNDS):
            turn = self.brain.complete(
                conversation.messages, system_prompt, tools
            )

            if not turn.tool_calls:
                text = turn.text.strip() or FALLBACK_TEXT
                new_proposals = conversation.proposals[first_new_proposal:]
                # Um registro só é verdadeiro se aconteceu neste turno ou se a
                # conversa já tem proposta registrada e não há rascunho
                # pendente. Caso contrário, "já registrei" é corrigido.
                registered = bool(new_proposals) or (
                    bool(conversation.proposals) and not conversation.drafts
                )
                text = self._guard_registration_claim(
                    conversation, text, registered
                )
                text = self._guard_unsupported_claims(text)
                text = self._ensure_total_line(
                    conversation, text, prepared_before
                )
                if turn.text.strip() and self._asks_for_confirmation(text):
                    for draft in conversation.drafts:
                        draft.presented = True
                conversation.messages.append(
                    {"role": "model", "text": text, "raw": turn.raw}
                )
                return AgentReply(
                    text=text,
                    proposals=new_proposals,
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

        # Se o modelo entrar em laço de ferramentas, o atendimento é
        # encaminhado de verdade e a resposta não pode afirmar um registro que
        # não aconteceu.
        self._register_human_handoff(
            conversation,
            "não foi possível concluir o atendimento automático",
        )
        text = (
            "Não consegui concluir o atendimento automático. Encaminhei sua "
            "solicitação para um atendente humano continuar."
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

    def _context_text(self) -> str:
        """Data, hora e limites atuais, que mudam a cada turno."""
        now = _now()
        today, limit = date_limits(now.date())
        weekday = WEEKDAYS[today.weekday()]
        return (
            f"agora é {today:%d/%m/%Y}, {now:%H:%M} ({weekday}), fuso "
            f"{settings.TIME_ZONE}. Datas aceitas para agendamento e reserva: de "
            f"{today:%d/%m/%Y} até {limit:%d/%m/%Y} (no máximo um ano à frente). "
            f"Se a data for hoje, o horário precisa ser depois de {now:%H:%M}. "
            "Toda data e horário propostos devem estar nesse intervalo."
        )

    def _user_message(self, message: str) -> str:
        """Mensagem do cliente com o contexto dinâmico no final.

        O prompt do sistema fica totalmente estático para que o prefixo da
        requisição (system instruction + ferramentas + histórico) seja
        reutilizado pelo cache de entrada do Gemini. O contexto que muda a cada
        turno entra apenas na mensagem mais recente.
        """
        return f"{message}\n\n[Contexto atual: {self._context_text()}]"

    def _system_prompt(self) -> str:
        """O prompt é estático; o contexto dinâmico vai na mensagem do cliente."""
        return self.system_prompt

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
                    "preço, estoque, disponibilidade e a lista completa de "
                    "categorias."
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
                    "categorias": catalog.list_categories(),
                    "produtos": catalog.search_products(
                        busca,
                        categoria,
                        only_available=somente_disponiveis,
                    ),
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
                    "Prepara e valida um rascunho de proposta para uma "
                    "operação. NÃO registra nada e não efetiva a operação. "
                    "Pode ser chamada mais de uma vez na mesma conversa para "
                    "operações diferentes. Depois de usar, apresente o resumo "
                    "ao cliente e peça confirmação explícita. Só use "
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
                                "Campos estruturados da operação. Preencha aqui, "
                                "e não apenas no resumo: tutor e animal sempre; "
                                "especie quando o cliente mencionar o animal; "
                                "servico e porte no agendamento; porte, "
                                "comportamento e necessidades_especiais na "
                                "reserva; itens no pedido (produto, quantidade "
                                "e preço). A retirada do pedido é sempre na "
                                "loja."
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
                        "valor": {
                            "type": "number",
                            "description": (
                                "Valor estimado da operação em reais, apenas o "
                                "número (ex.: 50.00). No pedido, some os itens; "
                                "não há taxa de entrega. Use os preços "
                                "retornados pelas ferramentas de consulta."
                            ),
                        },
                    },
                    "required": ["tipo", "resumo", "dados"],
                },
                func=partial(self._prepare_proposal, conversation),
            ),
            Tool(
                name="registrar_proposta",
                description=(
                    "Registra como PENDENTES todas as propostas preparadas. Só "
                    "pode ser usada depois de o cliente confirmar explicitamente "
                    "o resumo. Não recebe argumentos e não pode ser chamada no "
                    "mesmo turno de preparar_proposta."
                ),
                parameters={"type": "object", "properties": {}},
                func=partial(self._register_proposal, conversation),
            ),
            Tool(
                name="descartar_rascunho",
                description=(
                    "Descarta todos os rascunhos pendentes sem registrar nada. "
                    "Use quando o cliente desistir ou mudar de operação."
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
                "no formato dd/mm/aaaa. "
                f"Funcionamento: {BUSINESS_HOURS_TEXT}"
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
        valor: Any = None,
    ):
        kind = (tipo or "").strip().lower()
        if kind not in OPERATION_KINDS:
            return {
                "erro": (
                    "tipo inválido; use um de: " + ", ".join(OPERATION_KINDS)
                )
            }
        summary = (resumo or "").strip()
        if not summary:
            return {"erro": "o resumo da proposta é obrigatório"}

        details = dict(dados or {})
        amount = self._parse_amount(valor)
        if amount is None:
            amount = self._parse_amount(details.get("valor"))
        if amount is not None:
            details["valor"] = format_brl(amount)
        if kind in ("agendamento", "reserva") and self._filled(
            details.get("itens")
        ):
            return {
                "erro": (
                    "não inclua produtos no agendamento ou na reserva; prepare "
                    "um pedido separado. As duas propostas podem ficar na mesma "
                    "conversa."
                )
            }
        if self._filled(details.get("porte")):
            normalized_size = self._normalize_size(details["porte"])
            if normalized_size is None:
                return {"erro": "porte inválido; use pequeno, médio ou grande"}
            details["porte"] = normalized_size

        if kind == "pedido":
            # O pet shop não faz entrega: todo pedido é para retirada na loja.
            # O campo é definido no servidor para não depender do modelo.
            details.pop("retirada_ou_entrega", None)
            details.pop("forma_entrega", None)
            details.pop("entrega", None)
            details["retirada"] = "na loja"
            items = details.get("itens")
            if isinstance(items, list):
                for item in items:
                    if not isinstance(item, dict):
                        return {
                            "erro": (
                                "cada item do pedido precisa de produto e "
                                "quantidade"
                            )
                        }
                    quantity = self._parse_quantity(item.get("quantidade"))
                    if quantity is None:
                        return {
                            "erro": (
                                "quantidade inválida no pedido; use um número "
                                "inteiro maior que zero"
                            )
                        }
                    product = catalog.product_by_name(item.get("produto", ""))
                    if product is None:
                        continue
                    if quantity > product["stock_quantity"]:
                        return {
                            "erro": (
                                f"estoque insuficiente para "
                                f"{product['name']}: disponível "
                                f"{product['stock_quantity']}, solicitado "
                                f"{quantity}. Sugira uma quantidade menor ou "
                                "outra alternativa."
                            )
                        }

        missing = [
            field_name
            for field_name in REQUIRED_PROPOSAL_FIELDS[kind]
            if not self._filled(details.get(field_name))
        ]
        if missing:
            return {
                "erro": "faltam dados obrigatórios: " + ", ".join(missing)
            }

        if kind in ("agendamento", "reserva"):
            if MULTIPLE_ANIMALS.search(str(details.get("animal", ""))):
                return {
                    "erro": (
                        "inclua um animal por proposta; para mais de um cão, "
                        "prepare uma proposta separada para cada um."
                    )
                }
            species = details.get("especie")
            if self._filled(species) and (
                catalog.normalize(str(species)) not in DOG_SPECIES
            ):
                return {
                    "erro": (
                        "o banho, a tosa e o hotel são exclusivos para cães; "
                        "não é possível atender este animal. Ofereça produtos "
                        "para ele ou encaminhe ao atendente."
                    )
                }

        if kind == "agendamento":
            services = catalog.list_services()
            if services:
                names = {
                    catalog.normalize(service["name"]) for service in services
                }
                service_name = catalog.normalize(
                    str(details.get("servico", ""))
                )
                if service_name not in names:
                    return {
                        "erro": (
                            "serviço não está no catálogo ativo; consulte "
                            "consultar_servicos e use apenas os serviços "
                            "cadastrados."
                        )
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
            intervals = BUSINESS_HOURS[start.weekday()]
            if not any(
                open_time <= start_time <= close_time
                for open_time, close_time in intervals
            ):
                return {
                    "erro": (
                        f"o pet shop não atende {WEEKDAYS[start.weekday()]} "
                        f"às {start_time:%H:%M}. {BUSINESS_HOURS_TEXT} "
                        "Peça outro dia e horário ao cliente."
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
            # O hotel não abre aos domingos: não há entrada nem saída nesse dia.
            sundays = [d for d in (start, end) if d.weekday() == 6]
            if sundays:
                datas = " e ".join(f"{d:%d/%m/%Y}" for d in sundays)
                verbo = "cai" if len(sundays) == 1 else "caem"
                return {
                    "erro": (
                        f"o hotel não abre aos domingos; a data {datas} "
                        f"{verbo} em um domingo. Peça uma entrada e uma saída "
                        "de segunda a sábado."
                    )
                }
            details.pop("data", None)
            details["data_inicio"] = f"{start:%d/%m/%Y}"
            details["data_fim"] = f"{end:%d/%m/%Y}"
            details["diarias"] = (end - start).days
            details["disponibilidade"] = "a confirmar com atendente"
            if amount is None:
                hotel_size = HOTEL_SIZE_BY_PORTE.get(details.get("porte"))
                rate = next(
                    (
                        daily
                        for daily in catalog.hotel_info()["diarias"]
                        if daily["pet_size"] == hotel_size
                    ),
                    None,
                )
                if rate is not None:
                    total = Decimal(rate["daily_price"]) * details["diarias"]
                    amount = total
                    details["valor"] = format_brl(total)

        # Mantém um rascunho por tipo de operação: o cliente pode pedir banho,
        # hotel e produtos na mesma mensagem. Um novo rascunho do mesmo tipo
        # substitui o anterior.
        conversation.drafts = [
            draft for draft in conversation.drafts if draft.kind != kind
        ]
        conversation.drafts.append(
            ProposalDraft(
                kind=kind,
                summary=summary,
                details=details,
                user_count=conversation.user_count,
                amount=amount,
            )
        )
        conversation.prepared_count += 1
        result = {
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
        total = self._drafts_total(conversation.drafts)
        if total is not None:
            result["total_estimado"] = format_brl(total)
            result["mensagem"] = (
                result["mensagem"]
                + " Como há mais de uma proposta, termine o resumo com a linha "
                f"\"Total estimado: {format_brl(total)}\"."
            )
        if kind == "reserva":
            result["aviso"] = (
                "A disponibilidade de vagas não é verificada pelo sistema. "
                "Não afirme que há vaga; diga ao cliente que a disponibilidade "
                "será confirmada por um atendente humano."
            )
        return result

    def _register_proposal(self, conversation: Conversation):
        drafts = list(conversation.drafts)
        if not drafts:
            return {
                "erro": (
                    "nenhuma proposta preparada; use preparar_proposta, "
                    "apresente o resumo e peça confirmação explícita antes de "
                    "registrar"
                )
            }
        if any(not draft.presented for draft in drafts):
            return {
                "erro": (
                    "o resumo ainda não foi apresentado ao cliente; apresente "
                    "o resumo e peça confirmação explícita antes de registrar"
                )
            }
        if conversation.user_count <= max(
            draft.user_count for draft in drafts
        ):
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
        if len(drafts) > 1 and PARTIAL_CONFIRMATION.search(
            catalog.normalize(latest_user)
        ):
            return {
                "erro": (
                    "o cliente confirmou apenas parte das propostas; pergunte "
                    "explicitamente se ele confirma todas as propostas antes "
                    "de registrar"
                )
            }

        superseded = []
        registered = []
        for draft in drafts:
            superseded.extend(
                self._supersede_pending(
                    conversation, draft.kind, draft.details
                )
            )
            registered.append(
                self._append_proposal(
                    conversation,
                    draft.kind,
                    draft.summary,
                    draft.details,
                    draft.amount,
                )
            )
        conversation.drafts.clear()

        if len(registered) == 1:
            result = registered[0]
            if superseded:
                result["substituidas"] = superseded
                result["mensagem"] = (
                    "Proposta registrada como pendente. A proposta anterior de "
                    f"id {', '.join(str(item) for item in superseded)} foi "
                    "marcada como substituída e não está mais pendente. Um "
                    "atendente humano precisa aprovar a proposta atual."
                )
            return result

        result = {
            "status": "registrado",
            "propostas": registered,
            "mensagem": (
                "Propostas registradas como pendentes; um atendente humano "
                "precisa aprovar cada uma antes de qualquer confirmação."
            ),
        }
        if superseded:
            result["substituidas"] = sorted(set(superseded))
        return result

    def _supersede_pending(
        self,
        conversation: Conversation,
        kind: str,
        details: dict[str, Any],
    ) -> list[int]:
        """Marca propostas pendentes do mesmo animal como substituídas.

        Vale para agendamento e reserva: um novo horário ou período para o
        mesmo animal não pode deixar duas propostas conflitantes pendentes.
        Pedidos são mantidos, pois podem se referir a itens diferentes.
        """
        if kind not in ("agendamento", "reserva"):
            return []
        animal = catalog.normalize(str(details.get("animal", "")))
        if not animal:
            return []
        replaced = []
        for proposal in conversation.proposals:
            if proposal.kind != kind or proposal.status != "pendente":
                continue
            other = catalog.normalize(str(proposal.details.get("animal", "")))
            if other != animal:
                continue
            proposal.status = "substituida"
            replaced.append(proposal.id)
        return replaced

    def _discard_draft(self, conversation: Conversation):
        if not conversation.drafts:
            return {"erro": "não há rascunho pendente para descartar"}
        kinds = [draft.kind for draft in conversation.drafts]
        conversation.drafts.clear()
        result = {
            "status": "descartado",
            "tipos": kinds,
            "mensagem": "Rascunhos descartados; nada foi registrado.",
        }
        if len(kinds) == 1:
            result["tipo"] = kinds[0]
        return result

    def _register_human_handoff(
        self, conversation: Conversation, motivo: str
    ):
        reason = str(motivo or "").strip()
        if not reason:
            return {"erro": "o motivo do encaminhamento é obrigatório"}
        conversation.drafts.clear()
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
        amount: Decimal | None = None,
    ):
        proposal = Proposal(
            id=len(conversation.proposals) + 1,
            kind=kind,
            summary=summary,
            details=dict(details),
            amount=amount,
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
        """Texto original do cliente, sem o bloco de contexto dinâmico.

        A confirmação é detectada apenas no que o cliente escreveu; a data e a
        hora do bloco `[Contexto atual]` não podem ser confundidas com uma
        alteração de data ou horário.
        """
        for message in reversed(conversation.messages):
            if message["role"] == "user":
                return message.get("client_text", message.get("text", ""))
        return ""

    @staticmethod
    def _drafts_total(drafts: list[ProposalDraft]) -> Decimal | None:
        """Soma dos valores das propostas preparadas, quando todas têm valor.

        O total só é informado com duas ou mais operações e com valor em todas
        elas: um total parcial poderia induzir o cliente a erro.
        """
        if len(drafts) < 2 or any(draft.amount is None for draft in drafts):
            return None
        return sum((draft.amount for draft in drafts), Decimal("0"))

    def _ensure_total_line(
        self, conversation: Conversation, text: str, prepared_before: int
    ) -> str:
        """Garante o total estimado no fim do resumo de várias propostas.

        O total é calculado no código, e não pelo modelo. Se o resumo deste
        turno não trouxer o valor, ele entra antes da pergunta final, para o
        cliente ver o total logo antes de confirmar.
        """
        if conversation.prepared_count <= prepared_before:
            return text
        total = self._drafts_total(conversation.drafts)
        if total is None:
            return text
        # Só insere o total quando a resposta é de fato o resumo seguido da
        # pergunta de confirmação. Uma pergunta de dados ("qual é o porte?")
        # não pode receber a linha do total.
        if not text.rstrip().endswith("?") or not self._asks_for_confirmation(
            text
        ):
            return text
        rendered = format_brl(total)
        if rendered in text:
            return text
        line = f"Total estimado: {rendered}"
        paragraphs = text.split("\n\n")
        if paragraphs[-1].strip().endswith("?"):
            paragraphs.insert(len(paragraphs) - 1, line)
            return "\n\n".join(paragraphs)
        return f"{text}\n\n{line}"

    @staticmethod
    def _asks_for_confirmation(text: str) -> bool:
        """A resposta termina pedindo confirmação do resumo?"""
        return bool(CONFIRMATION_QUESTION.search(catalog.normalize(text)))

    @staticmethod
    def _claims_registration(text: str) -> bool:
        normalized = catalog.normalize(text)
        for match in REGISTRATION_CLAIM.finditer(normalized):
            prefix = normalized[max(0, match.start() - 30) : match.start()]
            if re.search(r"\b(nao|ainda nao|sem)\b", prefix):
                continue
            return True
        return False

    def _guard_registration_claim(
        self, conversation: Conversation, text: str, registered: bool
    ) -> str:
        """Impede que o cliente receba a informação de um registro inexistente.

        Vale mesmo quando não há rascunho: o modelo já afirmou ter registrado
        uma solicitação sem criar proposta alguma. Se nada foi registrado neste
        turno, a frase é corrigida explicitamente.
        """
        if registered:
            return text
        if not self._claims_registration(text):
            return text
        return (
            text
            + "\n\nCorreção: nenhuma proposta foi registrada ainda. "
            "Preciso da sua confirmação explícita do resumo para registrá-la."
        )

    @staticmethod
    def _asserts_payment_method(text: str) -> bool:
        """Há uma afirmação de forma de pagamento, e não uma negativa/ressalva?

        "Aceitamos Pix" é afirmação e recebe correção. "Não consta no sistema;
        um atendente pode confirmar se aceitamos Pix" não é: o método aparece
        dentro de uma frase que nega ou pede confirmação.
        """
        normalized = catalog.normalize(text)
        for match in PAYMENT_METHOD.finditer(normalized):
            start = match.start()
            boundary = max(
                normalized.rfind(".", 0, start),
                normalized.rfind("!", 0, start),
                normalized.rfind("?", 0, start),
                normalized.rfind("\n", 0, start),
            )
            prefix = normalized[boundary + 1 : start]
            if PAYMENT_HEDGE.search(prefix):
                continue
            return True
        return False

    @staticmethod
    def _guard_unsupported_claims(text: str) -> str:
        """Corrige respostas que afirmem dados ausentes do catálogo.

        Formas de pagamento e disponibilidade de vagas não são cadastradas. Se
        o modelo as afirmar mesmo assim, o cliente recebe uma correção
        explícita, independentemente do prompt. Frases que negam a informação
        ou pedem confirmação a um atendente não são corrigidas.
        """
        notes = []
        if PetShopAgent._asserts_payment_method(text):
            notes.append(
                "Correção: não tenho o cadastro das formas de pagamento; "
                "um atendente humano precisa confirmar quais são aceitas."
            )
        normalized = catalog.normalize(text)
        if AVAILABILITY_CLAIM.search(normalized):
            notes.append(
                "Correção: o sistema não consulta a agenda; a disponibilidade "
                "de vagas precisa ser confirmada por um atendente humano."
            )
        if not notes:
            return text
        return text + "\n\n" + "\n\n".join(notes)

    @staticmethod
    def _is_confirmation(text: str) -> bool:
        normalized = catalog.normalize(text)
        if not normalized:
            return False
        if NEGATIVE_CONFIRMATION.search(normalized):
            return False
        if CHANGED_DETAIL.search(normalized):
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
    def _parse_amount(value) -> Decimal | None:
        """Converte o valor informado em reais para Decimal.

        Aceita número ou texto como "50", "50.00", "50,00" e "R$ 1.234,56".
        Devolve None quando o valor não pode ser interpretado.
        """
        if value is None or isinstance(value, bool):
            return None
        if isinstance(value, (int, float, Decimal)):
            amount = Decimal(str(value))
        elif isinstance(value, str):
            text = value.strip().replace("R$", "").replace(" ", "")
            if not text:
                return None
            if "," in text:
                text = text.replace(".", "").replace(",", ".")
            try:
                amount = Decimal(text)
            except InvalidOperation:
                return None
        else:
            return None
        if not amount.is_finite() or amount < 0:
            return None
        return amount.quantize(Decimal("0.01"))

    @staticmethod
    def _parse_quantity(value):
        """Quantidade inteira e positiva; devolve None quando inválida."""
        if value is None or isinstance(value, bool):
            return None
        try:
            quantity = int(str(value).strip())
        except (TypeError, ValueError):
            return None
        return quantity if quantity > 0 else None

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
            text = catalog.normalize(value)
            return bool(text) and text not in PLACEHOLDER_VALUES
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
