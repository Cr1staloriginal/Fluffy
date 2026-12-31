"""Регрессионные проверки Discord.py UI и Components V2."""

import unittest

import discord

from discord import app_commands

from migration.cogs.tickets import CreateTicketView, TicketModal, Tickets
from migration.cogs.suggestions import SuggestionModal
from migration.cogs.temporary_voice import VoiceRoomModal


class DiscordPyModalTests(unittest.TestCase):
    def test_ticket_modal_uses_discord_py_text_input_api(self):
        modal = TicketModal("Общий вопрос")
        self.assertEqual(len(modal.children), 1)
        self.assertEqual(modal.children[0].custom_id, "ticket_reason")

    def test_suggestion_modal_uses_discord_py_text_input_api(self):
        modal = SuggestionModal()
        self.assertEqual(len(modal.children), 1)
        self.assertEqual(modal.children[0].custom_id, "suggestion_text")

    def test_temporary_voice_modal_uses_discord_py_text_input_api(self):
        modal = VoiceRoomModal(None, "limit")
        self.assertEqual(len(modal.children), 1)
        self.assertEqual(modal.children[0].custom_id, "value")

    def test_ticket_setup_panel_is_a_components_v2_layout_view(self):
        view = CreateTicketView()
        self.assertTrue(view.is_persistent())
        self.assertGreater(len(view.children), 0)

    def test_ticket_panel_text_uses_real_line_breaks(self):
        view = CreateTicketView()
        container = view.children[0]
        text_displays = [
            child for child in container.children
            if isinstance(child, discord.ui.TextDisplay)
        ]
        rendered_text = "\n".join(item.content for item in text_displays)
        self.assertIn("Центр обращений", rendered_text)
        self.assertIn("Создай тикет", rendered_text)
        self.assertNotIn("\\n", rendered_text)

    def test_setup_tickets_is_a_native_application_command(self):
        command = Tickets.setup_tickets
        self.assertIsInstance(command, app_commands.Command)
        self.assertEqual(command.name, "setup_tickets")


if __name__ == "__main__":
    unittest.main()
