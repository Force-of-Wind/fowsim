from django.core.paginator import Paginator

from fowsim import constants as CONS


def get_page_size(request):
    try:
        page_size = int(request.GET.get("num_per_page", CONS.DEFAULT_PAGE_SIZE))
    except ValueError:
        return CONS.DEFAULT_PAGE_SIZE
    return page_size if page_size > 0 else CONS.DEFAULT_PAGE_SIZE


def paginate(request, object_list, page_size):
    paginator = Paginator(object_list, page_size)
    page = paginator.get_page(request.GET.get("page"))
    page_range = list(paginator.get_elided_page_range(number=page.number, on_each_side=1, on_ends=1))
    return page, page_range
