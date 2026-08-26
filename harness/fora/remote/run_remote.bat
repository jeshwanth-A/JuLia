set FORGE_REMOTE_PORT=8790
set FORGE_REMOTE_ACCESS_KEY=eYXK8nYuNb6T0OGbbGOd8hsQ9H4h
set FORGE_API_BASE=http://127.0.0.1:8000
set FORGE_REMOTE_PROJECT_ID=63d60f63-a1e1-4998-bb0e-324ab8a921a1
set FORGE_DEV_BYPASS=developer
set FORGE_REMOTE_BIND=0.0.0.0
cd /d "C:\Users\jeshw\Downloads\dev\JuLia\dev\remote"
node server.mjs >> logs\remote.stdout.log 2>> logs\remote.stderr.log
