# Synaplan Charts

Official Helm charts for deploying Synaplan on Kubernetes. Neighbours, feature
pins, identity, the model catalog, and admin settings are Helm values. A pinned
value is locked in the admin UI.

The value reference for the application chart is
[charts/synaplan/README.md](charts/synaplan/README.md).

## Charts

| Chart | Version in this repo | What it runs |
| ----- | -------------------- | ------------ |
| [synaplan](charts/synaplan/) | 0.14.0 | Synaplan 6.5.0 (whisper.cpp transcription in the image), plus bundled Redis, a Messenger worker, a scheduler, optional Piper text-to-speech (image 2.1.1) and optional meeting notes for Jitsi |
| [synaplan-nextcloud](charts/synaplan-nextcloud/) | 0.2.0 | Nextcloud app 2.0.0, installed into a Nextcloud in the same namespace ([app](https://github.com/metadist/synaplan-nextcloud)) |
| [synaplan-opendesk](charts/synaplan-opendesk/) | 0.3.0 | Portal tile for Synaplan on openDesk |
| [synaplan-opencloud](charts/synaplan-opencloud/) | 0.2.0 | OpenCloud plugin 1.2.0: the token-exchange service and the web extension ([image](https://github.com/metadist/synaplan-opencloud/releases/tag/v1.2.0)) |
| [triton](charts/triton/) | 0.1.0 | Optional NVIDIA Triton 26.01. Default backend is vLLM on GPU. A model can use the Python backend (CPU) or the embedding backend (bge-m3) |
| [stt](charts/stt/) | 0.1.0 | Optional speech-to-text server: whisper.cpp `whisper-server` with the German Whisper large-v3-turbo model, on a GPU node or on CPU ([image](https://github.com/metadist/synaplan-stt)) |
| [synaplan-transcriber](charts/synaplan-transcriber/) | 0.1.0 | Synaplan's meeting subtitles and notes for a Jitsi (jitsi-helm) or an OpenTalk you already run, installed next to it. Synaplan can run elsewhere ([image](https://github.com/metadist/synaplan/tree/main/sidecars/synaplan-transcriber)) |

## AI backends

Synaplan uses [BGE-M3](https://huggingface.co/BAAI/bge-m3) for RAG embeddings.
Chat models and the embedding model run on the backend you point at:

- **[Ollama](https://ollama.com/)** — the usual choice. One service, CPU or GPU.
- **[NVIDIA Triton](https://developer.nvidia.com/triton-inference-server)** — the
  `triton` chart, when you want that model server in the cluster. vLLM is the
  GPU backend. An empty `triton.url` leaves Triton off.

```yaml
# Ollama
triton:
  url: ""
ollama:
  baseUrl: "http://ollama.synaplan.svc.cluster.local:11434"

# Triton
triton:
  url: "triton:8001"
ollama:
  baseUrl: ""
```

## Office engine (Collabora CODE)

Word, Excel, and PowerPoint thumbnails, PDF export, preview, and combine need
[Collabora Online](https://www.collaboraonline.com/) (`collabora/code`). The
chart does not deploy Collabora. Set `office.convertUrl` to CODE you already
run (openDesk, Nextcloud, OpenCloud, another namespace). The chart emits
`OFFICE_CONVERT_URL` and `OFFICE_CONVERT_TIMEOUT_MS` on the web, worker, and
scheduler pods.

Convert-to is server-to-server. Collabora does not see Synaplan users.

```yaml
office:
  convertUrl: http://collabora.office.svc.cluster.local:9980
  convertTimeoutMs: 60000
```

**Edit document** (Word, Excel and PowerPoint files open in Collabora inside
Synaplan) is two more values. It stays off until both are set, and the
button appears by itself once they are:

```yaml
office:
  publicUrl: https://office.example.com                 # the editor, as browsers reach it
  wopiUrl: http://synaplan.synaplan.svc.cluster.local   # Synaplan, as Collabora reaches it
  discoveryUrl: ""                                      # only if the pods cannot reach publicUrl
```

The cluster's Collabora has to allow `wopiUrl` as a place documents come
from, and Synaplan's public address as a page that may show the editor:
[the editor with a Collabora you already run](docs/collabora-office-engine.md#the-editor-with-a-collabora-you-already-run).

Integrator notes (identity, `net.post_allow`, the CODE healthcheck):
[docs/collabora-office-engine.md](docs/collabora-office-engine.md).
Product page: <https://docs.synaplan.com/index.php/office-documents>.

## Install switches

An empty URL turns a neighbour off. There is no second `enabled` flag for these:

| Value | Off when |
| ----- | -------- |
| `ollama.baseUrl` | `""` |
| `triton.url` | `""` |
| `qdrant.url` | `""` (memories and Qdrant search stay off; the chart does not deploy Qdrant) |
| `office.convertUrl` | `""` |
| `office.publicUrl` and `office.wopiUrl` | both `""`. One of the pair alone fails the render. `office.discoveryUrl` is optional and needs the pair |
| `compute.url` plus `compute.tokenSecretRef` | URL empty, or the token Secret is absent |
| `tika.enabled` | `false` |
| `tts.enabled` | `false` |
| `speech.whisperServerUrl` | `""` (speech-to-text runs on the whisper.cpp binary in the pod) |

Speech (`synaplan` >= 5.0.0). The Synaplan image includes whisper.cpp
(`/usr/local/bin/whisper`, built into the image by synaplan-base-php). The
Helmfile turns `speech.whisper` on and allow-lists the `whisper` provider
when cloud providers are off. The separate whisper-server, for a GPU or a
larger model, is the [`stt` chart](charts/stt/). `null` leaves the application
default:

```yaml
speech:
  webSpeech: false    # browser speech sends audio to the vendor cloud
  whisper: true       # whisper.cpp in the image
  whisperModel: base
```

With GPU nodes, install the [`stt` chart](charts/stt/) and send speech there
(Synaplan with the Whisper server mode; older images ignore the URL):

```yaml
speech:
  whisper: true
  whisperServerUrl: "http://stt.synaplan.svc.cluster.local:8080"
```

The [Helmfile](helmfile/) adds the release with `apps.synaplanStt.enabled: true` and
sets this URL.

Product flags (`synaplan` >= 5.0.0). `true` or `false` locks the admin toggle.
`null` leaves the database row:

```yaml
features:
  registration: false   # local sign-up off; >= 5.7.2 also closes Google, GitHub, Apple & wizards
  guestChat: false
  setupWizard: false
  userSearch: false
  customHttpTools: false
  urlFetch: false
  desktopAgent: false
  compute: false
```

Any other flag the application reads as `FEATURE_<GROUP>_<SETTING>` goes in
`featurePins`, keyed by the BCONFIG name (`COMPUTE.EGRESS_ENABLED`,
`MULTITASK.MCP_FETCH_ENABLED`, `MODULES.GATE_TIKA`). Do not also set those
variables in `env`. The render fails on a duplicate. `FILES.*` needs Synaplan
6.4.0 and `MESSAGES_GATEWAY.*` needs 6.4.2; the render fails below.

Who can create an account, the human check, and the ingress address are
`signup`, `humanCheck`, `social` and `trustedProxies` on the synaplan chart
(`signup` and `humanCheck` require `synaplan` >= 5.6.0). The guide is
[docs/IDENTITY.md](https://github.com/metadist/synaplan/blob/main/docs/IDENTITY.md).
A secret (Turnstile, Google, GitHub, the Apple p8) stays in a Secret. Name
the ingress in `trustedProxies` (string or list), not the whole cluster
network: otherwise every visitor shares one sign-up limit, or any pod can pick
the client address. `features.registration: false` does not stop a first SSO
sign-in; that switch is `oidc.accessPolicy.allowUserProvisioning`.

Who is an administrator comes from the identity provider:

```yaml
oidc:
  enabled: true
  autoRedirect: true
  scopes: "openid email profile groups"
  adminRoles: "synaplan-admin"   # OIDC_ADMIN_ROLES
  # roleClaims, roleMapping, providerLabel, bearerAudience — empty keeps the application default
```

A local first administrator, when you are not using SSO, is
`bootstrapAdmin.email` with `bootstrapAdmin.password` (kept in the Secret
`<fullname>-credentials`, key `admin-password`), or `bootstrapAdmin.secretRef`
(Secret keys `email` and `password`).

The model catalog is applied at startup by `models.providers.only` (an
allow-list; preferred for air-gapped installs), or by `models.providers.enabled`
/ `disabled`, then `models.enabled` / `models.disabled` and `models.defaults`.
Provider toggles need synaplan >= 4.3.6. `only` cannot be combined with
`enabled` or `disabled`.

Redis is on by default (`redis.enabled`). The worker and the scheduler are on
by default. They share the same environment as the web pod.

## Admin settings (synaplan >= 6.1.0)

Settings that live in the database — branding, sharing and audit, tool
policies, the MCP client, digest tuning, compute limits — are `settings`,
keyed by `GROUP.SETTING`. The chart emits `CONFIG_<GROUP>_<SETTING>`. The
admin field locks and shows that variable name. `true` and `false` are sent as
the strings `true` and `false`. A map or a list is sent as JSON.

```yaml
settings:
  "IAM.DIRECTORY_GROUPS_CLAIM": "groups"
  "IAM.EVERYONE_SHARES": "admins_only"
  "IAM.ADMIN_IMPERSONATION": "audited"
  "IAM.AUDIT_RETENTION_DAYS": 365
  "MCP.CLIENT_ENABLED": false
  "BRANDING.BRAND_NAME": "Example Corp"
```

`settingSecrets` is the same map when the value comes from a Secret (`name`
and `key`). Leave `M365.CLIENT_SECRET`, `DROPBOX.APP_SECRET`, and
`DIGEST.CURSOR` unset: the application stores the first two encrypted and uses
the third as bookkeeping, so a `CONFIG_*` pin would not take effect.

Chat that looks into a paired OpenCloud is `technical.synaplan.oidcCloud` in
the [Helmfile](helmfile/README.md#opencloud-mcp). It sets
`PLATFORM_LINKS_OIDC_CLOUD_*` on the Synaplan pods and needs Synaplan
**6.1.0** or newer. The chart's own release is new enough; the render fails
while `images.synaplan.tag` pins an older one. `MCP.CLIENT_ENABLED`
stays the application's own switch (seeded on; `false` in `settings` is the
kill switch). A sovereign install also pins `MULTITASK.MCP_FETCH_ENABLED` off
until `technical.synaplan.featurePins` turns it back on.

Do not repeat a key that `features.*`, `featurePins` or `signup.*` already
pins. Synaplan 6.0.0 and older ignore `CONFIG_*`, so a complete semver image
tag below 6.1.0 fails the render when either map is set. The chart's own
release reads them, so the check only meets an `image.tag` that pins an older
one. `6.0.0-alpine` fails. `6.1.0-rc.1` is accepted. A tag that is not a complete
semver skips that check. A group that joined later fails below its own
release: `BILLING` and `SYSTEM_FLAGS` below 6.3.0, `PROJECTS` below 6.4.0,
`MESSAGES_GATEWAY` below 6.4.2, `CLOUD_FILES` below 6.5.0.

Coding clients (Claude Code and others, Synaplan 6.4.2 or newer) are set up
the same way. The gateway is off until it is switched on:

```yaml
featurePins:
  MESSAGES_GATEWAY.ENABLED: true
settings:
  "MESSAGES_GATEWAY.UPSTREAM_URL": "https://api.anthropic.com"
  "MESSAGES_GATEWAY.WEB_SEARCH_MODE": "off"
```

## Environment variables

[docs/environment-variables.md](docs/environment-variables.md) lists every
environment variable of a Synaplan installation, with what it does, its
default, and the value of the `synaplan` chart that sets it: a named value,
`features` or `featurePins`, `settings` or `settingSecrets`, or `env`.
The list is generated from the application's own sources
(`scripts/environment-reference.py`); see [CONTRIBUTING.md](CONTRIBUTING.md).

## Helmfile

Synaplan with MariaDB, Tika and a model backend (Triton or Ollama) is the
[Helmfile](helmfile/), laid out like openDesk. It offers only models that run
in the cluster unless you allow cloud providers, and runs in three ways:

| | Sign-in | Guide |
| --- | --- | --- |
| In a cluster of its own (example environment `standalone`) | local accounts, first administrator from the deployment | [Standalone](helmfile/README.md#standalone) |
| Next to a running openDesk (example environment `opendesk`) | openDesk's Keycloak | [Next to openDesk](helmfile/README.md#next-to-opendesk) |
| As an app of openDesk's own Helmfile | openDesk's Keycloak | [Inside openDesk](helmfile/README.md#inside-opendesk) |

## Working with openDesk

We test this deployment on Kubernetes against openDesk **v1.21.5** (the pin in
[`e2e/environments/opendesk/env.sh`](e2e/environments/opendesk/env.sh)). That
edition keeps files in Nextcloud and meetings in Jitsi. Synaplan is the
release in the table above, the chart's `appVersion`.

- The **Synaplan Nextcloud plugin** (app 2.0.0) adds the AI actions on files:
  summaries, translations, and chat about a document. It watches a folder or a
  file, and each person connects with their own OAuth grant.
- The **OpenCloud plugin** (1.2.0) does the same for an OpenCloud: directory
  watches, and token exchange so the calls stay that person's. That is the
  journey that starts on a file. A question that starts in Synaplan chat and
  needs the person's live OpenCloud files uses OpenCloud MCP instead, paired
  with `technical.synaplan.oidcCloud` on the Synaplan release. The plugin
  chart does not deploy that server. See
  [OpenCloud and MCP](https://docs.synaplan.com/index.php/opencloud-mcp).
- The **synascriber plugin** transcribes Jitsi meetings and writes the notes
  into Synaplan. Jitsi copies the Prosody module from the transcriber image
  that its values file names
  ([`synascriber-jitsi.yaml.gotmpl`](helmfile/opendesk/synascriber-jitsi.yaml.gotmpl)).
  The transcriber Deployment follows `images.synaplanTranscriber`, and an
  empty tag there is the chart `appVersion`. Speech-to-text in the
  application itself is whisper.cpp in the Synaplan image. A Jitsi (jitsi-helm) or an OpenTalk outside
  openDesk takes the [`synaplan-transcriber` chart](charts/synaplan-transcriber/)
  instead, installed next to it.

Set the file target at the end of the environment. openDesk community edition
is `nextcloud`. A target that serves files from OpenCloud is `opencloud`.
Only the plugin for that target is installed. Meeting notes stay on, because
Jitsi is part of the openDesk test either way. Collabora, when openDesk runs
it, is the Office engine Synaplan uses for document previews.

```yaml
apps:
  synaplanOpendesk:
    enabled: true
technical:
  synaplan:
    synascriber:
      enabled: true
  synaplanOpendesk:
    files: nextcloud   # or opencloud
```

This checkout is the feature test: the chart, the Nextcloud plugin, and the
Jitsi plugin on a community openDesk. The following run is the tested release,
with the OpenCloud image pinned to a version tag instead of the test digest.
Details of the Helmfile wiring are in
[Nextcloud and the portal](helmfile/README.md#nextcloud-and-the-portal).

```bash
cp -r helmfile/environments/standalone helmfile/environments/my-cluster
$EDITOR helmfile/environments/my-cluster/values.yaml.gotmpl
export MASTER_PASSWORD='...'
helmfile -e my-cluster -n synaplan apply
```

## Installation

- Kubernetes 1.24+
- Helm 3.14+
- kubectl pointed at the cluster

Charts are published to GHCR when a git tag `synaplan-vX.Y.Z`,
`synaplan-nextcloud-vX.Y.Z`, `synaplan-opencloud-vX.Y.Z`,
`synaplan-opendesk-vX.Y.Z`, `triton-vX.Y.Z`, `stt-vX.Y.Z` or
`synaplan-transcriber-vX.Y.Z` is pushed. The
versions in this checkout are synaplan **0.12.0**, synaplan-nextcloud
**0.2.0**, synaplan-opencloud **0.2.0**, synaplan-opendesk **0.3.0**, triton
**0.1.0**, stt **0.1.0** and synaplan-transcriber **0.1.0**.

```bash
# Published release (after the matching tag exists)
helm install synaplan oci://ghcr.io/metadist/synaplan-charts/synaplan --version 0.12.0
helm install synaplan-nextcloud oci://ghcr.io/metadist/synaplan-charts/synaplan-nextcloud --version 0.2.0
helm install synaplan-opencloud oci://ghcr.io/metadist/synaplan-charts/synaplan-opencloud --version 0.2.0
helm install triton oci://ghcr.io/metadist/synaplan-charts/triton --version 0.1.0

# This checkout, including values that are not in an older GHCR release yet
helm install synaplan ./charts/synaplan
helm install triton ./charts/triton

# Development build from main: 0.0.0-dev.<commit>
helm install synaplan oci://ghcr.io/metadist/synaplan-charts/synaplan --version 0.0.0-dev.abc1234
```

Charts are public. Authentication is only required to publish.

## Development

helm-docs, kubeconform, the helm-unittest plugin and helmfile.

```bash
make install-helm-docs
make install-kubeconform
make install-helm-unittest
make install-helmfile

make docs       # regenerate charts/*/README.md from the .gotmpl sources
make lint
make validate
make check      # helm-unittest suites; renders the Helmfile (fetches its chart repos)
make package
make all        # all of the above
```

`charts/*/README.md` is generated. Edit the `.gotmpl` file, then `make docs`.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md), including how a git tag becomes a GHCR release.

## License

Copyright © 2025 metadist

Licensed under the Apache License, Version 2.0 (the "License");
you may not use this file except in compliance with the License.
You may obtain a copy of the License at

   http://www.apache.org/licenses/LICENSE-2.0

Unless required by applicable law or agreed to in writing, software
distributed under the License is distributed on an "AS IS" BASIS,
WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
See the License for the specific language governing permissions and
limitations under the License.
