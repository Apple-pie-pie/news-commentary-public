# Troubleshooting

## Service does not start
1. Check `pip install -r requirements.txt` succeeded.
2. Check `config/settings.yaml` syntax is valid YAML.
3. Check port 8000 is free.

## Pipeline returns zero items
1. Expected in skeleton mode because adapters are placeholders.
2. Implement adapter fetching logic per source.

## Report not generated
1. Trigger `POST /admin/run-now`.
2. Check `reports/latest.html`.
3. Check logs at `data/logs/app.log`.

## Mail not sent to real users
1. Current mail service is placeholder.
2. Integrate Tencent SES API or SMTP credentials in `config/secrets.yaml`.
