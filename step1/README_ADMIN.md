# Admin Usage

Default mode: `dry_run_only=true` in `config/settings.yaml`.
In this mode, admin run executes local demo data only and does not call real external services.

## Admin login
- API: `POST /admin/login`
- Body: `{"username": "...", "password": "..."}`

## Settings
- Read: `GET /admin/settings`
- Update: `POST /admin/settings`

## Sources
- Read: `GET /admin/sources`
- Update: `POST /admin/sources`

## Jobs and logs
- Jobs: `GET /admin/jobs`
- Logs: `GET /admin/logs`

## Mail targets
- List: `GET /mail/targets`
- Create: `POST /mail/targets`
- Enable/disable: `PUT /mail/targets/{id}`
- Delete: `DELETE /mail/targets/{id}`
