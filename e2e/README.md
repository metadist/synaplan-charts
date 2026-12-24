# End-to-end tests

Deploys the [Helmfile](../helmfile/) into a throwaway k3d cluster and signs in
with Playwright, like a user would. CI runs every environment for every pull
request (job *Test Deployment*). The *E2E* workflow can also be started by
hand, for another openDesk ref or with meeting notes. `opendesk` always
includes Jitsi, needs more than the standard runner's 4 vCPU and runs on
`ubuntu-latest-m`.

| Environment | Deployment | Checks |
| --- | --- | --- |
| `standalone` | the `standalone` example as it is, on CPU and without pulling its models ([values.yaml](environments/standalone/values.yaml)); ingress-nginx like the example | the first administrator signs in, a wrong password is refused, a new `MASTER_PASSWORD` keeps the administrator's password |
| `opendesk` | Synaplan inside openDesk (pinned release in [env.sh](environments/opendesk/env.sh)): openDesk's Helmfile with Synaplan's apps from this checkout, Synaplan's settings and Keycloak client in openDesk's environment, as in [Inside openDesk](../helmfile/README.md#inside-opendesk). openDesk runs reduced to Nubus (Keycloak) and Collabora, plus Jitsi (`E2E_OPENDESK_JITSI=false` leaves it out, [opendesk.yaml.gotmpl](environments/opendesk/opendesk.yaml.gotmpl)); haproxy-ingress, cert-manager, self-signed wildcard certificate | a Domain Admin signs in through Keycloak (setting up TOTP) and is administrator, a plain openDesk user is not; with Jitsi: two openDesk users sign in to Jitsi through Keycloak, meet in a room and receive each other's audio through the bridge (fake microphones, p2p off); with meeting notes: one of them starts meeting notes, speaks [fixtures/speech.wav](tests/opendesk/fixtures/speech.wav) into the room, the other sees live captions, and after Stop both find the transcript with the spoken words in Synaplan's Sources › Generated; a Word file uploaded to Synaplan gets a thumbnail and a PDF export through openDesk's Collabora |

The suite overrides as little as possible: the cluster is built to fit the
deployment (its ingress controller, its certificates), not the other way
round.

openDesk's images are pulled into the k3s node before `helmfile sync`,
four at a time. A pull from `registry.opencode.de` often outlasts Helm's
five-minute wait and a Deployment's progress deadline, and Helm then
reports the release as failed while the image is still downloading.
`helmfile sync --timeout 1200` covers an image the render did not name.
The openDesk job allows 90 minutes for that pull plus the suite.

## What this suite does not run

Three ideas from the original plan stay out, on purpose.

- **Next to openDesk.** Inside openDesk is the deployment under test: this
  checkout's apps, pulled by openDesk's Helmfile, with the same sign-in.
  A second cluster that installs Synaplan's own Helmfile beside a running
  openDesk would repeat that sign-in. The guide for that layout stays in
  the Helmfile README.
- **Removal.** `helmfile destroy`, the database volume and
  `synaplan-credentials` are the Remove section of that README. The suite
  does not assert them.
- **Upgrade from the previous chart release.** This suite does not install
  an older chart first. After each deploy it asks the database whether every
  migration of the application ran: `run.sh` fails when one is only
  recorded. That is the state earlier chart releases left, because their
  startup script built the schema with `doctrine:schema:update --force`.

## Environments

An environment is a directory in `environments/` with:

- `env.sh`, sourced by `run.sh`: `NAMESPACE`, `CERT_MANAGER`,
  `WILDCARD_DOMAIN` (resolved to the k3d node inside the cluster),
  `IGNORED_WORKLOADS` (globs), and the functions `deploy_environment`,
  `prepare_tests` (exports what the tests read) and `run_scenario`
- `ingress-nginx.yaml` or `haproxy-ingress.yaml`: the ingress controller
  and its values
- the values the deployment needs

plus a Playwright project in `playwright.config.ts` and its tests in
`tests/<environment>/`.

In `opendesk`, Nubus' consumer registration (`ums-provisioning-register-consumers`)
writes into a read-only working directory and fails, so `ums-portal-consumer`
and `ums-selfservice-listener` never start. Sign-in does not need them, so
the suite does not wait for them. It does wait for `ums-stack-data-ums`:
until that job has loaded the join data, the UDM REST API refuses the
Administrator (`Not in allowed groups`).

The test users are created through the UDM REST API with
`opendeskVideoconferenceEnabled`: openDesk grants Jitsi per user, and
without it Keycloak's userinfo for Jitsi's client lacks `opendesk_username`
and the Jitsi OIDC Adapter issues no token. Each request runs in a pod of
its own, and the suite reads the answer from that pod's log once the pod has
finished. A request that fails prints its HTTP status and the answer of the
API.

Running openDesk's Helmfile by hand against the e2e cluster: keep
`E2E_OPENDESK_JITSI` as it was for the deployment. With `false` the
environment renders `apps.jitsi.enabled: false`, `helmfile apply` uninstalls
Jitsi, and the next Keycloak bootstrap removes Jitsi's client.

Meeting notes are deployed with Synaplan
([synascriber.yaml.gotmpl](environments/opendesk/synascriber.yaml.gotmpl):
speech-to-text on CPU, `technical.synaplan.synascriber`, Jitsi's values and
Keycloak client from [helmfile/opendesk](../helmfile/opendesk/)) and
`notes.spec.ts` runs; `E2E_OPENDESK_SYNASCRIBER=false` leaves them out. They
need a Synaplan image with the plugin under `/plugins/synascriber` (plugin
0.4.1, Synaplan 5.6.0 or later: the environment sets the speech-to-text
model name) and the
transcriber image (`images.synaplanTranscriber`); `E2E_TRANSCRIBER_IMAGE` points Jitsi's
init container at another transcriber image (a local build imported with
`k3d image import`; the cluster never garbage-collects images, so an
import survives a full disk).

## Run it locally

Needs Docker, k3d 5.8 or newer, Helm 3 (3.17.3 or newer for openDesk),
Helmfile, kubectl, git, Node and pnpm.

```bash
cd e2e && pnpm install && pnpm exec playwright install chromium && cd ..
e2e/run.sh standalone          # about 4 minutes with cached images
e2e/run.sh opendesk            # about 20 minutes; E2E_OPENDESK_REF=develop for openDesk's develop, E2E_OPENDESK_JITSI=false without Jitsi
e2e/run.sh opendesk down       # delete the cluster
```

Steps one by one: `up`, `deploy`, `test`, `down`. `HELM` and `K3D` select
the binaries. After each deploy every Deployment and StatefulSet must roll
out and every Job must complete. The browser opens the host of Synaplan's Ingress on the k3d node's IP
(`--host-resolver-rules` for its whole domain), with the ingress
controller's or the self-signed certificate.
