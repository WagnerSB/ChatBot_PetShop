"""Skills em markdown que formam o prompt do sistema.

As regras ficam em `skills/`, um arquivo por grupo. O prompt é montado sempre na
mesma ordem: primeiro as regras comuns a qualquer conversa, depois o índice e as
skills dos setores. A data e a hora atuais não entram aqui: ficam no bloco
`[Contexto atual]` da mensagem mais recente do cliente. Esse prefixo estável é o
que permite aproveitar o cache de entrada do Gemini entre mensagens da mesma
conversa.
"""

from dataclasses import dataclass
from pathlib import Path


SKILLS_DIR = Path(__file__).resolve().parents[2] / "skills"


@dataclass(frozen=True)
class Skill:
    """Uma skill carregada de um arquivo markdown."""

    name: str
    filename: str
    when: str
    rules: str

    @property
    def path(self) -> Path:
        return SKILLS_DIR / self.filename

    @property
    def link(self) -> str:
        return f"skills/{self.filename}"

    def read(self) -> str:
        try:
            return self.path.read_text(encoding="utf-8").strip()
        except OSError as exc:
            raise RuntimeError(
                f"skill não encontrada em {self.path}: {exc}"
            ) from exc


# A ordem é intencional: regras comuns primeiro, setores depois. O bloco
# dinâmico (data/hora) fica fora deste prompt, sempre no final.
SKILLS = (
    Skill(
        "Atendimento",
        "atendimento.md",
        "todas as conversas",
        "RN01–RN03, RN24–RN27",
    ),
    Skill(
        "Formato",
        "formato.md",
        "em toda resposta ao cliente",
        "RN03, RN22",
    ),
    Skill(
        "Propostas",
        "propostas.md",
        "antes de preparar, confirmar ou registrar uma operação",
        "RN07, RN08, RN19, RN20, RN22, RN23",
    ),
    Skill(
        "Datas e horários",
        "datas_horarios.md",
        "ao interpretar ou validar datas, horários e funcionamento",
        "RN07, RN11",
    ),
    Skill(
        "Banho e tosa",
        "banho_tosa.md",
        "quando o assunto for banho ou tosa",
        "RN02, RN04–RN08",
    ),
    Skill(
        "Hotel",
        "hotel.md",
        "quando o assunto for hospedagem",
        "RN09–RN14",
    ),
    Skill(
        "Produtos",
        "produtos.md",
        "quando o assunto for venda de produtos",
        "RN15–RN21",
    ),
)


def skill_index() -> str:
    """Índice em markdown que linka cada arquivo de skill."""
    lines = [
        "## Índice de skills",
        "",
        "As regras são carregadas de arquivos markdown e fazem parte destas "
        "instruções. O índice indica o arquivo e quando cada grupo se aplica.",
        "",
        "| Skill | Arquivo | Quando se aplica | Regras de negócio |",
        "| --- | --- | --- | --- |",
    ]
    for skill in SKILLS:
        lines.append(
            f"| {skill.name} | [{skill.filename}]({skill.link}) | "
            f"{skill.when} | {skill.rules} |"
        )
    return "\n".join(lines)


# As quatro primeiras são comuns a qualquer conversa e ficam no início do
# prompt; as demais são específicas de um setor.
COMMON_SKILLS = SKILLS[:4]
SECTOR_SKILLS = SKILLS[4:]


def compose_system_prompt() -> str:
    """Monta o prompt estático na ordem usada pelo agente."""
    parts = [skill.read() for skill in COMMON_SKILLS]
    parts.append(skill_index())
    parts.extend(skill.read() for skill in SECTOR_SKILLS)
    return "\n\n---\n\n".join(parts)


SYSTEM_PROMPT = compose_system_prompt()
