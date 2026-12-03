# synaplan-transcriber

![Version: 0.1.0](https://img.shields.io/badge/Version-0.1.0-informational?style=flat-square) ![Type: application](https://img.shields.io/badge/Type-application-informational?style=flat-square) ![AppVersion: 6](https://img.shields.io/badge/AppVersion-6-informational?style=flat-square)

Synaplan's meeting subtitles and notes for an existing Jitsi or OpenTalk, installed next to the meeting app

## Maintainers

| Name | Email | Url |
| ---- | ------ | --- |
| metadist | <info@metadist.de> | <https://github.com/metadist> |

## Source Code

* <https://github.com/metadist/synaplan-charts>
* <https://github.com/metadist/synaplan/tree/main/sidecars/synaplan-transcriber>

## What it runs

One Deployment and one ClusterIP Service with the
[`synaplan-transcriber` image](https://github.com/metadist/synaplan/tree/main/sidecars/synaplan-transcriber).
The meeting app streams the speakers' audio to it. It sends the speech to
Synaplan, shows the lines in the meeting, and Synaplan saves the transcript
for the people in the meeting.

Install it next to the meeting app, in the meeting app's namespace. Synaplan
itself can run anywhere this pod reaches. One release serves one meeting app:
`mode: jitsi` or `mode: opentalk`. For both, install the chart twice.

Every install route (Helm, Docker, Debian packages, systemd) is in Synaplan's
guides: [Jitsi](https://github.com/metadist/synaplan/blob/main/docs/OPENDESK_MEETING_NOTES.md),
[OpenTalk](https://github.com/metadist/synaplan/blob/main/docs/OPENTALK_MEETING_NOTES.md).

## Before you start

Synaplan's administrator turns meeting notes on in **Admin → Meeting notes**
and sends you a setup text from that page ("Setup for your Jitsi
administrator" or "… OpenTalk administrator"). It needs Synaplan 6.1 or newer.
From that text:

| In the text | Here |
| --- | --- |
| `SYNAPLAN_URL` | `synaplan.url` |
| `SYNAPLAN_TRANSCRIBER_SECRET` | `secrets.transcriberSecret` |
| `SYNAPLAN_TRANSCRIBER_IMAGE` | `image.tag`: the part after the colon |
| `SYNAPLAN_OIDC_ISSUER`, the sign-in client (Jitsi) | the addresses in `examples/jitsi-helm-values.yaml` |

## Jitsi (jitsi-helm)

For Jitsi installed with [jitsi-helm](https://github.com/jitsi-contrib/jitsi-helm)
(chart `jitsi-meet` 3.14 or newer).

```bash
helm install synaplan-transcriber oci://ghcr.io/metadist/synaplan-charts/synaplan-transcriber \
  -n jitsi \
  --set synaplan.url=https://synaplan.example.com \
  --set secrets.transcriberSecret='<Shared secret with the transcriber>'
```

The chart writes two more Secrets for Jitsi: `<release>-prosody` with
`SYNASCRIBER_SECRET` and `<release>-jicofo` with
`SYNASCRIBER_TRANSCRIBER_TOKEN`. Add
[`examples/jitsi-helm-values.yaml`](examples/jitsi-helm-values.yaml) to
Jitsi's release, after you replace its example.com addresses:

```bash
helm upgrade jitsi jitsi/jitsi-meet -n jitsi -f your-values.yaml -f jitsi-helm-values.yaml
```

That file:

- loads Synaplan's Prosody module (`XMPP_MODULES=synascriber`). An init
  container copies it from this chart's image.
- points Jicofo's transcription at this Service.
- loads the **Meeting notes** button from Synaplan in Jitsi's `config.js`.
- adds the nginx route `/synascriber/` for a Synaplan outside the cluster.

Then in Synaplan, **Admin → Meeting notes → Jitsi**:

| Field | Value |
| --- | --- |
| Jitsi address | `https://<your-jitsi>` |
| Jitsi connection (Prosody) | Jitsi's Prosody Service on port 5280 when Synaplan runs in this cluster, for example `http://jitsi-jitsi-meet-prosody.jitsi.svc:5280` (`kubectl -n jitsi get svc \| grep prosody`). Otherwise `https://<your-jitsi>` |
| Shared secret with Jitsi | `kubectl -n jitsi get secret synaplan-transcriber -o jsonpath='{.data.prosody-secret}' \| base64 -d` |

The sign-in client (`synascriber` in the example) is a public client (PKCE,
no secret) in the identity provider Synaplan trusts:

- redirect address `https://<your-synaplan>/api/v1/plugins/synascriber/jitsi/silent`
- web origin `https://<your-jitsi>`
- its access tokens name Synaplan as audience: Synaplan's
  `OIDC_BEARER_AUDIENCE`, else its `OIDC_CLIENT_ID` (in Keycloak, an
  audience mapper on the client)

## OpenTalk

For OpenTalk 26.3 or newer.

```bash
helm install synaplan-transcriber oci://ghcr.io/metadist/synaplan-charts/synaplan-transcriber \
  -n opentalk \
  --set mode=opentalk \
  --set synaplan.url=https://synaplan.example.com \
  --set secrets.transcriberSecret='<Shared secret with the transcriber>' \
  --set secrets.opentalkServiceKey='controller:<one of the controller service_api_keys>' \
  --set opentalk.controllerUrl=https://controller.opentalk.example.com \
  --set opentalk.livekitUrl=http://livekit.opentalk.svc:7880
```

Add this to the controller's `controller.toml` and restart it. The id and
secret are the two halves of
`kubectl -n opentalk get secret synaplan-transcriber -o jsonpath='{.data.opentalk-init-key}' | base64 -d`.

```toml
[roomserver.modules.transcription]
url = "http://synaplan-transcriber.opentalk.svc:8095"
api_key = { id = "transcription", secret = "<secret>" }
```

LiveKit sends the audio over UDP. When the pod network does not reach
LiveKit's media ports, set `hostNetwork: true`. OpenTalk mode always runs one
pod: OpenTalk starts and stops a meeting's lines on the pod that took the call.

## Check

The service asks Synaplan when it starts and every 10 minutes, and logs the
result in lines that start with `Synaplan check:`. Synaplan's page then says
when the service last reported in. The same check on demand:

```bash
kubectl -n jitsi logs deploy/synaplan-transcriber | grep 'Synaplan check'
kubectl -n jitsi port-forward svc/synaplan-transcriber 8095 &
curl -s http://127.0.0.1:8095/check
```

`"ok": true` means Synaplan accepted the secret and the meeting app's part
is on. Otherwise each problem is one sentence under `problems`, for example a
refused secret, Jitsi switched off in Synaplan, Synaplan unable to reach
Prosody, or a Jicofo or OpenTalk key this service refused.

## Existing Secret

With `secrets.existingSecret` the chart writes no Secret. Put
`transcriber-secret` in it, plus `transcriber-token` (jitsi) or
`opentalk-service-key` and `opentalk-init-key` (opentalk). For Jitsi, give
Prosody `SYNASCRIBER_SECRET` and Jicofo `SYNASCRIBER_TRANSCRIBER_TOKEN`
through their own Secrets, with the same values.

## Configuration

## Values

| Key | Type | Default | Description |
|-----|------|---------|-------------|
| affinity | object | `{}` | Affinity |
| commitAfterMs | int | `8000` | Longest audio window (ms); windows usually end earlier, at a pause |
| extraEnv | list | `[]` | More environment variables for the container (list of `name`/`value` or `valueFrom`) |
| fullnameOverride | string | `""` | Overrides the full resource name |
| hostNetwork | bool | `false` | Run on the node's network. OpenTalk's LiveKit sends the audio over UDP; turn this on when the pod network does not reach LiveKit's media ports |
| image.pullPolicy | string | `"IfNotPresent"` | Pull policy of the image |
| image.registry | string | `"ghcr.io"` | Registry of the image |
| image.repository | string | `"metadist/synaplan-transcriber"` | Repository of the image (built from sidecars/synaplan-transcriber; it also carries the Prosody module for Jitsi) |
| image.tag | string | `""` | Tag of the image. Empty: the chart's appVersion, Synaplan's major version. Pin it to your Synaplan's version |
| imagePullSecrets | list | `[]` | Image pull secrets |
| jitsi.envSecrets | bool | `true` | Write the Secrets `<release>-prosody` and `<release>-jicofo` that Jitsi's Prosody and Jicofo read through `extraEnvFrom` (jitsi-helm). Ignored with `secrets.existingSecret` |
| language | string | `"auto"` | Meeting language until a meeting says otherwise: `auto`, `de`, `en`, `es`, `fr` or `tr` |
| mode | string | `"jitsi"` | `jitsi` or `opentalk` |
| nameOverride | string | `""` | Overrides the chart name in resource names |
| nodeSelector | object | `{}` | Node selector |
| opentalk.controllerUrl | string | `""` | OpenTalk's controller, for example `https://controller.opentalk.example.com` (required in opentalk mode) |
| opentalk.livekitUrl | string | `""` | LiveKit as this pod reaches it: the controller's `[livekit] service_url` (required in opentalk mode) |
| podAnnotations | object | `{}` | Annotations on the pod |
| podLabels | object | `{}` | Labels on the pod |
| podSecurityContext | object | `{"runAsGroup":1000,"runAsNonRoot":true,"runAsUser":1000,"seccompProfile":{"type":"RuntimeDefault"}}` | Pod security context (the image runs as node, uid 1000) |
| port | int | `8095` | Port of the service: Jitsi's bridge, OpenTalk's `/v1/init`, `/health` and `/check` |
| previewEveryMs | int | `1500` | Live caption preview interval per speaker while they talk (ms). 0: one caption per audio window |
| replicaCount | int | `1` | Replicas in jitsi mode; one serves many meetings. OpenTalk mode always runs one |
| resources | object | `{"limits":{"memory":"512Mi"},"requests":{"cpu":"50m","memory":"96Mi"}}` | Resources of the container |
| secrets.existingSecret | string | `""` | An existing Secret with the keys `transcriber-secret`, and `transcriber-token` (jitsi) or `opentalk-service-key` and `opentalk-init-key` (opentalk). The chart then writes no Secret, and for Jitsi you give Prosody and Jicofo their environment yourself (see the README). |
| secrets.opentalkInitKey | string | `""` | opentalk: the key OpenTalk calls this service with, as `id:secret`. Empty: `transcription:<made up>`, kept |
| secrets.opentalkServiceKey | string | `""` | opentalk: one of the controller's service API keys, as `id:secret`. Required in opentalk mode |
| secrets.prosodySecret | string | `""` | jitsi: the secret Synaplan sends to Prosody (Synaplan's "Shared secret with Jitsi"). Empty: made up once and kept |
| secrets.transcriberSecret | string | `""` | Synaplan's "Shared secret with the transcriber" (Admin → Meeting notes → Speech). Required |
| secrets.transcriberToken | string | `""` | jitsi: the token Jicofo sends to this service. Empty: made up once and kept |
| securityContext | object | `{"allowPrivilegeEscalation":false,"capabilities":{"drop":["ALL"]},"readOnlyRootFilesystem":true}` | Container security context |
| service.annotations | object | `{}` | Service annotations |
| service.type | string | `"ClusterIP"` | Service type. Jitsi's bridge and OpenTalk's RoomServer call it inside the cluster |
| synaplan.url | string | `""` | Synaplan's address as this pod reaches it, for example `https://synaplan.example.com` (required) |
| tolerations | list | `[]` | Tolerations |
