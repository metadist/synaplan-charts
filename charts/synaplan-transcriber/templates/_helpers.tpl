{{/*
Expand the name of the chart.
*/}}
{{- define "synaplan-transcriber.name" -}}
{{- default .Chart.Name .Values.nameOverride | trunc 63 | trimSuffix "-" }}
{{- end }}

{{/*
Fully qualified app name. A release name that already holds the chart name is
used as is.
*/}}
{{- define "synaplan-transcriber.fullname" -}}
{{- if .Values.fullnameOverride }}
{{- .Values.fullnameOverride | trunc 63 | trimSuffix "-" }}
{{- else }}
{{- $name := default .Chart.Name .Values.nameOverride }}
{{- if contains $name .Release.Name }}
{{- .Release.Name | trunc 63 | trimSuffix "-" }}
{{- else }}
{{- printf "%s-%s" .Release.Name $name | trunc 63 | trimSuffix "-" }}
{{- end }}
{{- end }}
{{- end }}

{{- define "synaplan-transcriber.chart" -}}
{{- printf "%s-%s" .Chart.Name .Chart.Version | replace "+" "_" | trunc 63 | trimSuffix "-" }}
{{- end }}

{{- define "synaplan-transcriber.labels" -}}
helm.sh/chart: {{ include "synaplan-transcriber.chart" . }}
{{ include "synaplan-transcriber.selectorLabels" . }}
app.kubernetes.io/version: {{ .Chart.AppVersion | quote }}
app.kubernetes.io/managed-by: {{ .Release.Service }}
app.kubernetes.io/component: {{ .Values.mode }}-transcriber
{{- end }}

{{- define "synaplan-transcriber.selectorLabels" -}}
app.kubernetes.io/name: {{ include "synaplan-transcriber.name" . }}
app.kubernetes.io/instance: {{ .Release.Name }}
{{- end }}

{{- define "synaplan-transcriber.image" -}}
{{- printf "%s/%s:%s" .Values.image.registry .Values.image.repository (.Values.image.tag | default .Chart.AppVersion) }}
{{- end }}

{{/*
The Secret the pod reads: the chart's, or secrets.existingSecret.
*/}}
{{- define "synaplan-transcriber.secretName" -}}
{{- .Values.secrets.existingSecret | default (include "synaplan-transcriber.fullname" .) }}
{{- end }}

{{/*
Checks the values once, before anything renders.
*/}}
{{- define "synaplan-transcriber.validate" -}}
{{- if not (has .Values.mode (list "jitsi" "opentalk")) }}
{{- fail (printf "mode must be jitsi or opentalk, not %q" .Values.mode) }}
{{- end }}
{{- if not (regexMatch "^https?://[^\\s]+$" (.Values.synaplan.url | default "")) }}
{{- fail "synaplan.url is needed: Synaplan's address as the pod reaches it, for example https://synaplan.example.com" }}
{{- end }}
{{- if eq .Values.mode "opentalk" }}
{{- if or (not .Values.opentalk.controllerUrl) (not .Values.opentalk.livekitUrl) }}
{{- fail "mode opentalk needs opentalk.controllerUrl and opentalk.livekitUrl" }}
{{- end }}
{{- end }}
{{- end }}

{{/*
A secret value: the one in values, else the one this release already stored,
else (when generate is set) a new one. Without generate a missing value fails
with the message in need. A new value is made once per render and kept in
.Values, so the Deployment's checksum include sees the value the Secret gets.
*/}}
{{- define "synaplan-transcriber.secretValue" -}}
{{- $existing := lookup "v1" "Secret" .ctx.Release.Namespace (include "synaplan-transcriber.fullname" .ctx) }}
{{- if .value }}{{ .value }}
{{- else if and $existing $existing.data (hasKey $existing.data .key) }}{{ index $existing.data .key | b64dec }}
{{- else if .generate }}
{{- if not (hasKey .ctx.Values "__synaplanTranscriberGenerated") }}{{ $_ := set .ctx.Values "__synaplanTranscriberGenerated" dict }}{{ end }}
{{- $made := index .ctx.Values "__synaplanTranscriberGenerated" }}
{{- if not (hasKey $made .key) }}{{ $_ := set $made .key (printf "%s%s" (.prefix | default "") (randAlphaNum 48)) }}{{ end }}
{{- index $made .key }}
{{- else }}{{ fail .need }}
{{- end }}
{{- end }}
