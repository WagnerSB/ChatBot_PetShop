"""Comando interativo para conversar com o agente no terminal."""

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from core.agent import GeminiBrain, PetShopAgent
from core.channels.console import run_session


class Command(BaseCommand):
    help = "Conversa com o atendente virtual do pet shop no terminal."

    def add_arguments(self, parser):
        parser.add_argument(
            "--model",
            default=None,
            help=(
                "Modelo Gemini a usar. Padrão: GEMINI_MODEL do .env "
                f"({getattr(settings, 'GEMINI_MODEL', 'gemini-2.5-flash')})."
            ),
        )

    def handle(self, *args, **options):
        if not getattr(settings, "GEMINI_API_KEY", ""):
            raise CommandError(
                "Defina GEMINI_API_KEY no arquivo .env (veja .env.example) "
                "antes de iniciar o atendimento."
            )

        agent = PetShopAgent(brain=GeminiBrain(model=options.get("model")))
        run_session(agent, write=self.stdout.write)
