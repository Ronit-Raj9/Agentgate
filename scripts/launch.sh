#!/usr/bin/env bash
# AgentGate Launch Script
# Starts the full stack with docker compose

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

# Check for required environment
if [ ! -f ".env" ]; then
    echo "Creating .env file from .env.example..."
    cp .env.example .env
    echo "Please edit .env and set AGENTGATE_TOKEN to a secure value"
    echo "Then run this script again"
    exit 1
fi

# Load environment variables
set -a
source .env
set +a

echo "Starting AgentGate stack..."
echo ""

# Start all services
docker compose up -d

echo ""
echo "Waiting for services to become healthy..."
sleep 5

# Check health
echo ""
echo "Service status:"
docker compose ps

echo ""
echo "AgentGate is now running!"
echo "  - Dashboard: http://localhost:3000"
echo "  - API:       http://localhost:8080"
echo "  - Health:    http://localhost:8080/health"
echo ""
echo "To view logs: docker compose logs -f"
echo "To stop:      docker compose down"
