# Baseline every site should have
Part A is for every site. From Part B use only the groups that match this project.

Protection that should be on from the first day, whether or not a vulnerability is known. Examples, not a complete list: add what this project needs.

**Must**: fix before the site is public. **Should**: plan it. Give each row one result: `pass`, `fail`, `not checked` (say what is needed) or `not applicable` (say why). A `pass` needs evidence: `file:line`, a setting or a response.

- **Rows are not findings.** Write one finding for each root cause and name all the rows it fails: one password in a Docker file can fail B02, B07 and B29. Its severity depends on the damage here, its status follows SKILL.md, step 5. Failed Should rows go together in one line, unless one does real damage.
- **Not checked is not a finding.** When the code for a row is not in the project but the site must have it somewhere (password reset, sign-up, payment), the result is `not checked`. `not applicable` is only for what this site does not do.
- **Rows only the owner can answer** (B31, B35, B46, B47, B50, the agreed time in B32) are listed at the end of the result as short questions. They do not stop the audit.

Use this list as a first pass. It does not replace the full OWASP ASVS for a sensitive system.

Check settings in the code and deployment files first. Send requests only to the local or staging URL the user gave. For a file that must not be public, read the status code only, never the content: `curl -s -o /dev/null -w "%{http_code}" <URL>/.env`. A single-page app may answer 200 with its own start page for every path, so compare with a path that does not exist before calling it a leak.

# Part A: every site

## 1. Files and secrets
| ID | Level | Rule | How to check |
|---|---|---|---|
| B01 | Must | `.env`, `.git/`, backups (`.bak`, `.sql`, `.zip`), logs and configuration files cannot be opened from the site | the public folder and server rules; the status code of `/.env`, `/.git/HEAD` |
| B02 | Must | No secret in the code or git history; `.gitignore` covers `.env*` and key files, with an `.env.example` without values | the secrets check in SKILL.md, step 3 |
| B03 | Must | No secret in what the browser receives | `NEXT_PUBLIC_*`, `VITE_*`, `REACT_APP_*`, Angular `environment*.ts`, the built files. Everything there is public |
| B04 | Must | Development, staging and production use different secrets, kept in the host's secret store or environment | deployment files, `appsettings*.json` |
| B05 | Should | No source maps and no folder listing in production | build settings, server rules |

## 2. Passwords and sign-in
| ID | Level | Rule | How to check |
|---|---|---|---|
| B06 | Must | Passwords are stored with Argon2id, or scrypt, or the framework's own password hasher with current settings; bcrypt (cost 10 or more, passwords up to 72 bytes) for systems that already use it. Never as text, MD5, SHA-1 or plain SHA-256 | the sign-up and password-change code |
| B07 | Must | No default or shared account such as `admin/admin`, in seed data too | seeds, migrations, Docker files |
| B08 | Must | Repeated sign-in, reset and code attempts are limited | middleware or gateway settings |
| B09 | Must | Reset links are random, work once and expire; the answer does not reveal whether an email exists | the reset code |
| B10 | Must | Passwords have at least 15 characters, or 8 when a second factor is always used. Up to 64 or more accepted, paste and password managers work, common and leaked passwords are refused. No forced symbols and no forced change every few months | validation rules |
| B11 | Must | Administrators use a second factor | the identity settings |

## 3. Sessions and permissions
| ID | Level | Rule | How to check |
|---|---|---|---|
| B12 | Must | Session cookies have `HttpOnly`, `Secure` and `SameSite`, and where possible a `__Host-` name; sign-out and password change end the session on the server | cookie settings, a response |
| B13 | Must | Every private route checks the user on the server; hiding a button is not protection | routes without a guard; closed by default is best |
| B14 | Must | Every record is checked for its owner or tenant, not only for a signed-in user | queries that use an ID from the request |
| B15 | Must | Requests that change data and use cookies are protected from CSRF | framework setting, tokens |
| B16 | Must | The server checks a token's signature, allowed algorithm, issuer, audience and expiry. Access tokens are short-lived | token settings |
| B36 | Must | A new session ID after sign-in; sessions end after idle time and a maximum time, and when the account is disabled | session settings, the sign-in code |
| B37 | Must | The answer contains only the fields the user may see, and a request cannot set fields such as `role`, `price` or `ownerId` | response models, model binding |

