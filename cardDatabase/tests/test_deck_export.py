"""
Deck export lists. Each target groups the deck's zones into its own sections. Only the TCG
Arena list marks paradoxical cards; only the Alceria list spells out the printing. All of
them export a card's front side and move runes parked in the ruler area where they belong.
"""

import pytest

from cardDatabase.models import DeckList
from cardDatabase.models.CardType import Card
from cardDatabase.models.DeckList import DeckListCard, DeckListZone, UserDeckListZone
from cardDatabase.templatetags.card_database_tags import alceria_list, tcga_list, untap_list
from fowsim import constants as CONS


def _make_card(name, card_id, card_colour, types=()):
    card = Card.objects.create(name=name, name_without_punctuation=name, card_id=card_id, rarity="R")
    card.colours.add(card_colour)
    for card_type in types:
        card.types.add(card_type)
    card.recompute_grouping(save=True)
    card.refresh_from_db()
    return card


@pytest.fixture
def deck_with_zones(profile, format_obj):
    decklist = DeckList.objects.create(profile=profile, name="Export Deck", deck_format=format_obj)

    def add(zone_name, card, quantity=1, position=1):
        zone, _ = DeckListZone.objects.get_or_create(name=zone_name)
        user_zone, _ = UserDeckListZone.objects.get_or_create(
            decklist=decklist, zone=zone, defaults={"position": UserDeckListZone.objects.count()}
        )
        return DeckListCard.objects.create(
            decklist=decklist, card=card, zone=user_zone, quantity=quantity, position=position
        )

    return decklist, add


def _cards_of(decklist):
    return list(decklist.cards.select_related("card", "zone__zone").prefetch_related("card__types").all())


@pytest.mark.django_db
class TestParadoxicalMarking:
    def test_tcga_marks_paradoxical_cards_only(self, deck_with_zones, card_colour, card_type, paradoxical_type):
        decklist, add = deck_with_zones
        normal = _make_card("Twin Soul", "EX-001", card_colour, [card_type])
        paradox = _make_card("Twin Soul", "EX-002", card_colour, [card_type, paradoxical_type])
        add("Main Deck", normal, quantity=4)
        add("Main Deck", paradox, quantity=2, position=2)

        cards = _cards_of(decklist)
        tcga = tcga_list(cards)

        assert "4 Twin Soul\n" in tcga
        assert f"2 Twin Soul{CONS.PARADOXICAL_DISPLAY_SUFFIX}\n" in tcga
        assert tcga.count(" (Paradoxical)") == 1

    def test_untap_never_marks_paradoxical_cards(self, deck_with_zones, card_colour, card_type, paradoxical_type):
        decklist, add = deck_with_zones
        paradox = _make_card("Twin Soul", "EX-002", card_colour, [card_type, paradoxical_type])
        add("Main Deck", paradox, quantity=2)

        untap = untap_list(_cards_of(decklist))

        assert "2 Twin Soul\n" in untap
        assert "(Paradoxical)" not in untap

    def test_paradoxical_marking_costs_no_extra_queries(
        self, deck_with_zones, card_colour, card_type, paradoxical_type, django_assert_num_queries
    ):
        decklist, add = deck_with_zones
        for index in range(5):
            add(
                "Main Deck",
                _make_card(f"Card {index}", f"EX-10{index}", card_colour, [card_type, paradoxical_type]),
                position=index + 1,
            )

        cards = _cards_of(decklist)  # Prefetch happens here
        with django_assert_num_queries(0):
            tcga_list(cards)


