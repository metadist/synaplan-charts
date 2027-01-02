# Synaplan Charts Makefile

# Dynamically discover all charts in charts/ directory
CHARTS := $(patsubst charts/%,%,$(wildcard charts/*))

SHELL := bash
.SHELLFLAGS := -o pipefail -c

HELM ?= helm
HELMFILE := helmfile --helm-binary $(HELM)

.PHONY: all docs lint package clean

all: docs lint validate check package ## Generate docs, lint, validate, check and package charts (default)

.PHONY: docs
docs: ## Generate documentation with helm-docs
	@command -v helm-docs >/dev/null 2>&1 || { echo "helm-docs not installed. Install from https://github.com/norwoodj/helm-docs"; exit 1; }
	@echo "Generating documentation..."
	@helm-docs --skip-version-footer

.PHONY: lint
lint: ## Lint all charts
	@echo "Linting charts..."
	@for chart in $(CHARTS); do \
		echo "Linting charts/$$chart..."; \
		$(HELM) lint charts/$$chart || exit 1; \
	done

.PHONY: template
template: ## Template charts for validation
	@echo "Templating and validating charts..."
	@for chart in $(CHARTS); do \
		echo "Templating charts/$$chart..."; \
		: > /tmp/$$chart-templated.yaml; \
		for values in ci/$$chart/lint-values*.yaml; do \
			if [ -f "$$values" ]; then \
				$(HELM) template charts/$$chart -f "$$values" >> /tmp/$$chart-templated.yaml || exit 1; \
			fi; \
		done; \
		if [ ! -s /tmp/$$chart-templated.yaml ]; then \
			$(HELM) template charts/$$chart > /tmp/$$chart-templated.yaml || exit 1; \
		fi; \
	done

.PHONY: package
package: ## Package all charts to dist/
	@echo "Packaging charts..."
	@mkdir -p dist
	@for chart in $(CHARTS); do \
		echo "Packaging charts/$$chart..."; \
		$(HELM) package charts/$$chart -d dist || exit 1; \
	done
	@echo "Charts packaged in dist/"

.PHONY: validate
validate: template ## Validate charts with kubeconform
	@command -v kubeconform >/dev/null 2>&1 || { echo "kubeconform not installed. Run 'make install-kubeconform'"; exit 1; }
	@echo "Validating Kubernetes manifests..."
	@for chart in $(CHARTS); do \
		echo "Validating charts/$$chart..."; \
		kubeconform -strict -summary /tmp/$$chart-templated.yaml || exit 1; \
	done

.PHONY: check
check: ## Unit-test the charts; render the Helmfile
	@$(HELM) unittest --help >/dev/null 2>&1 || { echo "helm-unittest not installed. Run 'make install-helm-unittest'"; exit 1; }
	@command -v helmfile >/dev/null 2>&1 || { echo "helmfile not installed. Run 'make install-helmfile'"; exit 1; }
	@command -v kubeconform >/dev/null 2>&1 || { echo "kubeconform not installed. Run 'make install-kubeconform'"; exit 1; }
	$(HELM) unittest charts/synaplan charts/synaplan-opencloud charts/synaplan-transcriber
	$(HELM) template charts/synaplan --set appSecret=check,database.password=check | kubeconform -strict -summary -
	MASTER_PASSWORD=check $(HELMFILE) -e standalone template | kubeconform -strict -summary -
	MASTER_PASSWORD=check $(HELMFILE) -e standalone --state-values-set apps.triton.enabled=true,technical.triton.mode=cpu template | kubeconform -strict -summary -
	MASTER_PASSWORD=check $(HELMFILE) -e opendesk template | kubeconform -strict -summary -
	(MASTER_PASSWORD=check $(HELMFILE) -e standalone --state-values-set apps.ollama.enabled=false template 2>&1 || true) | grep -q 'no model backend'
	($(HELMFILE) -e standalone -l name=synaplan template 2>&1 || true) | grep -q 'appSecret is empty'
	MASTER_PASSWORD=check $(HELMFILE) -e standalone -l name=synaplan template | grep -q 'name: BOOTSTRAP_ADMIN_EMAIL'
	MASTER_PASSWORD=check $(HELMFILE) -e opendesk --state-values-set technical.synaplan.oidc.accessPolicy.orgCode=org_1,technical.synaplan.oidc.accessPolicy.allowUserProvisioning=false,technical.synaplan.oidc.scopes=openid -l name=synaplan template | grep -A1 -E 'name: OIDC_(ORG_CODE|ALLOW_USER_PROVISIONING|SCOPES)$$' | grep -c -E 'value: "(org_1|false|openid)"' | grep -qx 9
	MASTER_PASSWORD=check $(HELMFILE) -e standalone --state-values-set certificate.wildcard=true,ingress.tls.secretName=wildcard-tls -l name=synaplan template | (! grep -q 'cert-manager.io/')
	MASTER_PASSWORD=check $(HELMFILE) -e standalone --state-values-set customization.release.synaplan.lint=../../../ci/synaplan/lint-values.yaml -l name=synaplan template | grep -q 'image: "ghcr.io/metadist/synaplan:latest"'
	MASTER_PASSWORD=check $(HELMFILE) -e standalone -l name=synaplan template | grep -A1 'name: FEATURE_FREEAPI_ENABLED$$' | grep -c 'value: "false"' | grep -qx 3
	MASTER_PASSWORD=check $(HELMFILE) -e opendesk -l name=synaplan template | grep -A1 'name: FEATURE_FREEAPI_ENABLED$$' | grep -c 'value: "false"' | grep -qx 3
	$(HELM) template charts/synaplan -f ci/synaplan/lint-values-identity-public.yaml | grep -A1 'name: REGISTRATION_MODE$$' | grep -c 'value: "open"' | grep -qx 3
	$(HELM) template charts/synaplan -f ci/synaplan/lint-values-identity-public.yaml | grep -A1 'name: SIGNUP_IP_LIMIT$$' | grep -c 'value: "5"' | grep -qx 3
	$(HELM) template charts/synaplan -f ci/synaplan/lint-values-identity-public.yaml | grep -A1 'name: SYMFONY_TRUSTED_PROXIES$$' | grep -c 'value: "10.0.0.8"' | grep -qx 3
	$(HELM) template charts/synaplan -f ci/synaplan/lint-values-identity-public.yaml | grep -A1 'name: SYMFONY_TRUSTED_HEADERS$$' | grep -c 'value: "x-forwarded-for"' | grep -qx 3
	$(HELM) template charts/synaplan -f ci/synaplan/lint-values-identity-public.yaml | grep -A5 'name: TURNSTILE_SECRET_KEY$$' | grep -c 'name: "turnstile-keys"' | grep -qx 3
	$(HELM) template charts/synaplan -f ci/synaplan/lint-values-identity-public.yaml | grep -A5 'name: GOOGLE_CLIENT_SECRET$$' | grep -c 'name: "google-oauth"' | grep -qx 3
	$(HELM) template charts/synaplan -f ci/synaplan/lint-values-identity-public.yaml | grep -A5 'name: APPLE_PRIVATE_KEY$$' | grep -c 'key: "apple-private-key"' | grep -qx 3
	$(HELM) template charts/synaplan -f ci/synaplan/lint-values-identity-public.yaml --set humanCheck.secretRef="",humanCheck.secretKey=turnstile-secret-value -s templates/deployment.yaml -s templates/worker-deployment.yaml -s templates/scheduler-deployment.yaml | (! grep -q 'turnstile-secret-value')
	$(HELM) template charts/synaplan -f ci/synaplan/lint-values-identity-sso.yaml | grep -A1 'name: REGISTRATION_ENABLED$$' | grep -c 'value: "false"' | grep -qx 3
	$(HELM) template charts/synaplan -f ci/synaplan/lint-values-identity-sso.yaml | grep -A1 'name: OIDC_ALLOW_USER_PROVISIONING$$' | grep -c 'value: "true"' | grep -qx 3
	$(HELM) template charts/synaplan -f ci/synaplan/lint-values-identity-sso.yaml | (! grep -q 'name: REGISTRATION_MODE$$')
	$(HELM) template charts/synaplan -f ci/synaplan/lint-values-identity-sso.yaml | (! grep -q 'name: TURNSTILE_')
	MASTER_PASSWORD=check $(HELMFILE) -e standalone --state-values-set technical.synaplan.trustedProxies=10.0.0.8,technical.synaplan.signup.ipLimit=5 -l name=synaplan template | grep -A1 -E 'name: (SYMFONY_TRUSTED_PROXIES|SIGNUP_IP_LIMIT)$$' | grep -c -E 'value: "(10\.0\.0\.8|5)"' | grep -qx 6
	MASTER_PASSWORD=check $(HELMFILE) -e standalone -l name=synaplan template | (! grep -q 'PLATFORM_LINKS_OIDC_CLOUD_')
	MASTER_PASSWORD=check $(HELMFILE) -e standalone --state-values-set technical.synaplan.oidcCloud.type=opencloud,technical.synaplan.oidcCloud.url=https://cloud.example.org,technical.synaplan.oidcCloud.clientId=opencloud,technical.synaplan.oidcCloud.mcpUrl=http://opencloud-mcp.cloud.svc:8090/mcp,images.synaplan.tag=6.1.0 -l name=synaplan template | grep -A1 -E 'name: PLATFORM_LINKS_OIDC_CLOUD_(TYPE|URL|CLIENT_ID|MCP_URL)$$' | grep -c -E 'value: "?(opencloud|https://cloud.example.org|http://opencloud-mcp.cloud.svc:8090/mcp)"?$$' | grep -qx 12
	MASTER_PASSWORD=check $(HELMFILE) -e standalone --state-values-set technical.synaplan.oidcCloud.type=opencloud,technical.synaplan.oidcCloud.url=https://cloud.example.org,technical.synaplan.oidcCloud.clientId=opencloud,technical.synaplan.oidcCloud.mcpUrl=http://opencloud-mcp.cloud.svc:8090/mcp -l name=synaplan template | grep -A1 -E 'name: PLATFORM_LINKS_OIDC_CLOUD_(TYPE|URL|CLIENT_ID|MCP_URL)$$' | grep -c -E 'value: "?(opencloud|https://cloud.example.org|http://opencloud-mcp.cloud.svc:8090/mcp)"?$$' | grep -qx 12
	(MASTER_PASSWORD=check $(HELMFILE) -e standalone --state-values-set technical.synaplan.oidcCloud.type=opencloud -l name=synaplan template 2>&1 || true) | grep -q 'oidcCloud needs type, url and clientId'
	MASTER_PASSWORD=check $(HELMFILE) -e standalone --state-values-set technical.synaplan.office.publicUrl=https://office.example.org,technical.synaplan.office.wopiUrl=http://synaplan.synaplan.svc,technical.synaplan.office.discoveryUrl=http://collabora.office.svc:9980 -l name=synaplan template | grep -A1 'name: OFFICE_DISCOVERY_URL$$' | grep -c 'value: "http://collabora.office.svc:9980"' | grep -qx 3
	(MASTER_PASSWORD=check $(HELMFILE) -e standalone --state-values-set technical.synaplan.office.discoveryUrl=http://collabora.office.svc:9980 -l name=synaplan template 2>&1 || true) | grep -q 'discoveryUrl is set without the editor'
	(MASTER_PASSWORD=check $(HELMFILE) -e standalone --state-values-set technical.synaplan.office.convertUrl=http://collabora.office.svc:9980,technical.synaplan.office.discoveryUrl=http://collabora.office.svc:9980 -l name=synaplan template 2>&1 || true) | grep -q 'discoveryUrl is set without the editor'
	(MASTER_PASSWORD=check $(HELMFILE) -e standalone --state-values-set technical.synaplan.oidcCloud.type=opencloud,technical.synaplan.oidcCloud.url=https://cloud.example.org,technical.synaplan.oidcCloud.clientId=opencloud,technical.synaplan.oidcCloud.mcpUrl=http://opencloud-mcp.cloud.svc:8090/mcp,images.synaplan.tag=6.0.0 -l name=synaplan template 2>&1 || true) | grep -q 'mcpUrl needs Synaplan 6.1.0 or newer, and images.synaplan.tag is 6.0.0'

.PHONY: clean
clean: ## Remove build artifacts
	@echo "Cleaning build artifacts..."
	@rm -rf dist/
	@rm -f /tmp/*-templated.yaml

.PHONY: install-helm-docs
install-helm-docs: ## Install helm-docs tool
	@echo "Installing helm-docs..."
	@cd /tmp && \
	wget https://github.com/norwoodj/helm-docs/releases/download/v1.14.2/helm-docs_1.14.2_Linux_x86_64.tar.gz && \
	tar -xzf helm-docs_1.14.2_Linux_x86_64.tar.gz && \
	sudo mv helm-docs /usr/local/bin/ && \
	rm helm-docs_1.14.2_Linux_x86_64.tar.gz

.PHONY: install-helm-unittest
install-helm-unittest: ## Install the helm-unittest plugin
	@echo "Installing helm-unittest..."
	@# v1.0.3 is the last release whose plugin.yaml Helm 3.14 (pinned in CI) can load.
	@$(HELM) plugin install https://github.com/helm-unittest/helm-unittest --version v1.0.3

.PHONY: install-helmfile
install-helmfile: ## Install helmfile
	@echo "Installing helmfile..."
	@cd /tmp && \
	curl -fsSL -o helmfile.tar.gz https://github.com/helmfile/helmfile/releases/download/v1.6.0/helmfile_1.6.0_linux_amd64.tar.gz && \
	tar -xzf helmfile.tar.gz helmfile && \
	sudo mv helmfile /usr/local/bin/ && \
	rm helmfile.tar.gz

.PHONY: install-k3d
install-k3d: ## Install k3d (for the e2e suite)
	@echo "Installing k3d..."
	@curl -fsSL -o /tmp/k3d https://github.com/k3d-io/k3d/releases/download/v5.8.3/k3d-linux-amd64 && \
	sudo install /tmp/k3d /usr/local/bin/k3d && \
	rm /tmp/k3d

.PHONY: install-kubeconform
install-kubeconform: ## Install kubeconform tool
	@echo "Installing kubeconform..."
	@cd /tmp && \
	curl -L https://github.com/yannh/kubeconform/releases/latest/download/kubeconform-linux-amd64.tar.gz | tar xz && \
	sudo mv kubeconform /usr/local/bin/

.PHONY: help
help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-20s\033[0m %s\n", $$1, $$2}'