## 4. Input and files
| ID | Level | Rule | How to check |
|---|---|---|---|
| B17 | Must | All input is validated on the server, with a maximum size for the request body | validators, body limits |
| B18 | Must | Queries use parameters; no joined SQL | data access code |
| B19 | Must | Output is escaped by the framework; raw HTML is cleaned first | `innerHTML`, `dangerouslySetInnerHTML`, `bypassSecurityTrust*`, `Html.Raw` |
| B38 | Must | No user input in shell commands, `eval`, unsafe deserialization or XML with external entities | `exec`, `eval`, `pickle`, `BinaryFormatter`, XML parser settings |
| B39 | Must | When the server opens an address given by a user (webhook, image link, import), private and internal addresses are refused, after redirects too | code that fetches a URL |
| B40 | Must | Changing data uses POST, PUT, PATCH or DELETE, never GET; tokens and personal data are not in the URL | routes, links |
| B41 | Must | Business steps cannot be skipped or repeated, and limits are checked on the server | the order of steps, requests sent at the same time |
| B20 | Must | Uploads: allowed types checked by content, size limit, new file name, stored where nothing can run | the upload code |

## 5. Automatic protection (settings)
Usually one place in the server, framework or host. Show the exact setting for this stack; do not copy a generic one.
| ID | Level | Rule | How to check |
|---|---|---|---|
| B21 | Must | HTTPS everywhere, HTTP redirects to it, only TLS 1.2 and 1.3, certificates renew by themselves | server or host settings |
| B22 | Should | `Strict-Transport-Security`, first with a short time, then at least one year. `includeSubDomains` only when every subdomain has HTTPS | response headers |
| B23 | Must | `Content-Security-Policy`, first as `Report-Only`, then enforced. From the first day: `frame-ancestors`, which limits who can embed the site | response headers |
| B24 | Should | `X-Content-Type-Options: nosniff`, `Referrer-Policy: strict-origin-when-cross-origin`, `Permissions-Policy` for unused features, `Cross-Origin-Opener-Policy`. Do not add `X-XSS-Protection`, `Expect-CT` or `Public-Key-Pins` | response headers |
| B42 | Should | Pages with private data send `Cache-Control: no-store`, and a CDN does not store them | response headers, CDN rules |
| B43 | Should | No version details in `Server`, `X-Powered-By`, `X-AspNet-Version` | response headers |
| B44 | Must | On an error the action is refused, not allowed: a failed permission, payment or token check never lets the request through | `catch` blocks around checks |
| B25 | Must | CORS lists the exact sites. Never any origin together with cookies, and never the request's origin sent back unchecked | CORS settings |
| B26 | Must | Debug mode, stack traces and detailed errors are off in production | environment settings, an error response |
| B27 | Must | API documentation, admin panels, health details and database tools are closed or behind sign-in | Swagger, phpMyAdmin, actuator and similar routes |
| B28 | Should | Rate limits on the API and on costly work: email, SMS, search, AI calls; a CDN or firewall in front of a busy public site | middleware or gateway settings |

## 6. Server, data, updates and domain
| ID | Level | Rule | How to check |
|---|---|---|---|
| B29 | Must | The database, cache and queue are not reachable from the internet and have a password | published ports in Docker and cloud files |
| B30 | Should | The application's database user has only the rights it needs, and the process does not run as root | connection settings, `Dockerfile` |
| B31 | Must | Backups run by themselves, are kept apart, and a restore was tried | ask the user; the code cannot prove it |
| B32 | Must | The lock file is committed, a dependency audit runs in CI, and there is an agreed time to fix critical and high results | CI files, `checks.json` |
| B45 | Should | Few outside scripts (analytics, chat, ads), each needed; a file that does not change is a copy on this site or has `integrity`; one that its vendor updates, such as live chat, is limited by the `Content-Security-Policy`; few people can publish in the tag manager | `<script src>`, tag manager |
| B46 | Should | Old versions, test sites and unused endpoints are closed; staging needs sign-in and has no real customer data | hosts and routes, ask the user |
| B33 | Should | Failed sign-ins, permission errors and admin actions are logged with an alert; no passwords, tokens or card data in logs | logging code |
| B34 | Should | Only needed personal data is collected, and the user can have it deleted | forms, data model |
| B35 | Should | Repository, host and domain accounts use a second factor; people who left have no access | ask the user |
| B47 | Should | The domain renews by itself and is locked; DNS records of stopped services are removed, because others can take them over; `CAA` names the allowed certificate issuers | DNS records, ask the user |
| B48 | Should | `SPF`, `DKIM` and `DMARC` are set, so others cannot send email in the site's name | DNS records |
| B49 | Should | `/.well-known/security.txt` with `Contact` and `Expires` | the public folder |
| B50 | Should | A one-page plan for an incident: who decides, how to revoke secrets and sessions, how to restore, who must be told | ask the user |

# Part B: by type of project
Check these in the code of that part; what Part A already covers is not counted twice.

## Shop or payments
| ID | Level | Rule |
|---|---|---|
| PAY1 | Must | Card data goes straight to the payment provider's page or fields. It never reaches this server, its database or its logs |
| PAY2 | Must | Price, discount, tax and total are calculated on the server; the browser sends only product and quantity |
| PAY3 | Must | An order is paid only after a provider message with a checked signature, or a request to the provider. The return page in the browser proves nothing |
| PAY4 | Must | The same message or click twice does not charge, ship or refund twice; stock and coupons hold under requests at the same time |
| PAY5 | Must | Scripts on the checkout page are listed, needed and protected from change. Ask the payment provider which PCI DSS form applies |