@pytest.mark.django_db
class TestExportSections:
    def test_tcga_sections(self, deck_with_zones, card_colour, card_type):
        decklist, add = deck_with_zones
        add("Ruler", _make_card("A Ruler", "EX-201", card_colour, [card_type]))
        add("Main Deck", _make_card("A Resonator", "EX-202", card_colour, [card_type]), quantity=4)
        add("Magic Stone Deck", _make_card("A Stone", "EX-203", card_colour, [card_type]), quantity=10)
        add("Side Deck", _make_card("A Sider", "EX-204", card_colour, [card_type]), quantity=3)
        add("Rune Deck", _make_card("A Rune", "EX-205", card_colour, [card_type]), quantity=2)

        tcga = tcga_list(_cards_of(decklist))

        #  Ruler, main deck and stones all go into the one maindeck section
        assert tcga.index("//maindeck") < tcga.index("//extra-deck") < tcga.index("//sideboard")
        assert "1 A Ruler\n" in tcga and "4 A Resonator\n" in tcga and "10 A Stone\n" in tcga
        assert "2 A Rune\n" in tcga
        assert "3 A Sider\n" in tcga

    def test_untap_sections(self, deck_with_zones, card_colour, card_type):
        decklist, add = deck_with_zones
        add("Ruler", _make_card("A Ruler", "EX-301", card_colour, [card_type]))
        add("Main Deck", _make_card("A Resonator", "EX-302", card_colour, [card_type]), quantity=4)
        add("Magic Stone Deck", _make_card("A Stone", "EX-303", card_colour, [card_type]), quantity=10)
        add("Side Deck", _make_card("A Sider", "EX-304", card_colour, [card_type]), quantity=3)

        untap = untap_list(_cards_of(decklist))

        assert untap.index("//deck-1") < untap.index("//play-1") < untap.index("//sideboard-1")
        assert untap.index("//sideboard-1") < untap.index("//deck-2")
        assert "1 A Ruler\n" in untap and "10 A Stone\n" in untap

    def test_empty_zones_produce_no_section(self, deck_with_zones, card_colour, card_type):
        decklist, add = deck_with_zones
        add("Main Deck", _make_card("Only Card", "EX-401", card_colour, [card_type]))

        tcga = tcga_list(_cards_of(decklist))
        untap = untap_list(_cards_of(decklist))

        assert "//sideboard" not in tcga and "//extra-deck" not in tcga and "//others" not in tcga
        assert "//play-1" not in untap and "//deck-2" not in untap

    def test_empty_deck_exports_nothing(self, profile, format_obj):
        decklist = DeckList.objects.create(profile=profile, name="Empty", deck_format=format_obj)
        assert tcga_list(_cards_of(decklist)) == ""
        assert untap_list(_cards_of(decklist)) == ""


@pytest.fixture
def rune_type():
    from cardDatabase.models.CardType import Type

    rune_type, _ = Type.objects.get_or_create(name=CONS.CARD_TYPE_RUNE)
    return rune_type


@pytest.fixture
def extension_rule_type():
    from cardDatabase.models.CardType import Type

    extension_type, _ = Type.objects.get_or_create(name=CONS.CARD_TYPE_EXTENSION_RULE)
    return extension_type


