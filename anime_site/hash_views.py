from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from functools import wraps
from django.shortcuts import render, redirect
from django.http import JsonResponse, HttpResponse
from django.core.paginator import Paginator
from django.db.models import Count, Q
from accounts.models import HashMapping
import json


def superuser_required(view_func):
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if not request.user.is_superuser:
            raise PermissionDenied
        return view_func(request, *args, **kwargs)

    return login_required(_wrapped)


@superuser_required
def mumble_hashes(request):
    """Main hash management page with upload and view"""
    upload_error = None
    upload_success = None
    
    if request.method == "POST" and request.FILES.get("json_file"):
        try:
            json_file = request.FILES["json_file"]
            import_source = request.POST.get("import_source", "").strip()

            if json_file.size > 20 * 1024 * 1024:
                raise ValueError("File too large. Please upload a JSON file under 20MB.")
            
            # Read and parse JSON
            content = json_file.read().decode("utf-8")
            data = json.loads(content)

            if not isinstance(data, dict):
                raise ValueError("JSON must be an object mapping hashes to names.")
            
            # Clear existing if requested
            if request.POST.get("clear_existing"):
                HashMapping.objects.all().delete()
            
            # Import hash mappings using bulk operations for speed
            # First, collect all mappings to create
            mappings_to_create = []
            for hash_value, display_names in data.items():
                if not isinstance(display_names, list):
                    display_names = [display_names]
                
                for display_name in display_names:
                    display_name = display_name.strip()
                    if not display_name:
                        continue
                    
                    mappings_to_create.append({
                        'hash_value': hash_value,
                        'display_name': display_name,
                        'source_file': json_file.name,
                        'import_source': import_source
                    })
            
            # Get unique hash values for efficient querying
            hash_values = set(m['hash_value'] for m in mappings_to_create)
            
            # Get existing mappings in one bulk query
            existing_mappings = {
                (m.hash_value, m.display_name): m
                for m in HashMapping.objects.filter(hash_value__in=hash_values).only('hash_value', 'display_name', 'import_source', 'id')
            }
            
            # Separate into new and update lists
            new_mappings = []
            updated_mappings = []
            
            for m in mappings_to_create:
                key = (m['hash_value'], m['display_name'])
                if key in existing_mappings:
                    # Update existing by appending new tag if different
                    existing = existing_mappings[key]
                    new_tag = m['import_source']
                    if new_tag and new_tag not in existing.import_source.split(','):
                        # Append new tag to existing tags
                        if existing.import_source:
                            existing.import_source = f"{existing.import_source},{new_tag}"
                        else:
                            existing.import_source = new_tag
                        updated_mappings.append(existing)
                else:
                    # Create new mapping
                    new_mappings.append(
                        HashMapping(
                            hash_value=m['hash_value'],
                            display_name=m['display_name'],
                            source_file=m['source_file'],
                            import_source=m['import_source']
                        )
                    )
            
            # Bulk create new mappings in chunks
            if new_mappings:
                chunk_size = 5000
                for i in range(0, len(new_mappings), chunk_size):
                    HashMapping.objects.bulk_create(new_mappings[i:i+chunk_size], ignore_conflicts=True)
            
            # Bulk update existing mappings in chunks
            if updated_mappings:
                chunk_size = 5000
                for i in range(0, len(updated_mappings), chunk_size):
                    HashMapping.objects.bulk_update(updated_mappings[i:i+chunk_size], ['import_source'])
            
            created_count = len(new_mappings)
            updated_count = len(updated_mappings)
            total_count = len(mappings_to_create)
            skipped_count = total_count - created_count - updated_count
            
            if updated_count > 0:
                upload_success = f"Successfully imported {created_count} new mappings, updated {updated_count} tags ({skipped_count} unchanged)"
            else:
                upload_success = f"Successfully imported {created_count} new mappings ({skipped_count} duplicates skipped)"
            
        except json.JSONDecodeError:
            upload_error = "Invalid JSON file format"
        except Exception as e:
            upload_error = f"Error: {str(e)}"
    
    # Search functionality
    search_query = request.GET.get("q", "").strip()

    # Exclude NULL, empty strings, and whitespace-only strings
    base_qs = HashMapping.objects.exclude(
        Q(hash_value="NULL") | Q(hash_value="") | Q(hash_value=" ")
    )

    if search_query:
        matching_hashes = base_qs.filter(
            Q(hash_value__icontains=search_query) | Q(display_name__icontains=search_query)
        ).values_list('hash_value', flat=True).distinct()
        base_qs = base_qs.filter(hash_value__in=matching_hashes)

    hash_values_qs = base_qs.values('hash_value').annotate(
        name_count=Count('display_name')
    ).order_by('-name_count', 'hash_value')

    # Pagination on hash values
    paginator = Paginator(hash_values_qs, 20)  # 20 hashes per page
    page_number = request.GET.get("page", 1)
    page_obj = paginator.get_page(page_number)
    page_hash_values = [item['hash_value'] for item in page_obj.object_list]

    # Fetch mappings only for the current page
    mappings = base_qs.filter(
        hash_value__in=page_hash_values
    ).values('hash_value', 'display_name', 'import_source').order_by('hash_value', 'display_name')

    # Group by hash_value for the page
    page_hashes = {}
    hash_sources = {}
    for row in mappings:
        hash_value = row['hash_value']
        page_hashes.setdefault(hash_value, []).append(row['display_name'])
        if hash_value not in hash_sources:
            hash_sources[hash_value] = row['import_source']

    total_hashes = hash_values_qs.count()
    total_mappings = HashMapping.objects.exclude(
        Q(hash_value="NULL") | Q(hash_value="") | Q(hash_value=" ")
    ).count()
    
    context = {
        "all_hashes": page_hashes,
        "hash_sources": hash_sources,
        "total_hashes": total_hashes,
        "total_mappings": total_mappings,
        "upload_error": upload_error,
        "upload_success": upload_success,
        "search_query": search_query,
        "showing_search": bool(search_query),
        # Pagination context
        "current_page": page_obj.number,
        "last_page": paginator.num_pages,
        "has_prev": page_obj.has_previous(),
        "has_next": page_obj.has_next(),
        "prev_page": page_obj.previous_page_number() if page_obj.has_previous() else None,
        "next_page": page_obj.next_page_number() if page_obj.has_next() else None,
    }
    
    return render(request, "mumble_hashes.html", context)


