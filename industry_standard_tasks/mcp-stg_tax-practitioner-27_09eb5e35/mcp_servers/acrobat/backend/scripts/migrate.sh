#!/usr/bin/env bash
# Migration helper script for Alembic

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND_DIR="$(dirname "$SCRIPT_DIR")"

cd "$BACKEND_DIR"

show_help() {
    cat << EOF
Usage: ./scripts/migrate.sh [COMMAND] [OPTIONS]

Alembic migration helper script.

Commands:
    create MESSAGE      Create a new migration with the given message
    merge MESSAGE       Merge multiple heads into a single migration
    upgrade [REVISION]  Upgrade to a specific revision (default: head)
    downgrade REVISION  Downgrade to a specific revision
    current            Show current migration revision
    history            Show migration history
    stamp REVISION     Mark a specific revision as current without running migrations
    heads              Show current head revisions

Examples:
    ./scripts/migrate.sh create "Add user table"
    ./scripts/migrate.sh merge "Merge parallel migrations"
    ./scripts/migrate.sh upgrade
    ./scripts/migrate.sh upgrade +1
    ./scripts/migrate.sh downgrade -1
    ./scripts/migrate.sh current
    ./scripts/migrate.sh history

EOF
}

if [ $# -eq 0 ]; then
    show_help
    exit 1
fi

COMMAND=$1
shift

case $COMMAND in
    create)
        if [ $# -eq 0 ]; then
            echo "Error: Migration message required"
            echo "Usage: ./scripts/migrate.sh create \"MESSAGE\""
            exit 1
        fi
        MESSAGE="$*"
        echo "Creating migration: $MESSAGE"
        uv run alembic revision --autogenerate -m "$MESSAGE"
        ;;
    
    merge)
        if [ $# -eq 0 ]; then
            echo "Error: Merge message required"
            echo "Usage: ./scripts/migrate.sh merge \"MESSAGE\""
            exit 1
        fi
        MESSAGE="$*"
        echo "Merging multiple heads: $MESSAGE"
        HEAD_COUNT=$(uv run alembic heads | wc -l | tr -d ' ')
        if [ "$HEAD_COUNT" -le 1 ]; then
            echo "No multiple heads to merge. Current heads:"
            uv run alembic heads
            exit 0
        fi
        echo "Found $HEAD_COUNT head(s). Creating merge migration..."
        uv run alembic merge -m "$MESSAGE" heads
        ;;
    
    upgrade)
        REVISION=${1:-head}
        echo "Upgrading to: $REVISION"
        uv run alembic upgrade "$REVISION"
        ;;
    
    downgrade)
        if [ $# -eq 0 ]; then
            echo "Error: Revision required"
            echo "Usage: ./scripts/migrate.sh downgrade REVISION"
            echo "Example: ./scripts/migrate.sh downgrade -1"
            exit 1
        fi
        REVISION=$1
        echo "Downgrading to: $REVISION"
        uv run alembic downgrade "$REVISION"
        ;;
    
    current)
        echo "Current migration revision:"
        uv run alembic current
        ;;
    
    history)
        echo "Migration history:"
        uv run alembic history
        ;;
    
    stamp)
        if [ $# -eq 0 ]; then
            echo "Error: Revision required"
            echo "Usage: ./scripts/migrate.sh stamp REVISION"
            exit 1
        fi
        REVISION=$1
        echo "Stamping database with revision: $REVISION"
        uv run alembic stamp "$REVISION"
        ;;
    
    heads)
        echo "Current head revisions:"
        uv run alembic heads
        ;;
    
    help|--help|-h)
        show_help
        ;;
    
    *)
        echo "Error: Unknown command: $COMMAND"
        echo ""
        show_help
        exit 1
        ;;
esac

