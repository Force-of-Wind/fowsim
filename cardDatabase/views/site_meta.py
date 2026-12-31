from django.http import JsonResponse
from django.shortcuts import redirect
from django.templatetags.static import static
from django.views.decorators.cache import cache_control

from fowsim import constants as CONS


@cache_control(public=True, max_age=60 * 60 * 24)
def web_manifest(request):
    manifest = {
        "name": "Force of Wind",
        "short_name": "FoWind",
        "description": CONS.SITE_DESCRIPTION,
        "start_url": "/",
        "display": "standalone",
        "background_color": CONS.BRAND_MINT,
        "theme_color": CONS.BRAND_NIGHT,
        "icons": [
            {"src": static("img/brand/icon-192.png"), "sizes": "192x192", "type": "image/png"},
            {"src": static("img/brand/icon-512.png"), "sizes": "512x512", "type": "image/png"},
            {
                "src": static("img/brand/icon-maskable-512.png"),
                "sizes": "512x512",
                "type": "image/png",
                "purpose": "maskable",
            },
        ],
    }
    return JsonResponse(manifest, content_type="application/manifest+json")


def favicon(request):
    return redirect(static("img/brand/favicon.ico"))
