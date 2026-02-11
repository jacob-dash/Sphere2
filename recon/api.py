"""API endpoints for recon data ingestion"""
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from .services import process_entity_log, process_local_log


@api_view(['POST'])
@permission_classes([AllowAny])
def ingest_entity_log(request):
    """
    API endpoint to receive entity log data from external sources (isxeve script)
    
    Expected JSON:
    {
        "system_name": "Jita",
        "ship_list": "Rattlesnake;12345<br>Astero;67890"
    }
    """
    system_name = request.data.get('system_name', '').strip()
    ship_list = request.data.get('ship_list', '').strip()
    
    if not system_name:
        return Response(
            {'error': 'Missing required field: system_name'},
            status=status.HTTP_400_BAD_REQUEST
        )
    
    # Allow empty ship_list (no ships detected in system)
    try:
        process_entity_log(system_name, ship_list)
        return Response({
            'status': 'success',
            'system': system_name,
            'message': 'Entity log processed successfully'
        }, status=status.HTTP_201_CREATED)
    except Exception as e:
        return Response(
            {'error': str(e)},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )


@api_view(['POST', 'GET'])
@permission_classes([AllowAny])
def ingest_local_log(request):
    """
    API endpoint to receive local chat data from external sources (logLocal.iss script)
    
    Expected:
    GET: http://server/recon/api/ingest-local/?system_name=Jita&pilot_list=Pilot1<br>Pilot2<br>...
    POST: 
    {
        "system_name": "Jita",
        "pilot_list": "Pilot1<br>Pilot2<br>..."
    }
    """
    # Support both GET (from isxeve) and POST (from API clients)
    if request.method == 'GET':
        system_name = request.GET.get('name', '').strip()  # Using 'name' to match isxeve script format
        pilot_list = request.GET.get('pilot_list', '').strip()
    else:
        system_name = request.data.get('system_name', '').strip()
        pilot_list = request.data.get('pilot_list', '').strip()
    
    if not system_name:
        return Response(
            {'error': 'Missing required field: system_name (or name)'},
            status=status.HTTP_400_BAD_REQUEST
        )
    
    # Allow empty pilot_list (no pilots in local)
    try:
        process_local_log(system_name, pilot_list)
        return Response({
            'status': 'success',
            'system': system_name,
            'message': 'Local log processed successfully'
        }, status=status.HTTP_201_CREATED)
    except Exception as e:
        return Response(
            {'error': str(e)},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )
