from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from functools import wraps
from django.shortcuts import render, redirect, get_object_or_404
from django.http import JsonResponse
from django.db.models import Q
from django.core.paginator import Paginator, EmptyPage, PageNotAnInteger
from accounts.models import Dossier


def superuser_required(view_func):
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if not request.user.is_superuser:
            raise PermissionDenied
        return view_func(request, *args, **kwargs)

    return login_required(_wrapped)


def _extract_all_tags():
    """Extract and sort all unique tags from dossiers"""
    all_tags = set()
    for dossier in Dossier.objects.values_list('tags', flat=True).filter(tags__gt=''):
        all_tags.update(tag.strip() for tag in dossier.split(',') if tag.strip())
    return sorted(list(all_tags))


@superuser_required
def dossiers_list(request):
    """List all dossiers with tag filtering and pagination"""
    search_query = request.GET.get("q", "").strip()
    tag_filter = request.GET.get("tag", "").strip()
    
    queryset = Dossier.objects.all().order_by('-updated_at')
    
    if search_query:
        queryset = queryset.filter(
            Q(name__icontains=search_query) | Q(notes__icontains=search_query)
        )
    
    if tag_filter:
        queryset = queryset.filter(tags__icontains=tag_filter)
    
    # Pagination
    paginator = Paginator(queryset, 15)
    page_number = request.GET.get("page", 1)
    try:
        page_obj = paginator.page(page_number)
    except (PageNotAnInteger, EmptyPage):
        page_obj = paginator.page(1)
    
    context = {
        "dossiers": page_obj.object_list,
        "page_obj": page_obj,
        "search_query": search_query,
        "tag_filter": tag_filter,
        "all_tags": _extract_all_tags(),
    }
    
    return render(request, "dossiers.html", context)


@superuser_required
def dossier_modal(request, dossier_id):
    """Get dossier data for modal popup"""
    dossier = get_object_or_404(Dossier, id=dossier_id)
    
    return JsonResponse({
        "id": dossier.id,
        "name": dossier.name,
        "notes": dossier.notes,
        "tags": dossier.get_tags_list(),
        "tags_str": dossier.tags,
        "created_at": dossier.created_at.strftime("%b %d, %Y %H:%M"),
        "updated_at": dossier.updated_at.strftime("%b %d, %Y %H:%M"),
    })


@superuser_required
def dossier_save(request, dossier_id):
    """Save dossier changes via AJAX"""
    if request.method != "POST":
        return JsonResponse({"error": "POST required"}, status=400)
    
    dossier = get_object_or_404(Dossier, id=dossier_id)
    
    notes = request.POST.get("notes", "").strip()
    tags = request.POST.get("tags", "").strip()
    
    if dossier.notes != notes or dossier.tags != tags:
        dossier.notes = notes
        dossier.tags = tags
        dossier.save(update_fields=['notes', 'tags'])
    
    return JsonResponse({
        "success": True,
        "tags": dossier.get_tags_list(),
        "updated_at": dossier.updated_at.strftime("%b %d, %Y %H:%M"),
    })


@superuser_required
def create_dossier(request):
    """Create a new dossier via AJAX"""
    if request.method == "POST":
        name = request.POST.get("name", "").strip()
        notes = request.POST.get("notes", "").strip()
        tags = request.POST.get("tags", "").strip()
        
        if not name:
            return JsonResponse({"error": "Dossier name is required"}, status=400)
        
        try:
            dossier, created = Dossier.objects.get_or_create(
                name=name,
                defaults={"notes": notes, "tags": tags}
            )
            if not created:
                dossier.notes = notes
                dossier.tags = tags
                dossier.save(update_fields=['notes', 'tags'])
            
            return JsonResponse({
                "success": True,
                "id": dossier.id,
                "message": f"Dossier {'created' if created else 'updated'} successfully"
            })
        except Exception as e:
            return JsonResponse({"error": str(e)}, status=500)
    
    return JsonResponse({"error": "Method not allowed"}, status=405)


@superuser_required
def delete_dossier(request, dossier_id):
    """Delete a dossier"""
    dossier = get_object_or_404(Dossier, id=dossier_id)
    if request.method == "POST":
        dossier.delete()
        return redirect("dossiers_list")
    return render(request, "dossier_delete.html", {"dossier": dossier})

