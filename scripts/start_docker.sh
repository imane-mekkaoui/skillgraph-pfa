#!/bin/bash
# Script de démarrage des conteneurs Docker pour SkillGraph

echo "=========================================="
echo "Démarrage des conteneurs Docker SkillGraph"
echo "=========================================="

# Vérifier si Docker est installé
if ! command -v docker &> /dev/null; then
    echo "Erreur: Docker n'est pas installé"
    exit 1
fi

# Vérifier si docker-compose est installé
if ! command -v docker-compose &> /dev/null && ! docker compose version &> /dev/null; then
    echo "Erreur: docker-compose n'est pas installé"
    exit 1
fi

# Arrêter les conteneurs existants
echo "Arrêt des conteneurs existants..."
docker-compose down 2>/dev/null || docker compose down 2>/dev/null

# Démarrer les conteneurs
echo "Démarrage des conteneurs..."
docker-compose up -d || docker compose up -d

# Attendre que PostgreSQL soit prêt
echo "Attente du démarrage de PostgreSQL..."
sleep 10

# Vérifier l'état des conteneurs
echo ""
echo "État des conteneurs:"
docker-compose ps || docker compose ps

echo ""
echo "=========================================="
echo "Conteneurs démarrés avec succès"
echo "=========================================="
echo "PostgreSQL: localhost:5432"
echo ""
echo "Pour charger les données O*NET:"
echo "  python data_engineering/load_data.py"
echo ""
echo "Pour arrêter les conteneurs:"
echo "  docker-compose down"
echo "=========================================="
