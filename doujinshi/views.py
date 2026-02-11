from typing import Optional, Dict, Any
import logging
import zipfile
import os
from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth.decorators import login_required, user_passes_test
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.views.decorators.http import require_http_methods

from accounts.utils import get_user_preferences

from .models import Doujinshi, UserDoujinshiBookmark, UserDoujinshiProgress
from .services import DoujinshiService

logger = logging.getLogger(__name__)

DEFAULT_PER_PAGE = 24


def _is_superuser(user):
    """Check if user is superuser"""
    return user.is_superuser


def _check_admin_access(user):
    """Check if user is admin, redirect to home if not"""
    if not user.is_authenticated:
        return False  # Let login_required handle this
    return user.is_superuser


def require_admin(view_func):
    """Decorator that requires admin access, redirects to home if user is not admin"""
    def wrapped_view(request, *args, **kwargs):
        if not request.user.is_authenticated:
            from django.contrib.auth.decorators import login_required as lr
            return lr(view_func)(request, *args, **kwargs)
        if not request.user.is_superuser:
            return redirect('/')
        return view_func(request, *args, **kwargs)
    return wrapped_view


def _nsfw_allowed(request: HttpRequest) -> bool:
    prefs = get_user_preferences(request.user)
    return bool(prefs and prefs.allow_nsfw)