## Several customers in one system (multi-tenant)
| ID | Level | Rule |
|---|---|---|
| TEN1 | Must | The tenant comes from the signed-in identity on the server. An ID from the request only selects among the user's own tenants |
| TEN2 | Must | Every query, cache key, file path, search index, export and background job includes the tenant; with no tenant it stops |
| TEN3 | Must | A test signs in as tenant A and asks for tenant B's records, and gets "not found" |
| TEN4 | Should | Limits for each tenant, and a clear way to export and delete its data when it leaves |

## API or mobile app
For an API that other programs or a mobile app use. A website's own backend is covered by Part A.
| ID | Level | Rule |
|---|---|---|
| API1 | Must | Access is checked for each object, each field and each function; admin functions are separate |
| API2 | Must | No secret inside the mobile app: anyone can extract it. Tokens are kept in the system's secure storage |
| API3 | Must | Page size, filters, query depth and costly calls have limits |
| API4 | Must | Incoming webhooks are checked by signature and time; answers from other services are validated like user input |
| API5 | Should | API keys belong to one client, have limited rights, are stored as hashes and can be revoked |
| API6 | Should | WebSocket connections use `wss`, check the origin and the user, and check permission for each message |

## AI features (chat, agents, RAG)
| ID | Level | Rule |
|---|---|---|
| AI1 | Must | Text from users, documents and web pages is data, never an instruction with rights. Permissions are enforced in code, not in the prompt |
| AI2 | Must | Tools have the least rights, use the user's own permissions, and ask before anything that cannot be undone |
| AI3 | Must | Model output is treated as untrusted: escaped in HTML, never run as SQL or a command |
| AI4 | Must | Search returns only documents this user may read; no secret is in the system prompt |
| AI5 | Must | Limits on tokens, calls and cost for each user |

## WordPress or another CMS
| ID | Level | Rule |
|---|---|---|
| CMS1 | Must | Core, themes and plugins update by themselves, from trusted sources; unused ones are deleted |
| CMS2 | Must | The admin area has a second factor and a limit on attempts |
| CMS3 | Must | The dashboard code editor is off (`DISALLOW_FILE_EDIT` in WordPress), and `wp-config.php` cannot be opened from the site |
| CMS4 | Should | Folders 755 and files 644; only the uploads folder can be written by the server, and no code runs there |

## Posts and files from users
| ID | Level | Rule |
|---|---|---|
| UGC1 | Must | Formatted text is cleaned by a known library with a list of allowed tags |
| UGC2 | Must | Uploaded files are served from another domain or as downloads with `nosniff`; `SVG` and HTML are not opened inside the site |
| UGC3 | Should | Images are re-encoded and location data is removed; documents are scanned |
| UGC4 | Should | Protection from automated accounts and spam, and a way to report content |

## Sensitive personal data (health, identity, finance, children)
An ordinary name, phone, address or email does not count; B34 covers it.
| ID | Level | Rule |
|---|---|---|
| PII1 | Must | The data is encrypted in storage and in backups, and its keys are kept apart |
| PII2 | Must | Each view and export by staff is logged, and access follows the job |
| PII3 | Must | Ask the user which privacy law applies to their customers, for consent, storage country, deletion and breach notice. Do not guess a legal answer |
| PII4 | Should | Retention time for each kind of data, with automatic deletion |

## Static or company page
Usually enough: B01 to B03, B21 to B24, B35, B45 and B47 to B49. A contact form adds B08, B17, B28 and B34.

# Sources
Read on 2027-01-02. Rules are written in our own words; levels are our own judgement.
- OWASP ASVS 5.0.0, level 1 (70 requirements): https://github.com/OWASP/ASVS
- OWASP Top 10:2025: https://top10.owasp.org/2025
- OWASP API Security Top 10 2023: https://api-security.owasp.org/editions/2023/en/0x11-t10
- OWASP Top 10 for LLM Applications 2026: https://genai.owasp.org/top-10-for-llm-applications-2026/
- OWASP Cheat Sheets (headers, passwords, sessions, uploads, third-party scripts, multi-tenant): https://cheatsheetseries.owasp.org
- NIST SP 800-63B-4, passwords: https://pages.nist.gov/800-63-4/sp800-63b.html
- MDN security guides: https://developer.mozilla.org/en-US/docs/Web/Security/Practical_implementation_guides
- CISA website security (2021, archived): https://www.cisa.gov/news-events/news/website-security
- WordPress hardening: https://developer.wordpress.org/advanced-administration/security/hardening/
- security.txt: https://securitytxt.org
- PCI SSC FAQ 1588 (found by search, its text was not read): https://www.pcisecuritystandards.org/faqs/1588/