@pytest.mark.django_db
class TestFrontSideExport:
    def test_j_ruler_half_exports_as_its_ruler(self, deck_with_zones, card_colour, card_type):
        decklist, add = deck_with_zones
        _make_card("Pricia", "TAT-001", card_colour, [card_type])
        j_side = _make_card("Pricia [J-Ruler]", "TAT-001J", card_colour, [card_type])
        add("Ruler", j_side)

        for export in (tcga_list(_cards_of(decklist)), untap_list(_cards_of(decklist))):
            assert "1 Pricia\n" in export
            assert "J-Ruler" not in export
        assert "1 Pricia [TAT-001]\n" in alceria_list(_cards_of(decklist))

    def test_colossal_and_double_sided_halves_resolve_to_the_front(self, deck_with_zones, card_colour, card_type):
        decklist, add = deck_with_zones
        _make_card("Warden Front", "DRC-018", card_colour, [card_type])
        _make_card("Colossal Front", "RDE-060", card_colour, [card_type])
        add("Main Deck", _make_card("Warden Back", "DRC-018^", card_colour, [card_type]))
        add("Main Deck", _make_card("Colossal Back", "RDE-060J^", card_colour, [card_type]), position=2)

        alceria = alceria_list(_cards_of(decklist))
        assert "1 Warden Front [DRC-018]\n" in alceria
        assert "1 Colossal Front [RDE-060]\n" in alceria
        assert "Back" not in alceria

    def test_a_half_with_no_front_in_the_database_is_left_alone(self, deck_with_zones, card_colour, card_type):
        decklist, add = deck_with_zones
        add("Main Deck", _make_card("Orphan Back", "ZZZ-999^", card_colour, [card_type]))

        assert "1 Orphan Back [ZZZ-999^]\n" in alceria_list(_cards_of(decklist))

    def test_front_sides_cost_the_same_few_queries_whatever_the_deck_size(
        self, deck_with_zones, card_colour, card_type, django_assert_num_queries
    ):
        """One query for the front sides plus one for their types, not one per card."""
        decklist, add = deck_with_zones
        for index in range(20):
            _make_card(f"Front {index:02}", f"FR-1{index:02}", card_colour, [card_type])
            add(
                "Main Deck",
                _make_card(f"Back {index:02}", f"FR-1{index:02}J", card_colour, [card_type]),
                position=index + 1,
            )

        cards = _cards_of(decklist)
        with django_assert_num_queries(2):
            alceria_list(cards)

    def test_a_deck_of_front_sides_needs_no_lookup_at_all(
        self, deck_with_zones, card_colour, card_type, django_assert_num_queries
    ):
        decklist, add = deck_with_zones
        for index in range(5):
            add(
                "Main Deck", _make_card(f"Front {index}", f"FR-20{index}", card_colour, [card_type]), position=index + 1
            )

        cards = _cards_of(decklist)
        with django_assert_num_queries(0):
            alceria_list(cards)


@pytest.mark.django_db
class TestRulerAreaShortcut:
    def test_runes_in_the_ruler_area_move_to_their_own_section(
        self, deck_with_zones, card_colour, card_type, rune_type
    ):
        decklist, add = deck_with_zones
        add("Ruler", _make_card("A Ruler", "RA-001", card_colour, [card_type]))
        add("Ruler", _make_card("A Rune", "RA-002", card_colour, [rune_type]), position=2)

        alceria = alceria_list(_cards_of(decklist))
        assert "// Ruler\n1 A Ruler [RA-001]\n" in alceria
        assert "// Rune Deck\n1 A Rune [RA-002]\n" in alceria

        tcga = tcga_list(_cards_of(decklist))
        assert "//maindeck\n1 A Ruler\n" in tcga
        assert "//extra-deck\n1 A Rune\n" in tcga

    def test_extension_rules_in_the_ruler_area_move_to_their_own_section(
        self, deck_with_zones, card_colour, card_type, extension_rule_type
    ):
        decklist, add = deck_with_zones
        add("Ruler", _make_card("A Ruler", "RA-003", card_colour, [card_type]))
        add("Ruler", _make_card("A Battleground", "CMB-000", card_colour, [extension_rule_type]), position=2)

        alceria = alceria_list(_cards_of(decklist))
        assert "// Extension Rule Area\n1 A Battleground [CMB-000]\n" in alceria
        assert "// Ruler\n1 A Ruler [RA-003]\n" in alceria

        #  TCG Arena has no extension section and keeps extension rules in the main deck
        tcga = tcga_list(_cards_of(decklist))
        assert "//maindeck\n1 A Ruler\n1 A Battleground\n" in tcga
        assert "//extra-deck" not in tcga

    def test_an_extension_rule_zone_goes_to_the_tcga_main_deck(
        self, deck_with_zones, card_colour, card_type, extension_rule_type
    ):
        """'Extension Rule' must not be swept up by the catch-all 'ex' zone match."""
        decklist, add = deck_with_zones
        add("Main Deck", _make_card("A Resonator", "RA-005", card_colour, [card_type]), quantity=4)
        add(
            "Extension Rule",
            _make_card("A Battleground", "CST-000", card_colour, [extension_rule_type]),
            position=2,
        )

        tcga = tcga_list(_cards_of(decklist))
        assert "//maindeck\n4 A Resonator\n1 A Battleground\n" in tcga
        assert "//extra-deck" not in tcga

        #  Alceria does have a section for them
        assert "// Extension Rule Area\n1 A Battleground [CST-000]\n" in alceria_list(_cards_of(decklist))

    def test_a_rune_zone_still_reaches_the_tcga_extra_deck(self, deck_with_zones, card_colour, rune_type):
        decklist, add = deck_with_zones
        add("Rune Deck", _make_card("A Rune", "RA-006", card_colour, [rune_type]), quantity=2)

        assert "//extra-deck\n2 A Rune\n" in tcga_list(_cards_of(decklist))

    def test_a_rune_in_the_rune_deck_is_not_moved_twice(self, deck_with_zones, card_colour, rune_type):
        decklist, add = deck_with_zones
        add("Rune Deck", _make_card("A Rune", "RA-004", card_colour, [rune_type]))

        assert alceria_list(_cards_of(decklist)).count("// Rune Deck") == 1


