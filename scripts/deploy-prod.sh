#!/bin/bash
set -euo pipefail

echo "🚀 Iniciando deploy de Ato3000 a producción..."

# 1. Pull últimos cambios
echo "📥 Descargando cambios del repositorio..."
git pull origin main

# 2. Cargar secretos desde AWS Secrets Manager
echo "🔐 Cargando secretos desde AWS Secrets Manager..."
SECRET_ID="ato3000/prod"

# Requiere que el aws-cli esté instalado y configurado (o tenga el IAM Role en la instancia EC2)
SECRET_JSON=$(aws secretsmanager get-secret-value \
  --secret-id "$SECRET_ID" \
  --query 'SecretString' \
  --output text)

# Exportar variables de entorno clave desde el JSON del secreto
export OPENAI_API_KEY=$(echo "$SECRET_JSON" | python3 -c "import sys,json; print(json.load(sys.stdin).get('OPENAI_API_KEY', ''))")
export DATABASE_PASSWORD=$(echo "$SECRET_JSON" | python3 -c "import sys,json; print(json.load(sys.stdin).get('DATABASE_PASSWORD', ''))")
export DATABASE_URL=$(echo "$SECRET_JSON" | python3 -c "import sys,json; print(json.load(sys.stdin).get('DATABASE_URL', ''))")
export CHECKPOINT_DB_URL=$(echo "$SECRET_JSON" | python3 -c "import sys,json; print(json.load(sys.stdin).get('CHECKPOINT_DB_URL', ''))")

export AWS_REGION=$(curl -s http://169.254.169.254/latest/meta-data/placement/region || echo "us-east-1")

echo "✅ Secretos cargados en variables de entorno."

# 3. Construir imágenes
echo "🏗️ Construyendo imágenes Docker..."
docker compose -f docker-compose.prod.yml build --no-cache

# 4. Reiniciar servicios
echo "🔄 Reiniciando servicios..."
docker compose -f docker-compose.prod.yml up -d --remove-orphans

# 5. Verificar health check
echo "⏳ Esperando a que la API esté disponible..."
for i in {1..10}; do
  if curl -sf http://localhost:8000/health > /dev/null 2>&1; then
    echo "✅ Deploy exitoso — La API está viva y respondiendo."
    break
  fi
  if [ $i -eq 10 ]; then
    echo "❌ Health check falló después de 10 intentos. Revisando logs:"
    docker compose -f docker-compose.prod.yml logs --tail=50 api
    exit 1
  fi
  sleep 3
done

# 6. Limpiar imágenes antiguas
echo "🧹 Limpiando imágenes Docker antiguas para liberar espacio..."
docker image prune -f

echo "🎉 Deploy completado con éxito."
