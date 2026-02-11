from django.contrib.auth.decorators import login_required
from django.shortcuts import render, redirect, get_object_or_404
from django.http import JsonResponse, FileResponse
from django.views.decorators.http import require_http_methods
from django.core.paginator import Paginator
import mimetypes

from .music_models import MusicTrack


@login_required
def music_library(request):
    """Display user's music library"""
    tracks = MusicTrack.objects.filter(uploaded_by=request.user)
    query = request.GET.get('q', '')
    
    if query:
        from django.db.models import Q
        tracks = tracks.filter(
            Q(title__icontains=query) |
            Q(artist__icontains=query)
        )
    
    paginator = Paginator(tracks, 50)
    page = request.GET.get('page', 1)
    tracks_page = paginator.get_page(page)
    
    return render(request, 'accounts/music_library.html', {
        'tracks': tracks_page,
        'query': query,
    })


@login_required
@require_http_methods(["POST"])
def upload_track(request):
    """Upload a new music track"""
    try:
        audio_file = request.FILES.get('audio_file')
        
        if not audio_file:
            return JsonResponse({'success': False, 'error': 'No audio file provided'}, status=400)
        
        track = MusicTrack.objects.create(
            title=request.POST.get('title', audio_file.name),
            artist=request.POST.get('artist', 'Unknown Artist'),
            duration=int(request.POST.get('duration', 0)),
            audio_file=audio_file,
            uploaded_by=request.user,
        )
        
        return JsonResponse({
            'success': True,
            'track': {
                'id': track.id,
                'title': track.title,
                'artist': track.artist,
                'url': track.audio_file.url,
            }
        })
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)}, status=500)


@login_required
@login_required
def serve_track(request, track_id):
    """Serve audio file"""
    track = get_object_or_404(MusicTrack, id=track_id)
    
    # Increment play count
    track.play_count += 1
    track.save(update_fields=['play_count'])
    
    response = FileResponse(track.audio_file.open('rb'))
    content_type, _ = mimetypes.guess_type(track.audio_file.name)
    if content_type:
        response['Content-Type'] = content_type
    return response


@login_required
def get_tracks_json(request):
    """Get all tracks as JSON for player"""
    tracks = MusicTrack.objects.all().values(
        'id', 'title', 'artist', 'duration'
    )
    
    tracks_list = []
    for track in tracks:
        tracks_list.append({
            'id': track['id'],
            'title': track['title'],
            'artist': track['artist'],
            'duration': track['duration'],
            'url': f"/accounts/music/track/{track['id']}/",
        })
    
    return JsonResponse({'tracks': tracks_list})


@login_required
@require_http_methods(["POST"])
def delete_track(request, track_id):
    """Delete a track"""
    track = get_object_or_404(MusicTrack, id=track_id, uploaded_by=request.user)
    track.delete()
    return JsonResponse({'success': True})
