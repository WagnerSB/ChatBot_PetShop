"""Formatação de dados do agente em texto simples.

As respostas ao cliente e os blocos de rascunho/proposta não usam JSON: listas
de itens viram linhas de texto e dicionários viram pares "Rótulo: valor".
"""

from decimal import Decimal

FIELD_LABELS = {
    "animal": "Animal",
    "data": "Data",
    "data_fim": "Data de saída",
    "data_inicio": "Data de entrada",
    "descricao": "Descrição",
    "diarias": "Diárias",
    "entrega": "Entrega",
    "forma_entrega": "Forma de entrega",
    "forma_pagamento": "Forma de pagamento",
    "horario": "Horário",
    "itens": "Itens",
    "motivo": "Motivo",
    "porte": "Porte",
    "preco": "Preço",
    "produto": "Produto",
    "quantidade": "Quantidade",
    "retirada": "Retirada",
    "servico": "Serviço",
    "servicos": "Serviços",
    "tutor": "Tutor",
    "valor": "Valor",
}


def label(key) -> str:
    text = str(key).strip()
    return FIELD_LABELS.get(
        text.lower(), text.replace("_", " ").capitalize()
    )


def format_scalar(value) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "sim" if value else "não"
    if isinstance(value, Decimal):
        return f"{value:.2f}".replace(".", ",")
    return str(value).strip()


def inline(value) -> str:
    """Representa um valor em uma única linha, sem chaves nem colchetes."""
    if isinstance(value, dict):
        return "; ".join(
            f"{label(key)}: {inline(item)}" for key, item in value.items()
        )
    if isinstance(value, (list, tuple, set)):
        return "; ".join(inline(item) for item in value)
    return format_scalar(value)


def format_value(value) -> list[str]:
    """Representa um valor em linhas de texto simples, sem JSON."""
    if isinstance(value, dict):
        return [f"{label(key)}: {inline(item)}" for key, item in value.items()]
    if isinstance(value, (list, tuple, set)):
        lines = []
        for item in value:
            rendered = inline(item)
            if rendered:
                lines.append(f"- {rendered}")
        return lines
    rendered = format_scalar(value)
    return [rendered] if rendered else []


def format_details(details, indent: str = "    ") -> list[str]:
    """Lista os campos de um rascunho ou proposta em texto simples."""
    lines = []
    for key, value in (details or {}).items():
        if isinstance(value, (dict, list, tuple, set)):
            rendered = format_value(value)
            if not rendered:
                continue
            lines.append(f"{indent}- {label(key)}:")
            lines.extend(f"{indent}  {line}" for line in rendered)
        else:
            rendered = format_scalar(value)
            if rendered:
                lines.append(f"{indent}- {label(key)}: {rendered}")
    return lines


def as_text(details) -> str:
    """Bloco de texto com os campos, usado para o agente copiar ao cliente."""
    return "\n".join(format_details(details, indent="  "))


def format_brl(amount) -> str:
    """Valor em reais no formato das respostas: R$ 1.234,56."""
    text = f"{Decimal(str(amount)):,.2f}"
    text = text.replace(",", "_").replace(".", ",").replace("_", ".")
    return f"R$ {text}"
