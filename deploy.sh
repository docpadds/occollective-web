#!/usr/bin/env bash
set -euo pipefail

DEV_DIR="/var/www/occollectivellc/dev"
LIVE_DIR="/var/www/occollectivellc/html"
BACKUP_DIR="/var/www/occollectivellc/backups"
BASE_DIR="/var/www/occollectivellc"

mkdir -p "$BACKUP_DIR"

usage() {
    echo "=================================================="
    echo "       OC COLLECTIVE WEBSITE DEPLOYMENT TOOL       "
    echo "=================================================="
    echo "Usage: $0 [live | diff | sync-to-dev | rollback]"
    echo ""
    echo "Commands:"
    echo "  live          Promote dev staging (/dev) to live production (/)"
    echo "  diff          Show file differences between dev and live"
    echo "  sync-to-dev   Copy live production back into dev staging"
    echo "  rollback      Restore live production from the last backup"
    echo ""
    exit 1
}

case "${1:-}" in
    live|deploy)
        echo "[+] Comparing dev to live..."
        if diff -rq "$DEV_DIR" "$LIVE_DIR" > /dev/null 2>&1; then
            echo "[i] No differences between dev and live. Nothing to deploy."
            exit 0
        fi

        TIMESTAMP=$(date +"%Y%m%d_%H%M%S")
        BACKUP_FILE="$BACKUP_DIR/live_$TIMESTAMP.tar.gz"

        echo "[+] Creating pre-deployment backup: $BACKUP_FILE"
        tar -czf "$BACKUP_FILE" -C "$LIVE_DIR" .

        echo "[+] Deploying dev -> live production..."
        rsync -av --delete --exclude=".git" --exclude=".DS_Store" "$DEV_DIR/" "$LIVE_DIR/"

        echo "[+] Setting permissions..."
        chown -R www-data:www-data "$LIVE_DIR"
        find "$LIVE_DIR" -type d -exec chmod 755 {} +
        find "$LIVE_DIR" -type f -exec chmod 644 {} +

        # Keep only the last 10 backups
        ls -tp "$BACKUP_DIR"/live_*.tar.gz 2>/dev/null | grep -v / | tail -n +11 | xargs -I {} rm -- {} 2>/dev/null || true

        # Track deployment in git if git repo is present
        if [ -d "$BASE_DIR/.git" ]; then
            git -C "$BASE_DIR" add dev/ html/
            git -C "$BASE_DIR" commit -m "Deploy to production: $TIMESTAMP" || true
        fi

        echo "[✓] Deployment successfully completed! Live site updated."
        ;;

    diff)
        echo "=== Differences between /dev (staging) and /html (live) ==="
        diff -u -r "$LIVE_DIR" "$DEV_DIR" || true
        ;;

    sync-to-dev)
        echo "[+] Syncing live production back to dev staging..."
        rsync -av --delete --exclude=".git" --exclude=".DS_Store" "$LIVE_DIR/" "$DEV_DIR/"
        chown -R www-data:www-data "$DEV_DIR"
        echo "[✓] Staging dev directory synced from live."
        ;;

    rollback)
        LATEST_BACKUP=$(ls -tp "$BACKUP_DIR"/live_*.tar.gz 2>/dev/null | head -n 1)
        if [ -z "$LATEST_BACKUP" ]; then
            echo "[!] No backup archives found in $BACKUP_DIR"
            exit 1
        fi
        echo "[+] Rolling back live production from $LATEST_BACKUP..."
        rm -rf "$LIVE_DIR"/*
        tar -xzf "$LATEST_BACKUP" -C "$LIVE_DIR"
        chown -R www-data:www-data "$LIVE_DIR"
        echo "[✓] Rollback complete."
        ;;

    *)
        usage
        ;;
esac