@pytest.mark.django_db
class TestAlceriaFormat:
    def test_sections_use_the_comment_prefix_and_deck_order(self, deck_with_zones, card_colour, card_type):
        decklist, add = deck_with_zones
        add("Ruler", _make_card("A Ruler", "AL-001", card_colour, [card_type]))
        add("Main Deck", _make_card("A Resonator", "AL-002", card_colour, [card_type]), quantity=4, position=2)
        add("Magic Stone Deck", _make_card("A Stone", "AL-003", card_colour, [card_type]), quantity=10, position=3)
        add("Side Deck", _make_card("A Sider", "AL-004", card_colour, [card_type]), quantity=3, position=4)

        alceria = alceria_list(_cards_of(decklist))

        assert alceria == (
            "// Ruler\n1 A Ruler [AL-001]\n\n"
            "// Main Deck\n4 A Resonator [AL-002]\n\n"
            "// Magic Stones\n10 A Stone [AL-003]\n\n"
            "// Side Deck\n3 A Sider [AL-004]\n\n"
        )

    def test_same_named_cards_stay_apart_through_their_printing(
        self, deck_with_zones, card_colour, card_type, paradoxical_type
    ):
        decklist, add = deck_with_zones
        add("Main Deck", _make_card("Rukh", "AVL-035", card_colour, [card_type, paradoxical_type]))
        add("Main Deck", _make_card("Rukh", "MPR-067", card_colour, [card_type]), position=2)

        alceria = alceria_list(_cards_of(decklist))
        assert "1 Rukh [AVL-035]\n" in alceria
        assert "1 Rukh [MPR-067]\n" in alceria
        #  Alceria identifies the card by its printing, so it needs no paradoxical marker
        assert "(Paradoxical)" not in alceria

    def test_zones_alceria_does_not_know_are_left_out(self, deck_with_zones, card_colour, card_type):
        decklist, add = deck_with_zones
        add("Main Deck", _make_card("A Resonator", "AL-010", card_colour, [card_type]))
        add("Maybeboard", _make_card("A Maybe", "AL-011", card_colour, [card_type]), position=2)
        add("Tokens", _make_card("A Token", "AL-012", card_colour, [card_type]), position=3)

        alceria = alceria_list(_cards_of(decklist))
        assert "A Resonator" in alceria
        assert "A Maybe" not in alceria and "A Token" not in alceria
        #  The other exports still carry them, in their catch-all section
        assert "A Maybe" in tcga_list(_cards_of(decklist))

    def test_zone_names_are_matched_case_and_spelling_insensitively(self, deck_with_zones, card_colour, card_type):
        decklist, add = deck_with_zones
        add("sideboard", _make_card("A Sider", "AL-020", card_colour, [card_type]), quantity=3)
        add("Stone Deck", _make_card("A Stone", "AL-021", card_colour, [card_type]), quantity=10, position=2)

        alceria = alceria_list(_cards_of(decklist))
        assert "// Side Deck\n3 A Sider [AL-020]\n" in alceria
        assert "// Magic Stones\n10 A Stone [AL-021]\n" in alceria

    def test_empty_deck_exports_nothing(self, profile, format_obj):
        decklist = DeckList.objects.create(profile=profile, name="Empty", deck_format=format_obj)
        assert alceria_list(_cards_of(decklist)) == ""
