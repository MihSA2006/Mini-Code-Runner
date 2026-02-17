#!/bin/bash

# ══════════════════════════════════════════
#   CodeRunner — Build toutes les images
# ══════════════════════════════════════════

set -e  # Arrêter si une erreur survient

GREEN='\033[0;32m'
RED='\033[0;31m'
YELLOW='\033[1;33m'
NC='\033[0m'

echo ""
echo "══════════════════════════════════════════"
echo "   CodeRunner — Build des images Docker"
echo "══════════════════════════════════════════"
echo ""

IMAGES=(
    "python:coderunner-python:sandboxes/python"
    "javascript:coderunner-javascript:sandboxes/javascript"
    "c:coderunner-c:sandboxes/c"
    "cpp:coderunner-cpp:sandboxes/cpp"
    "java:coderunner-java:sandboxes/java"
)

SUCCESS=0
FAILED=0

for entry in "${IMAGES[@]}"; do
    IFS=':' read -r lang image path <<< "$entry"

    echo -e "${YELLOW}▶ Build $lang → $image${NC}"

    if docker build -t "$image" "./$path/" > /dev/null 2>&1; then
        SIZE=$(docker image inspect "$image" --format='{{.Size}}' 2>/dev/null)
        SIZE_MB=$(echo "$SIZE / 1048576" | bc)
        echo -e "${GREEN}  ✅ $image (${SIZE_MB} MB)${NC}"
        ((SUCCESS++))
    else
        echo -e "${RED}  ❌ Échec build $image${NC}"
        echo "  Relancer manuellement : docker build -t $image ./$path/"
        ((FAILED++))
    fi

    echo ""
done

echo "══════════════════════════════════════════"
echo -e "  ✅ Succès : $SUCCESS"
echo -e "  ❌ Échecs : $FAILED"
echo "══════════════════════════════════════════"
echo ""

# Afficher les images créées
echo "Images disponibles :"
docker images | grep coderunner
echo ""

if [ $FAILED -eq 0 ]; then
    echo -e "${GREEN}🚀 Toutes les images sont prêtes !${NC}"
    echo ""
    echo "Lancer l'API :"
    echo "  source venv/bin/activate"
    echo "  uvicorn app.main:app --reload --host 0.0.0.0 --port 8000"
else
    echo -e "${RED}⚠️  $FAILED image(s) en échec — vérifier les Dockerfiles${NC}"
    exit 1
fi
