# Daily Flow

```mermaid
flowchart TD
A[00:30 lock 24h window] --> B[fetch adapters]
B --> C[normalize]
C --> D[translate intl analysis text]
D --> E[bucket split CN INTL MAIL_SUBS]
E --> F[cluster by bucket]
F --> G[importance for CN and INTL]
G --> H[extractive summary]
H --> I[sentiment]
I --> J[ranking]
J --> K[generate report]
K --> L[send email]
L --> M[backup db]
M --> N[retention cleanup]
```
