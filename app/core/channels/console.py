"""Canal de console: conversa com o agente no terminal.

Uso: `manage.py chat` a partir da pasta `app/`. A leitura e a escrita são
injetáveis para permitir testes sem terminal interativo.
"""

from typing import Callable

from ..agent import AgentReply, AgentUnavailable, Conversation, PetShopAgent


BANNER = """\
Atendente virtual do pet shop (Gemini)
Banho e tosa | Hotel para cães | Produtos
---
Digite sua mensagem. Comandos: /ajuda, /limpar, /sair.
"""

HELP_TEXT = """\
Comandos disponíveis:
  /ajuda   mostra esta ajuda
  /limpar  reinicia a conversa, descartando histórico e propostas
  /sair    encerra o atendimento

As propostas aparecem marcadas como pendentes: nada é agendado, reservado ou
vendido sem aprovação de um atendente humano.
"""

EXIT_COMMANDS = {"/sair", "/exit", "sair", "exit", "quit"}
HELP_COMMANDS = {"/ajuda", "/help", "ajuda"}
RESET_COMMANDS = {"/limpar", "/reset", "limpar"}

PROMPT = "Você: "


def format_proposal(reply: AgentReply) -> list[str]:
    lines = []
    for proposal in reply.proposals:
        kind = proposal.kind.replace("_", " ")
        lines.append("")
        lines.append(
            f"  [proposta #{proposal.id} - {kind} - {proposal.status}]"
        )
        lines.append(f"  {proposal.summary}")
        for key, value in proposal.details.items():
            lines.append(f"    - {key}: {value}")
        lines.append(
            "  Confirmação pendente de um atendente humano."
        )
    return lines


def format_reply(reply: AgentReply) -> str:
    """Mensagem do agente com as propostas pendentes renderizadas."""
    lines = [f"Atendente: {reply.text}"]
    lines.extend(format_proposal(reply))
    return "\n".join(lines)


def run_session(
    agent: PetShopAgent,
    conversation: Conversation | None = None,
    read: Callable[[str], str] | None = None,
    write: Callable[[str], None] = print,
) -> Conversation:
    """Conversa até o cliente sair ou a entrada terminar."""
    conversation = conversation or Conversation()
    read = read or input
    write(BANNER)

    while True:
        try:
            line = read(PROMPT)
        except (EOFError, KeyboardInterrupt):
            write("\nAtendimento encerrado.")
            return conversation

        command = line.strip().casefold()
        if command in EXIT_COMMANDS:
            write("Atendimento encerrado.")
            return conversation
        if command in HELP_COMMANDS:
            write(HELP_TEXT)
            continue
        if command in RESET_COMMANDS:
            conversation = Conversation()
            write("Conversa reiniciada.")
            continue
        if not line.strip():
            continue

        try:
            reply = agent.respond(conversation, line.strip())
        except AgentUnavailable as exc:
            write(f"[erro] {exc}")
            continue

        write(format_reply(reply))
