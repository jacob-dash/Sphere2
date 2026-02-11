from django.contrib import admin
from django.core.exceptions import ValidationError
from .models import Doujinshi, DoujinshiPage, UserDoujinshiBookmark, UserDoujinshiProgress
from django import forms
import json
import logging
import zipfile

logger = logging.getLogger(__name__)

# Maximum file size: 500MB
MAX_UPLOAD_SIZE = 524288000


class DoujinshiForm(forms.ModelForm):
    """Custom form for Doujinshi to handle JSON fields better"""
    artists_input = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={'rows': 3}),
        label='Artists (comma-separated)',
        help_text='Example: Artist One, Artist Two, Artist Three'
    )
    tags_input = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={'rows': 3}),
        label='Tags (comma-separated)',
        help_text='Example: tag1, tag2, tag3'
    )
    parodies_input = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={'rows': 3}),
        label='Parodies (comma-separated)',
        help_text='Example: Touhou, Love Live'
    )
    characters_input = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={'rows': 3}),
        label='Characters (comma-separated)',
        help_text='Example: Character 1, Character 2'
    )
    groups_input = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={'rows': 3}),
        label='Groups/Circles (comma-separated)',
        help_text='Example: Group One, Group Two'
    )
    
    class Meta:
        model = Doujinshi
        fields = '__all__'
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Auto-generate ID if creating new doujinshi
        if not self.instance.id:
            from .models import Doujinshi
            from django.db.models import Max
            max_id = Doujinshi.objects.all().aggregate(Max('id'))['id__max']
            next_id = (max_id or 0) + 1  # Start at 1 if no doujinshi exist
            self.fields['id'].initial = next_id
            self.fields['id'].widget.attrs['readonly'] = True
        
        # Always set is_local to True
        if 'is_local' in self.fields:
            self.fields['is_local'].initial = True
            self.fields['is_local'].widget.attrs['readonly'] = True
        
        # Make tags optional
        self.fields['tags_input'].required = False
        
        # Convert JSON fields to comma-separated for display
        if self.instance.id:
            self.fields['artists_input'].initial = ', '.join([a['name'] if isinstance(a, dict) else str(a) for a in self.instance.artists]) if self.instance.artists else ''
            self.fields['tags_input'].initial = ', '.join([t['name'] if isinstance(t, dict) else str(t) for t in self.instance.tags]) if self.instance.tags else ''
            self.fields['parodies_input'].initial = ', '.join([p['name'] if isinstance(p, dict) else str(p) for p in self.instance.parodies]) if self.instance.parodies else ''
            self.fields['characters_input'].initial = ', '.join([c['name'] if isinstance(c, dict) else str(c) for c in self.instance.characters]) if self.instance.characters else ''
            self.fields['groups_input'].initial = ', '.join([g['name'] if isinstance(g, dict) else str(g) for g in self.instance.groups]) if self.instance.groups else ''
    
    def clean(self):
        super().clean()
        # Always set is_local to True
        self.cleaned_data['is_local'] = True
        
        # Validate ZIP file upload
        local_file = self.cleaned_data.get('local_file')
        if local_file:
            # Check file size
            if local_file.size > MAX_UPLOAD_SIZE:
                raise ValidationError(f'File size exceeds maximum allowed size of {MAX_UPLOAD_SIZE // (1024*1024)}MB')
            
            # Check if it's a valid ZIP file
            if not local_file.name.endswith('.zip'):
                raise ValidationError('Only ZIP files are allowed')
            
            # Validate ZIP file structure
            try:
                import io
                zip_data = io.BytesIO(local_file.read())
                with zipfile.ZipFile(zip_data, 'r') as zip_file:
                    # Check for any potential security issues
                    for file_info in zip_file.filelist:
                        # Prevent directory traversal
                        if '..' in file_info.filename or file_info.filename.startswith('/'):
                            raise ValidationError('ZIP file contains invalid paths')
                # Reset file pointer after reading
                local_file.seek(0)
            except zipfile.BadZipFile:
                raise ValidationError('Invalid ZIP file')
        
        return self.cleaned_data
    
    def save(self, commit=True):
        instance = super().save(commit=False)
        
        # Always set is_local to True
        instance.is_local = True
        
        # Convert comma-separated inputs to JSON format
        if self.cleaned_data.get('artists_input'):
            instance.artists = [{'name': a.strip()} for a in self.cleaned_data['artists_input'].split(',') if a.strip()]
        else:
            instance.artists = []
            
        if self.cleaned_data.get('tags_input'):
            instance.tags = [{'name': t.strip()} for t in self.cleaned_data['tags_input'].split(',') if t.strip()]
        else:
            instance.tags = []
            
        if self.cleaned_data.get('parodies_input'):
            instance.parodies = [{'name': p.strip()} for p in self.cleaned_data['parodies_input'].split(',') if p.strip()]
        else:
            instance.parodies = []
            
        if self.cleaned_data.get('characters_input'):
            instance.characters = [{'name': c.strip()} for c in self.cleaned_data['characters_input'].split(',') if c.strip()]
        else:
            instance.characters = []
            
        if self.cleaned_data.get('groups_input'):
            instance.groups = [{'name': g.strip()} for g in self.cleaned_data['groups_input'].split(',') if g.strip()]
        else:
            instance.groups = []
        
        if commit:
            instance.save()
        return instance


