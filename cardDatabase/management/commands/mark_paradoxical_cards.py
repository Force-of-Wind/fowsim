"""
Marks existing prod cards as Paradoxical by attaching the ``Paradoxical`` ``Type`` to every
card whose JSON ``type`` array contains ``"Paradoxical"``.

The card JSON is the source of truth (see implementation-plan.md §8c). This is a narrow
type-attach pass: it only touches the ``types`` M2M (not card text/images), and the
``m2m_changed`` signal recomputes ``grouping_key``/``display_name`` as the type is added.

Cards not yet present in the DB are skipped (they'll get the type when added via Add Card or
a future import).

Usage:
    python manage.py mark_paradoxical_cards            # dry-run
    python manage.py mark_paradoxical_cards --commit   # apply
"""

import json

from django.core.management.base import BaseCommand
from django.db import transaction

from fowsim import constants as CONS
from cardDatabase.models.CardType import Card, Type


class Command(BaseCommand):
    help = "Attaches the Paradoxical Type to existing cards flagged Paradoxical in the card JSON."

    def add_arguments(self, parser):
        parser.add_argument(
            "--json-path",
            default="cardDatabase/static/cards.json",
            help="Path to the card JSON (defaults to the importjson source).",
        )
        parser.add_argument(
            "--paradoxical-file",
            default=None,
            help=(
                "Path to a curated list of Paradoxical card ids, used instead of --json-path. "
                "Accepts either a bare JSON list of ids or an export of the form "
                '{\"cards\": [{\"id\": ..., \"printingIds\": [...]}]}. '
                "Use this while the importjson source does not yet carry the Paradoxical type."
            ),
        )
        parser.add_argument(
            "--commit",
            action="store_true",
            help="Actually attach the type. Without this the command is a dry-run.",
        )

    @staticmethod
    def normalise_id(card_id):
        # importjson normalises "*" in card ids to the double-sided character.
        return card_id.replace("*", CONS.DOUBLE_SIDED_CARD_CHARACTER)

    def read_card_json_ids(self, json_path):
        """Pull Paradoxical ids out of the importjson source (fow -> clusters -> sets -> cards)."""
        with open(json_path, encoding="utf-8") as json_file:
            data = json.load(json_file)

        paradoxical_ids = []
        for cluster in data["fow"]["clusters"]:
            for fow_set in cluster["sets"]:
                for card in fow_set["cards"]:
                    if CONS.CARD_TYPE_PARADOXICAL in card.get("type", []):
                        paradoxical_ids.append(self.normalise_id(card["id"]))
        return paradoxical_ids

    def read_curated_ids(self, path):
        """Read a curated id list: either ["AVL-002", ...] or {"cards": [{"id", "printingIds"}]}."""
        with open(path, encoding="utf-8") as json_file:
            data = json.load(json_file)

        if isinstance(data, dict):
            entries = data.get("cards", [])
        else:
            entries = data

        paradoxical_ids = []
        for entry in entries:
            if isinstance(entry, str):
                paradoxical_ids.append(self.normalise_id(entry))
                continue
            # An export entry: every printing of the card carries the type.
            for printing_id in entry.get("printingIds") or [entry["id"]]:
                paradoxical_ids.append(self.normalise_id(printing_id))

        # Preserve order but drop duplicates (printingIds often repeats the id itself).
        return list(dict.fromkeys(paradoxical_ids))

    def handle(self, *args, **options):
        commit = options["commit"]
        if not commit:
            self.stdout.write(self.style.WARNING("DRY-RUN: no changes will be written (pass --commit to write).\n"))

        if options["paradoxical_file"]:
            paradoxical_ids = self.read_curated_ids(options["paradoxical_file"])
            source = options["paradoxical_file"]
        else:
            paradoxical_ids = self.read_card_json_ids(options["json_path"])
            source = options["json_path"]

        self.stdout.write(f"{len(paradoxical_ids)} card(s) flagged Paradoxical in {source}.\n")
        if not paradoxical_ids:
            self.stdout.write(
                self.style.WARNING(
                    f"{source} lists no Paradoxical cards. If that is unexpected, the source predates the "
                    "Paradoxical type - pass a curated list with --paradoxical-file instead."
                )
            )
            return

        to_mark = []
        skipped = []
        for card_id in paradoxical_ids:
            card = Card.objects.filter(card_id=card_id).first()
            if card is None:
                skipped.append(card_id)
                continue
            if card.is_paradoxical:
                continue  # already marked, idempotent
            to_mark.append(card)

        for card in to_mark:
            self.stdout.write(f"  - {card.card_id} '{card.name}'")
        if skipped:
            self.stdout.write(self.style.WARNING(f"\nSkipping {len(skipped)} card(s) not yet in DB: {skipped}"))

        if not commit:
            self.stdout.write(self.style.WARNING(f"\nDry-run: would mark {len(to_mark)} card(s). Re-run with --commit."))
            return

        paradoxical_type, _ = Type.objects.get_or_create(name=CONS.CARD_TYPE_PARADOXICAL)
        with transaction.atomic():
            for card in to_mark:
                card.types.add(paradoxical_type)  # m2m_changed recomputes grouping_key/display_name
        self.stdout.write(self.style.SUCCESS(f"\nMarked {len(to_mark)} card(s) as Paradoxical."))
