#!/usr/bin/env python
"""
Setup script for Discord Relay System
Run this after adding 'relay' to INSTALLED_APPS
"""
import os
import sys
import django

# Setup Django
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'anime_site.settings')
django.setup()

from django.core.management import call_command
from django.contrib.auth.models import User


def main():
    print("=== Discord Relay System Setup ===\n")
    
    # 1. Run migrations
    print("1. Running database migrations...")
    call_command('makemigrations', 'relay')
    call_command('migrate', 'relay')
    print("✓ Migrations complete\n")
    
    # 2. Check for Docker
    print("2. Checking Docker installation...")
    import subprocess
    try:
        result = subprocess.run(['docker', '--version'], capture_output=True, text=True)
        print(f"✓ {result.stdout.strip()}")
    except FileNotFoundError:
        print("✗ Docker not found. Please install Docker to use relay instances.")
        print("  Visit: https://docs.docker.com/get-docker/\n")
        return
    
    # 3. Build relay client image
    print("\n3. Building relay client Docker image...")
    build_choice = input("Build Docker image now? (y/n): ")
    if build_choice.lower() == 'y':
        try:
            relay_dir = os.path.join(os.path.dirname(__file__), 'relay')
            subprocess.run([
                'docker', 'build',
                '-t', 'discord-relay-client',
                relay_dir
            ], check=True)
            print("✓ Docker image built successfully")
        except subprocess.CalledProcessError:
            print("✗ Failed to build Docker image")
            print("  You can build it manually later with:")
            print("  cd relay && docker build -t discord-relay-client .")
    
    # 4. Create Docker network
    print("\n4. Creating Docker network...")
    try:
        subprocess.run([
            'docker', 'network', 'create',
            'anime_tool_network'
        ], check=True, capture_output=True)
        print("✓ Docker network created")
    except subprocess.CalledProcessError:
        print("✓ Docker network already exists")
    
    # 5. Install Python dependencies
    print("\n5. Checking Python dependencies...")
    try:
        import docker as docker_lib
        print("✓ docker library installed")
    except ImportError:
        print("Installing docker library...")
        subprocess.run([sys.executable, '-m', 'pip', 'install', 'docker'], check=True)
        print("✓ docker library installed")
    
    try:
        import rest_framework
        print("✓ djangorestframework installed")
    except ImportError:
        print("Installing djangorestframework...")
        subprocess.run([sys.executable, '-m', 'pip', 'install', 'djangorestframework'], check=True)
        print("✓ djangorestframework installed")
    
    print("\n" + "="*50)
    print("Setup complete! 🎉")
    print("="*50)
    print("\nNext steps:")
    print("1. Add 'relay' to INSTALLED_APPS in settings.py (if not already done)")
    print("2. Add path('relay/', include('relay.urls')) to your main urls.py")
    print("3. Add 'relay' link to your navigation in base.html")
    print("4. Start your Django server and navigate to /relay/")
    print("\nFor production deployment:")
    print("- Copy .env.example to .env and update values")
    print("- Use docker-compose.relay.yml for full stack deployment")
    print("- See README.md for documentation")
    

if __name__ == '__main__':
    main()
