# synaplan

![Version: 0.14.0](https://img.shields.io/badge/Version-0.14.0-informational?style=flat-square) ![Type: application](https://img.shields.io/badge/Type-application-informational?style=flat-square) ![AppVersion: 6.5.0](https://img.shields.io/badge/AppVersion-6.5.0-informational?style=flat-square)

Synaplan - AI-powered document analysis and planning platform

## Maintainers

| Name | Email | Url |
| ---- | ------ | --- |
| metadist | <info@metadist.de> | <https://github.com/metadist> |

## Source Code

* <https://github.com/metadist/synaplan-charts>
* <https://github.com/metadist/synaplan>

## Installation

### Install from GHCR

```bash
# Install latest version
helm install synaplan oci://ghcr.io/metadist/synaplan-charts/synaplan

# Or install specific version
helm install synaplan oci://ghcr.io/metadist/synaplan-charts/synaplan --version 0.14.0
```

### Install from local chart

```bash
helm install synaplan ./charts/synaplan
```

### Which Synaplan it runs

The chart runs Synaplan 6.5.0, its `appVersion`,
unless `image.tag` names another release.

### Upgrading

A new chart version can bring a new Synaplan release. The web pod applies the
pending database migrations when it starts; the worker, the scheduler and the
pump wait for it. Accounts, chats, files and settings are kept. Synaplan moves
from any release since 2.6.4 to any later one in one step
([upgrade path](https://github.com/metadist/synaplan/blob/main/docs/UPGRADE_PATH.md)).

- Chart 0.14.0 moves the default from Synaplan 5.10.2 to 6.4.1. A release
  that sets no `image.tag` takes that step with its next `helm upgrade`.
- Upgrades go forward only. Back up the database first. Going back means
  restoring that backup and setting the old `image.tag`.
- Set `image.tag` to stay on a release.
- For a jump over several releases, scale the web, worker, scheduler and pump
  Deployments to 0 before the upgrade, so no pod of the old release meets the
  migrated database. A rolling update runs old and new pods side by side, at
  any replica count. `helm upgrade` sets the replica counts again. With
  `autoscaling.enabled` the chart does not set the web replicas: scale the web
  Deployment back to 1 yourself, and the autoscaler takes over from there.

## Configuration

### AI Backend Configuration

Synaplan supports multiple AI backends for LLM inference and embedding. You can use either **NVIDIA Triton** or **Ollama** depending on your infrastructure needs.

#### Embedding Model: bge-m3

Synaplan uses [BGE-M3](https://huggingface.co/BAAI/bge-m3) as its embedding model for RAG (Retrieval-Augmented Generation). BGE-M3 is a multilingual, multi-granularity embedding model that supports over 100 languages and produces high-quality vector representations for semantic search. The embedding model runs on whichever backend you configure (Triton or Ollama).

#### Option 1: Ollama (Recommended)

[Ollama](https://ollama.com/) is a lightweight, easy-to-deploy inference server that supports both LLM chat and embedding models. It is the recommended backend for most deployments — whether local development, single-node GPU servers, or smaller production clusters.

Ollama advantages:
- Simple setup — single binary or container, no model compilation step
- Supports CPU and GPU inference out of the box
- Easy model management (`ollama pull`, `ollama run`)
- Broad model support (Mistral, Llama, Gemma, BGE-M3, etc.)

```yaml
triton:
  url: ""  # Disable Triton
ollama:
  baseUrl: "http://ollama.synaplan.svc.cluster.local:11434"
```

To deploy Ollama in your cluster, you can use the [ollama-helm](https://github.com/otwld/ollama-helm) chart or run it as a standalone container.

#### Option 2: NVIDIA Triton

[NVIDIA Triton Inference Server](https://developer.nvidia.com/triton-inference-server) serves the models in the `triton` chart. The default backend is vLLM on GPU. A model can instead use the Python backend (CPU, for development) or the embedding backend (bge-m3). Pick one backend per model.

Triton requires a separate deployment using the `triton` chart included in this repository:

```yaml
triton:
  url: "triton:8001"
ollama:
  baseUrl: ""
```

See the [triton chart](../triton/) for the model list, vLLM defaults, and the embedding backend.

### Office engine (Collabora CODE)

The chart does not deploy Collabora. Office thumbnails, PDF export, preview
and combine need a convert-to endpoint. Set `office.convertUrl` to CODE in the
cluster or to an existing instance; the chart emits `OFFICE_CONVERT_URL` and
`OFFICE_CONVERT_TIMEOUT_MS` on the web, worker and scheduler pods.

The editor stays off while `office.publicUrl` and `office.wopiUrl` are both
empty. Setting only one fails the render. When both are set they become
`OFFICE_PUBLIC_URL` and `OFFICE_WOPI_URL`, and **Edit document** appears in
the app by itself. The cluster's Collabora must allow `wopiUrl` as a WOPI
host. Previews do not need them. `office.discoveryUrl`
(`OFFICE_DISCOVERY_URL`) is for a cluster whose pods cannot reach
`publicUrl`: the in-cluster address of the same Collabora. It needs the
pair.

Convert-to never receives a Synaplan user id. Integrator README — AI features,
identity, 403 / `net.post_allow`, CODE 25.04 healthcheck, future sidecar
sketch: [docs/collabora-office-engine.md](../../docs/collabora-office-engine.md).

```yaml
office:
  convertUrl: http://collabora.office.svc.cluster.local:9980
  convertTimeoutMs: 60000
```

### Installation switches (synaplan >= 5.0.0)

Neighbour services are switched on by their URL and off by leaving it empty:
`ollama.baseUrl`, `triton.url`, `qdrant.url`, `office.convertUrl`,
`office.publicUrl` with `office.wopiUrl`,
`compute.url` (plus `compute.tokenSecretRef`), `tika.enabled`, `tts.enabled`,
`c2paSigner.enabled`. `qdrant.url` alone gives memories; `qdrant.documentVectors`
also moves the vectors of uploaded files from MariaDB to Qdrant.
`qdrant.apiKeySecretRef` sends `QDRANT_API_KEY` from the Secret key
`qdrant-api-key`. It needs `qdrant.url` and an image that sends the key
(synaplan >= 5.10.2, or a tag that is not a complete semver, such as
`latest`, built after 2026-11-24). A complete semver tag below 5.10.2,
including an older prerelease, fails the render.

Product features are pinned in `features.*` and `speech.*`. `true` or `false`
pins the feature for the whole installation and locks the admin toggle; `null`
(the default) leaves the decision to the admin UI. Each key maps to one
`FEATURE_*` (or `REGISTRATION_ENABLED` / `GUEST_CHAT_ENABLED` /
`WEB_SPEECH_ENABLED` / `WHISPER_ENABLED`) variable, listed in the values table
below. Do not also set those variables in `env`: the render fails on a
duplicate.

Any other flag the application pins from the environment goes into
`featurePins`, keyed by its BCONFIG name (`COMPUTE.EGRESS_ENABLED`,
`MULTITASK.MCP_FETCH_ENABLED`, `MODULES.GATE_TIKA`, …); the chart derives the
`FEATURE_*` variable the same way the application does. Two groups are read
from a later release, and a key of theirs fails the render below it: `FILES`
from 6.4.0 and `MESSAGES_GATEWAY` from 6.4.2.

Every variable of the application, with what it does and the value that sets
it, is in
[docs/environment-variables.md](https://github.com/metadist/synaplan-charts/blob/main/docs/environment-variables.md).

Each setting has one home. A neighbour is its URL. A product flag is a
`features` pin or a `featurePins` entry. An admin setting that lives in the
database is `settings` or `settingSecrets`. A secret is a reference to a
Secret.

A database change that Git must keep applying is an idempotent init command.
The model script is the pattern. A seeder that only inserts a missing row
does not follow a later change. A values and image mismatch fails the render.
The pod does not discover it.

`features.groupPolicies` only pins `FEATURE_IAM_GROUP_POLICIES_ENABLED`. The
chart does not write per-group rows. That waits until the application has a
command an init container can run.

### Content credentials

`c2paSigner.enabled` turns on the signer that already ships in the Synaplan
image. It listens on `127.0.0.1` inside the web, worker and scheduler pods.
There is no second Deployment, no Service, no host port and no Ingress.

The chart does not create a signing key. Create a Secret whose data keys are
`key.pem` and `cert.pem`. An init container copies them to `/certs`, mode
`0400`, owner uid 65532. The website user cannot read them. They are not
environment variables.

The binary is linux amd64 only. An arm64 pod does not sign. PNG and JPEG
still get the XMP note.

`C2PA_SIGNER_URL`, `C2PA_SIGNER_TOKEN` and `C2PA_ALG` are empty or unset
while the signer is off. Do not set them in `env`. Leave `tokenSecretRef`
empty to let the chart create the bearer token and keep it across upgrades.
The init container runs as root so it can change the owner of the key file.

```bash
kubectl create secret generic c2pa-signer \
  --from-file=key.pem=/path/to/key.pem \
  --from-file=cert.pem=/path/to/cert.pem
```

```yaml
c2paSigner:
  enabled: true
  keySecretRef: c2pa-signer
  certSecretRef: c2pa-signer
  alg: ps256
```

Use `alg: es256` for an EC key. A development certificate is not a public
trust anchor. Mount a real key before turning this on for a public site.

### Identity and sign-up

Who can create an account is covered in
[docs/IDENTITY.md](https://github.com/metadist/synaplan/blob/main/docs/IDENTITY.md).
A switch here closes account creation. Someone who already has an account
still signs in. Directory accounts (OIDC) follow `oidc.accessPolicy` only;
`features.registration` does not stop a first SSO sign-in.

`features.registration: false` closes local self-sign-up, and on `synaplan` >= 5.7.2
every self-sign-up door (email, Google, GitHub, Apple and the integration
wizards), including invitation codes; combining `features.registration: false`
with `social.*` fails the render on older semver tags. `signup.*` and
`humanCheck.*` need `synaplan` >= 5.6.0. `signup.mode: admission` requires a
plan or an invitation code — set it only when one of those exists. Leave
`signup.paused` `null` so Admin can pause without a new release; `true` pauses
self-sign-up with HTTP 503 (in `admission` mode a valid invitation code still
opens an account).

`trustedProxies` is the address or dedicated subnet of the ingress that
connects to Synaplan (comma-separated string or YAML list, for example
`"10.0.0.8"` or `["10.0.0.8", "10.0.0.9"]`). Leave it empty and every visitor
shares that ingress address, so the per-address sign-up limit is one limit for
the whole site. The chart refuses `*`, `REMOTE_ADDR`, `PRIVATE_SUBNETS`,
`private_ranges`, `0.0.0.0/0` and wide private or pod networks (`10.0.0.0/8`,
`172.16.0.0/12`, `192.168.0.0/16`, `/16` pod CIDRs): any pod in a trusted range
can choose the client address. `trustedHeaders` defaults to `x-forwarded-for`
and refuses `forwarded`. `CF-Connecting-IP` counts (`synaplan` >= 5.7.2) only
when the connecting hop is a Cloudflare address you listed.

Turnstile (`humanCheck`) and the Google, GitHub and Apple secrets are never
written into the pod spec. A value in `secretKey` / `clientSecret` /
`privateKey` is stored in `<fullname>-credentials` and kept across upgrades.
`secretRef` / `clientSecretRef` / `privateKeyRef` name an existing Kubernetes
Secret (one Secret may hold all of them); the keys inside it are
`turnstile-secret-key`, `google-client-secret`, `github-client-secret` and
`apple-private-key`. Set `publicUrl` so OAuth callback URLs are absolute. An id
without its secret fails the render. Do not put these names in `env`.

```yaml
# Public install. Admission only when codes or Stripe exist.
publicUrl: "https://synaplan.example.com"
signup:
  mode: open
  ipLimit: 5
  globalLimit: 20
trustedProxies: "10.0.0.8"
humanCheck:
  siteKey: "<widget site key>"
  secretRef: synaplan-identity
social:
  google:
    clientId: "<client id>.apps.googleusercontent.com"
    clientSecretRef: synaplan-identity
```

```yaml
# SSO only. Existing local accounts still sign in. The directory is OIDC.
publicUrl: "https://synaplan.example.com"
features:
  registration: false
  guestChat: false
  setupWizard: false
trustedProxies: "10.0.0.8"
oidc:
  enabled: true
  accessPolicy:
    allowUserProvisioning: true
```

```bash
kubectl create secret generic synaplan-identity \
  --from-literal=turnstile-secret-key=<widget secret> \
  --from-literal=google-client-secret=<google client secret>
```

`oidc.accessPolicy` (synaplan >= 5.3.1) decides who may use the instance at
all, `oidc.adminRoles` / `oidc.roleClaims` / `oidc.roleMapping` decide who
becomes administrator on login, and `bootstrapAdmin.secretRef` creates a
first local administrator where local accounts are used.

Every other environment variable the application reads can be set through
`env` (use `valueFrom.secretKeyRef` for secrets). The names this chart owns
are refused there.

#### Sign-in partners (more OIDC providers)

A Synaplan image with sign-in partners signs people in through more OpenID
Connect providers beside `oidc.*`: a JSON list in `OIDC_PARTNER_ISSUERS`,
and each partner's client secret in `OIDC_PARTNER_<SLUG>_CLIENT_SECRET` (the
slug in capitals, `-` as `_`). The application's `docs/OIDC_PARTNERS.md`
names the fields. The chart has no values of its own for partners yet; both
variables go through `env` and reach the web pods, the worker, the scheduler
and the pump:

```yaml
env:
  # Setting env replaces the chart's default list, so repeat its entries.
  - name: APP_ENV
    value: "prod"
  - name: APP_DEBUG
    value: "false"
  - name: OIDC_PARTNER_ISSUERS
    value: '[{"slug":"north-school","name":"North School","issuer":"https://id.north-school.example/","clientId":"synaplan","listed":true}]'
  - name: OIDC_PARTNER_NORTH_SCHOOL_CLIENT_SECRET
    valueFrom:
      secretKeyRef:
        name: synaplan-oidc-partners
        key: north-school-client-secret
```

```bash
kubectl create secret generic synaplan-oidc-partners \
  --from-literal=north-school-client-secret=<client secret>
```

- Partners do not need `oidc.enabled`. An install with password and social
  sign-in only takes them as well, and `oidc.*` renders the same with or
  without them.
- Create the Secret before the rollout. A reference to a missing Secret or
  key keeps every pod from starting. With `optional: true` on the reference
  the pods start, and the application refuses that one partner until the
  secret is there.
- `env` is a list, and Helm replaces a list instead of merging it. A values
  file that sets `env` must hold every entry the release needs.
- Put the JSON in a values file. `--set` splits it at the commas.
- A changed `OIDC_PARTNER_ISSUERS` rolls the pods. A changed Secret does
  not: run `kubectl rollout restart` on the deployments.

### Admin settings (synaplan >= 6.1.0)

Settings the admin UI stores in the database — branding, sharing and audit
options, tool policies, the MCP client, digest tuning, compute limits — are
pinned with `settings`, keyed by the BCONFIG name. The chart emits
`CONFIG_<GROUP>_<SETTING>` on the web, worker and scheduler pods. The
application locks the field and shows the variable name. `true` and `false`
are sent as the strings `true` and `false`. A map or a list is sent as JSON.

```yaml
settings:
  "IAM.DIRECTORY_GROUPS_CLAIM": "groups"
  "IAM.EVERYONE_SHARES": "admins_only"
  "IAM.ADMIN_IMPERSONATION": "audited"
  "IAM.AUDIT_RETENTION_DAYS": 365
  "MCP.CLIENT_ENABLED": false
  "BRANDING.BRAND_NAME": "Example Corp"
  "IAM.DIRECTORY_GROUP_NAMES":
    synaplan-users: "Synaplan users"
```

`settingSecrets` is the same map when the value must come from a Secret
(`name` and `key`). Do not put `M365.CLIENT_SECRET`, `DROPBOX.APP_SECRET` or
`DIGEST.CURSOR` in either map: the application stores the first two encrypted
and uses the third as bookkeeping, so a `CONFIG_*` pin would not take effect.
Microsoft 365 and Dropbox stay off until those secrets can be imported.

`MCP.CLIENT_ENABLED: false` is the kill switch for every outbound MCP call.
The seeded value is on. Pairing OpenCloud so chat can look into a person's
files is not a `settings` key: the Helmfile sets
`technical.synaplan.oidcCloud`, which becomes
`PLATFORM_LINKS_OIDC_CLOUD_*` in `env`. That connection is Synaplan 6.1.0
or newer, so the Helmfile refuses `mcpUrl` while `images.synaplan.tag` pins
an older release. A sovereign install also pins
`MULTITASK.MCP_FETCH_ENABLED` off; put it back with `featurePins` before
that chat path runs. The two OpenCloud journeys — the file plugin and this
paired MCP server — are in
[OpenCloud and MCP](https://docs.synaplan.com/index.php/opencloud-mcp).

A boolean that `features.*`, `featurePins` or `signup.*` already pins must not
be repeated under `settings`. That pin wins, and the render fails on the
duplicate. A switch that has a variable of its own is refused too, and the
failure names where it is set: the five on/off switches of `PROJECTS` are
variables under `env` (`PROJECTS_ENABLED`, `PROJECTS_BOARD_ENABLED`,
`PROJECTS_CALENDAR_FEED_ENABLED`, `PROJECTS_EXPORT_ENABLED`,
`PROJECTS_SHARING_ENABLED`), `CLOUD_FILES.ENABLED` is `features.cloudFiles`,
and the on/off switches of `MESSAGES_GATEWAY` are `featurePins`.

The groups the chart accepts are the groups the application reads from
`CONFIG_*`. A key of any other group fails the render.
[docs/environment-variables.md](https://github.com/metadist/synaplan-charts/blob/main/docs/environment-variables.md)
lists the settings of each group with their defaults.

Synaplan 6.0.0 and older do not read `CONFIG_*`. The render fails when
`image.tag` (or the chart `appVersion`, when the tag is empty) is a complete
semver below 6.1.0 and either map is non-empty. The chart's own release reads
them, so only an install that pins an older `image.tag` meets this check.
An older prerelease such as `6.0.0-alpine` fails too. A prerelease of 6.1.0 or
newer (`6.1.0-rc.1`) is accepted. A tag that is not a complete semver skips
that check. A group that joined later fails the render below its own release:
`BILLING` and `SYSTEM_FLAGS` below 6.3.0, `PROJECTS` below 6.4.0,
`MESSAGES_GATEWAY` below 6.4.2, `CLOUD_FILES` below 6.5.0.

### Files of a linked cloud

The file apps for Nextcloud, OpenCloud and ownCloud.online show which of a
person's cloud files Synaplan can search, and let people watch a file or a
folder. One switch covers both. The application has it off before 6.5.0 and on
from 6.5.0; `features.cloudFiles` pins it. The two limits are read from 6.5.0,
and these are their defaults:

```yaml
features:
  cloudFiles: true
settings:
  "CLOUD_FILES.WATCHES_PER_PERSON": 20
  "CLOUD_FILES.WATCHES_PER_INSTANCE": 1000
```

`WATCHES_PER_INSTANCE` counts everybody of one linked cloud together. The
scheduler and the worker have to run, or a watched file waits.

### Coding clients (synaplan >= 6.4.2)

Claude Code and other coding clients connect to the application's
Anthropic-compatible endpoint, `POST /v1/messages`. The gateway is off until an
administrator switches it on, and an install can do that from values: the
on/off switches are `featurePins`, every other setting is `settings`.

```yaml
image:
  tag: "6.4.2"
featurePins:
  MESSAGES_GATEWAY.ENABLED: true
  MESSAGES_GATEWAY.ALLOW_OPERATOR_KEY: false
settings:
  "MESSAGES_GATEWAY.UPSTREAM_URL": "https://api.anthropic.com"
  "MESSAGES_GATEWAY.WEB_SEARCH_MODE": "off"
  "MESSAGES_GATEWAY.MODEL_ALIASES":
    claude-sonnet: gpt-oss-120b
```

The seven switches and eleven settings are in
[docs/environment-variables.md](https://github.com/metadist/synaplan-charts/blob/main/docs/environment-variables.md);
what each one does for a client is in the application's
[docs/ANTHROPIC_COMPATIBLE_API.md](https://github.com/metadist/synaplan/blob/main/docs/ANTHROPIC_COMPATIBLE_API.md).
A value the application cannot use (aliases that are not a JSON object, an
upstream address that is not an absolute `http` or `https` URL) is ignored
with a warning in its log, and the stored value applies.

### Seats and billing (synaplan >= 6.3.0)

An install that sells seats is set from the values file alone. Nobody opens
an admin page for it, and nobody runs SQL. The values have two homes:

- `env` carries the variables the application reads as they are: the Stripe
  keys, the Stripe price id of each level (`STRIPE_PRICE_<LEVEL>`),
  `BILLING_PAY_FIRST`, and what a seat shows and includes
  (`PLAN_PRICE_<LEVEL>`, `PLAN_BUDGET_<LEVEL>`, `PLAN_ACTIVE_<LEVEL>`).
  `<LEVEL>` is `EDU`, `CORE`, `PRO`, `LPRO`, `TEAM` or `BUSINESS`.
- `settings` carries the billing settings the application stores in the
  database, keyed `BILLING.<SETTING>`: the markup, the reload limits, the
  model rules of a seat. The chart emits `CONFIG_BILLING_<SETTING>`, and that
  value wins over the stored one. A map is sent as one line of JSON. The cost
  budget gate is a `settings` key too:
  `SYSTEM_FLAGS.COST_BUDGET_GATE_ENABLED`.

The cost budget gate refuses a new chat turn once the budget of the person's
level is used up. Set it under `settings`, not under `env`. The application
stores the switch as on at its first start, and a stored value replaces the
`COST_BUDGET_GATE_ENABLED` variable: `COST_BUDGET_GATE_ENABLED=false` under
`env` no longer keeps the gate off. Only the `settings` key wins over the
stored value. The chart emits it as
`CONFIG_SYSTEM_FLAGS_COST_BUDGET_GATE_ENABLED`, and `false` is sent as the
string `false`.

The Stripe keys come from an existing Secret through `valueFrom`. Never write
them into a values file. A list under `env` replaces the chart's own list, so
repeat `APP_ENV` and `APP_DEBUG` in it.

`BILLING.*` needs Synaplan 6.3.0, the first release that reads
`CONFIG_BILLING_*`. `SYSTEM_FLAGS.*` needs it too: it is the first release
that reads the cost budget gate from the stored switch. An older release
decides the gate from `COST_BUDGET_GATE_ENABLED` under `env` and ignores the
`settings` key. The render fails when `image.tag` (or the chart
`appVersion`, when the tag is empty) is a complete semver below it, by the
same rule as for `settings` above. The chart checks the group, not each key,
and it does not check `env`: the application ignores a name its release does not know.
The table "Seats and billing" in
[docs/CONFIGURATION.md](https://github.com/metadist/synaplan/blob/main/docs/CONFIGURATION.md)
lists the names a release reads. Run a release that lists every name you set.

```yaml
# Sells seats. Every id is a placeholder.
image:
  tag: "<release>"  # a release that reads every name below
publicUrl: "https://synaplan.example.com"
env:
  - name: APP_ENV
    value: "prod"
  - name: APP_DEBUG
    value: "false"
  # Stripe keys, from the Secret below
  - name: STRIPE_SECRET_KEY
    valueFrom:
      secretKeyRef:
        name: synaplan-stripe
        key: secret-key
  - name: STRIPE_WEBHOOK_SECRET
    valueFrom:
      secretKeyRef:
        name: synaplan-stripe
        key: webhook-secret
  - name: STRIPE_PUBLISHABLE_KEY
    valueFrom:
      secretKeyRef:
        name: synaplan-stripe
        key: publishable-key
  # The price id maps a paid subscription to its level.
  # A level without one is not sold.
  - name: STRIPE_PRICE_EDU
    value: "price_test_edu"
  - name: STRIPE_PRICE_CORE
    value: "price_test_core"
  - name: STRIPE_PRICE_PRO
    value: "price_test_pro"
  - name: STRIPE_PRICE_LPRO
    value: "price_test_lpro"
  - name: STRIPE_PRICE_TEAM
    value: "price_test_team"
  - name: STRIPE_PRICE_BUSINESS
    value: "price_test_business"
  # A person without an account pays first
  - name: BILLING_PAY_FIRST
    value: "true"
  # What a seat shows (price a month) and includes (budget a month)
  - name: PLAN_PRICE_EDU
    value: "10"
  - name: PLAN_BUDGET_EDU
    value: "3"
  - name: PLAN_PRICE_CORE
    value: "30"
  - name: PLAN_BUDGET_CORE
    value: "10"
  - name: PLAN_PRICE_PRO
    value: "50"
  - name: PLAN_BUDGET_PRO
    value: "20"
  # BUSINESS is not offered
  - name: PLAN_ACTIVE_BUSINESS
    value: "false"
settings:
  # A new chat turn is refused once the budget is used up
  "SYSTEM_FLAGS.COST_BUDGET_GATE_ENABLED": true
  "BILLING.MARKUP_PERCENT": 2.5
  "BILLING.AUTO_RELOAD": true
  "BILLING.RELOAD_MAX_PER_PERIOD": 3
  "BILLING.SEAT_MODEL_RULES": true
  "BILLING.SEAT_MODEL_CLASSES":
    EDU: [basic]
    CORE: [basic, regular]
```

```bash
kubectl create secret generic synaplan-stripe \
  --from-literal=secret-key=<Stripe secret key> \
  --from-literal=webhook-secret=<Stripe webhook signing secret> \
  --from-literal=publishable-key=<Stripe publishable key>
```

`PLAN_PRICE_<LEVEL>` is the price the plan page shows. The charge itself is
the Stripe price. A `PLAN_BUDGET_<LEVEL>` of `0` means no limit. The `PLAN_*`
variables are applied at every start. Taking one away does not bring an old
value back: the plan keeps the last value until another is set.

A value set here cannot be changed by a click. To stop automatic reloads,
the model rules of a seat or the cost budget gate, set `BILLING.AUTO_RELOAD`,
`BILLING.SEAT_MODEL_RULES` or `SYSTEM_FLAGS.COST_BUDGET_GATE_ENABLED` to
`false` here and roll out.

Without Stripe nobody is charged, and no chat turn is refused at the budget.
API calls and background runs still stop at the budget of the person's
level. An install whose people come from the directory lifts that limit with
a budget of 0. Which person holds which seat is data in Synaplan, granted by
an administrator. The chart does not set it.

```yaml
# No Stripe. People sign in through the directory. The EDU seat has no limit.
image:
  tag: "<release>"  # a release that reads PLAN_*
publicUrl: "https://synaplan.example.com"
features:
  registration: false
oidc:
  enabled: true
  issuerURI: "https://idp.example.com/realms/synaplan"
  clientId: synaplan
  clientSecretRef: synaplan-oidc-credentials
env:
  - name: APP_ENV
    value: "prod"
  - name: APP_DEBUG
    value: "false"
  - name: PLAN_BUDGET_EDU
    value: "0"
```

### Database schema

The web pod builds and upgrades the database with the application's own
migrations, in its startup script, before the web server starts. The worker,
scheduler and pump pods wait for it. Nothing else changes the schema.

Earlier chart releases built the schema with `doctrine:schema:update`
instead. The application then recorded every migration as applied without
running one. Two tables that only a migration creates were never there:
`BSEARCHINDEX`, the search index, and `BMESSAGE_TASKS`, the stored plans of
answers with several steps. The worker log of such an install shows
`Table 'BSEARCHINDEX' doesn't exist` for every message it tries to index.

The first start with this release repairs that. Where one of the two tables
is missing, the startup script runs the migrations that create it and logs
one line per table. It needs no step from you. It changes nothing in a
database that has both tables. Take a database backup before the upgrade,
as before any upgrade.

An image older than Synaplan 2.7.0 has no migrations. For it the chart keeps
`doctrine:schema:update`.

### Capacity and probes (synaplan >= 5.6.0)

Each Synaplan pod runs a small watchdog next to PHP. It listens on port 8098
and serves three endpoints: `/live`, `/ready` and `/metrics`. Every five
seconds it writes the pod's load to Redis, and **Admin › Capacity** in
Synaplan shows one card per pod from those reports.
`watchdog.enabled` switches the watchdog on and changes the web pod's probes:

| Probe | Watchdog off (default) | Watchdog on |
| ----- | ---------------------- | ----------- |
| startup | none | `GET /api/health/ready` on `http`, 120 × 5 s for the first boot's migrations |
| liveness | `GET /` on `http` (a static file) | `GET /live` on `watchdog` |
| readiness | `GET /` on `http` (a static file) | `GET /ready` on `watchdog`: PHP answered its readiness endpoint within 2 s in the last 10 s, and Redis answers |

With the watchdog off, the static file answers even when every PHP worker is
busy, so Kubernetes keeps sending traffic to a full pod. With it on, a pod
whose AI stream pool is full stays live and ready: the readiness endpoint runs
in the separate `api` pool, and new streams get a "busy, retrying" answer.
The pod leaves the Service only when PHP itself stops answering.

The watchdog does not exist in 5.5.x. The render fails when `image.tag`, or
the chart `appVersion` when the tag is empty, is a complete semver below
5.6.0. A 5.6.0 prerelease is accepted. A tag that is not a complete semver
(`latest`, a digest) skips the check. Off sets `SYNAPLAN_WATCHDOG=0`, and
**Admin › Capacity** is then absent.

With the watchdog on, the chart passes each pod's place to it: the namespace
and node from the Downward API, plus the Deployment and container names. It
also passes the declared processor request and memory limit as written
(`1`, `3Gi`). The capacity card shows them under Technical details, with the
`kubectl logs` command for that pod. The pod name is the server id, so
`SYNAPLAN_SERVER_ID` stays unset.

```yaml
watchdog:
  enabled: true
frankenphp:
  workers: 8          # the api pool: every request that is not a stream
  streamWorkers: 24   # the streams pool: AI answers, the gateways, dictation, TTS
  maxWaitTime: 15s    # then "busy" with Retry-After instead of a silent wait
metrics:
  podMonitor:
    enabled: true
    labels:
      release: kube-prometheus-stack
  dashboard:
    enabled: true     # the "Synaplan capacity" Grafana dashboard
resources:
  requests:
    cpu: "1"
    memory: 1Gi
  limits:
    memory: 3Gi
```

`frankenphp.*` sets the two PHP worker pools of the web pod. An empty key keeps
the image default: 16 `api` workers, the same number of stream workers, and a
15 s wait. Every key except `workers` needs 5.6.0. Each PHP worker holds a
database connection while it works. Check the database's `max_connections`
against (`workers` + `streamWorkers`) × web replicas before you raise either.

`metrics.podMonitor` scrapes every role's watchdog. Web pods also pass
FrankenPHP's own metrics through. `metrics.serviceMonitor` does the same
through a headless `-metrics` Service, for a Prometheus that selects only
ServiceMonitors. Both need the Prometheus Operator CRDs. `metrics.dashboard`
ships [`dashboards/synaplan-capacity.json`](dashboards/synaplan-capacity.json)
as a ConfigMap for the Grafana sidecar. Its panels show stream slots in use,
busy workers per pool, waiting requests, request time, busy (503) answers,
and memory and processor per pod. Each of the three needs the watchdog.

The resources above are starting values, not measurements from your
installation. Set no processor limit: throttling shows up as slow answers,
not as a visible limit. Processor use alone does not see AI streams: a pod
whose stream pool is full uses a few percent of a processor. The next
section scales on the streams instead.

### Scaling Synaplan

A web pod answers as many chats at once as it has stream workers
(`frankenphp.streamWorkers`, 16 by default). The next chat waits up to
`maxWaitTime` and then gets "busy". The watchdog publishes the share of
stream workers in use as `synaplan_stream_slots_busy_ratio`, and that is
the number to scale on. How to size a server is in the
[capacity guide](https://github.com/metadist/synaplan/blob/main/docs/CAPACITY.md).
Every switch below is off by default.

**Scale on held streams.** `autoscaling.streamSlots.source` picks where the
autoscaler reads the ratio. Both keep the processor target as a fallback and
wait `scaleDownStabilizationSeconds` (10 min) before removing a pod.

| `source` | What the chart renders | What the cluster needs |
| -------- | ---------------------- | ---------------------- |
| `prometheus-adapter` | the HorizontalPodAutoscaler with an `External` metric, `synaplan_stream_slots_busy` for this release, target `targetRatio` (0.6) per pod | prometheus-adapter serving that metric, see the rule below |
| `keda` | a KEDA `ScaledObject` with a `prometheus` trigger on the ratio summed over this release's web pods, target `targetRatio` per pod, and no HorizontalPodAutoscaler (KEDA makes its own) | KEDA, and `keda.serverAddress` pointing at Prometheus |

Both read the ratio summed over the web pods and add a pod for every
`targetRatio` of it, so three web pods at 0.9 ask for five. The sum matters:
the web Deployment's selector also matches the worker, scheduler, Redis and
pump pods, which publish no ratio, and a per-pod average over that selector
would count them as idle.

```yaml
watchdog:
  enabled: true
metrics:
  podMonitor:
    enabled: true
autoscaling:
  enabled: true
  minReplicas: 2
  maxReplicas: 6
  streamSlots:
    source: keda
    keda:
      serverAddress: http://prometheus-operated.monitoring:9090
```

A prometheus-adapter external rule that serves the metric. The autoscaler
selects this release by `app_kubernetes_io_instance`, which
`metrics.podMonitor` and `metrics.serviceMonitor` copy from the pod; a
Prometheus scraping the pods by other means has to set that label itself.

```yaml
externalRules:
  - seriesQuery: 'synaplan_stream_slots_busy_ratio{namespace!="",app_kubernetes_io_instance!=""}'
    resources:
      overrides:
        namespace: { resource: namespace }
    name:
      as: synaplan_stream_slots_busy
    metricsQuery: 'sum(avg_over_time(<<.Series>>{<<.LabelMatchers>>}[1m]))'
```

Two web pods give a restart somewhere to go; set `minReplicas: 2` once more
than one pod can run. The web pods share the uploads volume, so more than
one needs ReadWriteMany storage, or affinity that keeps them on one node.

**Move the waits out of the web pod.** `pump.enabled` adds the stream pump
Deployment (synaplan >= 5.8.2). A pump holds the connection to the AI
provider for signed-in web chat and writes the answer to Redis; the browser
reads it from there. A stream worker is then held only while it relays the
answer. Turn the pump on in Synaplan as well: the admin setting
`RUNTIME.STREAM_PUMP` set to `all`, with `STREAM_PUMP_PERCENT` for a gradual
start. Widget, guest, incognito and channel turns stay in the web pod.

The pump stops claiming turns on SIGTERM and finishes the ones it holds, so
its grace period (`pump.terminationGracePeriodSeconds`, 300 s) is the longest
answer you want to survive a restart. A rollout starts the new pump before
it stops an old one (`maxSurge: 1`, `maxUnavailable: 0`). Pumps do not
autoscale yet: Synaplan does not publish a pump load metric, so set
`pump.replicaCount` (2) by hand.

**Restart without cutting answers.** `shutdown.preStopSleepSeconds` keeps a
stopping web pod serving for a few seconds while the Service and the
ingress stop sending it requests. `shutdown.terminationGracePeriodSeconds`
is how long its running streams then get. With the pump on, the answer
keeps running in the pump when the web pod stops, and the chat picks it up
again when it is reopened, so 30 s is enough; without the pump, a longer
grace period lets answers finish. `podDisruptionBudget.enabled` keeps one web pod
and one pump through a node drain. With a single replica that drain waits,
so enable it together with two replicas.

An install with its database, Tika and a model backend, on its own or inside
openDesk, is the [Helmfile](../../helmfile/).

## Values

| Key | Type | Default | Description |
|-----|------|---------|-------------|
| additionalInitContainers | list | `[]` |  |
| affinity | object | `{}` |  |
| apiKeys.a2agent | string | `""` | A2Agent. Sent as A2AGENT_API_KEY. |
| apiKeys.anthropic | string | `""` | Anthropic (Claude). Sent as ANTHROPIC_API_KEY. |
| apiKeys.braveSearch | string | `""` | Brave Search (web search). Sent as BRAVE_SEARCH_API_KEY. |
| apiKeys.cerebras | string | `""` | Cerebras. Sent as CEREBRAS_API_KEY. |
| apiKeys.cloudflareAccountId | string | `""` | Cloudflare account id for Workers AI embeddings; needs cloudflareApiToken too. Sent as CLOUDFLARE_ACCOUNT_ID. |
| apiKeys.cloudflareApiToken | string | `""` | Cloudflare API token with Workers AI access. Sent as CLOUDFLARE_API_TOKEN. |
| apiKeys.elevenlabs | string | `""` | ElevenLabs (text to speech). Sent as ELEVENLABS_API_KEY. |
| apiKeys.googleGemini | string | `""` | Google Gemini. Sent as GOOGLE_GEMINI_API_KEY. |
| apiKeys.groq | string | `""` | Groq. Sent as GROQ_API_KEY. |
| apiKeys.hetzner | string | `""` | Hetzner Inference API token (`hit_…`), models hosted in Germany and Finland. Sent as HETZNER_API_KEY. |
| apiKeys.higgsfield | string | `""` | Higgsfield key (media); needs higgsfieldSecret too. Sent as HIGGSFIELD_API_KEY. |
| apiKeys.higgsfieldSecret | string | `""` | Higgsfield secret, the second half of the Higgsfield credential. Sent as HIGGSFIELD_API_SECRET. |
| apiKeys.huggingface | string | `""` | Hugging Face. Sent as HUGGINGFACE_API_KEY. |
| apiKeys.llmtr | string | `""` | LLMTR. Sent as LLMTR_API_KEY. |
| apiKeys.loopling | string | `""` | loopling (video). Sent as LOOPLING_API_KEY. |
| apiKeys.meta | string | `""` | Meta Llama API. Sent as META_API_KEY. |
| apiKeys.mistral | string | `""` | Mistral AI. Sent as MISTRAL_API_KEY. |
| apiKeys.openai | string | `""` | OpenAI. Sent as OPENAI_API_KEY. |
| apiKeys.openrouter | string | `""` | OpenRouter. Sent as OPENROUTER_API_KEY. |
| apiKeys.scaleway | string | `""` | Scaleway Generative APIs. Sent as SCALEWAY_API_KEY. |
| apiKeys.tensorx | string | `""` | TensorX. Sent as TENSORX_API_KEY. |
| apiKeys.thehive | string | `""` | TheHive (media). Sent as THEHIVE_API_KEY. |
| apiKeys.trustedTokens | string | `""` | Trusted Tokens. Sent as TRUSTEDTOKENS_API_KEY. |
| apiKeys.xai | string | `""` | xAI (Grok). Sent as XAI_API_KEY. |
| apiKeysSecretRef | string | `""` |  |
| appSecret | string | `""` | Option 1: the value, kept in the Secret <fullname>-credentials. Empty: the value already in that Secret; the render fails without one. |
| appSecretRef | string | `""` | Option 2: name of an existing Secret holding the value under key app-secret. Takes precedence over appSecret. |
| autoscaling.enabled | bool | `false` |  |
| autoscaling.maxReplicas | int | `100` |  |
| autoscaling.minReplicas | int | `1` |  |
| autoscaling.scaleDownStabilizationSeconds | int | `600` | Seconds the load must stay low before a web pod is removed. Long, so a pod is not stopped between two bursts while it still holds streams. |
| autoscaling.streamSlots.keda.authenticationRef | string | `""` | Name of a KEDA TriggerAuthentication for a Prometheus that needs credentials. |
| autoscaling.streamSlots.keda.query | string | `""` | PromQL for the trigger; it must return the ratio summed over the web pods. Empty: the sum over this release's web pods. |
| autoscaling.streamSlots.keda.serverAddress | string | `""` | Prometheus address for the KEDA trigger, e.g. http://prometheus-operated.monitoring:9090. Required with source "keda". |
| autoscaling.streamSlots.source | string | `""` | Scale on `synaplan_stream_slots_busy_ratio` from the watchdog: "" (off), "prometheus-adapter" (an External metric of the HorizontalPodAutoscaler, served by prometheus-adapter) or "keda" (a KEDA ScaledObject with a prometheus trigger instead of the HorizontalPodAutoscaler). Needs watchdog.enabled and Prometheus scraping :8098 (metrics.podMonitor or metrics.serviceMonitor). |
| autoscaling.streamSlots.targetRatio | float | `0.6` | Share of the stream workers held, averaged over the web pods, above which a pod is added. 0.6 leaves room for a burst while the new pod starts. |
| autoscaling.targetCPUUtilizationPercentage | int | `80` |  |
| bootstrapAdmin.email | string | `""` | Email of the first administrator, instead of secretRef. Empty = off. |
| bootstrapAdmin.forcePasswordChange | bool | `nil` | BOOTSTRAP_ADMIN_FORCE_PASSWORD_CHANGE: the password is one-time use. null = application default. |
| bootstrapAdmin.password | string | `""` | Password of the first administrator, kept in the Secret <fullname>-credentials. Written once: Synaplan creates the administrator only while it has none, so a later value does not change it. |
| bootstrapAdmin.secretRef | string | `""` | Name of an existing Secret with keys email and password (BOOTSTRAP_ADMIN_EMAIL / BOOTSTRAP_ADMIN_PASSWORD). Empty = off. |
| c2paSigner.alg | string | `"ps256"` | C2PA_ALG. ps256 for an RSA key, es256 for an EC key. |
| c2paSigner.certSecretRef | string | `""` | Name of an existing Secret. The certificate is the data key cert.pem. May be the same Secret as keySecretRef. |
| c2paSigner.enabled | bool | `false` | Mount the key and set C2PA_SIGNER_URL to http://127.0.0.1 |
| c2paSigner.keySecretRef | string | `""` | Name of an existing Secret. The key material is the data key key.pem. May be the same Secret as certSecretRef. |
| c2paSigner.port | int | `8787` | Port the signer listens on inside the pod. Not a Service. |
| c2paSigner.tokenSecretRef | string | `""` | Existing Secret whose data key is token. Empty creates one and keeps it across upgrades. |
| compute.tokenSecretRef | string | `""` | Name of an existing Secret holding the token under key compute-token. |
| compute.url | string | `""` | Compute sidecar URL. Empty = off. |
| customRootCA.crt | string | `""` | Option 1: inline PEM certificate (the chart creates a Secret from it) |
| customRootCA.secretRef | string | `""` | Option 2: name of an existing Secret holding the CA under key ca.crt. Takes precedence over crt. |
| database.host | string | `"mariadb-cluster"` |  |
| database.name | string | `"synaplan"` |  |
| database.password | string | `""` | Database password, kept in the Secret <fullname>-credentials. Empty: the value already in that Secret; the render fails without one. Used unless passwordSecretRef is set. |
| database.passwordSecretRef | string | `""` | Name of an existing Secret holding the database password (key: password) |
| database.port | string | `"3306"` |  |
| database.rootPassword | string | `""` | Root password of a database installed next to Synaplan, kept in <fullname>-credentials (key database-root-password) for that database. Synaplan does not read it. Written once: a value already in that Secret wins, because the database only takes its root password on first start. |
| database.serverVersion | string | `"11.7.2-MariaDB"` |  |
| database.user | string | `"synaplan"` |  |
| env[0].name | string | `"APP_ENV"` |  |
| env[0].value | string | `"prod"` |  |
| env[1].name | string | `"APP_DEBUG"` |  |
| env[1].value | string | `"false"` |  |
| extraInitScripts | object | `{}` |  |
| featurePins | object | `{}` |  |
| features.agents | bool | `nil` | FEATURE_AGENTS_ENABLED (AI assistant builder) |
| features.cloudFiles | bool | `nil` | CLOUD_FILES_ENABLED (files of a linked cloud: which ones Synaplan can search, and the files and folders it watches; synaplan >= 5.6.2). null = the stored switch, which is off before 6.5.0 and on from 6.5.0 unless an administrator changed it. |
| features.compute | bool | `nil` | FEATURE_COMPUTE_ENABLED (installation kill switch for compute) |
| features.customHttpTools | bool | `nil` | FEATURE_TOOLS_CUSTOM_HTTP_ENABLED (user-declared HTTP / OpenAPI tools, outbound calls) |
| features.desktopAgent | bool | `nil` | FEATURE_DESKTOP_AGENT_ENABLED (desktop client pairing) |
| features.directorySync | bool | `nil` | FEATURE_IAM_DIRECTORY_SYNC_ENABLED (groups from the OIDC groups claim) |
| features.documentTools | bool | `nil` | FEATURE_DOCUMENT_TOOLS_ENABLED (Word / Excel / PowerPoint tools) |
| features.freeApi | bool | `false` | FEATURE_FREEAPI_ENABLED (Synaplan Demo shared onboarding key; pinned off on Kubernetes, set true for an evaluation cluster) |
| features.groupPolicies | bool | `nil` | FEATURE_IAM_GROUP_POLICIES_ENABLED (needs groups) |
| features.groups | bool | `nil` | FEATURE_IAM_GROUPS_ENABLED (people & groups) |
| features.guestChat | bool | `nil` | GUEST_CHAT_ENABLED (anonymous guest trial; false for SSO-only installs) |
| features.platformLinks | bool | `nil` | FEATURE_PLATFORM_LINKS_ENABLED (Nextcloud / ownCloud / OpenCloud account linking) |
| features.registration | bool | `nil` | REGISTRATION_ENABLED. false closes local self-sign-up, and on synaplan >= 5.7.2 every self-sign-up door (email, Google, GitHub, Apple, integration wizards), including invitation codes. An existing account still signs in. Directory sign-in is oidc.accessPolicy.allowUserProvisioning. null = application default. |
| features.setupWizard | bool | `nil` | SETUP_WIZARD_ENABLED (first-run setup page on an empty database; false for SSO-only installs) |
| features.sharing | bool | `nil` | FEATURE_IAM_SHARING_ENABLED (needs groups) |
| features.toolApprovals | bool | `nil` | FEATURE_TOOLS_APPROVALS_ENABLED (ask before a changing tool runs) |
| features.tools | bool | `nil` | FEATURE_TOOLS_REGISTRY_ENABLED (MCP / HTTP / built-in tool registry, kill switch) |
| features.urlFetch | bool | `nil` | FEATURE_MULTITASK_URL_FETCH_ENABLED (watched pages, fetches public URLs) |
| features.userSearch | bool | `nil` | FEATURE_IAM_USER_SEARCH_ENABLED (find any account by name/email in the share dialog) |
| features.workflows | bool | `nil` | FEATURE_WORKFLOWS_BUILDER_ENABLED (Saved Tasks steps + webhook trigger) |
| frankenphp.maxThreads | int | `nil` | Most PHP threads (FRANKENPHP_MAX_THREADS). |
| frankenphp.maxWaitTime | string | `nil` | How long a request waits for a free worker before the server answers "busy" with Retry-After (FRANKENPHP_MAX_WAIT_TIME). Image default 15s. |
| frankenphp.numThreads | int | `nil` | PHP threads at start (FRANKENPHP_NUM_THREADS). Must exceed workers + streamWorkers. |
| frankenphp.streamWorkers | int | `nil` | PHP workers for AI streams, the `streams` pool (FRANKENPHP_STREAM_WORKER_NUM). Image default: the same as `workers`. |
| frankenphp.workers | int | `nil` | PHP workers for short requests, the `api` pool (FRANKENPHP_WORKER_NUM). Image default 16. |
| fullnameOverride | string | `""` |  |
| humanCheck.secretKey | string | `""` | TURNSTILE_SECRET_KEY, stored in <fullname>-credentials under turnstile-secret-key (kept across upgrades when left empty afterwards). Prefer secretRef so the value stays out of values. |
| humanCheck.secretRef | string | `""` | Name of an existing Secret holding key turnstile-secret-key. |
| humanCheck.siteKey | string | `""` | TURNSTILE_SITE_KEY, the public widget key. Empty = Turnstile off. |
| image.pullPolicy | string | `"IfNotPresent"` |  |
| image.repository | string | `"ghcr.io/metadist/synaplan"` |  |
| image.tag | string | `""` |  |
| imagePullSecrets | list | `[]` |  |
| ingress.annotations."nginx.ingress.kubernetes.io/proxy-buffer-size" | string | `"16k"` |  |
| ingress.annotations."nginx.ingress.kubernetes.io/proxy-buffers-number" | string | `"4"` |  |
| ingress.annotations."nginx.ingress.kubernetes.io/proxy-busy-buffers-size" | string | `"16k"` |  |
| ingress.className | string | `""` |  |
| ingress.enabled | bool | `false` |  |
| ingress.hosts[0].host | string | `"synaplan.local"` |  |
| ingress.hosts[0].paths[0].path | string | `"/"` |  |
| ingress.hosts[0].paths[0].pathType | string | `"ImplementationSpecific"` |  |
| ingress.tls | list | `[]` |  |
| livenessProbe | object | `{"failureThreshold":3,"httpGet":{"path":"/","port":"http"},"initialDelaySeconds":120,"periodSeconds":10}` | Web pod liveness probe while the watchdog is off. `GET /` is a static file: it never touches PHP, so a pod whose workers are all held stays live. More information: https://kubernetes.io/docs/tasks/configure-pod-container/configure-liveness-readiness-startup-probes/ |
| mailerDsn | string | `"null://null"` |  |
| metrics.dashboard.annotations | object | `{}` | Annotations, e.g. the folder for the Grafana sidecar. |
| metrics.dashboard.enabled | bool | `false` | Ship the "Synaplan capacity" Grafana dashboard as a ConfigMap (`dashboards/synaplan-capacity.json`). |
| metrics.dashboard.labels | object | `{"grafana_dashboard":"1"}` | Labels the Grafana dashboard sidecar watches for. |
| metrics.podMonitor.enabled | bool | `false` | Create a PodMonitor (Prometheus Operator) for :8098/metrics on every role. |
| metrics.podMonitor.interval | string | `"30s"` | Scrape interval. |
| metrics.podMonitor.labels | object | `{}` | Extra labels, e.g. the `release` label your Prometheus selects on. |
| metrics.podMonitor.scrapeTimeout | string | `"10s"` | Scrape timeout. |
| metrics.serviceMonitor.enabled | bool | `false` | Create a headless metrics Service and a ServiceMonitor for :8098/metrics, for a Prometheus that selects ServiceMonitors only. |
| metrics.serviceMonitor.interval | string | `"30s"` | Scrape interval. |
| metrics.serviceMonitor.labels | object | `{}` | Extra labels, e.g. the `release` label your Prometheus selects on. |
| metrics.serviceMonitor.scrapeTimeout | string | `"10s"` | Scrape timeout. |
| models.defaults.analyze | string | `""` |  |
| models.defaults.chat | string | `""` |  |
| models.defaults.pic2text | string | `""` |  |
| models.defaults.sort | string | `""` |  |
| models.defaults.sound2text | string | `""` |  |
| models.defaults.summarize | string | `""` |  |
| models.defaults.text2pic | string | `""` |  |
| models.defaults.text2sound | string | `""` |  |
| models.defaults.text2vid | string | `""` |  |
| models.defaults.tools | string | `""` |  |
| models.defaults.vectorize | string | `""` |  |
| models.disabled | list | `[]` |  |
| models.enabled | list | `[]` |  |
| models.providers.disabled | list | `[]` | Providers whose complete catalog is disabled on startup (models are kept, hidden from users) |
| models.providers.enabled | list | `[]` | Providers whose complete catalog is enabled on startup (e.g. ["ollama", "groq"]) |
| models.providers.only | list | `[]` | Allow-list: enable only these providers and disable every other catalog provider (air-gap) |
| nameOverride | string | `""` |  |
| nodeSelector | object | `{}` |  |
| office.convertTimeoutMs | int | `60000` | Convert timeout in milliseconds. Only emitted when convertUrl is set. |
| office.convertUrl | string | `""` | Convert-to base URL (e.g. http://collabora.office.svc.cluster.local:9980). Empty = off. Previews and PDF export do not need the editor URLs. |
| office.discoveryUrl | string | `""` | Where the backend reads the editor's description, /hosting/discovery (OFFICE_DISCOVERY_URL). Empty = publicUrl. Set it to Collabora's Service (e.g. http://collabora.office.svc.cluster.local:9980) when the pods cannot reach publicUrl. Needs publicUrl and wopiUrl. |
| office.publicUrl | string | `""` | Browser URL of Collabora (OFFICE_PUBLIC_URL). Set with wopiUrl, or leave both empty. One of the pair alone fails the render. openDesk's Collabora must allow wopiUrl as a WOPI host. |
| office.wopiUrl | string | `""` | URL Collabora uses to call Synaplan (OFFICE_WOPI_URL), e.g. http://synaplan:80. Set with publicUrl, or leave both empty. One of the pair alone fails the render. |
| oidc.accessPolicy.allowUserProvisioning | bool | `nil` | Create an account on the first SSO sign-in (OIDC_ALLOW_USER_PROVISIONING). false = only people who signed in through SSO before. null = application default (true). |
| oidc.accessPolicy.orgClaim | string | `""` | Claim holding the organization (OIDC_ORG_CLAIM), e.g. organization on Keycloak. Empty = application default (org_code). |
| oidc.accessPolicy.orgCode | string | `""` | Organization the token must name (OIDC_ORG_CODE); also sent as org_code at sign-in (Kinde). Empty = no check. |
| oidc.accessPolicy.permissionsClaim | string | `""` | Claim holding the permissions (OIDC_PERMISSIONS_CLAIM). Empty = application default (permissions). |
| oidc.accessPolicy.requiredPermissions | string | `""` | Comma-separated permissions, all required (OIDC_REQUIRED_PERMISSIONS). Empty = no check. |
| oidc.accessPolicy.requiredRole | string | `""` | Comma-separated roles, at least one required (OIDC_REQUIRED_ROLE). Read from oidc.roleClaims; set roleClaims to roles for Kinde. Empty = no check. |
| oidc.adminRoles | string | `""` | Comma-separated claim values that make a user administrator on login (OIDC_ADMIN_ROLES). Empty = application default (admin, realm-admin, synaplan-admin, administrator). |
| oidc.autoRedirect | bool | `true` | Auto-redirect to OIDC provider on login page |
| oidc.bearerAudience | string | `""` | Expected JWT audience for login, refresh and bearer tokens (OIDC_BEARER_AUDIENCE). Empty = clientId. synaplan >= 5.3.1 also requests it at sign-in; Kinde and Auth0 need that (Kinde: the API audience). |
| oidc.clientId | string | `""` |  |
| oidc.clientSecret | string | `""` |  |
| oidc.clientSecretRef | string | `""` |  |
| oidc.enabled | bool | `false` |  |
| oidc.issuerURI | string | `""` |  |
| oidc.providerLabel | string | `""` | Text on the sign-in button (OIDC_PROVIDER_LABEL). Empty = "Enterprise SSO". |
| oidc.roleClaims | string | `""` | Comma-separated dot paths the roles are read from (OIDC_ROLE_CLAIMS); {client_id} is replaced by clientId. Empty = application default (Keycloak realm/client roles + groups). |
| oidc.roleMapping | string | `""` | Extra role mapping "idp_role:SYMFONY_ROLE,..." (OIDC_ROLE_MAPPING). Empty = none. |
| oidc.scopes | string | `"openid email profile offline_access"` | Space-separated OIDC scopes requested during login. Remove offline_access if your provider doesn't support it (internal app tokens provide a 7-day fallback). |
| ollama.baseUrl | string | `""` | Ollama API base URL. Set this to use Ollama for LLM inference and bge-m3 embedding. Example: http://ollama.synaplan.svc.cluster.local:11434 |
| persistence.uploads.accessMode | string | `"ReadWriteMany"` |  |
| persistence.uploads.enabled | bool | `false` |  |
| persistence.uploads.existingClaim | string | `""` |  |
| persistence.uploads.size | string | `"10Gi"` |  |
| persistence.uploads.storageClass | string | `""` |  |
| podAnnotations | object | `{}` |  |
| podDisruptionBudget.enabled | bool | `false` |  |
| podDisruptionBudget.minAvailable | int | `1` | Pods of each kind that must stay up during a voluntary disruption. |
| podLabels | object | `{}` |  |
| podSecurityContext | object | `{}` |  |
| prompts.seed | bool | `true` |  |
| publicUrl | string | `""` |  |
| pump.affinity | object | `{}` |  |
| pump.enabled | bool | `false` |  |
| pump.nodeSelector | object | `{}` |  |
| pump.readinessProbe | object | `{"exec":{"command":["/usr/local/bin/container-healthcheck"]},"failureThreshold":3,"periodSeconds":10}` | Ready only once the stream pump process runs, not while the entrypoint still waits for the web pod's migrations, so a surge rollout or the disruption budget never counts a pump that claims no turns. |
| pump.replicaCount | int | `2` |  |
| pump.resources | object | `{}` |  |
| pump.terminationGracePeriodSeconds | int | `300` | How long a stopping pump may finish the answers it holds. Long answers with tools run for minutes. |
| pump.tolerations | list | `[]` |  |
| qdrant.apiKeySecretRef | string | `""` | Name of an existing Secret. The key `qdrant-api-key` is sent as QDRANT_API_KEY (the `api-key` header), and must equal QDRANT__SERVICE__API_KEY on Qdrant. Empty sends no credential. Needs url. synaplan >= 5.10.2 reads it; a tag that is not a complete semver, such as `latest` or `5.10.2_branch`, built after 2026-11-24 does too. A complete semver tag below 5.10.2, including an older prerelease such as `5.10.1-alpine`, fails the render, because that image would ignore the key. |
| qdrant.documentVectors | bool | `false` | Keep the vectors of uploaded files in Qdrant as well (VECTOR_STORAGE_PROVIDER=qdrant) instead of MariaDB, the application default. Needs url. Files vectorized before the switch stay in MariaDB until they are migrated, file by file (POST /api/v1/files/{id}/migrate). A provider chosen in the application's system config wins over this value. |
| qdrant.url | string | `""` | Qdrant REST URL (e.g. http://qdrant.synaplan.svc.cluster.local:6333). Empty = off: the application switches memories and Qdrant search off. |
| readinessProbe | object | `{"failureThreshold":3,"httpGet":{"path":"/","port":"http"},"initialDelaySeconds":30,"periodSeconds":5}` | Web pod readiness probe while the watchdog is off. Same static file, so it cannot see a full server; turn on the watchdog for that. |
| redis.dsn | string | `""` | External Redis DSN (e.g. redis://user:pass@redis.example.svc:6379). Takes precedence over the bundled Redis. Must not carry a path - the Messenger transports append their stream names to it. Plain value ends up in the pod spec; use dsnSecretRef for DSNs carrying credentials. |
| redis.dsnSecretRef | string | `""` | Name of an existing Secret holding the external DSN under key redis-dsn. Takes precedence over dsn. |
| redis.enabled | bool | `true` | Deploy a bundled single-node Redis. NOT persistent: queued async jobs are lost when it restarts. Disable to use an external Redis via dsn. |
| redis.image.pullPolicy | string | `"IfNotPresent"` |  |
| redis.image.repository | string | `"redis"` |  |
| redis.image.tag | string | `"8.12-alpine"` |  |
| redis.resources | object | `{}` |  |
| replicaCount | int | `1` |  |
| resources | object | `{}` | Resources of the web pod. Empty by default so the chart installs on small clusters. Starting values for production (see "Capacity and probes" in the README): memory request 1Gi, memory limit 3Gi, processor request 1 and no processor limit, because throttling shows up as slow answers, not as a visible limit. With the watchdog on, the declared processor request and memory limit appear on Admin > Capacity. |
| scheduler | object | `{"affinity":{},"enabled":true,"nodeSelector":{},"resources":{},"tolerations":[]}` | Scheduler (SYNAPLAN_ROLE=scheduler): periodic maintenance tasks. Singleton; same uploads-volume sharing caveat as the worker. |
| securityContext | object | `{}` |  |
| service.port | int | `80` |  |
| service.type | string | `"ClusterIP"` |  |
| serviceAccount.annotations | object | `{}` |  |
| serviceAccount.automount | bool | `true` |  |
| serviceAccount.create | bool | `true` |  |
| serviceAccount.name | string | `""` |  |
| settingSecrets | object | `{}` | BCONFIG admin settings whose value comes from a Secret ({name, key}). Requires synaplan >= 6.1.0. |
| settings | object | `{}` | BCONFIG admin settings (GROUP.SETTING -> CONFIG_*). Empty = database default. Requires synaplan >= 6.1.0. |
| shutdown.preStopSleepSeconds | int | `0` | Seconds the web pod keeps serving after it is marked for termination, so the Service and the ingress stop sending it requests before PHP gets SIGTERM. 0: no preStop hook. |
| shutdown.terminationGracePeriodSeconds | int | `nil` | terminationGracePeriodSeconds of the web pod. Empty: the Kubernetes default, 30 s. With the pump on, an answer outlives the web pod and the chat picks it up again; without the pump it ends early. |
| signup.globalLimit | int | `nil` | SIGNUP_GLOBAL_LIMIT (synaplan >= 5.6.0), new accounts for the whole installation per 10 minutes. null = application default (20). |
| signup.ipLimit | int | `nil` | SIGNUP_IP_LIMIT (synaplan >= 5.6.0), new accounts per client address per hour. null = application default (5). The address is the visitor's only when trustedProxies names the ingress. |
| signup.mode | string | `""` | REGISTRATION_MODE (synaplan >= 5.6.0). open creates an active account. admission requires a plan or an invitation code. Empty = application default (open). Set admission only when codes or Stripe exist. |
| signup.paused | bool | `nil` | SIGNUP_PAUSED (synaplan >= 5.6.0). true pauses self-sign-up (HTTP 503; in admission mode a valid invitation code still opens an account). An existing account still signs in. null = Admin can pause. false pins the pause off. |
| social.apple.bundleId | string | `""` | APPLE_APP_BUNDLE_ID for the native app token. Empty = application default. |
| social.apple.clientId | string | `""` | APPLE_CLIENT_ID, the Services ID (public). Empty = Sign in with Apple off. |
| social.apple.keyId | string | `""` | APPLE_KEY_ID of the Sign in with Apple key, 10 letters or digits. |
| social.apple.privateKey | string | `""` | APPLE_PRIVATE_KEY, the p8 PEM, stored under apple-private-key. Prefer privateKeyRef. |
| social.apple.privateKeyRef | string | `""` | Name of an existing Secret holding key apple-private-key. |
| social.apple.teamId | string | `""` | APPLE_TEAM_ID, 10 letters or digits. |
| social.github.clientId | string | `""` | GITHUB_CLIENT_ID (public). Empty = GitHub sign-in off. |
| social.github.clientSecret | string | `""` | GITHUB_CLIENT_SECRET, stored under github-client-secret. Prefer clientSecretRef. |
| social.github.clientSecretRef | string | `""` | Name of an existing Secret holding key github-client-secret. |
| social.google.clientId | string | `""` | GOOGLE_CLIENT_ID (public). Empty = Google sign-in off. |
| social.google.clientSecret | string | `""` | GOOGLE_CLIENT_SECRET, stored under google-client-secret. Prefer clientSecretRef. |
| social.google.clientSecretRef | string | `""` | Name of an existing Secret holding key google-client-secret. |
| speech.webSpeech | bool | `nil` | Browser Web Speech API. It streams microphone audio to the browser vendor's cloud: set false for sovereign / air-gapped installs. |
| speech.whisper | bool | `nil` | Local whisper.cpp speech-to-text (`/usr/local/bin/whisper` in the Synaplan image). |
| speech.whisperModel | string | `""` | Whisper model name (e.g. base, small). Only emitted when set. |
| speech.whisperServerUrl | string | `""` | Whisper server URL (`WHISPER_SERVER_URL`), e.g. the `stt` chart's `http://stt.synaplan.svc.cluster.local:8080`. Speech-to-text then runs there (GPU) instead of the whisper.cpp binary in the pod. Needs Synaplan with the Whisper server mode; older images ignore it. Empty = off. |
| synascriber.enabled | bool | `false` | Deploy meeting notes: the transcriber, the Secrets for Jitsi, the registration Job, and DEFAULT_USER_PLUGINS for Synaplan |
| synascriber.opentalk.controllerUrl | string | `""` | OpenTalk controller the transcriber calls, e.g. https://talk.example |
| synascriber.opentalk.enabled | bool | `false` | Start the OpenTalk transcriber and turn on OpenTalk meetings in the plugin |
| synascriber.opentalk.livekitUrl | string | `""` | LiveKit the transcriber joins. OpenTalk's popout token does not carry this address |
| synascriber.registration.affinity | object | `{}` | Affinity of the Job's pod. With a ReadWriteOnce uploads volume, pin it to the node of the web pod like the worker and the scheduler |
| synascriber.registration.enabled | bool | `true` | Run the registration Job after install and upgrade |
| synascriber.registration.resources | object | `{"limits":{"memory":"512Mi"},"requests":{"cpu":"100m","memory":"256Mi"}}` | Resources of the Job |
| synascriber.registration.settings.captions | bool | `true` | Live captions in the meeting |
| synascriber.registration.settings.defaultLanguage | string | `"de"` | Language selected by default |
| synascriber.registration.settings.folder | string | `"Meetings"` | Folder in Sources, Generated |
| synascriber.registration.settings.jitsiUrl | string | `""` | Jitsi as the participants reach it, e.g. https://meet.example.org: the only window the button's sign-in page hands a code to |
| synascriber.registration.settings.languages | list | `["de","en"]` | Languages offered in the meeting (de, en, es, fr, tr) |
| synascriber.registration.settings.prosodyUrl | string | `""` | Jitsi's Prosody, e.g. http://jitsi-prosody:5280 |
| synascriber.registration.settings.sttModel | string | `""` | Model name the plugin sends to the speech-to-text server (plugin setting stt_model). whisper.cpp ignores it. vLLM needs the name it serves. Empty sends nothing, and the plugin keeps its default of whisper. Needs plugin 0.4.1 (Synaplan 5.6.0 or later). An older image makes the Job refuse |
| synascriber.registration.settings.sttUrl | string | `""` | Speech-to-text server with the OpenAI transcription API (whisper.cpp whisper-server, vLLM, a cloud service). Empty: speech.whisperServerUrl |
| synascriber.registration.settings.timezone | string | `"Europe/Berlin"` | Times in the transcript |
| synascriber.secrets.opentalkInitKey | string | `""` | id:secret OpenTalk uses to call this transcriber. The same pair is the controller's transcription api_key. Empty keeps the Secret value, or generates one on first install |
| synascriber.secrets.opentalkServiceKey | string | `""` | id:secret the OpenTalk transcriber uses to call the controller. Empty keeps the Secret value, or generates one on first install. Only used when opentalk.enabled |
| synascriber.secrets.prosodySecret | string | `""` | Shared secret between the plugin and the Prosody module (Secret synascriber-prosody, SYNASCRIBER_SECRET) |
| synascriber.secrets.sttApiKey | string | `""` | API key of the speech-to-text server (plugin setting stt_api_key). Sent as a bearer token, for a vLLM server or a cloud service. Empty sends nothing, and a key already stored by the plugin stays. Needs plugin 0.4.1 (Synaplan 5.6.0 or later). An older image makes the Job refuse |
| synascriber.secrets.transcriberSecret | string | `""` | Shared secret between the plugin and the transcriber (plugin setting transcriber_secret, transcriber env SYNAPLAN_TRANSCRIBER_SECRET) |
| synascriber.secrets.transcriberToken | string | `""` | Bearer token Jitsi's bridge sends to the transcriber (Secret synascriber-jicofo, SYNASCRIBER_TRANSCRIBER_TOKEN) |
| synascriber.transcriber.affinity | object | `{}` | Affinity of the transcriber |
| synascriber.transcriber.commitAfterMs | int | `8000` | Longest audio window (ms); windows usually end earlier, at a pause |
| synascriber.transcriber.image.pullPolicy | string | `"IfNotPresent"` | Pull policy of the transcriber image |
| synascriber.transcriber.image.registry | string | `"ghcr.io"` | Registry of the transcriber image |
| synascriber.transcriber.image.repository | string | `"metadist/synaplan-transcriber"` | Repository of the transcriber image (metadist/synaplan, sidecars/synaplan-transcriber; it also carries mod_synascriber.lua) |
| synascriber.transcriber.image.tag | string | `""` | Tag of the transcriber image. Empty: the chart's appVersion, the transcriber is released together with Synaplan |
| synascriber.transcriber.language | string | `"de"` | Meeting language the transcriber assumes until a session says otherwise |
| synascriber.transcriber.nodeSelector | object | `{}` | Node selector of the transcriber |
| synascriber.transcriber.podAnnotations | object | `{}` | Annotations on the transcriber pod |
| synascriber.transcriber.podSecurityContext | object | `{"runAsGroup":1000,"runAsNonRoot":true,"runAsUser":1000,"seccompProfile":{"type":"RuntimeDefault"}}` | Pod security context of the transcriber (the image runs as node, uid 1000) |
| synascriber.transcriber.port | int | `8095` | Port of the transcriber's WebSocket; Jicofo's transcription url-template points at ws://<release>-synascriber-transcriber:<port>/transcribe |
| synascriber.transcriber.previewEveryMs | int | `1500` | Live caption preview interval per speaker while they talk (ms). 0: one caption per audio window |
| synascriber.transcriber.replicaCount | int | `1` | Replicas; one serves many meetings |
| synascriber.transcriber.resources | object | `{"limits":{"memory":"512Mi"},"requests":{"cpu":"50m","memory":"96Mi"}}` | Resources of the transcriber |
| synascriber.transcriber.securityContext | object | `{"allowPrivilegeEscalation":false,"capabilities":{"drop":["ALL"]},"readOnlyRootFilesystem":true}` | Container security context of the transcriber |
| synascriber.transcriber.tolerations | list | `[]` | Tolerations of the transcriber |
| tika.enabled | bool | `false` |  |
| tika.url | string | `"http://tika.synaplan.svc.cluster.local:9998"` |  |
| tolerations | list | `[]` |  |
| triton.url | string | `"triton:8001"` | Triton gRPC endpoint URL. Leave empty to disable Triton backend. |
| tritonMode | string | `"gpu"` | Triton deployment mode (cpu or gpu) - determines which model to register in database |
| trustedHeaders | string | `""` | SYMFONY_TRUSTED_HEADERS. Comma-separated string or YAML list, used only together with trustedProxies. Empty = x-forwarded-for. Must include x-forwarded-for (forwarded is refused). CF-Connecting-IP counts on synaplan >= 5.7.2 only when that hop is a Cloudflare address listed in trustedProxies. |
| trustedProxies | string | `""` | SYMFONY_TRUSTED_PROXIES. Comma-separated string or YAML list of addresses/CIDRs of the hop that connects to Synaplan. Empty = ignore X-Forwarded-For, so every visitor shares the ingress address. Refuses *, REMOTE_ADDR, PRIVATE_SUBNETS, private_ranges, 0.0.0.0/0 and wide private/pod networks. |
| tts | object | `{"defaultVoice":"en_US-lessac-medium","enabled":false,"extraVoices":{"accessMode":"ReadWriteOnce","enabled":false,"existingClaim":"","size":"1Gi","storageClass":""},"huggingfaceVoices":{"image":{"repository":"python","tag":"3.15-slim"},"repo":"rhasspy/piper-voices","revision":"","voices":[]},"image":{"pullPolicy":"IfNotPresent","repository":"ghcr.io/metadist/synaplan-tts","tag":"2.1.1@sha256:4cdf1d6fd2b66d4a0b91f66efda39948766e7c364b800715c815c1688c3f29c9"},"maxTextLength":"5000","port":10200,"synthWorkers":"4"}` | TTS (text-to-speech) sub-deployment using Piper voices |
| volumeMounts | list | `[]` |  |
| volumes | list | `[]` |  |
| watchdog.enabled | bool | `false` | Run the watchdog and let the web pod's probes follow PHP capacity: liveness asks the watchdog, readiness turns false when PHP stops answering its own probe within 2 s or Redis is down, and a startup probe gives the first boot's migrations time. Off: SYNAPLAN_WATCHDOG=0, Admin > Capacity is absent, and the web pod keeps `livenessProbe` / `readinessProbe` below. Needs synaplan >= 5.6.0; the render fails on an older semver tag. |
| watchdog.livenessProbe | object | `{"failureThreshold":3,"httpGet":{"path":"/live","port":"watchdog"},"periodSeconds":10,"timeoutSeconds":2}` | Web pod liveness probe while the watchdog is on. A pod whose stream pool is full stays live; only a stopped watchdog restarts it. |
| watchdog.readinessProbe | object | `{"failureThreshold":2,"httpGet":{"path":"/ready","port":"watchdog"},"periodSeconds":5,"timeoutSeconds":2}` | Web pod readiness probe while the watchdog is on. The watchdog is ready while PHP answered its readiness endpoint within 2 s at least once in the last 10 s and Redis answers. That endpoint runs in the `api` pool, so a full stream pool alone does not make the pod unready. |
| watchdog.startupProbe | object | `{"failureThreshold":120,"httpGet":{"path":"/api/health/ready","port":"http"},"periodSeconds":5,"timeoutSeconds":2}` | Web pod startup probe while the watchdog is on. PHP's own readiness endpoint; 120 x 5 s leaves ten minutes for the first boot's migrations. |
| worker | object | `{"affinity":{},"enabled":true,"nodeSelector":{},"replicaCount":1,"resources":{},"tolerations":[],"transports":""}` | Messenger worker (SYNAPLAN_ROLE=worker): consumes the async queues (AI jobs, extraction, indexing). Required for synaplan >= 4.0 async features. Shares the uploads volume with the web pod: with a ReadWriteOnce PVC the worker must be co-scheduled with the web pod (set affinity accordingly) or the PVC switched to ReadWriteMany. |
| worker.transports | string | `""` | Space-separated Messenger transport list; empty = image default. |

## Usage

After installation, Synaplan will be available at the configured ingress endpoint.

Default credentials and configuration depend on your values.yaml settings.
