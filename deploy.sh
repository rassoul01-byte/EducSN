#!/bin/bash
set -e

echo "=========================================================="
echo "   🚀 DÉPLOIEMENT EN PRODUCTION - PLATEFORME EDUCSN SAAS   "
echo "=========================================================="

# Check if Docker is available
if command -v docker-compose &> /dev/null; then
    echo "[1/2] Lancement de l'application via Docker Compose..."
    docker-compose down || true
    docker-compose up -d --build
    echo "✓ Conteneur Docker déployé avec succès !"
elif command -v docker &> /dev/null; then
    echo "[1/2] Lancement de l'application via Docker..."
    docker build -t educsn-app .
    docker stop educsn_instance || true
    docker rm educsn_instance || true
    docker run -d --name educsn_instance -p 3000:3000 -p 8000:8000 educsn-app
    echo "✓ Conteneur Docker construit et démarré !"
else
    echo "[1/2] Lancement natif du serveur..."
    chmod +x start.sh stop.sh
    ./stop.sh || true
    ./start.sh
    echo "✓ Serveurs démarrés en arrière-plan !"
fi

SERVER_IP=$(hostname -I 2>/dev/null | awk '{print $1}' || echo "localhost")

echo ""
echo "=========================================================="
echo " 🎉 EDUCSN EST EN LIGNE ET PRÊT POUR LES TESTS !"
echo "=========================================================="
echo " 🌐 Interface Web Utilisateur : http://${SERVER_IP}:3000"
echo " ⚙️ API Backend FastAPI        : http://${SERVER_IP}:8000"
echo " 📄 Documentation Swagger      : http://${SERVER_IP}:8000/docs"
echo "=========================================================="
echo " 💡 Pour partager un lien public depuis votre machine :"
echo "    npx localtunnel --port 3000"
echo "=========================================================="
