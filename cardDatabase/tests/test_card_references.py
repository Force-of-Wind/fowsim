"""
Tests for links between cards whose names appear in ability texts.
"""

import pytest

from cardDatabase.models.CardType import AbilityText, Card
from cardDatabase.templatetags.card_database_tags import add_card_reference_links, card_referenced_by


def create_card(name, card_id, ability_text=None):
    card = Card.objects.create(name=name, name_without_punctuation=name, card_id=card_id, rarity="R")
    if ability_text:
        card.ability_texts.add(AbilityText.objects.create(text=ability_text))
    return card


@pytest.mark.django_db
class TestAddCardReferenceLinks:
    @pytest.fixture(autouse=True)
    def binding_chain(self):
        return create_card("Binding Chain", "VIN001-061")

    def test_links_card_name(self):
        output = add_card_reference_links('Search your main deck for a card named "Binding Chain".')
        assert output.count('class="referenced-card"') == 1
        assert output.startswith('Search your main deck for a card named "<a ')
        assert output.endswith('</a>".')

    def test_does_not_link_gods_art_name(self):
        text = 'God\'s Art "Binding Chain" {U}{B}: Rest target resonator.'
        assert add_card_reference_links(text) == text

    def test_links_only_the_card_when_gods_art_has_the_same_name(self):
        gods_art = 'God\'s Art "Binding Chain" {U}{B}: Search for a card named '
        output = add_card_reference_links(f'{gods_art}"Binding Chain".')
        assert output.startswith(f'{gods_art}"<a ')
        assert output.count('class="referenced-card"') == 1

    def test_links_card_after_gods_art_abilities_of(self):
        output = add_card_reference_links('You may play God\'s Art abilities of "Binding Chain" again.')
        assert output.count('class="referenced-card"') == 1

    def test_does_not_change_unknown_names(self):
        text = 'Put a "Unknown Token" into the field.'
        assert add_card_reference_links(text) == text


@pytest.mark.django_db
class TestCardReferencedBy:
    def test_ignores_gods_art_names(self):
        card = create_card("Binding Chain", "VIN001-061")
        create_card("Valentina", "SDAO2-031J", 'God\'s Art "Binding Chain" {U}{B}: Rest target resonator.')
        searcher = create_card("Searcher", "TST-001", 'Search your main deck for a card named "Binding Chain".')
        both = create_card("Both", "TST-002", 'God\'s Art "Binding Chain" {U}: Search for "Binding Chain".')
        assert set(card_referenced_by(card)) == {searcher, both}

    def test_name_with_special_characters(self):
        card = create_card("Who? (Me+You)", "TST-003")
        searcher = create_card("Searcher", "TST-001", 'Search for a card named "Who? (Me+You)".')
        assert list(card_referenced_by(card)) == [searcher]
