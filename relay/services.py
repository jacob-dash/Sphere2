import docker
import os
import json
from pathlib import Path
from django.conf import settings


class RelayManager:
    """Manages Docker containers for relay instances"""
    
    def __init__(self):
        self.client = docker.from_env()
        self.image_name = 'discord-relay-client'
        self.network_name = 'anime_tool_network'
    
    def start_relay(self, instance):
        """Start a relay instance in a Docker container"""
        
        # Check if image exists, if not try to build it
        try:
            self.client.images.get(self.image_name)
        except docker.errors.ImageNotFound:
            # Try to build the image
            try:
                self.build_image()
            except Exception as e:
                raise Exception(
                    f"Docker image '{self.image_name}' not found. "
                    f"Please build it first by running: cd relay && docker build -t {self.image_name} . "
                    f"Or run: python setup_relay.py"
                )
        
        # Prepare environment variables
        http_port = 3000 + int(instance.id)
        # Use host.docker.internal to access host machine from Docker container (Windows/Mac)
        # Keep the in-container HTTP port fixed at 3000 and map host port dynamically.
        env_vars = {
            'RELAY_INSTANCE_ID': str(instance.id),
            'API_BASE_URL': os.getenv('API_BASE_URL', 'http://host.docker.internal:8000'),
            'API_TOKEN': self._get_or_create_api_token(instance),
            'DB_HOST': os.getenv('DB_HOST', 'host.docker.internal'),
            'DB_PORT': os.getenv('DB_PORT', '3306'),
            'DB_USER': os.getenv('DB_USER', 'anime_user'),
            'DB_PASSWORD': os.getenv('DB_PASSWORD', 'anime_password_change_me'),
            'DB_NAME': os.getenv('DB_NAME', 'anime_db'),
            'RELAY_HTTP_PORT': '3000',
        }
        
        # Container configuration
        container_config = {
            'image': self.image_name,
            'name': f'relay_{instance.id}_{instance.name.lower().replace(" ", "_")}',
            'environment': env_vars,
            'detach': True,
            'restart_policy': {
                'Name': 'unless-stopped'
            },
            'ports': {
                '3000/tcp': http_port
            },
            'labels': {
                'relay.instance.id': str(instance.id),
                'relay.instance.name': instance.name,
                'relay.http.port': str(http_port),
            }
        }
        
        # Start container
        container = self.client.containers.run(**container_config)
        
        return container.id
    
    def stop_relay(self, instance):
        """Stop a relay instance"""
        if not instance.container_id:
            return
        
        try:
            container = self.client.containers.get(instance.container_id)
            container.stop(timeout=10)
            container.remove()
        except docker.errors.NotFound:
            # Container doesn't exist, that's fine
            pass
    
    def restart_relay(self, instance):
        """Restart a relay instance"""
        self.stop_relay(instance)
        return self.start_relay(instance)
    
    def get_container_status(self, instance):
        """Get container status"""
        if not instance.container_id:
            return 'not_running'
        
        try:
            container = self.client.containers.get(instance.container_id)
            return container.status
        except docker.errors.NotFound:
            return 'not_found'
    
    def get_container_logs(self, instance, tail=100):
        """Get container logs"""
        if not instance.container_id:
            return ''
        
        try:
            container = self.client.containers.get(instance.container_id)
            logs = container.logs(tail=tail, timestamps=True)
            return logs.decode('utf-8')
        except docker.errors.NotFound:
            return 'Container not found'
    
    def _get_or_create_api_token(self, instance):
        """Get or create API token for the relay instance"""
        # In production, use Django Rest Framework tokens
        # For now, use a simple token based on instance ID
        from django.contrib.auth.models import User
        from rest_framework.authtoken.models import Token
        
        # Get or create a service user for this relay
        user, created = User.objects.get_or_create(
            username=f'relay_{instance.id}',
            defaults={
                'is_active': True,
                'is_staff': False
            }
        )
        
        # Get or create token
        token, created = Token.objects.get_or_create(user=user)
        return token.key
    
    def build_image(self):
        """Build Docker image for relay client"""
        relay_dir = Path(__file__).parent
        
        # Build image
        image, logs = self.client.images.build(
            path=str(relay_dir),
            tag=self.image_name,
            rm=True
        )
        
        return image.id
    
    def list_running_containers(self):
        """List all running relay containers"""
        return self.client.containers.list(
            filters={'label': 'relay.instance.id'}
        )
    
    def cleanup_stopped_containers(self):
        """Remove stopped relay containers"""
        containers = self.client.containers.list(
            all=True,
            filters={'label': 'relay.instance.id', 'status': 'exited'}
        )
        
        for container in containers:
            container.remove()
        
        return len(containers)