@admin.register(Doujinshi)
class DoujinshiAdmin(admin.ModelAdmin):
    form = DoujinshiForm
    list_display = ('id', 'title', 'pages', 'upload_date')
    list_filter = ('upload_date', 'pages')
    search_fields = ('title', 'title_japanese')
    readonly_fields = ('created_at', 'updated_at', 'pages', 'cover_url', 'thumbnail_url')
    fieldsets = (
        ('Basic Info', {
            'fields': ('id', 'title', 'title_japanese')
        }),
        ('Local File Storage', {
            'fields': ('local_file',),
            'description': 'Upload a ZIP file with images named: 1.jpg, 2.jpg, 3.jpg, etc. - Pages and URLs auto-generated'
        }),
        ('Content Metadata (Easy Entry)', {
            'fields': ('artists_input', 'tags_input', 'parodies_input', 'characters_input', 'groups_input'),
            'description': 'Enter as comma-separated values - automatically converted to JSON'
        }),
        ('Auto-Generated Fields', {
            'fields': ('pages', 'cover_url', 'thumbnail_url'),
            'description': 'Automatically populated from the ZIP file',
            'classes': ('collapse',)
        }),
        ('Upload Date', {
            'fields': ('upload_date',),
            'classes': ('collapse',)
        }),
        ('Timestamps', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )
    
    def save_model(self, request, obj, form, change):
        """Override save to handle local file uploads with auto URL generation"""
        if obj.local_file and obj.is_local:
            import zipfile
            try:
                with zipfile.ZipFile(obj.local_file.path, 'r') as zip_ref:
                    # Get all files and filter for images, exclude Mac system files and folders
                    all_files = zip_ref.namelist()
                    image_files = [f for f in all_files 
                                  if f.lower().endswith(('.jpg', '.jpeg', '.png', '.gif', '.webp')) 
                                  and not f.startswith('__MACOSX')
                                  and not f.endswith('/')]  # Exclude directories
                    
                    if image_files:
                        # Update pages count
                        obj.pages = len(image_files)
                        
                        # Auto-generate cover and thumbnail URLs pointing to first image
                        obj.cover_url = f'/doujinshi/page/{obj.id}/1/'
                        obj.thumbnail_url = f'/doujinshi/page/{obj.id}/1/'
                        
                        logger.info(f"ZIP file for doujinshi {obj.id} contains {len(image_files)} images. Files: {image_files[:5]}...")
            except Exception as e:
                logger.error(f"Error processing ZIP file: {e}")
        
        super().save_model(request, obj, form, change)


@admin.register(DoujinshiPage)
class DoujinshiPageAdmin(admin.ModelAdmin):
    list_display = ('doujinshi', 'page_num', 'image_url')
    list_filter = ('doujinshi',)
    search_fields = ('doujinshi__title',)
    readonly_fields = ('image_url',)


@admin.register(UserDoujinshiBookmark)
class UserDoujinshiBookmarkAdmin(admin.ModelAdmin):
    list_display = ('user', 'doujinshi', 'created_at')
    list_filter = ('created_at', 'user')
    search_fields = ('user__username', 'doujinshi__title')
    readonly_fields = ('created_at',)


@admin.register(UserDoujinshiProgress)
class UserDoujinshiProgressAdmin(admin.ModelAdmin):
    list_display = ('user', 'doujinshi', 'current_page', 'completed', 'last_read_at')
    list_filter = ('completed', 'last_read_at')
    search_fields = ('user__username', 'doujinshi__title')
    readonly_fields = ('last_read_at',)
