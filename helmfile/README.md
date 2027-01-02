# Synaplan Helmfile

Synaplan with its database, Tika and a model backend, laid out like
[openDesk](https://gitlab.opencode.de/bmi/opendesk/deployment/opendesk): the
same value keys (`global`, `platform`, `ingress`, `certificate`, `apps`,
`secrets`, `technical`, ...) and the same file structure. The same apps run in
three ways:

| | Sign-in | Section |
| --- | --- | --- |
| In a cluster of its own | local accounts, first administrator from the deployment | [Standalone](#standalone) |
| In the namespace of a running openDesk, openDesk unchanged | openDesk's Keycloak | [Next to openDesk](#next-to-opendesk) |
| As an app of openDesk's own Helmfile | openDesk's Keycloak | [Inside openDesk](#inside-opendesk) |

```text
helmfile.yaml.gotmpl                # environment, then helmfile-defaults
helmfile-defaults.yaml.gotmpl       # the apps, in order
helmfile/
├── bases/environments.yaml.gotmpl
├── environments/
│   ├── default/                    # Synaplan's own values, the same everywhere
│   ├── standalone/                 # example: a cluster of its own
│   └── opendesk/                   # example: next to a running openDesk
├── apps/                           # each: helmfile, -defaults, -child, values-<release>
│   ├── synaplan/                   # Synaplan, speech-to-text server, MariaDB
│   └── services-external/          # Tika, Triton, Ollama
└── opendesk/                       # files for openDesk's environment
    ├── synaplan-client.yaml.gotmpl     # Synaplan's Keycloak client
    ├── synascriber-client.yaml.gotmpl  # meeting notes: the Jitsi button's Keycloak client
    ├── synascriber-jitsi.yaml.gotmpl   # meeting notes: values for openDesk's jitsi release
    └── nextcloud-app.yaml.gotmpl       # Nextcloud: mount the Synaplan app
```

| Release | Installed when | Chart |
| --- | --- | --- |
| `synaplan` | `apps.synaplan.enabled` (default) | [charts/synaplan](../charts/synaplan/) |
| `synaplan-mariadb` | `apps.synaplanMariadb.enabled` (default) | openDesk's MariaDB chart, with MariaDB 11.8 (Synaplan needs `VECTOR`) |
| `synaplan-stt` | `apps.synaplanStt.enabled` | [charts/stt](../charts/stt/) |
| meeting notes (in `synaplan`) | `technical.synaplan.synascriber.enabled` | [charts/synaplan](../charts/synaplan/), see [Meeting notes](#meeting-notes) |
| Nextcloud app | `apps.synaplanNextcloud.enabled` | [charts/synaplan-nextcloud](../charts/synaplan-nextcloud/), see [Nextcloud and the portal](#nextcloud-and-the-portal) |
| openDesk portal tile | `apps.synaplanOpendesk.enabled` | [charts/synaplan-opendesk](../charts/synaplan-opendesk/), see [Nextcloud and the portal](#nextcloud-and-the-portal) |
| OpenCloud plugin | `apps.synaplanOpencloud.enabled` | [charts/synaplan-opencloud](../charts/synaplan-opencloud/), see [OpenCloud plugin](#opencloud-plugin) |
| `tika` | `apps.tika.enabled` (default) | Apache Tika |
| `triton` | `apps.triton.enabled` | [charts/triton](../charts/triton/) |
| `ollama` | `apps.ollama.enabled` | otwld/ollama-helm |

## Requirements

- Kubernetes 1.24+, Helm 3.14+, Helmfile 1.x, and `helm-diff` for `apply`
  and `diff`. Inside openDesk, openDesk's own requirements apply.
- An ingress controller, and cert-manager or a TLS Secret of your own.
- `MASTER_PASSWORD` in the environment: the deployment derives its secrets
  from it (see [Secrets](#secrets)).
- Run Helmfile from the root of the repository whose `helmfile.yaml.gotmpl`
  you deploy: this one, or openDesk's when Synaplan runs inside it. Every
  release goes into the namespace given with `-n`.

## How the values are put together

An environment is a directory in `helmfile/environments/`. Its files are
merged over [environments/default](environments/default/), which holds only
Synaplan's own values (`apps`, `technical`, `secrets`, `databases`, `images`,
`charts`, `persistence.storages`, `customization`). The platform values
(`global`, `platform`, `cluster`, `ingress`, `certificate`,
`persistence.storageClassNames`) come from the environment, or from openDesk
when Synaplan runs inside it. Environment directories other than `default`,
`standalone` and `opendesk` are gitignored, so a copy of an example with your
values stays out of git.

Each app also runs on its own:

```bash
helmfile -f helmfile/apps/synaplan/helmfile.yaml.gotmpl -e my-cluster -n synaplan apply
```

## Standalone

1. Copy the example and edit it:

   ```bash
   cp -r helmfile/environments/standalone helmfile/environments/my-cluster
   $EDITOR helmfile/environments/my-cluster/values.yaml.gotmpl
   ```

   At least `global.domain`, `ingress.ingressClassName`, `certificate.*`,
   the model backend ([Model backend](#model-backend)) and
   `technical.synaplan.bootstrapAdmin.email`.

2. Deploy:

   ```bash
   export MASTER_PASSWORD='...'
   helmfile -e my-cluster -n synaplan apply
   ```

3. Sign in at `https://synaplan.<global.domain>` with
   `technical.synaplan.bootstrapAdmin.email` and the first administrator's
   password:

   ```bash
   kubectl -n synaplan get secret synaplan-credentials -o jsonpath='{.data.admin-password}' | base64 -d
   ```

Synaplan creates that administrator on its first start, while it has no
administrator. Changing the password in Synaplan afterwards is fine; the
Secret then no longer matches it. The host name below the domain is
`global.hosts.synaplan` (`synaplan`).

## Next to openDesk

Synaplan in the namespace of an openDesk that already runs, with openDesk's
Keycloak, its wildcard certificate and its Collabora. openDesk's deployment
does not change, apart from the Keycloak client.

1. Copy the example and edit it:

   ```bash
   cp -r helmfile/environments/opendesk helmfile/environments/my-opendesk
   $EDITOR helmfile/environments/my-opendesk/values.yaml.gotmpl
   ```

   The values with openDesk names take the values of your openDesk
   environment: `global.domain`, `global.hosts.keycloak`, `platform.realm`,
   `ingress.ingressClassName`, `ingress.tls.secretName`. With self-signed
   certificates in openDesk, also `certificate.selfSigned: true`. Then the
   model backend ([Model backend](#model-backend)).

2. Deploy with openDesk's `MASTER_PASSWORD`, into openDesk's namespace:

   ```bash
   export MASTER_PASSWORD='<openDesk MASTER_PASSWORD>'
   helmfile -e my-opendesk -n <openDesk namespace> apply
   ```

3. Register the Keycloak client. openDesk's Keycloak bootstrap removes every
   client its environment does not declare, on every openDesk deployment,
   so the client goes into openDesk's environment: put
   [opendesk/synaplan-client.yaml.gotmpl](opendesk/synaplan-client.yaml.gotmpl),
   or a symlink to it, into openDesk's `helmfile/environments/<env>/`. It
   takes the domain from `DOMAIN` and derives the client secret from
   `MASTER_PASSWORD`, as openDesk does, so it matches the secret in
   `synaplan-credentials`. Then, from openDesk's root:

   ```bash
   helmfile apply -e <env> -n <openDesk namespace> -l name=opendesk-keycloak-bootstrap
   ```

   That file is the registration path openDesk ships. The bootstrap reads
   clients from the environment (`functional.authentication.oidc.clients`)
   and deletes every client the environment does not name. Two changes would
   let an add-on register a client without this copy: clients discovered from
   a labeled Secret or ConfigMap, or a name prefix the reconciliation leaves
   alone. An optional mount of a Secret that does not exist yet would only
   let the bootstrap start before that Secret is created. The client would
   still have to be declared in the environment, so the copy step would stay.
   openDesk has added none of these. This repository keeps the environment
   file, for the `synaplan` client and for `synascriber`.

4. Sign in at `https://synaplan.<domain>` with an openDesk account. Members
   of openDesk's group **Domain Admins** (e.g. openDesk's `Administrator`)
   become Synaplan administrators; openDesk asks them to set up a second
   factor first. There is no local administrator.

The [opendesk](environments/opendesk/) example sets
`technical.synaplan.sovereign: true` (sign-in only through Keycloak,
internet-facing features off, see [Model backend](#model-backend)) and adds
"domain admins" to `technical.synaplan.oidc.adminRoles`. The client file
assumes the host `synaplan`; change it there too if you change
`global.hosts.synaplan`.

## Inside openDesk

Synaplan as an app of openDesk's own Helmfile, deployed and updated with
openDesk.

1. Add the two apps to the `helmfiles` of openDesk's
   `helmfile-defaults.yaml.gotmpl`, e.g. before `opendesk-migrations-post`:

   ```yaml
     - path: "git::https://github.com/metadist/synaplan-charts.git@helmfile/apps/synaplan/helmfile-defaults.yaml.gotmpl?ref=<tag>"
       values: *values
     - path: "git::https://github.com/metadist/synaplan-charts.git@helmfile/apps/services-external/helmfile-defaults.yaml.gotmpl?ref=<tag>"
       values: *values
   ```

2. Put Synaplan's settings into a file in openDesk's
   `helmfile/environments/<env>/`. The platform values come from openDesk;
   Synaplan needs at least a model backend. The switches of the
   [opendesk](environments/opendesk/) example:

   ```yaml
   technical:
     synaplan:
       sovereign: true
       ollama:
         baseUrl: "http://ollama.example:11434"
       models:
         enabled: ["ollama:gpt-oss-20b", "ollama:bge-m3"]
         defaults: {chat: "ollama:gpt-oss-20b", sort: "ollama:gpt-oss-20b", vectorize: "ollama:bge-m3"}
       oidc:
         adminRoles: "admin,realm-admin,synaplan-admin,administrator,domain admins"
   ```

   `apps.*`, `images.*` and the other keys of
   [environments/default](environments/default/) go into the same file.

3. Put the Keycloak client file there too (step 3 of
   [Next to openDesk](#next-to-opendesk)).

4. Deploy openDesk as usual, from openDesk's root. The apps read openDesk's
   defaults from `<PWD>/helmfile/environments/default`, which is why the
   root matters. Only Synaplan:

   ```bash
   helmfile apply -e <env> -n <namespace> -l name=synaplan -l name=synaplan-mariadb -l name=tika
   ```

Sign-in as in step 4 of [Next to openDesk](#next-to-opendesk).

## Secrets

Synaplan's secrets live in the Secret `synaplan-credentials`:

- With `MASTER_PASSWORD` set, they are derived from it and written on every
  apply.
- Without it, the values already in that Secret stay.
- Without it and without that Secret, the render fails.

The MariaDB root password and the first administrator's password are
written once: MariaDB and Synaplan take them only on their first start, so a
new `MASTER_PASSWORD` does not change them.

| Key in `synaplan-credentials` | Value | Written |
| --- | --- | --- |
| `app-secret` | `secrets.synaplan.appSecret` | every apply |
| `password` | `databases.synaplan.password` | every apply |
| `client-secret` | `secrets.keycloak.clientSecret.synaplan`, with OIDC | every apply |
| `database-root-password` | `secrets.synaplanMariadb.rootPassword` | once |
| `admin-password` | `secrets.synaplan.adminPassword`, with `technical.synaplan.bootstrapAdmin.email` | once |

Meeting notes keep theirs in `synaplan-synascriber` (`prosody-secret`,
`transcriber-token`, `transcriber-secret`, from `secrets.synascriber.*`), copied into
`synaplan-synascriber-prosody` and `synaplan-synascriber-jicofo` for
deployments that wire Jitsi by hand. Same rules: derived from
`MASTER_PASSWORD`, else kept. `opendesk/synascriber-jitsi.yaml.gotmpl`
derives the same values itself. The one key that cannot be derived, the API
key of an external speech-to-text server (`stt-api-key`), comes from
`SYNASCRIBER_STT_API_KEY` in the environment and is absent otherwise.

To use an OIDC client secret the provider already has, set
`secrets.keycloak.clientSecret.synaplan.value`, or point
`technical.synaplan.oidc.clientSecretRef` at a Secret with key
`client-secret`.

`helmfile diff` and `helmfile template` cannot read the cluster. Without
`MASTER_PASSWORD` they fail; use `--diff-args=--dry-run=server` for a diff
against the values in the cluster.

## Sign-in

| Setting | Sign-in |
| --- | --- |
| `technical.synaplan.oidc.enabled: false`, as in `standalone` | local accounts |
| `technical.synaplan.oidc.enabled: true` (default) | an OIDC provider, e.g. Keycloak |

`technical.synaplan.bootstrapAdmin.email` creates the first administrator, a
local account (see [Standalone](#standalone)). `trustedProxies`,
`trustedHeaders`, `signup`, `humanCheck` and `social` under
`technical.synaplan` go to the chart's identity values as they are (see
[Identity and sign-up](../charts/synaplan/README.md#identity-and-sign-up)).

With OIDC, the issuer is
`https://<global.hosts.keycloak>.<global.domain>/realms/<platform.realm>`
unless `technical.synaplan.oidc.issuerURI` sets another, so any OIDC
provider works. It needs a confidential client
(`technical.synaplan.oidc.clientId`, default `synaplan`) with the redirect
URI `https://<synaplan host>/api/v1/auth/keycloak/callback`, and tokens with
`sub`, `email`, `preferred_username` and the claim `groups`. Users with one
of the roles or groups in `technical.synaplan.oidc.adminRoles` are
administrators; Synaplan checks this on every sign-in.

`scopes`, `roleClaims`, `roleMapping`, `providerLabel`, `bearerAudience` and
`accessPolicy` under `technical.synaplan.oidc` go to the chart's `oidc.*`
values as they are (see the chart's
[README](../charts/synaplan/README.md)). A successful sign-in at the provider
admits everyone by default; `accessPolicy` limits Synaplan to one
organization, a role or a set of permissions, and can stop the first sign-in
from creating an account (Synaplan 5.3.1 or newer). Example for Kinde:

```yaml
technical:
  synaplan:
    oidc:
      issuerURI: "https://acme.kinde.com"
      clientId: "<client id>"
      bearerAudience: "<audience of the API registered in Kinde>"
      roleClaims: "roles"
      accessPolicy:
        orgCode: "org_yyyzzzzxxxxx"
        requiredRole: "admin"
        allowUserProvisioning: false
```

## Model backend

| Backend | Set |
| --- | --- |
| Triton, installed here | `apps.triton.enabled: true`, `technical.triton.mode: gpu` or `cpu` |
| Ollama, installed here | `apps.ollama.enabled: true`, `technical.ollama.mode: gpu` or `cpu`, `technical.ollama.pull` |
| An Ollama you run | `technical.synaplan.ollama.baseUrl` |

`technical.synaplan.models` lists the models Synaplan enables and its
defaults, by their catalog keys (`ollama:gpt-oss-20b`, `triton:gpt-oss-20b`);
`technical.ollama.pull` lists the Ollama model names the Ollama release pulls
(`gpt-oss:20b`). The render fails without a backend, or when a listed model
has none. A key Synaplan does not know stops the web pod at its start
("Unknown model key" in its log).

By default only models that run in the cluster are offered, and the browser's
Web Speech API is off because it sends audio to the browser vendor.
`technical.synaplan.cloudProviders: true` lifts both.

`technical.synaplan.sovereign: true` allows sign-in only through the identity
provider (no registration, guest chat or setup wizard) and switches off the
features that reach the internet, including
`MULTITASK.MCP_FETCH_ENABLED` and `MULTITASK.MCP_ACTION_ENABLED`.
`technical.synaplan.features` and `featurePins` still override single ones.
Chat that calls a paired OpenCloud needs the fetch pin back on; see
[OpenCloud MCP](#opencloud-mcp).

GPU backends (`technical.triton.mode`, `technical.ollama.mode` or
`technical.synaplanStt.mode` set to `gpu`) need a node with `nvidia.com/gpu`:

```bash
kubectl get nodes -o json | grep nvidia.com/gpu
```

## Tika, Office, speech-to-text

| Service | Default | Another one |
| --- | --- | --- |
| Tika | the `tika` release | `technical.synaplan.tika.url` |
| Office previews | openDesk's Collabora, when `apps.collabora.enabled` (openDesk's flag) | `technical.synaplan.office.convertUrl` |
| Office editor | off | `technical.synaplan.office.publicUrl` and `wopiUrl`, both set. openDesk's Collabora must allow `wopiUrl` as a WOPI host. `discoveryUrl` (optional) when the pods cannot reach `publicUrl` |
| Speech-to-text | whisper.cpp in the Synaplan pod, or the `synaplan-stt` release (`apps.synaplanStt.enabled`, `technical.synaplanStt.mode`) | `technical.synaplan.speech.whisperServerUrl` |

## Meeting notes

Subtitles in Jitsi. Add the block below, put
`helmfile/opendesk/synascriber-client.yaml.gotmpl` next to the other Keycloak
files, and apply. The **Meeting notes** button is then in Jitsi. You do not
edit Jitsi by hand.

OpenTalk is not this block. It is a second container. Both installs are
written out at
[docs.synaplan.com/meeting-notes](https://docs.synaplan.com/meeting-notes).

```yaml
apps:
  synaplanStt:
    enabled: true           # or technical.synaplan.speech.whisperServerUrl
technical:
  synaplan:
    synascriber:
      enabled: true
      jitsiRelease: jitsi   # openDesk's Jitsi release (Prosody is <release>-prosody)
customization:
  release:
    jitsi:
      synascriber: "<path>/helmfile/opendesk/synascriber-jitsi.yaml.gotmpl"
```

With that, the `synaplan` release adds the transcriber, the Secrets for
Jitsi, `DEFAULT_USER_PLUGINS=["synascriber"]` (Synaplan installs the plugin
for every new user), and a Job that registers the plugin after every apply:
installs it for every verified user and writes the plugin's settings and
secrets with the plugin's console command `synascriber:settings` (languages,
folder, timezone, captions, the speech-to-text, Prosody and Jitsi URLs, the
Prosody and transcriber secrets). No account is involved: the settings, the
sessions and the loader script belong to the installation (plugin 0.4.0).

OpenTalk is a second transcriber. Leave it off until you have the controller
and LiveKit addresses. The chart then starts the process, turns **OpenTalk
meetings** on, and keeps the two API keys in the meeting-notes Secret
(`opentalk-service-key`, `opentalk-init-key`). Put that init id and secret
into OpenTalk's `[roomserver.modules.transcription]`, and point `url` at
`<release>-synaplan-synascriber-opentalk:8095` when OpenTalk can reach the
cluster. The transcript is saved when the subtitles stop.

```yaml
technical:
  synaplan:
    synascriber:
      enabled: true
      opentalk:
        enabled: true
        controllerUrl: https://talk.example
        livekitUrl: http://livekit:7880
```

The speech-to-text server is whisper.cpp from the `stt` release by default.
Any server with the OpenAI transcription API works
(`technical.synaplan.speech.whisperServerUrl`); vLLM and the cloud services
need the model name the plugin sends (`technical.synaplan.synascriber.sttModel`,
vLLM's `--served-model-name`) and perhaps a key (`SYNASCRIBER_STT_API_KEY`).
Both are sent only when set, and setting them needs plugin 0.4.1
(Synaplan 5.6.0 or later): with an older image the Job stops with a message
instead of writing settings the plugin refuses.

It is a plain Job next to the release (one per revision, gone after a day),
not a Helm hook: a hook would hold the install until the web pod answers,
and on a first install the database release only follows once this release
is installed.

Two more files go into openDesk's environment folder:

- [opendesk/synascriber-client.yaml.gotmpl](opendesk/synascriber-client.yaml.gotmpl),
  the public Keycloak client the Jitsi button signs in with (like
  `synaplan-client.yaml.gotmpl`, with `DOMAIN`, `JITSI_HOST` and
  `SYNAPLAN_HOST`): Keycloak returns to the plugin's sign-in page on
  Synaplan, which hands the code to the Jitsi window named in
  `technical.synaplan.synascriber.jitsiUrl`.
- [opendesk/synascriber-jitsi.yaml.gotmpl](opendesk/synascriber-jitsi.yaml.gotmpl)
  as a values file of openDesk's `jitsi` release (`customization.release.jitsi`):
  `head.html` loads the loader script from Synaplan, an
  init container puts the Prosody module into Prosody from the transcriber
  image, and Jicofo streams audio to the transcriber. Prosody's and Jicofo's
  secrets are derived from `MASTER_PASSWORD` exactly as the `synaplan`
  release derives them, so Jitsi may be deployed before Synaplan. It reads
  `MASTER_PASSWORD`, `DOMAIN`, `SYNAPLAN_TRANSCRIBER_IMAGE` (default: the
  transcriber release named at the top of that file, the image Jitsi copies the
  Prosody module from; the transcriber Deployment uses
  `images.synaplanTranscriber`, and an empty tag there is the chart
  appVersion), `SYNAPLAN_HOST`, `KEYCLOAK_HOST`,
  `KEYCLOAK_REALM` and `SYNAPLAN_RELEASE`.

openDesk grants Jitsi per user (`opendeskVideoconferenceEnabled`); only
those users can start or receive notes. The e2e suite runs all of this with
`E2E_OPENDESK_SYNASCRIBER=true`, see [e2e](../e2e/).

### Turn meeting notes off

Set `technical.synaplan.synascriber.enabled` to false and apply. Remove
`synascriber-client.yaml.gotmpl` from openDesk's environment and the
`customization.release.jitsi` entry that points at
`synascriber-jitsi.yaml.gotmpl`, then re-run the Keycloak bootstrap and
Jitsi's release. Jitsi does not mount a Secret from the Synaplan release.
The module and the token live in Jitsi's own values, derived from
`MASTER_PASSWORD`, so Jitsi still starts after meeting notes are gone.

The synaScriber repository is not this deployment. The Helmfile here is.

## Nextcloud and the portal

The combination openDesk publishes with Synaplan is Synaplan itself, the
Nextcloud app, the portal tile and meeting notes. Meeting notes are
[above](#meeting-notes). The Nextcloud app is the release `synaplan-nextcloud`
([charts/synaplan-nextcloud](../charts/synaplan-nextcloud/)), the tile the
release `synaplan-opendesk` ([charts/synaplan-opendesk](../charts/synaplan-opendesk/)):

```yaml
apps:
  collabora:
    enabled: true          # openDesk's Collabora; Synaplan uses it for Office files
  synaplanNextcloud:
    enabled: true
  synaplanOpendesk:
    enabled: true
technical:
  synaplan:
    synascriber:
      enabled: true
customization:
  release:
    opendeskNextcloud:
      synaplan: '<synaplan-charts>/helmfile/opendesk/nextcloud-app.yaml.gotmpl'
    jitsi:
      synascriber: '<synaplan-charts>/helmfile/opendesk/synascriber-jitsi.yaml.gotmpl'
```

`nextcloud-app.yaml.gotmpl` mounts the volume `synaplan-nextcloud-app` into
Nextcloud. The Job writes the current
[synaplan-nextcloud](https://github.com/metadist/synaplan-nextcloud) release
onto that volume and enables it; people connect their own Synaplan account.
The same Job adds the Synaplan bird to the portal's central navigation.
`archiveUrl` on the chart points the tarball at a mirror when the cluster
cannot reach GitHub. An install that already has the client secret sets
`SYNAPLAN_OIDC_EXISTING_SECRET` to that Secret's name before openDesk's
Keycloak bootstrap, and `technical.synaplan.oidc.clientSecretRef` to the same
Secret. A database that already exists stays in place with
`apps.synaplanMariadb.enabled: false` and
`databases.synaplan.password.secretRef`.

## OpenCloud plugin

An OpenCloud next to Synaplan gets the plugin from the release
`synaplan-opencloud` ([charts/synaplan-opencloud](../charts/synaplan-opencloud/)):
the token-exchange service, and the web extension OpenCloud serves from the
same image. The OpenCloud release itself is configured elsewhere (its proxy
route to the Service and the extension mount). The plugin's settings are
passed through from `technical.synaplanOpencloud` as they are; with
`certificate.selfSigned` the chart's `customRootCA.secretRef` points at the
certificate Secret.

Plugin 1.2.0 keeps offline tokens in OpenCloud's NATS and reads files while
a person is away with OpenCloud's machine auth key. `store.nodes` is that
NATS; the image default is `127.0.0.1:9233` inside the plugin pod.

```yaml
apps:
  synaplanOpencloud:
    enabled: true
technical:
  synaplanOpencloud:
    revaGateway: "kubernetes://opencloud-gateway:9142"
    jwtSecretRef: rolling-secrets
    machineAuthSecretRef: opencloud-machine-auth
    store:
      nodes: "opencloud-nats:9233"
      encryptionSecretRef: synaplan-store
    oidc:
      issuer: "https://id.example.org/realms/opendesk"
      tokenEndpoint: "https://id.example.org/realms/opendesk/protocol/openid-connect/token"
      exchangeClientId: synaplan-opencloud
      exchangeClientSecretRef: synaplan-opencloud-oidc
      targetAudience: synaplan
```

## OpenCloud MCP

A question that starts in Synaplan chat, and needs the files in that person's
OpenCloud, follows [OpenCloud MCP](https://github.com/opencloud-eu/opencloud-mcp).
The plugin above is the other journey: the person is already in OpenCloud and
acts on the file in front of them. Run both when you need both. This Helmfile
does not install the MCP server; it is a lab project and stays a process you
run beside OpenCloud.

Pair it on the Synaplan release. The four values become
`PLATFORM_LINKS_OIDC_CLOUD_TYPE`, `_URL`, `_CLIENT_ID` and `_MCP_URL`. The
MCP address is the in-cluster URL Synaplan calls. It may be plain HTTP on the
cluster network. `localhost` is refused.

The paired cloud is Synaplan **6.1.0** or newer. The chart's own release has
it, so an empty `images.synaplan.tag` renders. A block with `mcpUrl` fails
the render while that tag pins an older release (a tag that is not a
complete semver, such as `latest`, is left to you).

```yaml
images:
  synaplan:
    tag: "6.1.0"
technical:
  synaplan:
    oidcCloud:
      type: opencloud
      url: "https://cloud.example.org"
      clientId: opencloud
      mcpUrl: "http://opencloud-mcp.cloud.svc.cluster.local:8090/mcp"
    # sovereign installs pin these off; chat needs the fetch pin back on
    featurePins:
      "MULTITASK.MCP_FETCH_ENABLED": true
```

`internalUrl` and `userClaim` are optional
(`PLATFORM_LINKS_OIDC_CLOUD_INTERNAL_URL`, `_USER_CLAIM`). A partial block
fails the render: `type`, `url` and `clientId` belong together, and `type` is
`opencloud` or `nextcloud`. When the block is set, the release also keeps
`APP_ENV=prod` and `APP_DEBUG=false`. A later `customization.release.synaplan`
file that sets `env` replaces that whole list, so repeat these names there.

On a sovereign install the fetch pin above is what lets the planner call the
server. Leave `MCP.CLIENT_ENABLED` at its seeded on; set it `false` under
`settings` only to stop every outbound MCP call.

The MCP server is a separate process. It has to listen for Streamable HTTP
(`OPENCLOUD_MCP_LISTEN`, for example `:8090`) and it exchanges the person's
identity-provider token for an OpenCloud one (RFC 8693). Point
`OPENCLOUD_URL` at OpenCloud, `OPENCLOUD_MCP_OIDC_ISSUER` at the same issuer
Synaplan uses, and `OPENCLOUD_MCP_OIDC_CLIENT_ID` at a confidential client.
`OPENCLOUD_MCP_OIDC_CLIENT_SECRET` is that client's secret; the server
refuses to start the exchange without it. On Keycloak, turn **Standard
token exchange** on for that client, and let it mint an audience of
OpenCloud's client (a role the person has, or an audience mapper). Set
`OPENCLOUD_MCP_OIDC_EXCHANGE_AUDIENCE` to OpenCloud's client id and
`OPENCLOUD_MCP_OIDC_EXCHANGE_SCOPE` to `openid profile email`, plus the
scope that carries groups when OpenCloud replaces group membership from the
token. Leave the resource metadata unset: Synaplan already holds the
person's token. That token's audience has to be the MCP client id, which on
Keycloak is a role of the client handed out by a client scope, with Full
Scope Allowed off. `OPENCLOUD_MCP_READ_ONLY=true` offers only tools that
change nothing.

Synaplan's own default is **Auto** for read and write tools and **Approve**
for a tool the server marks destructive (`write_file` is one). **Approve**
does not run on this connection: the approved call happens outside the
browser session, which has no token. Set a destructive tool you trust to
**Auto** (the page asks you to confirm that), or **Block** when it must
never be offered.

The row appears on **Manage → Connections → MCP Servers** the first time that
person is signed in through the identity provider. The hint is that the
administrator set it up and that it uses their sign-in. An API key alone has
no cloud token, so this path is the signed-in chat. How to ask, and the
flags, are in
[OpenCloud and MCP](https://docs.synaplan.com/index.php/opencloud-mcp).

## Certificates

| Setting | Ingress certificate |
| --- | --- |
| default | cert-manager issues `synaplan-tls` with `certificate.issuerRef` |
| `certificate.create: false` | `synaplan-tls`, created by you |
| `certificate.wildcard: true` | the existing Secret `ingress.tls.secretName` |

`certificate.selfSigned: true` makes Synaplan trust the CA (`ca.crt`) in that
Secret. openDesk's wildcard Secret carries one.

## More chart values

`customization.release.<release>` adds values files to a release, after all
others:

```yaml
customization:
  release:
    synaplan:
      branding: '{{ env "PWD" }}/my-synaplan-values.yaml'
```

`images.<name>` overrides an image, `charts.<name>` a chart source.

## Remove

```bash
helmfile -e my-cluster -n synaplan destroy
kubectl -n synaplan delete pvc data-synaplan-mariadb-0
kubectl -n synaplan delete secret synaplan-credentials
```

`synaplan-credentials` carries `helm.sh/resource-policy: keep`, so a
reinstall finds the same passwords. Delete it only together with the
database volume: MariaDB keeps the root password it started with. Next to or
inside openDesk, also remove the client file (and the apps in
`helmfile-defaults.yaml.gotmpl`) from openDesk. Destroying
`synaplan-opendesk` runs its pre-delete Job, which removes the portal tile.
Standalone never installs that release.

## Check the installation

```bash
kubectl -n <namespace> get pods,svc,ingress
kubectl -n <namespace> describe pod <pod>
kubectl -n <namespace> logs deployment/synaplan
```

| Symptom | Look at |
| --- | --- |
| `triton`, `ollama` or `stt` Pending | a node with `nvidia.com/gpu`, or `mode: cpu` |
| `synaplan` restarts right after its model setup | "Unknown model key" in its log: a key in `technical.synaplan.models` is not in Synaplan's catalog |
| `synaplan` cannot reach the database | the `synaplan-mariadb-bootstrap` job: it sets the user's password from `synaplan-credentials` on every apply |
| Inside openDesk, the render fails with "certificate.wildcard needs ingress.tls.secretName" | Helmfile did not run from openDesk's root |
| Sign-in fails | the issuer is reachable from the cluster; client ID and secret match the identity provider (the same `MASTER_PASSWORD` for openDesk and Synaplan) |
| Signed in, but not an administrator | the `groups` claim and `technical.synaplan.oidc.adminRoles` |
