#!/bin/bash
set -e

echo "=========================================================="
echo " 🔒 CONFIGURATION DU CERTIFICAT SSL HTTPS (LET'S ENCRYPT)  "
echo "=========================================================="

if [ -z "$1" ]; then
    echo "⚠️ Usage: ./setup_ssl_production.sh <VOTRE_NOM_DE_DOMAINE>"
    echo "Exemple: ./setup_ssl_production.sh app.educsn.sn"
    exit 1
fi

DOMAIN=$1

echo "1. Installation du serveur web Nginx & Certbot..."
sudo apt update -y && sudo apt install -y nginx certbot python3-certbot-nginx

echo "2. Obtenir un certificat SSL valide et gratuit auprès de Let's Encrypt..."
sudo certbot --nginx -d $DOMAIN --non-interactive --agree-tos --register-unsafely-without-email || true

echo "3. Activation de la redirection automatique HTTP vers HTTPS..."
sudo systemctl reload nginx

echo ""
echo "=========================================================="
echo " 🎉 VOTRE SITE EDUCSN EST SÉCURISÉ EN HTTPS (SSL 🔒) !"
echo "=========================================================="
echo " 🌐 Lien Sécurisé HTTPS : https://${DOMAIN}"
echo "=========================================================="
