/**
 * SYNTHETIC sample. Text copied verbatim from the repo fixtures
 * fixtures/webhooks/validating-deleted.yaml, fixtures/inventory/services.yaml and
 * fixtures/inventory/endpointslices.yaml (the 'webhook_deleted' case in evals/sre).
 * It does not describe a real cluster. Expected result: RED, backend Service missing.
 */
export const SAMPLE_SOURCES = {
  webhook: "fixtures/webhooks/validating-deleted.yaml",
  services: "fixtures/inventory/services.yaml",
  endpointslices: "fixtures/inventory/endpointslices.yaml",
} as const;

export const SAMPLE_WEBHOOK_YAML = "apiVersion: admissionregistration.k8s.io/v1\nkind: ValidatingWebhookConfiguration\nmetadata:\n  name: guard-webhook\nwebhooks:\n  - name: guard.example.test\n    failurePolicy: Fail\n    clientConfig:\n      service:\n        name: guard-svc\n        namespace: default\n      caBundle: LS0tLS1CRUdJTiBDRVJUSUZJQ0FURS0tLS0tCk1JSUJKVENCMktBREFnRUNBaFFYcThvSmpRVnJFS0NHU3J1Vk9oQUxOcFJoa2pBRkJnTXJaWEF3SURFZU1Cd0cKQTFVRUF3d1ZaM1ZoY21RdGMzWmpMbVJsWm1GMWJIUXVjM1pqTUI0WERUSTJNREV3TVRBd01EQXdNRm9YRFRNMQpNREV3TVRBd01EQXdNRm93SURFZU1Cd0dBMVVFQXd3VlozVmhjbVF0YzNaakxtUmxabUYxYkhRdWMzWmpNQ293CkJRWURLMlZ3QXlFQVNBYmlLZW5RUU9kNlFhNEJNaWdhZWVJajFML1VUSWcyYmNONmJ1Vy9XU0tqSkRBaU1DQUcKQTFVZEVRUVpNQmVDRldkMVlYSmtMWE4yWXk1a1pXWmhkV3gwTG5OMll6QUZCZ01yWlhBRFFRRFYzWHc2YUx3RgpxNG9kMmRYY3VEMkdvcTQ0cGdSK0t3Z001K2FzVGYreG9MWi9QcHgzeFV4b0w1NDV5N2xlOExmSDRoSzFlaWwwCkE3ME9hVjg3TFFZRAotLS0tLUVORCBDRVJUSUZJQ0FURS0tLS0tCg==\n    rules:\n      - apiGroups: [\"\"]\n        apiVersions: [\"v1\"]\n        resources: [\"pods\"]\n        operations: [\"CREATE\"]\n";

export const SAMPLE_SERVICES_YAML = "apiVersion: v1\nkind: List\nitems: []\n";

export const SAMPLE_ENDPOINTSLICES_YAML = "apiVersion: discovery.k8s.io/v1\nkind: List\nitems: []\n";