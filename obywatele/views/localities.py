from django.http import JsonResponse
from django.views.decorators.http import require_GET

from obywatele.localities import search_localities
from obywatele.models import Country


def _catalog_access_allowed(request):
    """The picker is used in onboarding, which is session-based, not login-based."""
    if request.user.is_authenticated:
        return True
    return bool(request.session.get('onboarding_user_id'))


@require_GET
def locality_search(request):
    """Limited autocomplete for the locality picker, always scoped to one country."""
    if not _catalog_access_allowed(request):
        return JsonResponse({'results': []}, status=403)

    country_code = (request.GET.get('country') or '').strip().upper()
    query = (request.GET.get('q') or '').strip()
    if len(country_code) != 2:
        return JsonResponse({'error': 'country is required'}, status=400)
    if len(query) < 2:
        return JsonResponse({'results': []})
    country = Country.objects.filter(code=country_code).first()
    if country is None:
        return JsonResponse({'error': 'unknown country'}, status=400)

    results = [
        {'id': locality.pk, 'name': locality.name, 'context': locality.disambiguation, 'label': f'{locality.name} ({locality.disambiguation})' if locality.disambiguation else locality.name}
        for locality in search_localities(country, query)
    ]
    return JsonResponse({'results': results})
