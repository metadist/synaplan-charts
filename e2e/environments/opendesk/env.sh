# Synaplan inside openDesk: openDesk's own Helmfile deploys Synaplan's apps
# from this checkout, as in helmfile/README.md (Inside openDesk).

NAMESPACE=opendesk
CERT_MANAGER=true
WILDCARD_DOMAIN=opendesk.test
OPENDESK_REF=${E2E_OPENDESK_REF:-v1.21.4}
export E2E_OPENDESK_JITSI=${E2E_OPENDESK_JITSI:-true}
# Meeting notes (synaScriber) with Synaplan; needs Jitsi
export E2E_OPENDESK_SYNASCRIBER=${E2E_OPENDESK_SYNASCRIBER:-true}
if [ "$E2E_OPENDESK_SYNASCRIBER" = true ]; then export E2E_OPENDESK_JITSI=true; fi
export E2E_ROOT=$ROOT
OPENDESK=$E2E/.opendesk-$OPENDESK_REF
# Nubus' consumer registration writes into its read-only working directory
# and fails, so the registration job never completes and these two never
# start. Sign-in does not need them.
IGNORED_WORKLOADS="job.batch/ums-provisioning-register-consumers-* statefulset.apps/ums-portal-consumer deployment.apps/ums-selfservice-listener"
E2E_USER_PASSWORD=e2e-plain-user-7f3a9c

opendesk_helmfile() {
  (cd "$OPENDESK" && MASTER_PASSWORD=e2e-master-password DOMAIN=$WILDCARD_DOMAIN SYNAPLAN_TRANSCRIBER_IMAGE=${E2E_TRANSCRIBER_IMAGE:-} \
    $HELMFILE -e test -n "$NAMESPACE" "$@")
}

deploy_environment() {
  if [ ! -d "$OPENDESK/.git" ]; then
    git clone --quiet --depth 1 --branch "$OPENDESK_REF" \
      https://gitlab.opencode.de/bmi/opendesk/deployment/opendesk.git "$OPENDESK"
  fi
  local defaults=$OPENDESK/helmfile-defaults.yaml.gotmpl
  if ! grep -q "$ROOT/helmfile/apps/synaplan" "$defaults"; then
    sed -i "s#^  - path: \"helmfile/apps/opendesk-migrations-post/#  - path: \"$ROOT/helmfile/apps/synaplan/helmfile-defaults.yaml.gotmpl\"\n    values: *values\n  - path: \"$ROOT/helmfile/apps/services-external/helmfile-defaults.yaml.gotmpl\"\n    values: *values\n&#" "$defaults"
  fi
  local environment=$OPENDESK/helmfile/environments/test
  cp "$ENV_DIR/opendesk.yaml.gotmpl" "$environment/e2e-opendesk.yaml.gotmpl"
  cp "$ENV_DIR/synaplan.yaml.gotmpl" "$environment/e2e-synaplan.yaml.gotmpl"
  ln -sf "$ROOT/helmfile/opendesk/synaplan-client.yaml.gotmpl" "$environment/synaplan-client.yaml.gotmpl"
  rm -f "$environment/e2e-synascriber.yaml.gotmpl" "$environment/synascriber-client.yaml.gotmpl"
  if [ "$E2E_OPENDESK_SYNASCRIBER" = true ]; then
    cp "$ENV_DIR/synascriber.yaml.gotmpl" "$environment/e2e-synascriber.yaml.gotmpl"
    ln -sf "$ROOT/helmfile/opendesk/synascriber-client.yaml.gotmpl" "$environment/synascriber-client.yaml.gotmpl"
  fi

  kubectl create namespace "$NAMESPACE" --dry-run=client -o yaml | kubectl apply -f -
  prefetch_images
  # openDesk's default wait is 300s. A pull from registry.opencode.de that is
  # still running at that mark is not a failed release; 1200s is the backstop
  # for an image the render did not name.
  opendesk_helmfile sync --concurrency 6 --timeout 1200
}

