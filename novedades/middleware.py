from . import bandeja


class ChipNuevoMiddleware:
    """
    Quita el chip «Nuevo» a quien entra a esa sección (lo anota en su Lectura).
    Solo mira las novedades con chip vigente (como máximo 2), así que casi no cuesta.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_view(self, request, view_func, view_args, view_kwargs):
        user = getattr(request, "user", None)
        coincidencia = getattr(request, "resolver_match", None)
        if request.method == "GET" and user is not None and user.is_authenticated and coincidencia:
            bandeja.entro_a(user, coincidencia.view_name)
        return None
