from django.core.files.storage import default_storage
from django.core.management.base import BaseCommand, CommandError
from django.db.models import Q

from cardDatabase.models.CardType import Card
from fowsim import constants as CONS


class Command(BaseCommand):
    help = (
        "Associates cards in the database with images in the storage backend based on their card_id, "
        "looking for cards/<card_id>.jpg. Without filters every card is checked; use --set / --card-id "
        "to scope the run to the cards you just uploaded images for, and --missing-only to leave cards "
        "that already have an image alone."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--set",
            action="append",
            dest="sets",
            default=None,
            metavar="SET_CODE",
            help=(
                "Only process cards in this set, e.g. --set ABC-WB. May be repeated or given as a "
                "comma separated list. Matches the set code part of card_id, not a prefix search."
            ),
        )
        parser.add_argument(
            "--card-id",
            action="append",
            dest="card_ids",
            default=None,
            metavar="CARD_ID",
            help="Only process this card_id, e.g. --card-id ABC-WD-064^. May be repeated or comma separated.",
        )
        parser.add_argument(
            "--missing-only",
            action="store_true",
            help="Only process cards that currently have no image assigned.",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Report what would be assigned without modifying anything.",
        )

    @staticmethod
    def split_values(values):
        """--set A,B --set C  ->  ['A', 'B', 'C']"""
        result = []
        for value in values or []:
            result.extend(part.strip() for part in value.split(",") if part.strip())
        return result

    def get_queryset(self, sets, card_ids):
        cards = Card.objects.all()

        selector = Q()
        for set_code in sets:
            # Cards are <set_code>-<number>, but some oddities ("D2 Buy a Box") are just the set code
            selector |= Q(card_id__startswith=f"{set_code}-") | Q(card_id=set_code)
        for card_id in card_ids:
            selector |= Q(card_id=card_id)

        if selector:
            cards = cards.filter(selector)

        return cards.order_by("card_id")

    def find_image_path(self, card):
        # Always a forward slash: these are storage keys, not local filesystem paths
        card_image_path = f"cards/{card.card_id}.jpg"
        if default_storage.exists(card_image_path):
            return card_image_path

        # Double sided cards often share a single file with their front side. Deliberately only "^":
        # stripping the "J" or "*" side characters would hand a J-Ruler its Ruler's artwork.
        if CONS.DOUBLE_SIDED_CARD_CHARACTER in card.card_id:
            fallback = card_image_path.replace(CONS.DOUBLE_SIDED_CARD_CHARACTER, "")
            if default_storage.exists(fallback):
                return fallback

        return None

    def handle(self, *args, **options):
        sets = self.split_values(options["sets"])
        card_ids = self.split_values(options["card_ids"])
        missing_only = options["missing_only"]
        dry_run = options["dry_run"]

        cards = self.get_queryset(sets, card_ids)

        total = cards.count()
        if total == 0:
            raise CommandError("No cards matched the given filters.")

        skipped = 0
        if missing_only:
            cards = cards.filter(Q(_card_image="") | Q(_card_image__isnull=True))
            skipped = total - cards.count()
            total -= skipped

        if sets or card_ids:
            self.stdout.write(f"Checking {total} card(s) matching the given filters.")
        else:
            self.stdout.write(
                f"Checking all {total} card(s). Pass --set or --card-id to scope this to a single import."
            )

        if skipped:
            self.stdout.write(f"Skipping {skipped} card(s) that already have an image (--missing-only).")

        assigned = []
        unchanged = 0
        missing = []

        for card in cards.iterator():
            card_image_path = self.find_image_path(card)

            if card_image_path is None:
                missing.append(card.card_id)
                continue

            if card._card_image and card._card_image.name == card_image_path:
                unchanged += 1
                continue

            assigned.append((card.card_id, card._card_image.name or None, card_image_path))

            if not dry_run:
                card._card_image = card_image_path
                # Saving triggers resize_image_if_new, which rewrites the file as a 480x670 JPEG
                card.save()

        prefix = "[dry-run] " if dry_run else ""
        for card_id, previous, card_image_path in assigned:
            was = f" (was {previous})" if previous else ""
            self.stdout.write(f"{prefix}{card_id} -> {card_image_path}{was}")

        for card_id in missing:
            self.stdout.write(self.style.WARNING(f"No image found for {card_id}"))

        summary = f"{prefix}{len(assigned)} assigned, {unchanged} already correct, {len(missing)} without an image"
        summary += f", {skipped} skipped." if skipped else "."
        if missing:
            self.stdout.write(self.style.WARNING(summary))
        else:
            self.stdout.write(self.style.SUCCESS(summary))
