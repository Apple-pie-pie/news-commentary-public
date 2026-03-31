# Backup and Restore

## Backup
1. Run `python scripts/backup_db.py`.
2. Upload generated file in `backups/` to COS permanent bucket path `db_backup/`.

## Restore
1. Stop service.
2. Copy selected backup DB to `data/db/news_hub.db`.
3. Start service.

## Suggested policy
- Keep daily snapshots in COS permanent bucket.
- Verify restore monthly with a dry run.