# Pull every image the render names into the k3s node before Helm starts
# waiting. The registry often takes longer than Helm's wait and longer than
# a Deployment's progress deadline, and several releases pulling at once
# makes each of them slower. Four at a time, straight into containerd, so
# the wait that follows is for the process to start.
prefetch_images() {
  local rendered node
  local -a images
  rendered=$(mktemp)
  node="k3d-${CLUSTER}-server-0"
  opendesk_helmfile template >"$rendered"
  mapfile -t images < <(grep -oE 'image:[[:space:]]*"?[^"[:space:]]+' "$rendered" \
    | sed -E 's/^image:[[:space:]]*"?//' \
    | grep -E '^[^[:space:]]+/[^[:space:]]+(:|@)' \
    | grep -v '{{' \
    | while read -r image; do
        host=${image%%/*}
        # containerd takes the first segment as the registry when it has no
        # dot. Docker Hub names (apache/tika, curlimages/curl) need docker.io.
        case $host in
          *.*|localhost|*:* ) printf '%s\n' "$image" ;;
          *) printf 'docker.io/%s\n' "$image" ;;
        esac
      done \
    | sort -u)
  rm -f "$rendered"
  if [ "${#images[@]}" -eq 0 ]; then
    echo "openDesk render named no images" >&2
    exit 1
  fi
  echo "pulling ${#images[@]} images into ${node}"
  printf '%s\n' "${images[@]}" \
    | xargs -P 4 -n 1 docker exec "$node" ctr -n k8s.io images pull
}

# The UDM REST API answers inside the cluster only, so curl runs in a pod.
# Prints the response body and, on a last line of its own, the HTTP status
# (000: no answer). Both are read from the log of the finished pod. An
# attached run (kubectl run -i) loses what the container wrote before the
# attach was up: on main on 2026-12-22 (actions/runs/51159207794) the status
# came back empty and the run stopped with every workload up.
udm() {
  local pod=e2e-udm-$RANDOM
  kubectl -n "$NAMESPACE" run "$pod" --restart=Never \
    --image=curlimages/curl:8.10.1 --env="ADMIN_PASSWORD=$(secret ums-nubus-credentials administrator_password)" \
    --command -- sh -c "curl -s -w '\n%{http_code}' -u \"Administrator:\$ADMIN_PASSWORD\" \
      -H 'Content-Type: application/json' -H 'Accept: application/json' \
      -X $1 'http://ums-udm-rest-api:9979/univention/udm/users/user/$2' -d '$3' || true" >/dev/null
  if ! kubectl -n "$NAMESPACE" wait --for=jsonpath='{.status.phase}'=Succeeded "pod/$pod" --timeout=3m >/dev/null; then
    kubectl -n "$NAMESPACE" describe pod "$pod" >&2
    return 1
  fi
  kubectl -n "$NAMESPACE" logs "$pod" || return 1
  kubectl -n "$NAMESPACE" delete pod "$pod" --wait=false >/dev/null
}

# $1: what was tried, $2: what udm printed.
udm_failed() {
  echo "$1 failed: HTTP ${2##*$'\n'}" >&2
  echo "${2%$'\n'*}" >&2
  exit 1
}

# A plain openDesk user who may use Jitsi: openDesk grants it per user
# (opendeskVideoconferenceEnabled puts them into managed-by-attribute-Videoconference).
create_user() {
  local response
  response=$(udm POST "" "{\"position\": \"cn=users,dc=swp-ldap,dc=internal\", \"properties\": {\"username\": \"$1\",
    \"firstname\": \"E2E\", \"lastname\": \"$2\", \"password\": \"$E2E_USER_PASSWORD\",
    \"mailPrimaryAddress\": \"$1@$WILDCARD_DOMAIN\", \"opendeskVideoconferenceEnabled\": true}}")
  case ${response##*$'\n'} in
    201) ;;
    422) response=$(udm PATCH "uid%3D$1%2Ccn%3Dusers%2Cdc%3Dswp-ldap%2Cdc%3Dinternal" \
           "{\"properties\": {\"opendeskVideoconferenceEnabled\": true}}")
         [ "${response##*$'\n'}" = 204 ] || udm_failed "updating $1" "$response" ;;
    *) udm_failed "creating $1" "$response" ;;
  esac
}

prepare_tests() {
  create_user e2e-user User
  create_user e2e-user-2 Two
  E2E_ADMIN_USERNAME=Administrator
  E2E_ADMIN_PASSWORD=$(secret ums-nubus-credentials administrator_password)
  export E2E_ADMIN_USERNAME E2E_ADMIN_PASSWORD E2E_USER_USERNAME=e2e-user E2E_USER2_USERNAME=e2e-user-2 E2E_USER_PASSWORD
  export E2E_TOTP_FILE=$E2E/.totp-$ENVIRONMENT.json
  if [ "$E2E_OPENDESK_JITSI" = true ]; then
    E2E_JITSI_HOST=$(kubectl -n "$NAMESPACE" get ingress jitsi-web -o 'jsonpath={.spec.rules[0].host}')
    export E2E_JITSI_HOST
  fi
  if [ "$E2E_OPENDESK_SYNASCRIBER" = true ]; then export E2E_SYNASCRIBER=true; fi
}

run_scenario() {
  deploy
  test_suite
}