@superuser_required
def download_certlog(request):
    """Download certlog.dll plugin file"""
    # Path to your certlog.dll file
    certlog_path = "media/certlog/certlog.dll"
    
    try:
        with open(certlog_path, "rb") as f:
            response = HttpResponse(f.read(), content_type="application/octet-stream")
            response["Content-Disposition"] = 'attachment; filename="certlog.dll"'
            return response
    except FileNotFoundError:
        return HttpResponse("certlog.dll not found", status=404)


@superuser_required
def export_hashes_json(request):
    """Export hashes as JSON (all or filtered by search query)"""
    # Check for search query parameter
    search_query = request.GET.get("q", "").strip()
    
    if search_query:
        # Filter by search query (same logic as main view)
        hash_matches = HashMapping.objects.filter(
            hash_value__icontains=search_query
        ).values_list('hash_value', flat=True).distinct()
        
        name_matches = HashMapping.objects.filter(
            display_name__icontains=search_query
        ).values_list('hash_value', flat=True).distinct()
        
        matching_hashes = set(list(hash_matches) + list(name_matches))
        queryset = HashMapping.objects.filter(hash_value__in=matching_hashes).exclude(
            Q(hash_value="NULL") | Q(hash_value="") | Q(hash_value=" ")
        )
        filename = f"mumble_hashes_search_{search_query[:20]}.json"
    else:
        queryset = HashMapping.objects.exclude(
            Q(hash_value="NULL") | Q(hash_value="") | Q(hash_value=" ")
        )
        filename = "mumble_hashes.json"
    
    # Group by hash value
    hashes_dict = {}
    for mapping in queryset.order_by("-hash_value", "display_name"):
        if mapping.hash_value not in hashes_dict:
            hashes_dict[mapping.hash_value] = []
        hashes_dict[mapping.hash_value].append(mapping.display_name)
    
    response = JsonResponse(hashes_dict, json_dumps_params={"indent": 2})
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response
