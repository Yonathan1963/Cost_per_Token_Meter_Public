{{- define "ctm.fullname" -}}{{- printf "%s" .Release.Name | trunc 50 | trimSuffix "-" -}}{{- end -}}
{{- define "ctm.image" -}}{{ .Values.image.repository }}:{{ .Values.image.tag | default .Chart.AppVersion }}{{- end -}}
{{- define "ctm.labels" -}}
app.kubernetes.io/name: cost-per-token-meter
app.kubernetes.io/instance: {{ .Release.Name }}
app.kubernetes.io/version: {{ .Chart.AppVersion | quote }}
app.kubernetes.io/managed-by: {{ .Release.Service }}
helm.sh/chart: {{ .Chart.Name }}-{{ .Chart.Version }}
{{- end -}}
{{- define "ctm.selector" -}}
app.kubernetes.io/name: cost-per-token-meter
app.kubernetes.io/instance: {{ .Release.Name }}
{{- end -}}
{{- define "ctm.pgcluster" -}}{{ include "ctm.fullname" . }}-pg{{- end -}}
{{- define "ctm.bootstrapSecret" -}}{{ .Values.bootstrap.existingSecret | default (printf "%s-bootstrap" (include "ctm.fullname" .)) }}{{- end -}}

{{/* Database environment. direct=true: primary (session features: advisory locks). false: pooler if enabled.
     service: api, worker or collector. Without it, or without separateAccounts: the owner of the tables. */}}
{{- define "ctm.dbEnv" -}}
{{- $direct := .direct -}}
{{- $service := "" -}}
{{- if .ctx.Values.database.separateAccounts }}{{ $service = default "" .service }}{{ end -}}
{{- with .ctx -}}
{{- $secret := ternary (printf "%s-%s" (include "ctm.pgcluster" .) (default "app" $service)) "" (eq .Values.database.mode "cnpg") -}}
{{- if eq .Values.database.mode "cnpg" }}
- name: DB_USER
  valueFrom: { secretKeyRef: { name: {{ $secret }}, key: username } }
- name: DB_PASSWORD
  valueFrom: { secretKeyRef: { name: {{ $secret }}, key: password } }
{{- if and (not $direct) .Values.database.cnpg.pooler.enabled }}
- name: CTM_DATABASE_URL
  value: "postgresql://$(DB_USER):$(DB_PASSWORD)@{{ include "ctm.pgcluster" . }}-pooler-rw:5432/ctm?sslmode=require"
- name: CTM_DB_DISABLE_PREPARE
  value: "true"
{{- else }}
- name: CTM_DATABASE_URL
  value: "postgresql://$(DB_USER):$(DB_PASSWORD)@{{ include "ctm.pgcluster" . }}-rw:5432/ctm?sslmode=require"
{{- end }}
{{- else if $service }}
- name: CTM_DATABASE_URL
  valueFrom: { secretKeyRef: { name: {{ required (printf "database.external.%sSecret is required with database.separateAccounts" $service) (index .Values.database.external (printf "%sSecret" $service)) }}, key: url } }
{{- else }}
- name: CTM_DATABASE_URL
  valueFrom: { secretKeyRef: { name: {{ if and (not $direct) .Values.database.external.poolerSecret }}{{ .Values.database.external.poolerSecret }}{{ else }}{{ .Values.database.external.existingSecret }}{{ end }}, key: url } }
{{- end }}
- name: CTM_LEASE_NAMESPACE
  value: {{ .Values.leaseNamespace | quote }}
{{- with .Values.extraEnv }}
{{ toYaml . }}
{{- end }}
{{- end -}}
{{- end -}}

{{- define "ctm.podCommon" -}}
{{- with .Values.imagePullSecrets }}
imagePullSecrets: {{ toYaml . | nindent 2 }}
{{- end }}
serviceAccountName: {{ include "ctm.fullname" . }}
securityContext: {{ toYaml .Values.podSecurityContext | nindent 2 }}
{{- with .Values.nodeSelector }}
nodeSelector: {{ toYaml . | nindent 2 }}
{{- end }}
{{- with .Values.tolerations }}
tolerations: {{ toYaml . | nindent 2 }}
{{- end }}
{{- end -}}

{{- define "ctm.spread" -}}
{{- if .ctx.Values.topologySpread }}
topologySpreadConstraints:
  - maxSkew: 1
    topologyKey: topology.kubernetes.io/zone
    whenUnsatisfiable: ScheduleAnyway
    labelSelector: { matchLabels: { app.kubernetes.io/instance: {{ .ctx.Release.Name }}, app.kubernetes.io/component: {{ .component }} } }
  - maxSkew: 1
    topologyKey: kubernetes.io/hostname
    whenUnsatisfiable: ScheduleAnyway
    labelSelector: { matchLabels: { app.kubernetes.io/instance: {{ .ctx.Release.Name }}, app.kubernetes.io/component: {{ .component }} } }
{{- end }}
{{- end -}}
