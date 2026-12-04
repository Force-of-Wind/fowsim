from cardDatabase.models import DeckTag


def clean_deck_tags(raw_slugs):
    """The tags a client asked for by slug: the ones that exist, without repeats, in tag order."""
    if not isinstance(raw_slugs, list | tuple):
        return []
    wanted = {slug for slug in raw_slugs if isinstance(slug, str)}
    return list(DeckTag.objects.filter(slug__in=wanted))
