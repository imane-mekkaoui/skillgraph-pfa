# Script de démarrage des conteneurs Docker pour SkillGraph (Windows PowerShell)

Write-Host "==========================================" -ForegroundColor Green
Write-Host "Démarrage des conteneurs Docker SkillGraph" -ForegroundColor Green
Write-Host "==========================================" -ForegroundColor Green

# Vérifier si Docker est installé
if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    Write-Host "Erreur: Docker n'est pas installé" -ForegroundColor Red
    exit 1
}

# Vérifier si docker-compose est installé
if (-not (Get-Command docker-compose -ErrorAction SilentlyContinue) -and -not (docker compose version 2>$null)) {
    Write-Host "Erreur: docker-compose n'est pas installé" -ForegroundColor Red
    exit 1
}

# Arrêter les conteneurs existants
Write-Host "Arrêt des conteneurs existants..." -ForegroundColor Yellow
try {
    docker-compose down 2>$null
} catch {
    try {
        docker compose down 2>$null
    } catch {
        Write-Host "Aucun conteneur existant" -ForegroundColor Yellow
    }
}

# Démarrer les conteneurs
Write-Host "Démarrage des conteneurs..." -ForegroundColor Yellow
try {
    docker-compose up -d
} catch {
    docker compose up -d
}

# Attendre que PostgreSQL soit prêt
Write-Host "Attente du démarrage de PostgreSQL..." -ForegroundColor Yellow
Start-Sleep -Seconds 10

# Vérifier l'état des conteneurs
Write-Host ""
Write-Host "État des conteneurs:" -ForegroundColor Cyan
try {
    docker-compose ps
} catch {
    docker compose ps
}

Write-Host ""
Write-Host "==========================================" -ForegroundColor Green
Write-Host "Conteneurs démarrés avec succès" -ForegroundColor Green
Write-Host "==========================================" -ForegroundColor Green
Write-Host "PostgreSQL: localhost:5432" -ForegroundColor Cyan
Write-Host ""
Write-Host "Pour charger les données O*NET:" -ForegroundColor Yellow
Write-Host "  python data_engineering/load_data.py" -ForegroundColor White
Write-Host ""
Write-Host "Pour arrêter les conteneurs:" -ForegroundColor Yellow
Write-Host "  docker-compose down" -ForegroundColor White
Write-Host "==========================================" -ForegroundColor Green
