#!/bin/bash

# Exit immediately if a command exits with a non-zero status
set -e

echo "=== EDUCSN Hackathon Starter Script ==="

cd backend
mkdir -p data

# Create missing tables (never deletes existing data; use "python3 seed_educsn.py --reset" to wipe)
echo "Vérification du schéma de la base de données EDUCSN..."
python3 seed_educsn.py

# Start FastAPI server on port 8000
echo "Démarrage de l'API FastAPI sur http://localhost:8000..."
nohup python3 -m uvicorn main:app --host 0.0.0.0 --port 8000 > ../fastapi.log 2>&1 &
API_PID=$!
disown
cd ..

# Save PID to kill later
echo $API_PID > fastapi.pid

# Start static file server for frontend on port 3000
echo "Démarrage du serveur web Frontend sur http://localhost:3000..."
nohup python3 -m http.server 3000 --directory frontend > frontend.log 2>&1 &
FRONTEND_PID=$!
disown
echo $FRONTEND_PID > frontend.pid


echo "============================================="
echo " EDUCSN est maintenant disponible !"
echo " - Frontend : http://localhost:3000"
echo " - API Backend : http://localhost:8000"
echo " - Documentation Swagger : http://localhost:8000/docs"
echo "============================================="
echo "Pour arrêter l'application, vous pouvez exécuter : ./stop.sh"
echo "============================================="

