#!/bin/bash

echo "=== Arrêt de EDUCSN ==="

if [ -f fastapi.pid ]; then
    API_PID=$(cat fastapi.pid)
    if ps -p $API_PID > /dev/null; then
        echo "Arrêt de l'API FastAPI (PID: $API_PID)..."
        kill $API_PID
    fi
    rm fastapi.pid
fi

if [ -f frontend.pid ]; then
    FRONTEND_PID=$(cat frontend.pid)
    if ps -p $FRONTEND_PID > /dev/null; then
        echo "Arrêt du serveur Frontend (PID: $FRONTEND_PID)..."
        kill $FRONTEND_PID
    fi
    rm frontend.pid
fi

echo "EDUCSN s'est arrêté avec succès !"