@require_admin
def gallery(request: HttpRequest) -> HttpResponse:
    """
    Display gallery of doujinshi with search and pagination
    
    Args:
        request: HTTP request object
        
    Returns:
        Rendered gallery template with doujinshi list
    """
    if not _nsfw_allowed(request):
        return redirect("/")
    query = request.GET.get('q', '')
    page_num = int(request.GET.get('page', 1))
    sort = request.GET.get('sort', 'recent')
    bookmarked_only = request.GET.get('bookmarked', '') == '1'
    per_page = 48  # Match anime list - fills grid evenly
    
    try:
        # Get local doujinshi from database - optimize with only() for needed fields
        local_query = Doujinshi.objects.filter(is_local=True).only(
            'id', 'title', 'title_japanese', 'pages', 'thumbnail_url', 'updated_at'
        )
        
        # Get user bookmarks once - optimize query
        user_bookmarks = set(
            UserDoujinshiBookmark.objects.filter(user=request.user)
            .values_list('doujinshi_id', flat=True)
        )
        
        # Filter by bookmarks if requested
        if bookmarked_only:
            local_query = local_query.filter(id__in=user_bookmarks)
        
        if query:
            # Search in local doujinshi
            from django.db.models import Q
            local_query = local_query.filter(
                Q(title__icontains=query) | 
                Q(title_japanese__icontains=query) |
                Q(tags__icontains=query)
            )
        
        # Sort
        if sort == 'recent':
            local_query = local_query.order_by('-updated_at')
        elif sort == 'title':
            local_query = local_query.order_by('title')
        else:
            local_query = local_query.order_by('-updated_at')
        
        # Get total count
        total_count = local_query.count()
        total_pages = max(1, (total_count + per_page - 1) // per_page)
        
        # Paginate
        start = (page_num - 1) * per_page
        end = start + per_page
        local_doujinshi = list(local_query[start:end])
        
        parsed_doujinshi = []
        
        # Add local doujinshi to list
        for item in local_doujinshi:
            metadata = {
                'id': item.id,
                'title': item.title,
                'title_japanese': item.title_japanese,
                'pages': item.pages,
                'thumbnail_url': item.thumbnail_url or f'/doujinshi/page/{item.id}/1/',
                'is_local': True,
            }
            parsed_doujinshi.append(metadata)
        
        # Only query API if there are local doujinshi to blend with, and user is searching
        # Since all doujinshi are local-only now, skip API calls
        if False:  # Disabled API queries for local-only mode
            pass
        
        # Add bookmark status to each item (using pre-fetched bookmarks)
        for item in parsed_doujinshi:
            item['is_bookmarked'] = item['id'] in user_bookmarks
        
        context = {
            'doujinshi_list': parsed_doujinshi,
            'query': query,
            'current_page': page_num,
            'total_pages': total_pages,
            'page_numbers': list(range(1, total_pages + 1)),
            'sort': sort,
            'total_count': total_count,
            'bookmarked_only': bookmarked_only,
        }
        
        return render(request, 'doujinshi/gallery.html', context)
    
    except Exception as e:
        logger.error(f"Error loading doujinshi gallery: {e}")
        context = {
            'error': 'Failed to load gallery',
            'doujinshi_list': [],
            'query': query,
            'current_page': 1,
            'total_pages': 1,
        }
        return render(request, 'doujinshi/gallery.html', context)


@require_admin
def viewer(request: HttpRequest, doujinshi_id: int) -> HttpResponse:
    """
    View a doujinshi in full-page reader
    
    Args:
        request: HTTP request object
        doujinshi_id: ID of doujinshi to view
        
    Returns:
        Rendered viewer template with pages
    """
    if not _nsfw_allowed(request):
        return redirect("/")
    try:
        # Try to get from database first
        doujinshi = Doujinshi.objects.filter(id=doujinshi_id).first()
        
        if not doujinshi:
            # Try to fetch from API if not in database
            data = DoujinshiService.fetch_doujinshi(doujinshi_id)
            if not data:
                return render(request, 'doujinshi/error.html', 
                            {'error': 'Doujinshi not found'}, status=404)
            
            metadata = DoujinshiService.parse_doujinshi_metadata(data)
            if not metadata:
                return render(request, 'doujinshi/error.html',
                            {'error': 'Could not parse doujinshi data'}, status=400)
            
            media_id = data.get('media_id')
            num_pages = data.get('num_pages', 0)
            is_local = False
        else:
            metadata = {
                'id': doujinshi.id,
                'title': doujinshi.title,
                'pages': doujinshi.pages,
                'cover_url': doujinshi.cover_url,
                'thumbnail_url': doujinshi.thumbnail_url,
            }
            media_id = None
            num_pages = doujinshi.pages
            is_local = doujinshi.is_local
        
        # Get or create progress tracking
        progress, created = UserDoujinshiProgress.objects.get_or_create(
            user=request.user,
            doujinshi_id=doujinshi_id,
            defaults={'current_page': 1}
        )
        
        # Check if bookmarked
        is_bookmarked = UserDoujinshiBookmark.objects.filter(
            user=request.user,
            doujinshi_id=doujinshi_id
        ).exists()
        
        context = {
            'doujinshi': metadata,
            'media_id': media_id,
            'pages': list(range(1, num_pages + 1)),
            'current_page': progress.current_page,
            'is_bookmarked': is_bookmarked,
            'is_local': is_local,
        }
        
        return render(request, 'doujinshi/viewer.html', context)
    
    except Exception as e:
        logger.error(f"Error loading doujinshi viewer: {e}")
        return render(request, 'doujinshi/error.html',
                    {'error': 'Failed to load viewer'}, status=500)


@require_admin
@require_http_methods(["POST"])
def toggle_bookmark(request: HttpRequest, doujinshi_id: int) -> JsonResponse:
    """
    Toggle bookmark status for a doujinshi
    
    Args:
        request: HTTP request object
        doujinshi_id: ID of doujinshi
        
    Returns:
        JSON response with new bookmark status
    """
    if not _nsfw_allowed(request):
        return redirect("/")
    try:
        bookmark, created = UserDoujinshiBookmark.objects.get_or_create(
            user=request.user,
            doujinshi_id=doujinshi_id
        )
        
        if not created:
            bookmark.delete()
            is_bookmarked = False
        else:
            is_bookmarked = True
        
        return JsonResponse({'success': True, 'is_bookmarked': is_bookmarked})
    
    except Exception as e:
        logger.error(f"Error toggling bookmark: {e}")
        return JsonResponse({'success': False, 'error': str(e)}, status=400)


@require_admin
@require_http_methods(["POST"])
def update_progress(request: HttpRequest, doujinshi_id: int) -> JsonResponse:
    """
    Update reading progress for a doujinshi
    
    Args:
        request: HTTP request object
        doujinshi_id: ID of doujinshi
        
    Returns:
        JSON response with updated progress
    """
    if not _nsfw_allowed(request):
        return redirect("/")
    try:
        page_num = int(request.POST.get('page', 1))
        total_pages = int(request.POST.get('total_pages', 1))
        
        progress, created = UserDoujinshiProgress.objects.get_or_create(
            user=request.user,
            doujinshi_id=doujinshi_id,
            defaults={'current_page': page_num}
        )
        
        # Update progress
        progress.current_page = page_num
        progress.completed = page_num >= total_pages
        progress.save()
        
        return JsonResponse({
            'success': True,
            'current_page': progress.current_page,
            'completed': progress.completed
        })
    
    except Exception as e:
        logger.error(f"Error updating progress: {e}")
        return JsonResponse({'success': False, 'error': str(e)}, status=400)


@require_admin
def serve_local_page(request: HttpRequest, doujinshi_id: int, page_num: int) -> HttpResponse:
    """
    Serve a page image from locally stored ZIP file
    
    Args:
        request: HTTP request object
        doujinshi_id: ID of doujinshi
        page_num: Page number to serve
        
    Returns:
        Image file or 404
    """
    if not _nsfw_allowed(request):
        return redirect("/")
    try:
        doujinshi = get_object_or_404(Doujinshi, id=doujinshi_id, is_local=True)
        
        if not doujinshi.local_file:
            return HttpResponse('File not found', status=404)
        
        zip_path = doujinshi.local_file.path
        
        # Try multiple image formats and naming patterns
        image_patterns = [
            f'{page_num}.jpg',
            f'{page_num}.JPG',
            f'{page_num}.jpeg',
            f'{page_num}.JPEG',
            f'{page_num}.png',
            f'{page_num}.PNG',
            f'{page_num}.gif',
            f'{page_num}.GIF',
            f'{page_num}.webp',
            f'{page_num}.WEBP',
            f'{page_num:03d}.jpg',  # 001.jpg, 002.jpg, etc.
            f'{page_num:03d}.JPG',
            f'{page_num:03d}.png',
            f'{page_num:03d}.PNG',
            f'{page_num:03d}.webp',
            f'{page_num:03d}.WEBP',
            f'page_{page_num}.jpg',  # page_1.jpg
            f'page_{page_num}.JPG',
            f'page_{page_num}.png',
            f'page_{page_num}.PNG',
            f'page_{page_num}.webp',
            f'page_{page_num}.WEBP',
            f'{page_num:02d}.jpg',  # 01.jpg, 02.jpg, etc.
            f'{page_num:02d}.JPG',
            f'{page_num:02d}.webp',
            f'{page_num:02d}.WEBP',
        ]
        
        with zipfile.ZipFile(zip_path, 'r') as zip_ref:
            # Get list of files in ZIP
            file_list = zip_ref.namelist()
            
            # Try exact pattern matches first
            for image_name in image_patterns:
                if image_name in file_list:
                    try:
                        image_data = zip_ref.read(image_name)
                        # Determine content type
                        content_type = 'image/jpeg'
                        if image_name.lower().endswith('.png'):
                            content_type = 'image/png'
                        elif image_name.lower().endswith('.gif'):
                            content_type = 'image/gif'
                        elif image_name.lower().endswith('.webp'):
                            content_type = 'image/webp'
                        
                        response = HttpResponse(image_data, content_type=content_type)
                        response['Cache-Control'] = 'max-age=3600'
                        return response
                    except Exception as e:
                        logger.error(f"Error reading {image_name}: {e}")
                        continue
            
            # If not found at root, search in subdirectories
            for file_path in file_list:
                # Get filename only (part after last slash)
                filename = file_path.split('/')[-1]
                
                # Check if this file matches any pattern
                for pattern in image_patterns:
                    if filename == pattern:
                        try:
                            image_data = zip_ref.read(file_path)
                            # Determine content type
                            content_type = 'image/jpeg'
                            if file_path.lower().endswith('.png'):
                                content_type = 'image/png'
                            elif file_path.lower().endswith('.gif'):
                                content_type = 'image/gif'
                            elif file_path.lower().endswith('.webp'):
                                content_type = 'image/webp'
                            
                            response = HttpResponse(image_data, content_type=content_type)
                            response['Cache-Control'] = 'max-age=3600'
                            return response
                        except Exception as e:
                            logger.error(f"Error reading {file_path}: {e}")
                            continue
        
        logger.warning(f"Image not found for doujinshi {doujinshi_id} page {page_num}. Files: {file_list}")
        return HttpResponse('Image not found', status=404)
    
    except Exception as e:
        logger.error(f"Error serving local page: {e}")
        return HttpResponse('Error loading image', status=500)
