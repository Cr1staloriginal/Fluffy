"""Проверки базовых компонентов Discord Components V2."""

import unittest

import discord

from utils.components_v2 import FluffyLayoutView


class ComponentsV2Tests(unittest.TestCase):
    def test_view_uses_layout_view(self):
        view = FluffyLayoutView()
        self.assertIsInstance(view, discord.ui.LayoutView)

    def test_add_text_container(self):
        view = FluffyLayoutView()
        container = view.add_text_container("# Fluffy\nПривет!")
        self.assertIsInstance(container, discord.ui.Container)
        self.assertEqual(len(view.children), 1)

    def test_empty_text_is_rejected(self):
        view = FluffyLayoutView()
        with self.assertRaises(ValueError):
            view.add_text_container("   ")


if __name__ == "__main__":
    unittest.main()
