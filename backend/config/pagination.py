from rest_framework.pagination import PageNumberPagination


class FlexiblePageNumberPagination(PageNumberPagination):
    """PageNumberPagination allowing optional `?page_size=` or `?limit=` up to 500."""

    page_size_query_param = "page_size"
    max_page_size = 500

    def get_page_size(self, request):
        if self.page_size_query_param not in request.query_params and "limit" in request.query_params:
            try:
                val = int(request.query_params.get("limit") or 0)
                if val > 0:
                    return min(val, self.max_page_size)
            except (TypeError, ValueError):
                pass
        return super().get_page_size(request)

