"""Núcleo do agente de atendimento, independente do canal de conversa.

O agente interpreta mensagens em linguagem natural, consulta o catálogo pelas
ferramentas e registra **propostas**. Nenhum agendamento, reserva ou pedido é
efetivado aqui: a proposta fica pendente de aprovação humana, conforme as
regras de negócio (RN22 e RN23 de `docs/regras_negocio_pet_shop.md`).

Os canais (`core.channels`) apenas enviam a mensagem do cliente para
`PetShopAgent.respond` e apresentam a resposta. Trocar o canal não exige mudar
o agente.
"""

from dataclasses import dataclass, field
from typing import Any, Callable, Protocol

from django.conf import settings

from . import catalog


PROPOSAL_KINDS = {
    "agendamento": "Agendamento",
    "reserva": "Reserva de hotel",
    "pedido": "Pedido de compra",
    "atendimento_humano": "Atendimento humano",
}

MAX_TOOL_ROUNDS = 6

# Limite por chamada ao Gemini; evita travar a apresentação se a rede falhar.
REQUEST_TIMEOUT_MS = 30_000

FALLBACK_TEXT = (
    "Desculpe, não consegui concluir essa consulta agora. "
    "Pode reformular a pergunta? Se preferir, posso encaminhar você para um "
    "atendente."
)

SYSTEM_PROMPT = """Você é o atendente virtual de um pet shop. Atende tutores por
texto, em português do Brasil, com linguagem cordial, simples e objetiva.

O que o pet shop oferece:
- Banho, tosa e banho e tosa, com preço por porte (pequeno, médio, grande) e
  adicionais como hidratação e corte de unhas;
- Hotel somente para cães de porte pequeno e médio, cobrado por diária;
- Venda de produtos (rações, petiscos, brinquedos, roupas, higiene e outros).

Regras obrigatórias:
1. Consulte as ferramentas antes de informar qualquer preço, descrição,
   estoque ou diária. Nunca invente valores, produtos, disponibilidade, datas,
   vacinas ou serviços que não estejam nos dados retornados.
2. Se a informação não existir no catálogo, diga que precisa confirmar com um
   atendente humano e use `encaminhar_para_atendente`.
3. Trate cada intenção da mensagem separadamente. Se o cliente pedir, por
   exemplo, banho e também ração, responda aos dois assuntos e registre uma
   proposta para cada um.
4. Antes de montar uma proposta, verifique se faltam dados essenciais e
   pergunte: porte do cão (para serviços e hotel), serviço desejado, nome do
   tutor e do animal, data e horário (agendamento e reserva), quantidade e
   forma de retirada ou entrega (produtos). Pergunte o que faltar, de forma
   curta, em vez de supor.
5. Você apenas PROPÕE. Use `registrar_proposta` quando o cliente concordar com
   um resumo, e deixe claro que a proposta está pendente de aprovação de um
   atendente humano. Nunca afirme que um agendamento, reserva ou pedido foi
   confirmado, concluído ou registrado no sistema.
6. Informe o preço estimado antes de registrar a proposta e lembre que o
   orçamento final pode depender de avaliação presencial quando houver
   características que alterem o valor.
7. Para o hotel, confirme o porte: cães de porte grande não são aceitos, diga
   isso com educação. Se o cliente quiser reservar, verifique as datas e
   avise que a disponibilidade de vagas será confirmada por um atendente.
8. Se o cliente pedir atendimento humano, reclamar ou relatar problema com
   pedido, use `encaminhar_para_atendente` e avise que a conversa será
   encaminhada.
9. Assuntos fora do pet shop: responda brevemente ou encaminhe ao atendente.

Formato: respostas curtas, em texto corrido, sem tabelas e sem markdown.
Escreva valores como "R$ 70,00". Não repita o catálogo inteiro; ofereça apenas
o que responde à pergunta."""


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
class Conversation:
    """Histórico neutro de uma conversa, reaproveitável por qualquer canal."""

    messages: list[dict[str, Any]] = field(default_factory=list)
    proposals: list[Proposal] = field(default_factory=list)

    def reset(self):
        self.messages.clear()
        self.proposals.clear()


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
        first_new_proposal = len(conversation.proposals)

        for _ in range(MAX_TOOL_ROUNDS):
            turn = self.brain.complete(
                conversation.messages, self.system_prompt, tools
            )

            if not turn.tool_calls:
                text = turn.text.strip() or FALLBACK_TEXT
                conversation.messages.append({"role": "model", "text": text})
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
                name="registrar_proposta",
                description=(
                    "Registra uma proposta PENDENTE de aprovação humana. Use "
                    "somente depois de apresentar o resumo ao cliente. Nunca "
                    "use para dizer que algo foi confirmado."
                ),
                parameters={
                    "type": "object",
                    "properties": {
                        "tipo": {
                            "type": "string",
                            "enum": list(PROPOSAL_KINDS),
                            "description": (
                                "agendamento (banho/tosa), reserva (hotel), "
                                "pedido (produtos) ou atendimento_humano."
                            ),
                        },
                        "resumo": {
                            "type": "string",
                            "description": "Resumo curto do que está sendo proposto.",
                        },
                        "dados": {
                            "type": "object",
                            "description": (
                                "Campos coletados, como tutor, animal, porte, "
                                "serviço, data, itens e valores."
                            ),
                        },
                    },
                    "required": ["tipo", "resumo"],
                },
                func=lambda tipo, resumo, dados=None: self._register_proposal(
                    conversation, tipo, resumo, dados
                ),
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
                func=lambda motivo: self._register_proposal(
                    conversation,
                    "atendimento_humano",
                    "Cliente encaminhado para atendimento humano.",
                    {"motivo": motivo},
                ),
            ),
        ]
        return {tool.name: tool for tool in tools}

    def _register_proposal(
        self,
        conversation: Conversation,
        tipo: str,
        resumo: str,
        dados: dict[str, Any] | None = None,
    ):
        kind = (tipo or "").strip().lower()
        if kind not in PROPOSAL_KINDS:
            return {
                "erro": (
                    "tipo inválido; use um de: "
                    + ", ".join(PROPOSAL_KINDS)
                )
            }
        summary = (resumo or "").strip()
        if not summary:
            return {"erro": "o resumo da proposta é obrigatório"}

        proposal = Proposal(
            id=len(conversation.proposals) + 1,
            kind=kind,
            summary=summary,
            details=dict(dados or {}),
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


class GeminiBrain:
    """Implementação do `Brain` usando o SDK oficial `google-genai`."""

    def __init__(self, api_key: str | None = None, model: str | None = None):
        self.api_key = api_key if api_key is not None else getattr(
            settings, "GEMINI_API_KEY", ""
        )
        self.model = model or getattr(
            settings, "GEMINI_MODEL", "gemini-2.5-flash"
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
